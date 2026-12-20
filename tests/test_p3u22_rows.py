from fractions import Fraction
from itertools import pairwise

import numpy as np
import pytest

from rnglab import first_hop as fh
from rnglab import oversub, spraypoint, topology, traffic
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop_rows as audit
from rnglab.experiments import physical_crossover as pc


def fabric(widths, seed):
    edges = [(s, u + 3) for s, row in enumerate(widths) for u, k in enumerate(row) for _ in range(k)]
    g = topology.from_edges(6, edges, capacity=np.full(6, 3))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=seed))
    return g, route


@pytest.mark.parametrize("seed", range(10))
def test_price_replay_without_visit_matrix(seed):
    rng = np.random.default_rng(seed)
    g, route = fabric(rng.integers(1, 5, size=(3, 3)), seed)
    sigma = aa.sigma_of(traffic.permutation(np.arange(g.n), seed))
    model = fh.build(g, route, sigma)
    p = rng.integers(0, 2**32, size=g.nbr.size, dtype=np.int64)
    ticks = np.ones(g.nbr.size, dtype=np.int64)
    lower, _ = fh.bounds(model, ticks, p, flow_scale=1, bound_scale=256)
    bound, gap, discounts = audit.price_rows(g, route, sigma, p, 256)
    assert bound == lower
    assert gap == (bound - 1) * 256 * int(g.arc_capacity @ p)
    assert np.all(discounts >= 0)
    assert (discounts[g.nbr == sigma[g.arc_src]] == 0).all()


def test_two_nonuniform_rows_are_both_necessary_and_sufficient():
    g, route = fabric([(1, 3, 3), (1, 3, 3), (1, 1, 2)], 79)
    sigma = np.array([5, 2, 3, 4, 1, 0])
    tr = pc.full_permutation(g, sigma)
    prices = np.array([0, 0, 0, 100, 0, 0, 99, 28, 0, 28, 28, 0, 0, 0, 100, 32, 0, 100])
    lower, gap, discounts = audit.price_rows(g, route, sigma, prices, 256)
    assert lower == Fraction(111, 97)
    assert audit.required(g, gap, discounts) == (2, 2, 1)
    # An explicit routing of three units per source, with rows (u,t) = (5,3) and (1,0).
    paths = [[0, 5]] * 3 + [[1, 4, 2]] + [[1, 5, 2]] * 2 + [[2, 3], [2, 5, 0, 3], [2, 5, 1, 3]]
    paths += [[3, u, 4] for u in range(3)] + [[4, 1]] * 3 + [[5, 0]] * 2 + [[5, 1, 4, 0]]
    c = oversub._Commodities(g, route, tr)
    point = np.zeros_like(route.next_hop, dtype=np.int64)
    spray = np.zeros((g.n, g.n), dtype=np.int64)
    for path in paths:
        spray[path[0], path[1]] += 4096
        row = route.dst_index[path[-1]]
        for u, v in pairwise(path[1:]):
            point[row, u, route.next_hop[row, u] == v] += 4096
    vector = np.r_[point[c.valid & c.reachable()[:, :, None]],
                   spray[g.arc_src[c.spray_arc], g.nbr[c.spray_arc]]]
    proof = {"num": 1, "den": 1, "scale": 4096, "flow": aa.pack(vector, "<u4")}
    assert audit.feasible(g, route, tr, proof) == (2, 2, 1)
    with pytest.raises(ValueError, match="verified H"):
        audit.feasible(g, route, tr, {**proof, "den": 2})


def test_switch_and_row_limits_have_different_meanings():
    g, route = fabric([[1] * 3] * 3, 2)
    # Each switch in the right partition has three useful discounts of four units.
    discounts = np.where(g.nbr >= 3, 4, 0)
    assert audit.required(g, 13, discounts) == (4, 2, 2)
    assert audit.required(g, 0, discounts) == (0, 0, 0)
    with pytest.raises(ValueError, match="not enough"):
        audit.required(g, 37, discounts)
    with pytest.raises(ValueError, match="permutation"):
        audit.price_rows(g, route, np.zeros(g.n, dtype=int), discounts, 1)
    with pytest.raises(ValueError, match="price"):
        audit.price_rows(g, route, np.roll(np.arange(g.n), 1), -discounts, 1)
