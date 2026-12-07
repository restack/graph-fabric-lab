import dataclasses

import numpy as np
import pytest

from rnglab.paths import path_length_pmf
from rnglab.routing import Routing
from rnglab.spraypoint import IR, SpraypointConfig, build
from rnglab.topology import from_edges
from rnglab.verify import verify

PRISM = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (0, 3), (1, 4), (2, 5)]


@pytest.fixture
def prism():
    topo = from_edges(6, PRISM)
    return topo, build(topo, SpraypointConfig(p=1, h=2, seed=3))


def with_next_hops(routing, row, node, hops):
    next_hop = routing.next_hop.copy()
    next_hop[row, node] = -1
    next_hop[row, node, : len(hops)] = hops
    return dataclasses.replace(routing, next_hop=next_hop)


@pytest.mark.parametrize(
    ("node", "hops", "check"),
    [
        (4, [5], "next_hop_rule"),  # 5 is WP1, a peer of 4, not a WP0 parent
        (4, [2], "not_neighbor"),  # N(4) = {1, 3, 5}
        (4, [1, 1], "duplicate"),
        (4, [1], "next_hop_count"),  # h=2 and node 4 has two WP0 parents, 1 and 3
        (5, [], "no_next_hop"),
        (0, [1], "destination_has_next_hop"),
    ],
)
def test_verifier_flags_a_broken_next_hop(prism, node, hops, check):
    topo, routing = prism
    row = routing.dst_index[0]

    report = verify(topo, with_next_hops(routing, row, node, hops))

    assert not report.ok
    assert report.violations[check] >= 1


def test_verifier_flags_a_cycle(prism):
    topo, routing = prism
    row = routing.dst_index[0]
    looped = with_next_hops(with_next_hops(routing, row, 1, [4]), row, 4, [1])

    assert verify(topo, looped).violations.get("cycle") == 1


def test_verifier_flags_a_wrong_level(prism):
    topo, routing = prism
    level = routing.level.copy()
    level[routing.dst_index[0], 4] = IR

    assert not verify(topo, dataclasses.replace(routing, level=level)).ok


def test_shortest_path_routing_on_a_path_graph():
    # 0 - 1 - 2 with next hops along the path. Pairs: four at 1 hop, two at 2 hops.
    topo = from_edges(3, [(0, 1), (1, 2)])
    next_hop = np.full((3, 3, 1), -1, dtype=np.int32)
    next_hop[0, 1:, 0] = [0, 1]
    next_hop[1, [0, 2], 0] = [1, 1]
    next_hop[2, :2, 0] = [1, 2]
    level = np.array([[0, 1, 2], [1, 0, 1], [2, 1, 0]], dtype=np.int8)  # hop distances
    routing = Routing(level=level, next_hop=next_hop, first_hop="next_hop",
                      dst_index=np.arange(3, dtype=np.int32), meta={"routing": "shortest_path"})

    assert verify(topo, routing).ok
    assert path_length_pmf(topo, routing) == pytest.approx([0, 4 / 6, 2 / 6])
