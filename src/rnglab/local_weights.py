"""P3-U9: spray weights a switch computes from the topology alone, without the traffic matrix.

Both splits keep Spraypoint's paths (the source sprays to every neighbour, the pointing DAG takes
the packet on) and change only the source's spray shares. Pointing shares stay even: every next
hop of a Spraypoint node is one level closer to the destination, so weighting next hops by their
remaining distance gives the even split (tests/test_p3u9_local_weights.py checks this).

`depth[t, v]` is the hop count from v to t along the pointing DAG (0 at t). A neighbour v of the
source s gives a path of 1 + depth[t, v] hops.

distance_split  each neighbour's spray share is proportional to its links times
                base ** (depth[t, v] - the smallest depth among s's neighbours), so base 1 is the
                even split and base 0 sprays over the shortest paths only.
hose_split      the shortest-first split that keeps every source link within the hose bound: a
                link carries at most 1 / capacity[s] of any pair's demand, so no traffic matrix that
                s's NICs can send puts more than one link's worth on it. Levels of equal depth fill
                in order of depth, each link of a level at that cap, until the shares reach 1;
                the level that crosses 1 is shared evenly per link.
"""

import numpy as np

from rnglab.oversub import Split, even_split
from rnglab.routing import Routing
from rnglab.topology import Topology


def split(topo: Topology, routing: Routing, spec: dict) -> Split:
    """The split a `weightings` entry names: {kind: distance, base: b} or {kind: hose}."""
    if spec["kind"] == "distance":
        return distance_split(topo, routing, spec["base"])
    if spec["kind"] == "hose":
        return hose_split(topo, routing)
    raise ValueError(f"unknown weighting kind {spec['kind']!r}")


def pointing_depth(routing: Routing) -> np.ndarray:
    """int64[n_dst, n]: the longest pointing path from u to destination row t, 0 at t, -1 if u has
    no path."""
    rows, n, _ = routing.next_hop.shape
    valid = routing.next_hop >= 0
    hops = np.where(valid, routing.next_hop, 0)
    depth = np.full((rows, n), -1, dtype=np.int64)
    depth[np.arange(rows), routing.destinations] = 0
    index = np.arange(rows)[:, None, None]
    for _ in range(n + 1):
        ahead = np.where(valid, depth[index, hops], 0)
        known = valid.any(axis=2) & ~(valid & (ahead < 0)).any(axis=2)
        fresh = np.where(known & (depth != 0), ahead.max(axis=2) + 1, depth)
        if np.array_equal(fresh, depth):
            return depth
        depth = fresh
    raise ValueError("pointing graph has a cycle")


def distance_split(topo: Topology, routing: Routing, base: float) -> Split:
    links, depth, real = _spray_slots(topo, routing)
    rel = depth - np.where(real, depth, np.iinfo(np.int64).max).min(axis=2, keepdims=True)
    weight = np.where(real, links * np.power(float(base), np.where(real, rel, 0)), 0.0)
    return _split(topo, routing, weight, {"source": "distance", "base": float(base)})


def hose_split(topo: Topology, routing: Routing) -> Split:
    links, depth, real = _spray_slots(topo, routing)
    cap = np.where(topo.capacity > 0, 1.0 / np.maximum(topo.capacity, 1e-300), 0.0)[:, None]
    share = np.zeros_like(links)
    filled = np.zeros(depth.shape[:2])
    for level in range(int(depth.max()) + 1):
        at = real & (depth == level)
        level_cap = (links * at).sum(axis=2) * cap
        left = np.where(filled < 1.0 - 1e-12, 1.0 - filled, 0.0)  # rounding must not reach the next level
        f = np.clip(left / np.where(level_cap > 0, level_cap, 1.0), 0.0, 1.0)
        share += np.where(at, links * cap[..., None] * f[..., None], 0.0)
        filled += level_cap * f
    short = ~np.isclose(share.sum(axis=2), 1.0, rtol=0, atol=1e-12)
    weight = np.where(short[..., None], np.where(real, links, 0.0), share)  # fewer links than NICs: even
    return _split(topo, routing, weight, {"source": "hose"})


def _spray_slots(topo: Topology, routing: Routing):
    """Per (source s, destination row t, slot j of s's arcs): the arc's links, its head's depth
    toward t, and whether the slot is a real arc to a neighbour with a path to t."""
    if routing.first_hop != "all_neighbors":
        raise ValueError("spray weights need a routing whose source sprays to all neighbours")
    width = int(topo.degree.max())
    slot = np.arange(width)
    arcs = np.minimum(topo.indptr[:-1, None] + slot, topo.nbr.size - 1)
    in_row = slot < topo.degree[:, None]
    depth = np.transpose(pointing_depth(routing)[:, topo.nbr[arcs]], (1, 0, 2))  # [n, rows, width]
    real = in_row[:, None, :] & (depth >= 0)
    links = np.broadcast_to(np.where(in_row, topo.arc_capacity[arcs], 0)[:, None, :], depth.shape).astype(np.float64)
    return links, depth, real


def _split(topo: Topology, routing: Routing, weight: np.ndarray, meta: dict) -> Split:
    even = even_split(topo, routing)
    total = weight.sum(axis=2, keepdims=True)
    own = np.zeros(weight.shape[:2], dtype=bool)
    own[routing.destinations, np.arange(routing.destinations.size)] = True  # s = t: no pair
    use = (total[..., 0] > 0) & ~own
    spray = np.where(use[..., None], weight / np.where(total > 0, total, 1.0), even.spray)
    return Split(spray=spray, point=even.point.copy(), meta=meta)
