"""Three-tier fat tree (Figure 13's comparison fabric).

Layout FT-A (phase0/paper-unknowns.md 4.2, the one `costs.fat_tree` counts): a ToR sends P/2
ports to servers and P/2 up; an aggregation switch splits its P ports r:1 down:up, so the r:1
oversubscription sits between aggregation and spine; a spine uses all P ports down.

A pod of a ToRs holds a(r+1)/(2r) aggregation switches and joins every ToR to every one of them
with the same number of parallel links. The full pod, a = P r/(r+1), has P/2 aggregation switches
and single links; the paper's Figure 13 tree fits pods of 24 ToRs, which at 128 ports means 16
aggregation switches and 4 parallel links per ToR-aggregation pair (phase1/notes/u6.md section 4).

Full-spine layout (default): aggregation index j belongs to group j // g, and each group owns sigma spines. Within a
group the g * pods switches, pod-major, deal their P/(r+1) uplinks round-robin over the group's
spines, one link per (switch, spine), so every spine fills its P ports. g is the smallest divisor
of the pod's aggregation count that gives sigma >= P/(r+1), and every spine must reach every pod.
When pods divide P (Phase 1's trees) this makes every switch of a group link to every spine of
the group, so a spine meets each pod equally. At 128 ports and 40 pods a spine cannot (128/40 =
3.2): it meets each pod over 3 or 4 links, meta["spine_pod_links"] gives the range, and
`pod_cut_bound` is then a lower bound. In the AI layout with balance_pods=True, each pod restarts
the round-robin deal on the same spine. Uneven pod counts leave spare ports at the spines.

Node ids run by tier: ToRs first (pod-major), then aggregation (pod-major), then spines
(group-major). Only ToRs are endpoints; a ToR's capacity is its P/2 uplinks, so r = 1 is
non-blocking.

Every shortest path here climbs, then descends (ToR, agg, [spine, agg,] ToR), so
`rnglab.shortest.build` routes it up-down: a ToR spreads over all its aggregation switches, an
aggregation switch outside t's pod over all its spines, a spine over its switches in t's pod.
"""

import math

import numpy as np

from rnglab.topology import Topology, from_edges
from rnglab.traffic import Traffic


def topology(ports: int, oversub: int, pods: int, *, tors_per_pod: int | None = None,
             balance_pods: bool = False) -> Topology:
    """FT-A with optional spare spine ports for equal fan-in from every pod.

    The original reproduction fills every spine. For the AI Clos, balance_pods
    repeats the same uplink assignment in each pod when pods do not divide P.
    Each spine can then take at most floor(P / pods) links from one pod.
    """
    if ports % 2 or (ports * oversub) % (oversub + 1):
        raise ValueError(f"{ports} ports do not split 1:1 at the ToR and {oversub}:1 at aggregation")
    half = ports // 2
    down = ports * oversub // (oversub + 1)  # aggregation ports facing ToRs
    up = ports - down  # spine links per aggregation switch
    per_pod = down if tors_per_pod is None else tors_per_pod
    if per_pod < 1 or (per_pod * half) % down or half % (per_pod * half // down):
        raise ValueError(f"pods of {per_pod} ToRs do not fill whole aggregation switches with equal parallel links")
    aggs_per_pod = per_pod * half // down
    links = half // aggs_per_pod  # parallel links per ToR-aggregation pair
    if not 2 <= pods <= ports:
        raise ValueError(f"{pods} pods need between 2 and {ports} links at each spine")
    symmetric = balance_pods and ports % pods != 0
    if symmetric:
        spines = math.ceil(aggs_per_pod * up / (ports // pods))
        group = aggs_per_pod
    else:
        if (pods * aggs_per_pod * up) % ports:
            raise ValueError(f"{pods} pods do not fill whole spines")
        spines = pods * aggs_per_pod * up // ports
        group = next((g for g in range(1, aggs_per_pod + 1) if aggs_per_pod % g == 0
                      and (spines * g) % aggs_per_pod == 0 and spines * g // aggs_per_pod >= up), None)
        if group is None:
            raise ValueError(f"no spine grouping gives every aggregation switch {up} distinct spines")
    per_group = spines * group // aggs_per_pod
    tors, aggs = pods * per_pod, pods * aggs_per_pod

    tor_pod = np.repeat(np.arange(pods), per_pod)
    agg_ids = tors + np.arange(aggs).reshape(pods, aggs_per_pod)
    tor_agg = np.repeat(np.stack([np.repeat(np.arange(tors), aggs_per_pod), agg_ids[tor_pod].ravel()], axis=1),
                        links, axis=0)
    q, j = np.divmod(np.arange(aggs), aggs_per_pod)
    offset = j if symmetric else q * group + j % group
    dealt = offset[:, None] * up + np.arange(up)
    spine = tors + aggs + (j // group)[:, None] * per_group + dealt % per_group
    agg_spine = np.stack([np.repeat(tors + np.arange(aggs), up), spine.ravel()], axis=1)

    n = tors + aggs + spines
    endpoint = np.arange(n) < tors
    capacity = np.where(endpoint, float(half), 0.0)
    pod_links = np.zeros((pods, spines), dtype=np.int64)
    np.add.at(pod_links, (np.repeat(q, up), spine.ravel() - tors - aggs), 1)
    if pod_links.min() == 0:
        raise ValueError(f"{pods} pods leave a spine without a link to some pod")
    meta = {"generator": "fat_tree", "ports": ports, "oversub": oversub, "pods": pods,
            "servers": tors * half, "tor": tors, "aggregation": aggs, "spine": spines,
            "tors_per_pod": per_pod, "aggregation_per_pod": aggs_per_pod, "tor_agg_links": links,
            "spine_groups": aggs_per_pod // group, "spines_per_group": per_group,
            "spine_pod_links": [int(pod_links.min()), int(pod_links.max())]}
    return from_edges(n, np.concatenate([tor_agg, agg_spine]), endpoint=endpoint, capacity=capacity, meta=meta)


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
