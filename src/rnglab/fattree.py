"""Three-tier fat tree (Figure 13's comparison fabric) and its up-down shortest-path Routing.

Layout FT-A (phase0/paper-unknowns.md 4.2, the one `costs.fat_tree` counts): a ToR sends P/2
ports to servers and P/2 up; an aggregation switch splits its P ports r:1 down:up, so the r:1
oversubscription sits between aggregation and spine; a spine uses all P ports down.

A pod is the complete bipartite graph of P r/(r+1) ToRs and P/2 aggregation switches, one link
per pair. Across pods, aggregation index j belongs to group j // g with g = P / pods; every
switch of a group connects to the P/(r+1) spines of that group, so a spine meets g switches in
each pod and fills its P ports. Every aggregation switch then reaches every pod through every
one of its spines, which needs pods to divide P and P/2 to be a multiple of g (pods even).
There are no parallel links.

Node ids run by tier: ToRs first (pod-major), then aggregation (pod-major), then spines
(group-major). Only ToRs are endpoints; a ToR's capacity is its P/2 uplinks, so r = 1 is
non-blocking.

Every shortest path here climbs, then descends (ToR, agg, [spine, agg,] ToR), so routing over
all shortest paths is up-down routing: a ToR spreads over all its aggregation switches, an
aggregation switch outside t's pod over all its spines, a spine over its switches in t's pod.
"""

import numpy as np
import scipy.sparse.csgraph

from rnglab.routing import Routing, freeze
from rnglab.topology import Topology, adjacency, from_edges


def topology(ports: int, oversub: int, pods: int) -> Topology:
    if ports % 2 or (ports * oversub) % (oversub + 1):
        raise ValueError(f"{ports} ports do not split 1:1 at the ToR and {oversub}:1 at aggregation")
    half = ports // 2
    down = ports * oversub // (oversub + 1)  # ToRs per pod
    up = ports - down  # spine links per aggregation switch
    if pods < 2 or ports % pods or half % (ports // pods):
        raise ValueError(f"{pods} pods do not divide {ports} ports into whole spine groups")
    group = ports // pods
    tors, aggs = pods * down, pods * half
    spines = (half // group) * up

    pod_tor = np.repeat(np.arange(pods), down)
    tor_ids = np.arange(tors)
    agg_ids = tors + np.arange(aggs).reshape(pods, half)
    tor_agg = [(t, a) for t in tor_ids for a in agg_ids[pod_tor[t]]]
    agg_spine = [(int(agg_ids[q, j]), tors + aggs + (j // group) * up + m)
                 for q in range(pods) for j in range(half) for m in range(up)]

    n = tors + aggs + spines
    endpoint = np.arange(n) < tors
    capacity = np.where(endpoint, float(half), 0.0)
    meta = {"generator": "fat_tree", "ports": ports, "oversub": oversub, "pods": pods,
            "servers": tors * half, "tor": tors, "aggregation": aggs, "spine": spines,
            "tors_per_pod": down}
    return from_edges(n, tor_agg + agg_spine, endpoint=endpoint, capacity=capacity, meta=meta)


def up_down(topo: Topology) -> Routing:
    """Every shortest-path next hop toward each ToR; first hop from the source by next_hop.

    level[t, u] is u's hop distance to t.
    """
    dsts = np.flatnonzero(topo.endpoint)
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True, indices=dsts).astype(np.int64)
    src, dst = topo.arc_src, topo.nbr
    closer = dist[:, dst] == dist[:, src] - 1  # [n_dst, A]
    # Slot of each closer arc among its tail's closer arcs, in neighbour order.
    before = np.cumsum(closer, axis=1) - closer
    slot = before - before[:, topo.indptr[src]]
    k = int(slot[closer].max()) + 1
    next_hop = np.full((dsts.size, topo.n, k), -1, dtype=np.int32)
    row, arc = np.nonzero(closer)
    next_hop[row, src[arc], slot[row, arc]] = dst[arc]
    dst_index = np.full(topo.n, -1, dtype=np.int32)
    dst_index[dsts] = np.arange(dsts.size, dtype=np.int32)
    return Routing(level=freeze(dist.astype(np.int8)), next_hop=freeze(next_hop), first_hop="next_hop",
                   dst_index=freeze(dst_index), meta={"routing": "up_down", "topology": topo.meta})
