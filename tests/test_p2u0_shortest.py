"""ECMP shortest-path routing on arbitrary graphs, checked by hand."""

import dataclasses

import numpy as np

from rnglab import oversub, shortest
from rnglab.paths import min_cut
from rnglab.routing import freeze
from rnglab.topology import from_edges, random_regular
from rnglab.traffic import Traffic
from rnglab.verify import verify

# Triangular prism: triangles 0-1-2 and 3-4-5 joined by 0-3, 1-4, 2-5.
PRISM = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (0, 3), (1, 4), (2, 5)]


def hops(routing, t, u):
    row = routing.next_hop[routing.dst_index[t], u]
    return sorted(row[row >= 0].tolist())


def test_prism_next_hops_are_every_closer_neighbour():
    topo = from_edges(6, PRISM)
    routing = shortest.build(topo)

    assert verify(topo, routing).ok
    assert routing.first_hop == "next_hop"
    assert routing.level[routing.dst_index[0]].tolist() == [0, 1, 1, 1, 2, 2]
    assert hops(routing, 0, 1) == [0]
    assert hops(routing, 0, 4) == [1, 3]  # 4 is two hops from 0 through 1 or through 3
    assert hops(routing, 0, 5) == [2, 3]
    assert hops(routing, 0, 0) == []
    # 4 -> 0 has two link-disjoint shortest paths; 1 -> 0 has one.
    assert min_cut(topo, routing, [4, 1], [0, 0]).tolist() == [2, 1]


def test_parallel_links_do_not_change_distances_or_next_hops():
    simple = from_edges(6, PRISM)
    doubled = from_edges(6, PRISM + [(1, 4), (1, 4), (0, 1)])
    a, b = shortest.build(simple), shortest.build(doubled)

    assert np.array_equal(a.level, b.level)
    assert np.array_equal(a.next_hop, b.next_hop)
    # 4 -> 0: 4-1 has 3 links and 1-0 has 2, plus 4-3-0 with 1. 4 -> 1: the 3 links.
    assert min_cut(simple, a, [4, 4], [0, 1]).tolist() == [2, 1]
    assert min_cut(doubled, b, [4, 4], [0, 1]).tolist() == [3, 3]


def test_random_regular_graph_passes_verify():
    topo = random_regular(64, 8, seed=1)
    routing = shortest.build(topo)
    report = verify(topo, routing)

    assert report.ok
    assert report.stats["unreachable_nodes"] == 0


def test_split_graph_leaves_unreachable_nodes_without_next_hops():
    # Components {0, 1, 2} (a path) and {3, 4}; node 5 is isolated and not an endpoint.
    endpoint = np.arange(6) < 5
    topo = from_edges(6, [(0, 1), (1, 2), (3, 4)], endpoint=endpoint)
    routing = shortest.build(topo)
    report = verify(topo, routing)

    assert report.ok
    # Unreachable (destination, node): 0, 1, 2 miss 3 nodes each; 3 and 4 miss 4 each.
    assert report.stats["unreachable_nodes"] == 3 * 3 + 2 * 4
    assert report.stats["unreachable_endpoint_pairs"] == 3 * 2 + 2 * 3
    assert routing.level[routing.dst_index[0]].tolist() == [0, 1, 2, -1, -1, -1]
    assert hops(routing, 0, 3) == []

    tr = Traffic(src=np.array([2, 3, 4], dtype=np.int32), dst=np.array([0, 0, 3], dtype=np.int32),
                 rate=np.ones(3), meta={})
    assert oversub.routable(topo, routing, tr).tolist() == [True, False, True]


def test_verify_flags_a_next_hop_that_is_not_closer():
    topo = from_edges(6, PRISM)
    routing = shortest.build(topo)
    broken = np.array(routing.next_hop)
    broken[routing.dst_index[0], 4] = [1, 5]  # 5 is as far from 0 as 4
    report = verify(topo, dataclasses.replace(routing, next_hop=freeze(broken)))

    assert report.violations == {"next_hop_not_closer": 1}


def test_verify_flags_a_missing_closer_neighbour():
    topo = from_edges(6, PRISM)
    routing = shortest.build(topo)
    broken = np.array(routing.next_hop)
    broken[routing.dst_index[0], 4] = [1, -1]
    report = verify(topo, dataclasses.replace(routing, next_hop=freeze(broken)))

    assert report.violations == {"closer_neighbour_missing": 1}
