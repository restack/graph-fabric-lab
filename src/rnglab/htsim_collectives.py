"""Collectives as htsim_graph connection schedules, and a max-min fluid model of one (P3-U4).

A `Schedule` is the connection matrix of one collective: connections between hosts with their
bytes, what starts each (time 0 or a barrier) and which barrier each one's completion signals.
`htsim_export.write_matrix` writes start times only; `write` adds upstream's trigger lines
(uet-htsim datacenter/connection_matrix.cpp): `trigger <id>` makes a connection wait for barrier
<id> and `send_done_trigger <id>` activates it once the sender has every byte acknowledged. A
barrier fires after `count` activations, count being the number of connections that signal it.

Only the sender signals. At the pinned commit UecSink stores a recv_done_trigger but nothing
activates it (uec.cpp:3019-3021; the one activate() is UecSrc's, uec.cpp:860), so a schedule
that waited on receipt would never start. Send-done comes one ACK latency after receipt.
htsim_graph wires one send-done trigger per connection, so each connection signals at most one
barrier.

Hosts are GPU NICs, host g = GPU g (`Hosts(switch=Attachment.switch)`). A GPU pair on one
server talks over NVLink and never reaches its NICs, so every builder drops it.

A connection is one QP: htsim_graph's switches hash (flow id, entropy), and every connection has
its own flow id, so a single-entropy connection keeps one path for its life and a new connection
draws a new one. Real collectives reuse their QPs across steps; the builders therefore give each
QP one connection per phase:

  long_lived(flows, server, conns)   size 0, start 0: the steady-state reference
  ring(flows, server, conns)         every cross-server ring edge of
                                     collectives.ring_allreduce, all 2(N - 1) steps in one
                                     connection per QP, start 0. No step coupling: a fast edge
                                     does not wait for a slow one upstream
  all_to_all(flows, server, conns)   dispatch at 0; every dispatch connection into GPU e signals
                                     barrier e when sent, and e's combine (the same pairs
                                     reversed) waits for it
  ring_steps(src, dst, step_bytes, steps)
                                     one connection per (edge, step), step k waiting for every
                                     edge's step k - 1 (a per-step barrier, the strictest ring).
                                     Each step is a new connection, so a single-entropy run
                                     redraws its path every step; used to check the triggers
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import scipy.sparse

from rnglab.traffic import GpuTraffic

_TOL = 1e-9
MSS_HEADER = 64  # UecSrc::_hdr_size: a wire packet of `mtu` bytes carries mtu - 64 payload bytes


@dataclass(frozen=True, eq=False)
class Schedule:
    src: np.ndarray  # int32[C], host
    dst: np.ndarray  # int32[C], host
    size: np.ndarray  # int64[C], payload bytes; 0 never ends
    phase: np.ndarray  # int8[C], 0 for connections that start at time 0
    pair: np.ndarray  # int32[C], the GPU pair (row of the phase's traffic) the connection carries
    after: np.ndarray  # int32[C], barrier the connection waits for, -1 to start at 0
    signals: np.ndarray  # int32[C], barrier its send-done activates, -1 none
    barriers: int
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        c = self.src.size
        if not all(a.size == c for a in (self.dst, self.size, self.phase, self.pair, self.after, self.signals)):
            raise ValueError("every connection field needs one entry per connection")
        if np.any(self.src == self.dst):
            raise ValueError("a connection from a host to itself")
        waits = np.unique(self.after[self.after >= 0])
        if not np.array_equal(waits, np.flatnonzero(self.counts())) or waits.size != self.barriers:
            raise ValueError("every barrier needs at least one waiting connection and one signal")

    def counts(self) -> np.ndarray:
        """int64[B]: activations each barrier needs before it fires."""
        return np.bincount(self.signals[self.signals >= 0], minlength=self.barriers)


def split(size, conns: int) -> np.ndarray:
    """int64[P, conns]: each pair's bytes over `conns` connections, as even as whole bytes allow."""
    size = np.asarray(size, dtype=np.int64)
    base, extra = np.divmod(size, conns)
    return base[:, None] + (np.arange(conns) < extra[:, None])


def network_pairs(flows: GpuTraffic, server: np.ndarray) -> np.ndarray:
    """bool[F]: pairs on different servers, the ones that use NICs."""
    return server[flows.src] != server[flows.dst]


def long_lived(flows: GpuTraffic, server: np.ndarray, conns: int) -> Schedule:
    keep = np.flatnonzero(network_pairs(flows, server))
    src, dst = np.repeat(flows.src[keep], conns), np.repeat(flows.dst[keep], conns)
    return _independent(src, dst, np.zeros(src.size, dtype=np.int64), np.repeat(keep, conns),
                        meta={"workload": "long_lived", "connections_per_pair": conns})


def ring(flows: GpuTraffic, server: np.ndarray, conns: int) -> Schedule:
    keep = np.flatnonzero(network_pairs(flows, server))
    size = split(np.rint(flows.bytes[keep]).astype(np.int64), conns).ravel()
    src, dst = np.repeat(flows.src[keep], conns), np.repeat(flows.dst[keep], conns)
    return _independent(src, dst, size, np.repeat(keep, conns),
                        meta={"workload": "ring", "connections_per_pair": conns, **flows.meta})


def all_to_all(flows: GpuTraffic, server: np.ndarray, conns: int) -> Schedule:
    keep = np.flatnonzero(network_pairs(flows, server))
    size = split(np.rint(flows.bytes[keep]).astype(np.int64), conns).ravel()
    src, dst = np.repeat(flows.src[keep], conns), np.repeat(flows.dst[keep], conns)
    experts, barrier = np.unique(dst, return_inverse=True)  # barrier b: GPU experts[b] has all its tokens
    pair = np.repeat(keep, conns)
    none = np.full(src.size, -1)
    return Schedule(
        src=_i32(np.concatenate([src, dst])), dst=_i32(np.concatenate([dst, src])),
        size=np.concatenate([size, size]).astype(np.int64),
        phase=np.concatenate([np.zeros(src.size), np.ones(src.size)]).astype(np.int8),
        pair=_i32(np.concatenate([pair, pair])),
        after=_i32(np.concatenate([none, barrier])),  # the combine from dst waits for dst's barrier
        signals=_i32(np.concatenate([barrier, none])),
        barriers=int(experts.size),
        meta={"workload": "all_to_all", "connections_per_pair": conns, **flows.meta})


def ring_steps(src, dst, step_bytes, steps: int) -> Schedule:
    """Edge i (src[i] -> dst[i], dst[i - 1] == src[i] around the ring) sends step_bytes[i] in each
    of `steps` steps, one connection per (edge, step), numbered edge-major within a step; barrier
    k - 1 waits for every edge's step k - 1 and starts step k."""
    src, dst = np.asarray(src), np.asarray(dst)
    edges = src.size
    if edges < 2 or not np.array_equal(np.roll(dst, 1), src):
        raise ValueError("edges must form one ring: dst[i - 1] == src[i]")
    step = np.repeat(np.arange(steps), edges)
    edge = np.tile(np.arange(edges), steps)
    return Schedule(
        src=_i32(src[edge]), dst=_i32(dst[edge]), size=np.asarray(step_bytes, dtype=np.int64)[edge],
        phase=step.astype(np.int8), pair=_i32(edge),
        after=_i32(step - 1), signals=_i32(np.where(step == steps - 1, -1, step)),
        barriers=steps - 1, meta={"workload": "ring_steps", "steps": steps, "edges": edges})


def write(path: Path, hosts: int, s: Schedule) -> None:
    """Upstream's connection matrix with barrier triggers; connection i gets flow id i + 1 and
    barrier b trigger id b + 1."""
    if np.any(s.size > np.iinfo(np.int32).max):
        raise ValueError("upstream reads size as an int")
    lines = [f"Nodes {hosts}", f"Connections {s.src.size}", f"Triggers {s.barriers}"]
    for i, (a, b, size, after, signal) in enumerate(zip(s.src.tolist(), s.dst.tolist(), s.size.tolist(),
                                                         s.after.tolist(), s.signals.tolist())):
        start = f"trigger {after + 1}" if after >= 0 else "start 0"
        done = f" send_done_trigger {signal + 1}" if signal >= 0 else ""
        lines.append(f"{a}->{b} id {i + 1} {start} size {size}{done}")
    lines += [f"trigger id {b + 1} barrier count {n}" for b, n in enumerate(s.counts().tolist())]
    Path(path).write_text("\n".join(lines) + "\n")


def wire_bytes(size, mtu: int) -> np.ndarray:
    """float64: bytes on the wire for `size` payload bytes in full UEC packets."""
    return np.ceil(np.asarray(size, dtype=np.float64) / (mtu - MSS_HEADER)) * mtu


def maxmin(fractions: scipy.sparse.csr_array, capacity: np.ndarray, *, slack: float = 0.0) -> np.ndarray:
    """float64[F]: `fluid.maxmin` rates by progressive filling, freezing in one step the flows on
    every link whose fair share is within (1 + slack) of the tightest. With slack 0 it is
    fluid.maxmin; with slack s the rates stay within about a fraction s of max-min (tested). A
    link's load per unit of rate is kept up to date by subtracting what each frozen flow used, so
    the work is one pass over the matrix plus one pass over the links per step."""
    rows = scipy.sparse.csr_array(fractions)
    cols = rows.T.tocsr()  # row l lists the flows on link l
    flows = rows.shape[0]
    rate = np.zeros(flows)
    residual = np.asarray(capacity, dtype=np.float64).copy()
    active = np.ones(flows, dtype=bool)
    pace = np.asarray(rows.sum(axis=0)).ravel()  # link load added per unit of rate of the active flows
    level = 0.0
    while active.any():
        loaded = pace > _TOL
        share = np.full(residual.shape, np.inf)
        share[loaded] = residual[loaded] / pace[loaded]
        step = share.min()
        if not np.isfinite(step):
            raise ValueError("a flow touches no link")
        level += step
        residual -= step * pace
        tight = np.flatnonzero(loaded & (share <= step * (1 + slack + 1e-9)))
        hit = np.unique(cols[tight].indices)
        frozen = hit[active[hit]]
        rate[frozen] = level
        active[frozen] = False
        pace -= np.asarray(rows[frozen].sum(axis=0)).ravel()
        pace[np.abs(pace) <= _TOL] = 0.0
    return rate


def fluid_finish(s: Schedule, fractions: scipy.sparse.csr_array, capacity: np.ndarray, wire: np.ndarray, *,
                 rel_step: float = 0.01, slack: float = 0.01) -> np.ndarray:
    """float64[C]: finish time of each connection when active connections share the links max-min
    fairly (`maxmin`) and a barrier starts its connections when its last signal finishes.

    fractions[c, l] is connection c's share on link l (its paths), capacity[l] in bytes per second,
    wire[c] the bytes it moves. Rates are recomputed after each batch: a batch runs to the next
    finish or for rel_step of the time elapsed, whichever is later, at the rates of its start;
    connections due inside it finish at their own times, and connections it releases start at its
    end. Times are therefore late by about rel_step + slack at most, and the number of batches is
    about ln(last finish / first finish) / rel_step.
    """
    if np.any(s.size <= 0):
        raise ValueError("fluid_finish needs every connection to end")
    remaining = np.asarray(wire, dtype=np.float64).copy()
    finish = np.full(s.src.size, np.inf)
    pending = s.counts().copy()
    waiting = s.after >= 0
    active = ~waiting
    now = 0.0
    while active.any():
        idx = np.flatnonzero(active)
        rate = maxmin(fractions[idx], capacity, slack=slack)
        due = remaining[idx] / rate
        horizon = max(due.min(), rel_step * now)
        done = due <= horizon
        finish[idx[done]] = now + due[done]
        remaining[idx] -= rate * horizon
        remaining[idx[done]] = 0.0
        active[idx[done]] = False
        now += horizon
        if s.barriers:
            signals = s.signals[idx[done]]
            np.subtract.at(pending, signals[signals >= 0], 1)
            released = waiting & (pending[np.maximum(s.after, 0)] == 0)
            waiting &= ~released
            active |= released
    return finish


def _independent(src, dst, size, pair, meta) -> Schedule:
    none = np.full(src.size, -1, dtype=np.int32)
    return Schedule(src=_i32(src), dst=_i32(dst), size=np.asarray(size, dtype=np.int64),
                    phase=np.zeros(src.size, dtype=np.int8), pair=_i32(pair), after=none, signals=none.copy(),
                    barriers=0, meta=meta)


def _i32(values) -> np.ndarray:
    return np.asarray(values, dtype=np.int32)
