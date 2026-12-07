"""Three-tier fat tree (Figure 13's comparison fabric).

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

Every shortest path here climbs, then descends (ToR, agg, [spine, agg,] ToR), so
`rnglab.shortest.build` routes it up-down: a ToR spreads over all its aggregation switches, an
aggregation switch outside t's pod over all its spines, a spine over its switches in t's pod.
"""

import numpy as np

from rnglab.topology import Topology, from_edges
from rnglab.traffic import Traffic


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


def pod_cut_bound(traffic: Traffic, tors_per_pod: int, oversub: float) -> float:
    """r of `traffic` on a fat tree, without building it: the largest load over four cuts.

    ToRs are endpoints 0..T-1, pod-major in pods of `tors_per_pod`, all of one capacity c with c
    uplinks; a pod has tors_per_pod * c / oversub aggregation-spine links. The cuts are a ToR's
    uplinks (its row sum), its downlinks (its column sum), and a pod's links out of and into the
    spine layer (the demand that leaves or enters the pod). No routing beats a cut, and up-down
    ECMP splits each cut's traffic evenly over its links when every aggregation switch reaches
    every spine of its group (`topology`), so LP r = ECMP r = this bound there. A spine layer
    wired unevenly can only raise r above it. Rates are shares of c, so c cancels.
    """
    pod = traffic.src // tors_per_pod, traffic.dst // tors_per_pod
    cross = pod[0] != pod[1]
    rate = traffic.rate
    pod_links = tors_per_pod / oversub  # in units of c
    return float(max(np.bincount(traffic.src, rate).max(), np.bincount(traffic.dst, rate).max(),
                     np.bincount(pod[0][cross], rate[cross]).max(initial=0) / pod_links,
                     np.bincount(pod[1][cross], rate[cross]).max(initial=0) / pod_links))
