"""LP, ECMP, min cut and path length on small multigraphs, counted by hand.

A repeated link is a parallel link: one arc of capacity c. ECMP and spraying split per link,
so a neighbour behind c links gets c shares; the LP and the min cut see c units.
"""

import numpy as np
import pytest

from rnglab import oversub
from rnglab.paths import k_shortest, min_cut, path_length_pmf
from rnglab.routing import Routing, freeze
from rnglab.topology import from_edges
from rnglab.traffic import Traffic
from rnglab.verify import verify

# 0 = s, 3 = t. Two links 0-1, one 1-3, one 0-2, two 2-3.
DIAMOND = [(0, 1), (0, 1), (1, 3), (0, 2), (2, 3), (2, 3)]


def by_hand(n: int, hops: dict[int, dict[int, list[int]]], first_hop: str) -> Routing:
    """A Routing with the given next hops per destination; level is unused here."""
    dests = sorted(hops)
    k = max(len(v) for table in hops.values() for v in table.values())
    next_hop = np.full((len(dests), n, k), -1, dtype=np.int32)
    for row, t in enumerate(dests):
        for u, vs in hops[t].items():
            next_hop[row, u, : len(vs)] = vs
    dst_index = np.full(n, -1, dtype=np.int32)
    dst_index[dests] = np.arange(len(dests), dtype=np.int32)
    return Routing(level=freeze(np.zeros((len(dests), n), dtype=np.int8)), next_hop=freeze(next_hop),
                   first_hop=first_hop, dst_index=freeze(dst_index), meta={"routing": "by_hand"})


def one_pair(s: int, t: int) -> Traffic:
    return Traffic(src=np.array([s], dtype=np.int32), dst=np.array([t], dtype=np.int32), rate=np.ones(1), meta={})


def diamond(first_hop: str):
    endpoint = np.isin(np.arange(4), [0, 3])
    topo = from_edges(4, DIAMOND, endpoint=endpoint)  # node 0 sends its 3 links' worth
    routing = by_hand(4, {0: {1: [0], 2: [0], 3: [1, 2]}, 3: {0: [1, 2], 1: [3], 2: [3]}}, first_hop)
    return topo, routing


@pytest.mark.parametrize("first_hop", ["next_hop", "all_neighbors"])
def test_diamond_lp_ecmp_and_min_cut(first_hop):
    topo, routing = diamond(first_hop)
    assert verify(topo, routing).ok
    tr = one_pair(0, 3)  # demand 3

    # Cut {1->3, 0->2} carries 2 links, so 3 units need r = 3/2.
    lp = oversub.lp(topo, routing, tr)
    assert lp.r == pytest.approx(1.5, rel=1e-6)
    assert lp.utilization.max() == pytest.approx(1.0, abs=1e-6)

    # Per-link split at 0: 2 of 3 links lead to 1, so 2 units cross the single 1->3 link.
    load = oversub.ecmp(topo, routing, tr)
    arc = {(int(u), int(v)): a for a, (u, v) in enumerate(zip(topo.arc_src, topo.nbr))}
    assert load.arc_load[arc[0, 1]] == pytest.approx(2.0)
    assert load.arc_load[arc[1, 3]] == pytest.approx(2.0)
    assert load.utilization[arc[2, 3]] == pytest.approx(0.5)
    assert load.r == pytest.approx(2.0)

    assert min_cut(topo, routing, [0], [3]).tolist() == [2]


def test_single_path_min_cut_counts_parallel_links():
    topo = from_edges(3, [(0, 1)] * 3 + [(1, 2)] * 2)
    routing = by_hand(3, {2: {0: [1], 1: [2]}}, "next_hop")

    assert min_cut(topo, routing, [0], [2]).tolist() == [2]
    assert oversub.lp(topo, routing, one_pair(0, 2)).r == pytest.approx(1.5, rel=1e-6)  # 3 units on 2 links
    assert oversub.ecmp(topo, routing, one_pair(0, 2)).r == pytest.approx(1.5)


def test_k_shortest_min_cut_counts_parallel_links():
    topo = from_edges(4, DIAMOND)
    out = k_shortest(topo, [0], [3], [1, 2])

    assert out[1]["min_cut"].tolist() == [1]  # one path through a single link
    assert out[2]["min_cut"].tolist() == [2]
    assert out[2]["paths"].tolist() == [2]


def test_spray_path_lengths_weigh_parallel_links():
    # Node 0 has 1 link to 3 and 2 links to 1; node 3 has 1 link to 0 and 1 to 1.
    endpoint = np.isin(np.arange(4), [0, 3])
    topo = from_edges(4, [(0, 3), (0, 1), (0, 1), (1, 3)], endpoint=endpoint)
    routing = by_hand(4, {0: {1: [0], 3: [0]}, 3: {0: [3], 1: [3]}}, "all_neighbors")

    # 0 -> 3: 1 hop with 1/3, 2 hops with 2/3. 3 -> 0: 1 hop with 1/2, 2 hops with 1/2.
    assert path_length_pmf(topo, routing) == pytest.approx([0.0, 5 / 12, 7 / 12])


def test_lp_and_ecmp_refuse_traffic_a_routing_cannot_deliver():
    # 2 is cut off from 0: no next hop toward 0, so (2, 0) is not routable.
    topo = from_edges(4, [(0, 1), (2, 3)])
    routing = by_hand(4, {0: {1: [0]}, 1: {0: [1]}, 2: {3: [2]}, 3: {2: [3]}}, "next_hop")
    tr = Traffic(src=np.array([1, 2], dtype=np.int32), dst=np.array([0, 0], dtype=np.int32), rate=np.ones(2),
                 meta={})

    assert oversub.routable(topo, routing, tr).tolist() == [True, False]
    with pytest.raises(ValueError, match="not routable"):
        oversub.lp(topo, routing, tr)
    with pytest.raises(ValueError, match="not routable"):
        oversub.ecmp(topo, routing, tr)
