"""Fat-tree topology and up-down routing, checked on trees small enough to count by hand."""

import numpy as np
import pytest

from rnglab import fattree, oversub, shortest, traffic
from rnglab.costs import fat_tree as fat_tree_counts
from rnglab.paths import min_cut
from rnglab.verify import pointing_depths, verify

TOR, AGG, SPINE = 0, 1, 2


def tiers(topo):
    m = topo.meta
    return np.repeat([TOR, AGG, SPINE], [m["tor"], m["aggregation"], m["spine"]])


def pods_of(topo):
    """Pod of each ToR and aggregation switch, -1 for spines, from the documented node order."""
    m = topo.meta
    per_pod_agg = m["aggregation"] // m["pods"]
    return np.concatenate([np.arange(m["tor"]) // m["tors_per_pod"], np.arange(m["aggregation"]) // per_pod_agg,
                           np.full(m["spine"], -1)])


@pytest.mark.parametrize(("ports", "ratio", "pods"), [(4, 3, 2), (4, 1, 4), (8, 3, 2), (8, 3, 4), (32, 3, 8)])
def test_switch_counts_equal_cost_model(ports, ratio, pods):
    topo = fattree.topology(ports, ratio, pods)
    expected = fat_tree_counts(topo.meta["servers"], ports, ratio)
    tier = tiers(topo)

    assert [(tier == k).sum() for k in (TOR, AGG, SPINE)] == [expected.tor, expected.aggregation, expected.spine]
    assert topo.n == expected.switches
    # ToRs use half their ports upward (the rest face servers); every other switch uses all P.
    assert np.all(topo.degree[tier == TOR] == ports // 2)
    assert np.all(topo.degree[tier != TOR] == ports)
    assert np.array_equal(topo.endpoint, tier == TOR)
    assert np.all(topo.capacity[topo.endpoint] == ports // 2)


def test_smallest_three_to_one_tree_by_hand():
    # 4-port, 3:1, 2 pods: each pod is 3 ToRs x 2 aggregation switches; each aggregation
    # switch has 3 ports down and 1 up, to the single 4-port spine.
    topo = fattree.topology(4, 3, 2)
    assert (topo.n, topo.meta["servers"]) == (11, 12)
    assert topo.neighbors(0).tolist() == [6, 7]
    assert topo.neighbors(3).tolist() == [8, 9]
    assert topo.neighbors(6).tolist() == [0, 1, 2, 10]
    assert topo.neighbors(10).tolist() == [6, 7, 8, 9]


def test_up_down_next_hops_by_hand():
    topo = fattree.topology(4, 3, 2)
    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    assert routing.first_hop == "next_hop"

    def hops(t, u):
        row = routing.next_hop[routing.dst_index[t], u]
        return sorted(row[row >= 0].tolist())

    assert hops(3, 0) == [6, 7]  # up to both aggregation switches
    assert hops(3, 6) == [10]  # t outside the pod: up to the spine
    assert hops(3, 10) == [8, 9]  # down into t's pod
    assert hops(3, 8) == [3]
    assert hops(3, 4) == [8, 9]  # same pod: up and straight down
    assert routing.level[routing.dst_index[3], 0] == 4
    assert routing.level[routing.dst_index[3], 4] == 2


@pytest.mark.parametrize(("ports", "ratio", "pods"), [(8, 3, 4), (32, 3, 8)])
def test_routes_climb_then_descend_over_every_equal_cost_link(ports, ratio, pods):
    topo = fattree.topology(ports, ratio, pods)
    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    tier, pod = tiers(topo), pods_of(topo)
    fewest, longest, acyclic = pointing_depths(routing)
    assert acyclic

    for row, t in enumerate(routing.destinations):
        for u in range(topo.n):
            got = set(routing.next_hop[row, u][routing.next_hop[row, u] >= 0].tolist())
            nbrs = topo.neighbors(u)
            if u == t:
                expected = set()
            elif tier[u] == TOR:
                expected = set(nbrs.tolist())  # every uplink
            elif tier[u] == AGG and pod[u] == pod[t]:
                expected = {int(t)}
            elif tier[u] == AGG:
                expected = set(nbrs[tier[nbrs] == SPINE].tolist())
            else:
                expected = set(nbrs[pod[nbrs] == pod[t]].tolist())
            assert got == expected, (int(t), u)
        tors = np.flatnonzero(tier == TOR)
        hops = np.where(pod[tors] == pod[t], 2, 4)
        hops[tors == t] = 0
        assert np.array_equal(fewest[row, tors], hops)
        assert np.array_equal(longest[row, tors], hops)


def pod_cut_bound(topo, tr):
    """Largest of: ToR uplinks and downlinks (row and column sum over P/2 links), and each
    pod's out-of-pod and into-pod demand over its P/2 * P/(r+1) aggregation-spine links."""
    m = topo.meta
    half = m["ports"] // 2
    up = m["ports"] - m["tors_per_pod"]
    amount = traffic.demand(tr, topo.capacity)
    pod = pods_of(topo)
    cross = pod[tr.src] != pod[tr.dst]
    rows = np.bincount(tr.src, amount, minlength=m["tor"])
    cols = np.bincount(tr.dst, amount, minlength=m["tor"])
    out = np.bincount(pod[tr.src][cross], amount[cross], minlength=m["pods"])
    into = np.bincount(pod[tr.dst][cross], amount[cross], minlength=m["pods"])
    return max(rows.max() / half, cols.max() / half, out.max() / (half * up), into.max() / (half * up))


@pytest.mark.parametrize("senders", [1, 2, 3])
def test_one_pod_sending_out_by_hand(senders):
    # 4-port 3:1: the pod's two aggregation-spine links carry everything that leaves pod 0.
    # Each sender sends its full 2 units, so r = 2 * senders / 2 = senders, LP and ECMP.
    topo = fattree.topology(4, 3, 2)
    routing = shortest.build(topo)
    tr = traffic.Traffic(src=np.arange(senders), dst=3 + np.arange(senders), rate=np.ones(senders), meta={})

    assert oversub.lp(topo, routing, tr).r == pytest.approx(senders, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(senders)


def test_inside_one_pod_is_non_blocking():
    topo = fattree.topology(4, 3, 2)
    routing = shortest.build(topo)
    tr = traffic.Traffic(src=np.array([0, 1, 2]), dst=np.array([1, 2, 0]), rate=np.ones(3), meta={})
    assert oversub.lp(topo, routing, tr).r == pytest.approx(1.0, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(1.0)


@pytest.mark.parametrize("seed", range(3))
def test_classic_k4_fat_tree_is_non_blocking(seed):
    # 4-port 1:1 with 4 pods is the k=4 fat tree of 20 switches and 16 servers.
    topo = fattree.topology(4, 1, 4)
    routing = shortest.build(topo)
    assert (topo.n, topo.meta["servers"]) == (20, 16)
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), seed)
    assert oversub.lp(topo, routing, tr).r == pytest.approx(1.0, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(1.0)


def test_pod_to_pod_permutation_is_the_worst_case():
    # 8-port 3:1, 4 pods of 6 ToRs: every ToR of pod q sends to pod q + 1, so each pod pushes
    # 6 * 4 = 24 units through 4 * 2 = 8 aggregation-spine links: r = 3.
    topo = fattree.topology(8, 3, 4)
    routing = shortest.build(topo)
    src = np.arange(24)
    tr = traffic.Traffic(src=src, dst=(src + 6) % 24, rate=np.ones(24), meta={})
    assert oversub.lp(topo, routing, tr).r == pytest.approx(3.0, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(3.0)


@pytest.mark.parametrize("pattern", ["matchings", "clique", "hubs"])
@pytest.mark.parametrize("f", [0.1, 0.4, 1.0])
def test_lp_and_ecmp_meet_the_pod_cut_bound(pattern, f):
    # Up-down ECMP spreads a pod's traffic evenly over its aggregation-spine links, so even
    # splitting already meets the cut bound and the LP cannot do better.
    topo = fattree.topology(8, 3, 4)
    routing = shortest.build(topo)
    tr = traffic.PATTERNS[pattern](np.flatnonzero(topo.endpoint), f, (7, 1))
    bound = pod_cut_bound(topo, tr)
    assert oversub.lp(topo, routing, tr).r == pytest.approx(bound, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(bound)


@pytest.mark.parametrize(("ports", "ratio", "pods"), [(32, 2, 8), (32, 3, 128), (32, 3, 1), (32, 3, 64), (6, 3, 2)])
def test_layouts_that_cannot_be_wired_are_rejected(ports, ratio, pods):
    # Ports that do not split, one pod, and 64 or 128 pods, where a spine's 32 ports cannot reach every pod.
    with pytest.raises(ValueError):
        fattree.topology(ports, ratio, pods)


def test_every_pair_has_as_many_disjoint_paths_as_uplinks():
    # Section 9.3 (p.11): shortest-path routing on a fat tree finds edge-disjoint paths equal to
    # the ToR degree. 8-port: 4 uplinks per ToR, so every ordered ToR pair has min cut 4.
    topo = fattree.topology(8, 3, 4)
    routing = shortest.build(topo)
    s, t = np.nonzero(~np.eye(topo.meta["tor"], dtype=bool))
    assert np.all(min_cut(topo, routing, s, t) == 4)
