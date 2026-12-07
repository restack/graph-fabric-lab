import numpy as np
import pytest

from rnglab.paths import k_shortest, k_shortest_entries, min_cut, next_hop_entries
from rnglab.routing import Routing
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import from_edges

PRISM = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (0, 3), (1, 4), (2, 5)]
SQUARE = [(0, 1), (1, 2), (2, 3), (3, 0)]

# Destination 0 with neighbours 1 and 2; node 3 points only to 1, node 4 only to 3.
FUNNEL = [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (1, 4), (2, 4)]
FUNNEL_NEXT_HOP = [[], [0], [0], [1], [3]]


def funnel_routing(first_hop):
    next_hop = np.full((1, 5, 1), -1, dtype=np.int32)
    for u, hops in enumerate(FUNNEL_NEXT_HOP):
        next_hop[0, u, : len(hops)] = hops
    dst_index = np.array([0, -1, -1, -1, -1], dtype=np.int32)
    return Routing(level=np.zeros((1, 5), dtype=np.int8), next_hop=next_hop, first_hop=first_hop,
                   dst_index=dst_index, meta={"routing": "hand"})


def test_min_cut_counts_spray_arcs_and_the_bottleneck_behind_them():
    topo = from_edges(5, FUNNEL)
    routing = funnel_routing("all_neighbors")

    # s=4 sprays to 1, 2 and 3, but 3 points only to 1, so arcs 1->0 and 2->0 cut it: 2.
    # s=3 has one next hop, yet spraying reaches both 1 and 2: 2.
    # s=1 sprays to 0, 3 and 4, but 3 and 4 lead back into 1: 1.
    # s=2 has 2->0 and 2->3->1->0: 2.
    cuts = min_cut(topo, routing, [4, 3, 1, 2], [0, 0, 0, 0])

    assert cuts.tolist() == [2, 2, 1, 2]


def test_min_cut_with_next_hop_first_hop_uses_only_the_sources_next_hops():
    topo = from_edges(5, FUNNEL)

    cuts = min_cut(topo, funnel_routing("next_hop"), [4, 3], [0, 0])

    assert cuts.tolist() == [1, 1]


def test_min_cut_rejects_a_target_that_is_not_a_destination():
    topo = from_edges(5, FUNNEL)

    with pytest.raises(ValueError):
        min_cut(topo, funnel_routing("all_neighbors"), [0], [4])


def test_spraypoint_prism_reaches_the_degree_for_every_pair():
    # p=1, h=2: WP0 = N(t), the two other nodes are WP1 and each points to both of its
    # WP0 neighbours, so each of the source's 3 spray arcs reaches t on its own path.
    topo = from_edges(6, PRISM)
    routing = build(topo, SpraypointConfig(p=1, h=2, seed=3))
    s, t = np.nonzero(~np.eye(6, dtype=bool))

    assert min_cut(topo, routing, s, t).tolist() == [3] * 30


@pytest.mark.parametrize("ties", ["yen", "uniform"])
def test_k_shortest_on_a_square(ties):
    topo = from_edges(4, SQUARE)

    # (0, 2): two 2-hop paths, edge-disjoint. (0, 1): the edge, then the 3-hop way round.
    out = k_shortest(topo, [0, 0], [2, 1], [1, 2, 3], ties=ties)

    assert out[1]["min_cut"].tolist() == [1, 1]
    assert out[1]["routers"].tolist() == [3, 2]
    assert out[2]["min_cut"].tolist() == [2, 2]
    assert out[2]["routers"].tolist() == [6, 6]
    assert out[3]["paths"].tolist() == [2, 2]  # only two loopless paths exist


@pytest.mark.parametrize("ties", ["yen", "uniform"])
def test_k_shortest_min_cut_counts_a_shared_arc_once(ties):
    # Both 0->4 paths leave through arc 0->1.
    topo = from_edges(5, [(0, 1), (1, 2), (1, 3), (2, 4), (3, 4)])

    out = k_shortest(topo, [0], [4], [2], ties=ties)

    assert out[2]["paths"].tolist() == [2]
    assert out[2]["min_cut"].tolist() == [1]


# 0 and 1 are adjacent and share middles 2, 3, 4; 5 hangs off 2 and 1, a 3-hop way round.
FAN = [(0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (1, 3), (1, 4), (2, 5), (5, 1)]


@pytest.mark.parametrize("seed", range(5))
def test_uniform_ties_keep_every_shorter_path_and_fill_from_the_next_length(seed):
    topo = from_edges(6, FAN)

    # k=3: the edge plus two of the three 2-hop paths. k=5: the edge, all three 2-hop
    # paths and the 3-hop path 0-2-5-1, which shares arc 0->2 with 0-2-1.
    out = k_shortest(topo, [0], [1], [3, 5], ties="uniform", seed=seed)

    assert (out[3]["min_cut"].tolist(), out[3]["routers"].tolist()) == ([3], [2 + 3 + 3])
    assert (out[5]["min_cut"].tolist(), out[5]["routers"].tolist()) == ([4], [2 + 3 * 3 + 4])


def test_k_shortest_rejects_an_unknown_tie_rule():
    with pytest.raises(ValueError):
        k_shortest(from_edges(4, SQUARE), [0], [2], [1], ties="lexicographic")


def test_k_shortest_entries_follow_the_papers_count_on_a_square():
    # k=2 on the square: every ordered pair's two paths traverse 6 routers in total, so
    # 12 pairs x 6 = 72 entries over 4 routers is 18 each.
    topo = from_edges(4, SQUARE)
    s, t = np.nonzero(~np.eye(4, dtype=bool))

    routers = k_shortest(topo, s, t, [2])[2]["routers"]

    assert k_shortest_entries(4, routers) == 18


@pytest.mark.parametrize(("h", "per_destination"), [(2, 7), (1, 5)])
def test_next_hop_entries_on_the_prism(h, per_destination):
    # Per destination: three WP0 nodes hold t; the two WP1 nodes hold min(h, 2) each.
    topo = from_edges(6, PRISM)

    entries = next_hop_entries(build(topo, SpraypointConfig(p=1, h=h, seed=3)))

    assert entries.tolist() == [per_destination] * 6


def test_next_hop_entries_sum_over_routers_per_destination():
    # One destination row; routers 1-4 hold one next hop each.
    assert next_hop_entries(funnel_routing("all_neighbors")).tolist() == [4]
