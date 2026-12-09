"""Arc-count bounds on small graphs worked by hand, and the LP never beating them."""

import numpy as np
import pytest

from rnglab import oversub, shortest
from rnglab.experiments import capacity_bound as cb
from rnglab.topology import from_edges
from rnglab.traffic import Traffic

CYCLE6 = from_edges(6, [(i, (i + 1) % 6) for i in range(6)], capacity=np.ones(6))
K4 = from_edges(4, [(i, j) for i in range(4) for j in range(i + 1, 4)], capacity=np.ones(4))


def test_arc_floor_by_hand():
    assert cb.arc_floor(18, 0, 9) == 2 * 9 + 3 * 9  # 9 units on 2-hop paths, 9 on 3-hop
    assert cb.arc_floor(18, 1, 3) == 1 + 2 * 3 + 3 * 14
    assert cb.arc_floor(2, 1, 5) == 1 + 2  # direct link, then one 2-hop unit
    assert cb.arc_floor(0.5, 1, 0) == 0.5


def test_common_neighbours_on_the_cycle():
    adj, cn = cb.structure(CYCLE6)
    assert adj[0].tolist() == [False, True, False, False, False, True]
    assert cn[0].tolist() == [2, 0, 1, 0, 1, 0]  # 0 and 3 share none; 0 and 2 share 1


def test_counting_adversary_picks_antipodes_and_the_lp_cannot_beat_its_bound():
    # One NIC per node. Antipodal pairs on C6 share no neighbour, so each unit needs 3 arcs: 6 x 3 = 18
    # arc-units on 12 arcs, r >= 1.5. Shortest-path routing splits each pair over its two 3-hop paths, 1.5.
    adj, cn = cb.structure(CYCLE6)
    sigma = cb.counting_permutation(adj, cn, np.ones(6), np.random.default_rng(1))
    assert sigma.tolist() == [3, 4, 5, 0, 1, 2]
    nodes = np.arange(6)
    r_count = cb.counting_r(nodes, sigma, np.ones(6), adj, cn, float(adj.sum()))
    assert r_count == pytest.approx(1.5)
    traffic = Traffic(src=nodes.astype(np.int32), dst=sigma.astype(np.int32), rate=np.ones(6), meta={})
    lp_r = oversub.lp(CYCLE6, shortest.build(CYCLE6), traffic).r
    assert lp_r == pytest.approx(1.5, rel=1e-6)
    assert lp_r >= r_count * (1 - 1e-6)


def test_nonadjacent_permutation_exists_on_the_cycle_not_on_k4():
    adj, _ = cb.structure(CYCLE6)
    nodes = np.arange(6)
    for seed in range(5):
        dst = cb.nonadjacent_permutation(adj, nodes, np.random.default_rng(seed))
        assert sorted(dst.tolist()) == list(range(6))
        assert not np.any(adj[nodes, dst]) and not np.any(dst == nodes)
    assert cb.dirac_holds(adj, nodes)  # 2 neighbours <= 6/2 - 1
    adj4, _ = cb.structure(K4)
    assert cb.nonadjacent_permutation(adj4, np.arange(4), np.random.default_rng(0)) is None
    assert not cb.dirac_holds(adj4, np.arange(4))
