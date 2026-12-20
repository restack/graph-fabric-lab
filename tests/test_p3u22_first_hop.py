"""Check the reduced LP against delivery through the existing Split implementation."""

from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest
from scipy.optimize import linprog

from rnglab import first_hop as fh
from rnglab import oversub, spraypoint, topology, traffic
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop_rows as audit

OPTIONS = {"solver": "pdlp", "tolerance": 1e-7, "threads": 1, "time_limit": 30}
SCALES = {"flow_scale": 2**22, "bound_scale": 256}


def cycle(demand=1):
    g = topology.from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)], capacity=np.full(4, demand))
    r = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    return g, r, np.array([2, 3, 0, 1])


def solve(m):
    status, r, flow, duals = fh.optimize(m, **OPTIONS)
    assert status == "Optimal"
    ticks = fh.integer_flow(m.graph, flow, SCALES["flow_scale"])
    lo, hi = fh.bounds(m, ticks, aa.lengths_from_duals(duals, 1, 32), **SCALES)
    assert float(lo) <= r + 1e-5 and r <= float(hi) + 1e-5
    return lo, hi


@pytest.mark.parametrize("mass", [1, 2, 3])
def test_exact_cycle(mass):
    g, route, sigma = cycle(mass)
    m = fh.build(g, route, sigma)
    even = np.full(8, mass * SCALES["flow_scale"] // 2, dtype=np.int64)
    assert fh.bounds(m, even, np.ones(8, dtype=np.int64), **SCALES) == (mass, mass)
    lo, hi = solve(m)
    assert lo <= mass <= hi
    assert hi - lo < 1e-4
    assert fh.classify(mass, mass) == ("fits" if mass == 1 else "overload")


def test_strict_near_one():
    just_above = 1 + Fraction(1, 10**17)
    assert fh.classify(1, just_above) == "unresolved"
    assert fh.classify(just_above, just_above) == "overload"
    with pytest.raises(ValueError, match="inconsistent"):
        fh.classify(just_above, 1)


def test_parallel_lanes_and_return_to_source():
    g, _, _ = cycle()
    g = topology.from_edges(4, [(0, 1), (1, 2), (1, 2), (1, 2), (2, 3), (3, 0)],
                            capacity=g.capacity)
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    m = fh.build(g, route, np.array([3, 0, 1, 2]))
    x = np.zeros(g.nbr.size)
    x[0] = 1  # Source 0 sprays to 1 on the way to 3. Both 0 and 2 can point to 3.
    assert dict(zip(zip(g.arc_src, g.nbr), m.loads(x))) == {
        (0, 1): 1, (1, 0): .25, (0, 3): .25, (1, 2): .75, (2, 3): .75,
        (2, 1): 0, (3, 0): 0, (3, 2): 0,
    }


@pytest.mark.parametrize("seed", range(10))
def test_compare_each_column_and_optimum_with_existing_routing(seed):
    # Complete bipartite graphs have both direct paths and three-hop detours.
    rng = np.random.default_rng(seed)
    edges = [(u, v) for u in range(3) for v in range(3, 6) for _ in range(rng.integers(1, 4))]
    g = topology.from_edges(6, edges, capacity=np.full(6, 4))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=seed))
    tr = traffic.permutation(np.arange(g.n), seed)
    sigma = aa.sigma_of(tr)
    m = fh.build(g, route, sigma)
    split = oversub.even_split(g, route)
    visits = []
    for e, s in enumerate(g.arc_src):
        split.spray.fill(0.)
        split.spray[s, route.dst_index[sigma[s]], e - g.indptr[s]] = 1.
        visits.append(oversub.split_load(g, route, tr, split).arc_load / g.capacity[s])
    direct = np.array(visits).T
    np.testing.assert_allclose(direct, m.visits.toarray() / m.divisor, atol=1e-14)
    # Minimize congestion directly. The production LP maximizes a demand multiplier.
    sources = np.eye(g.n)[g.arc_src].T
    opt = linprog(np.r_[np.zeros(len(visits)), 1.],
                  A_ub=np.c_[direct, -g.arc_capacity], b_ub=np.zeros(len(visits)),
                  A_eq=np.c_[sources, np.zeros(g.n)], b_eq=g.capacity)
    assert opt.success
    lo, hi = solve(m)
    assert float(lo) - 1e-10 <= opt.fun <= float(hi) + 1e-10
    assert hi - lo < 1e-4


@pytest.mark.parametrize("bad", [[1, 1, 0, 2], [0, 2, 3, 1], [1, 2, 3, 0.], [1, 0]])
def test_invalid_permutation(bad):
    g, route, _ = cycle()
    with pytest.raises(ValueError):
        fh.build(g, route, np.array(bad))


@pytest.mark.parametrize("hops", [[], [2, 2], [0], [7]])
def test_invalid_next_hop(hops):
    g, route, sigma = cycle()
    table = route.next_hop.copy()
    table[2, 1] = -1
    table[2, 1, :len(hops)] = hops
    bad = replace(route, next_hop=table)
    with pytest.raises(ValueError):
        fh.build(g, bad, sigma)
    with pytest.raises(ValueError):
        audit.price_rows(g, bad, sigma, np.ones(g.nbr.size, dtype=np.int64), 256)


@pytest.mark.parametrize("bad", [-1, 2**32, 0, 1.5, np.nan])
def test_invalid_proof(bad):
    m = fh.build(*cycle())
    ticks = np.full(8, SCALES["flow_scale"] // 2, dtype=np.int64)
    prices = np.ones(8, dtype=np.int64)
    with pytest.raises(ValueError):
        fh.bounds(m, ticks, np.full(8, bad), **SCALES)
    with pytest.raises(ValueError):
        fh.bounds(m, np.full(8, bad), prices, **SCALES)


def test_flows_and_prices_are_checked_per_arc():
    m = fh.build(*cycle())
    x = np.ones(8)
    ticks = fh.integer_flow(m.graph, x, SCALES["flow_scale"])
    prices = x.astype(np.int64)
    with pytest.raises(ValueError, match="unsigned"):
        fh.bounds(m, ticks, prices[:-1], **SCALES)
    with pytest.raises(ValueError, match="scale"):
        fh.bounds(m, ticks, prices, flow_scale=1 << 32, bound_scale=256)
    ticks[0] += 1
    ticks[-1] -= 1
    with pytest.raises(ValueError, match="entire demand"):
        fh.bounds(m, ticks, prices, **SCALES)
    x[:2] = 0
    with pytest.raises(ValueError, match="no usable"):
        fh.integer_flow(m.graph, x, 1 << 22)
