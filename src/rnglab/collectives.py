"""GPU-level collective traffic as GpuTraffic (phase3/PLAN.md sections 2-3).

Each generator gives the bytes of one whole collective at the algorithm level: who sends how many
bytes to whom, not NCCL's chunking, pipelining or protocol (PLAN section 6). GPU ids follow
rnglab.attachment: GPU = server * gpus_per_server + NIC index. A job is a list of whole servers
in rank order (`place_job`, `job_gpus`).

ring_allreduce(servers, size): NCCL's ring algorithm with one channel per NIC. Channel c carries
  size / gpus_per_server bytes around a ring of all N job GPUs: inside a server over NVLink from
  GPU c to c + 1, ..., c - 1 (mod gpus_per_server), between servers from NIC c to NIC c of the
  next server, rail-aligned as NCCL's PXN forwarding keeps it on rail-optimized fabrics [추론].
  The leaving hop is recorded from GPU c, whose NIC sends it. The ring runs 2(N - 1) steps
  (reduce-scatter, then all-gather), and in every step each rank sends 1/N of its channel's bytes
  to its successor, so every step has the same pairs and bytes. The result is the aggregate over
  all steps: 2(N - 1)/N * size / gpus_per_server per ring edge, 2(N - 1) * size in all. After
  attachment.switch_traffic scales to line rate, one step and the aggregate give the same r.
all_to_all(groups, size, skew, seed): each row of `groups` is one expert-parallel group running
  its own all-to-all (MoE dispatch). A GPU splits its size bytes over the group's members in
  proportion to their weights and keeps its own share. skew = 0 is the uniform all-to-all, size / E
  to each other member; skew = a > 0 gives the members Zipf weights k^-a in a seeded random order,
  so a few hot experts receive most tokens. Either way a group moves (E - 1) * size bytes. The
  combine step is the same flows reversed. It builds k * E * (E - 1) flows.
parameter_server(workers, servers, size): the model's size bytes sharded evenly over the k
  servers; each worker pushes size / k gradient bytes to each server and pulls size / k parameter
  bytes back, 2 * workers * size bytes in all.
permutation(gpus, size, seed): a uniform random derangement of `gpus`, size bytes per GPU.
switch_permutation(att, size, seed): the switch-level worst case. A random derangement of the NIC
  switches sends the j-th NIC of switch u to the j-th NIC of its partner, rotated by one when the
  two switches share servers (rail leaves of one group), so no pair stays on NVLink. After
  switch_traffic every switch sends its whole NIC capacity to one other: traffic.matchings(1).
"""

import numpy as np

from rnglab.attachment import Attachment
from rnglab.traffic import GpuTraffic, derangement

PLACEMENTS = ("contiguous", "random")


def place_job(servers: int, f: float, how: str, seed=0) -> np.ndarray:
    """int64[k], k = max(1, round(f * servers)) server ids in rank order. "contiguous" takes servers
    0..k-1, "random" a seeded uniform sample, sorted (launchers rank hosts in name order)."""
    if not 0 < f <= 1:
        raise ValueError(f"job fraction {f} outside (0, 1]")
    k = max(1, round(f * servers))
    if how == "contiguous":
        return np.arange(k)
    if how == "random":
        return np.sort(np.random.default_rng(seed).choice(servers, size=k, replace=False))
    raise ValueError(f"unknown placement {how!r}, expected one of {PLACEMENTS}")


def job_gpus(servers, gpus_per_server: int = 8) -> np.ndarray:
    """int64[S * gpus_per_server]: the GPUs of `servers`, server by server."""
    servers = np.asarray(servers, dtype=np.int64)
    return (servers[:, None] * gpus_per_server + np.arange(gpus_per_server)).ravel()


def ring_allreduce(servers, size: float, *, gpus_per_server: int = 8) -> GpuTraffic:
    servers = np.asarray(servers, dtype=np.int64)
    if np.unique(servers).size != servers.size:
        raise ValueError("a server appears twice in the ring")
    g, count = gpus_per_server, servers.size
    ranks = count * g
    if ranks < 2:
        raise ValueError("a ring needs at least 2 GPUs")
    channel = np.arange(g)
    step = np.arange(g - 1)
    base = servers[:, None, None] * g
    local_src = base + (channel[:, None] + step) % g  # [server, channel, hop]
    local_dst = base + (channel[:, None] + step + 1) % g
    if count > 1:
        cross_src = (servers[:, None] * g + channel).ravel()
        cross_dst = (np.roll(servers, -1)[:, None] * g + channel).ravel()
    else:  # one server: the ring closes over NVLink
        cross_src, cross_dst = servers[0] * g + (channel - 1) % g, servers[0] * g + channel
    src = np.concatenate([local_src.ravel(), cross_src])
    dst = np.concatenate([local_dst.ravel(), cross_dst])
    per_edge = 2 * (ranks - 1) / ranks * size / g
    meta = {"collective": "ring_allreduce", "servers": int(count), "ranks": int(ranks), "size": size,
            "channels": g, "steps": 2 * (ranks - 1)}
    return _flows(src, dst, np.full(src.size, per_edge), meta)


def all_to_all(groups, size: float, *, skew: float = 0.0, seed=0) -> GpuTraffic:
    groups = np.atleast_2d(np.asarray(groups, dtype=np.int64))
    k, members = groups.shape
    if members < 2 or np.unique(groups).size != groups.size:
        raise ValueError("groups need at least 2 members and no GPU twice")
    if skew:
        rng = np.random.default_rng(seed)
        weight = (1.0 + np.stack([rng.permutation(members) for _ in range(k)])) ** -skew
    else:
        weight = np.ones((k, members))
    share = weight / weight.sum(axis=1, keepdims=True)
    src = np.broadcast_to(groups[:, :, None], (k, members, members))
    dst = np.broadcast_to(groups[:, None, :], (k, members, members))
    amount = np.broadcast_to(size * share[:, None, :], (k, members, members))
    off = ~np.eye(members, dtype=bool)[None].repeat(k, axis=0)
    meta = {"collective": "all_to_all", "groups": int(k), "group_size": int(members), "size": size, "skew": skew,
            "seed": seed}
    return _flows(src[off], dst[off], amount[off], meta)


def parameter_server(workers, servers, size: float) -> GpuTraffic:
    workers = np.asarray(workers, dtype=np.int64)
    servers = np.asarray(servers, dtype=np.int64)
    if np.intersect1d(workers, servers).size or not workers.size or not servers.size:
        raise ValueError("workers and servers must be non-empty and disjoint")
    w = np.repeat(workers, servers.size)
    s = np.tile(servers, workers.size)
    shard = size / servers.size
    meta = {"collective": "parameter_server", "workers": int(workers.size), "servers": int(servers.size),
            "size": size}
    return _flows(np.concatenate([w, s]), np.concatenate([s, w]), np.full(2 * w.size, shard), meta)


def permutation(gpus, size: float, seed) -> GpuTraffic:
    gpus = np.asarray(gpus, dtype=np.int64)
    perm = derangement(gpus.size, np.random.default_rng(seed))
    meta = {"collective": "permutation", "gpus": int(gpus.size), "size": size, "seed": _seed(seed)}
    return _flows(gpus, gpus[perm], np.full(gpus.size, float(size)), meta)


def switch_permutation(att: Attachment, size: float, seed) -> GpuTraffic:
    switches, per_switch = np.unique(att.switch, return_counts=True)
    if np.any(per_switch != per_switch[0]) or switches.size < 2:
        raise ValueError("a switch permutation needs at least 2 switches with the same NIC count")
    nics = np.argsort(att.switch, kind="stable").reshape(switches.size, per_switch[0])
    partner = nics[derangement(switches.size, np.random.default_rng(seed))]
    shared = np.any(att.server[nics] == att.server[partner], axis=1)
    partner[shared] = np.roll(partner[shared], 1, axis=1)
    if np.any(att.server[nics] == att.server[partner]):
        raise ValueError("no rotation keeps every pair on different servers")
    meta = {"collective": "switch_permutation", "switches": int(switches.size), "size": size, "seed": _seed(seed)}
    return _flows(nics.ravel(), partner.ravel(), np.full(nics.size, float(size)), meta)


def _flows(src, dst, size, meta: dict) -> GpuTraffic:
    def frozen(values, dtype):
        array = np.array(values, dtype=dtype)
        array.flags.writeable = False
        return array

    return GpuTraffic(src=frozen(src, np.int32), dst=frozen(dst, np.int32), bytes=frozen(size, np.float64), meta=meta)


def _seed(seed):
    seed = [int(x) for x in np.atleast_1d(seed)]
    return seed if len(seed) > 1 else seed[0]
