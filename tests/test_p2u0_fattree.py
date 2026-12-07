"""Fat trees whose pods hold fewer ToRs than an aggregation switch has down ports, so each
ToR-aggregation pair carries parallel links."""

import numpy as np
import pytest

from rnglab import fattree, oversub, shortest, traffic
from rnglab.costs import fat_tree as fat_tree_counts
from rnglab.paths import min_cut
from rnglab.verify import verify


def test_eight_port_tree_with_two_links_per_tor_aggregation_pair():
    # 8 ports, 3:1: a ToR has 4 uplinks, an aggregation switch 6 down and 2 up. Pods of 3 ToRs
    # need 3 * 4 / 6 = 2 aggregation switches, so every ToR-aggregation pair has 2 links.
    # 4 pods: 12 ToRs, 8 aggregation, 8 * 2 / 8 = 2 spines, each meeting every pod twice.
    topo = fattree.topology(8, 3, 4, tors_per_pod=3)
    tors, aggs = np.arange(12), 12 + np.arange(8)

    assert (topo.meta["tor"], topo.meta["aggregation"], topo.meta["spine"]) == (12, 8, 2)
    assert topo.meta["tor_agg_links"] == 2
    assert topo.meta["spine_pod_links"] == [2, 2]
    assert topo.neighbors(0).tolist() == [12, 13]
    assert topo.arc_capacity[topo.indptr[0] : topo.indptr[1]].tolist() == [2, 2]
    assert np.all(topo.link_degree[tors] == 4)
    assert np.all(topo.link_degree[aggs] == 8)
    assert np.all(topo.link_degree[20:] == 8)
    assert np.all(topo.capacity[tors] == 4)

    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    # Every ToR pair has the ToR's 4 uplinks as link-disjoint paths, inside a pod or across.
    assert min_cut(topo, routing, [0, 0], [1, 3]).tolist() == [4, 4]

    # The 3 ToRs of pod 0 send everything to pod 1: 12 units over pod 0's 4 spine links.
    tr = traffic.Traffic(src=np.arange(3, dtype=np.int32), dst=np.arange(3, 6, dtype=np.int32), rate=np.ones(3),
                         meta={})
    assert oversub.lp(topo, routing, tr).r == pytest.approx(3.0, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(3.0)
    assert fattree.pod_cut_bound(tr, 3, 3) == pytest.approx(3.0)


@pytest.mark.parametrize("pattern", ["matchings", "clique", "hubs"])
@pytest.mark.parametrize("f", [0.25, 0.5, 1.0])
def test_evenly_wired_parallel_tree_meets_the_pod_cut_bound(pattern, f):
    topo = fattree.topology(8, 3, 4, tors_per_pod=3)
    routing = shortest.build(topo)
    tr = traffic.PATTERNS[pattern](np.flatnonzero(topo.endpoint), f, (7, round(100 * f)))
    bound = fattree.pod_cut_bound(tr, 3, 3)

    assert oversub.lp(topo, routing, tr).r == pytest.approx(bound, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(bound, rel=1e-9)


def test_unevenly_wired_spines_never_beat_the_bound():
    # 16 ports, 3:1, pods of 6 ToRs: 4 aggregation switches with 2 links to each ToR, 4 spine
    # links each. 5 pods give 5 spines of 16 ports, 3.2 links per pod on average.
    topo = fattree.topology(16, 3, 5, tors_per_pod=6)
    routing = shortest.build(topo)
    assert topo.meta["spine_pod_links"] == [3, 4]
    assert verify(topo, routing).ok
    for seed in range(4):
        tr = traffic.matchings(np.flatnonzero(topo.endpoint), 1.0, seed)
        assert oversub.lp(topo, routing, tr).r >= fattree.pod_cut_bound(tr, 6, 3) - 1e-6


def test_paper_tree_has_the_paper_switch_counts_and_passes_verify():
    topo = fattree.topology(128, 3, 40, tors_per_pod=24)
    counts = fat_tree_counts(topo.meta["servers"], 128, 3)
    tors = np.flatnonzero(topo.endpoint)

    assert (topo.meta["tor"], topo.meta["aggregation"], topo.meta["spine"]) == (960, 640, 160)
    assert (counts.tor, counts.aggregation, counts.spine) == (960, 640, 160)
    assert topo.meta["servers"] == 61_440
    assert topo.meta["tor_agg_links"] == 4
    assert np.all(topo.degree[tors] == 16) and np.all(topo.link_degree[tors] == 64)
    assert np.all(topo.link_degree[960:] == 128)
    assert topo.meta["spine_pod_links"] == [3, 4]
    assert verify(topo, shortest.build(topo)).ok


@pytest.mark.parametrize(("ports", "ratio", "pods", "per_pod"), [(8, 3, 4, 4), (8, 3, 2, 3), (128, 3, 7, 24)])
def test_rejects_pods_that_do_not_wire_evenly(ports, ratio, pods, per_pod):
    with pytest.raises(ValueError):
        fattree.topology(ports, ratio, pods, tors_per_pod=per_pod)
