"""ECMP shortest-path routing on any graph: every neighbour one hop closer to the destination.

Per endpoint t, level[t, u] is u's hop distance to t, UNREACHABLE where no path exists, and
next_hop[t, u] lists u's neighbours at distance level - 1 in neighbour order. The source injects
traffic at itself (first_hop "next_hop"), and oversub splits it per link (a neighbour behind c
parallel links takes c shares).

On a fat tree every shortest path climbs then descends, so this is up-down routing. On a graph
that a failure split (rnglab.failures), a node that cannot reach t gets no next hop toward it;
verify() counts it as unreachable rather than as a routing fault, and oversub.routable drops the
pairs it would strand.
"""

import numpy as np
import scipy.sparse.csgraph

from rnglab.routing import Routing, freeze
from rnglab.topology import Topology, adjacency

UNREACHABLE = -1
_ROWS_PER_CHUNK = 128


def build(topo: Topology) -> Routing:
    dsts = np.flatnonzero(topo.endpoint)
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True, indices=dsts).reshape(dsts.size, topo.n)
    reached = np.isfinite(dist)
    if reached.any() and dist[reached].max() > np.iinfo(np.int8).max:
        raise ValueError("a hop distance does not fit the int8 level array")
    level = np.where(reached, dist, UNREACHABLE).astype(np.int8)

    src, dst = topo.arc_src, topo.nbr
    rows, arcs = [], []
    for start in range(0, dsts.size, _ROWS_PER_CHUNK):
        d = level[start : start + _ROWS_PER_CHUNK].astype(np.int16)
        r, a = np.nonzero((d[:, src] >= 1) & (d[:, dst] == d[:, src] - 1))
        rows.append(r + start)
        arcs.append(a)
    row = np.concatenate([np.empty(0, dtype=np.int64), *rows])
    arc = np.concatenate([np.empty(0, dtype=np.int64), *arcs])
    tail = src[arc]
    # Slot of each closer arc among its tail's closer arcs; nonzero keeps (row, arc) order.
    group = row * topo.n + tail
    first = np.flatnonzero(np.diff(group, prepend=-1))
    slot = np.arange(group.size) - np.repeat(first, np.diff(np.append(first, group.size)))
    k = int(slot.max()) + 1 if slot.size else 1
    next_hop = np.full((dsts.size, topo.n, k), -1, dtype=np.int32)
    next_hop[row, tail, slot] = dst[arc]

    dst_index = np.full(topo.n, -1, dtype=np.int32)
    dst_index[dsts] = np.arange(dsts.size, dtype=np.int32)
    return Routing(level=freeze(level), next_hop=freeze(next_hop), first_hop="next_hop",
                   dst_index=freeze(dst_index), meta={"routing": "shortest_path", "topology": topo.meta})
