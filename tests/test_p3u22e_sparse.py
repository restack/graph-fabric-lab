from collections import Counter
from fractions import Fraction
from itertools import product

import numpy as np
import pytest

from rnglab import first_hop as fh
from rnglab import sparse_pointing as sp
from rnglab import spraypoint, topology

SCALE = 2**18


def build(edges, sigma, demand, seed=1):
    g = topology.from_edges(len(sigma), edges, capacity=np.full(len(sigma), demand))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=seed))
    return sp.columns(fh.build(g, route, sigma), route, sigma), route


def test_joint_discount_against_exhaustive_choices():
    rng = np.random.default_rng(22)
    for _ in range(50):
        first = rng.permutation(np.repeat([0, 1, 2], [3, 4, 2]))
        cap = rng.integers(1, 6, size=4)
        gains = rng.integers(0, 9, size=len(first))
        widths = rng.integers(1, 4, size=len(first))
        result = sp.joint_cap(first, cap, gains, widths)
        for i in range(len(cap)):
            paths = first == i
            amounts = product(*(range(w + 1) for w in widths[paths]))
            assert result[i] == max(np.dot(gains[paths], x) for x in amounts if sum(x) <= cap[i])
    # Taking the minimum of two independent caps gives 12. Jointly only 9 fits.
    assert sp.joint_cap(np.array([0, 0]), np.array([2]), np.array([6, 3]), np.array([1, 2])).tolist() == [9]


@pytest.mark.parametrize("demand", range(2, 9))
@pytest.mark.parametrize("scale", [1, 256])
def test_bottleneck_requires_exactly_two_changes(demand, scale):
    # 0 -> 2 and its reverse lack one unit each. Both alternate first links
    # have width 1. Their pointing rows must avoid returning to the source.
    b = demand
    edges = [(0, 2)] * (b - 1) + [(0, 3), (1, 2)] + [(1, 3)] * (b + 1)
    cols, _ = build(edges, np.array([2, 3, 0, 1]), demand)
    prices = np.array([b + 2, b + 1, 0, 0, b + 2, b + 1, 0, 0], dtype=np.int64)
    assert sp.necessity(cols, prices, scale) == (2, 2, 1)
    # 0 -> 3 -> 1 -> 2 and 2 -> 1 -> 3 -> 0 use the last unit of each detour.
    ticks = np.zeros(len(cols.owner), dtype=np.int64)
    ticks[:8] = [b - 1, 0, 0, b, b - 1, 0, 0, b]
    ticks[8:] = [tuple(t) in ((1, 7, 2), (5, 3, 6)) for t in cols.arcs]
    assert sp.check_flow(cols, ticks, 1) == (Fraction(1), (2, 2, 1))
    ticks[8:] = 0
    ticks[[1, 5]] = 1
    peak, rows = sp.check_flow(cols, ticks, 1)
    assert peak > 1 and rows == (0, 0, 0)


@pytest.mark.parametrize("seed", range(10))
def test_rational_traffic_by_direct_path_addition(seed):
    rng = np.random.default_rng(seed)
    edges = [(i, j) for i in range(3) for j in range(3, 6) for _ in range(rng.integers(1, 5))]
    sigma = np.array([3, 4, 5, 1, 2, 0])
    cols, route = build(edges, sigma, 3, seed)
    ticks = sp.round_flows(cols, rng.random(len(cols.owner)), SCALE)
    peak, required = sp.check_flow(cols, ticks, SCALE)
    g = cols.fixed.graph
    capacity = Counter()
    load = Counter()
    for s, u in edges:
        capacity[s, u] += 1
        capacity[u, s] += 1
    # Expand the uniform part without the visits matrix, using literal lane
    # multiplicities and fractions. Retain source revisits as separate hops.
    branches = Counter()
    for (s, u), ticks_e in zip(sorted(capacity), ticks[:cols.split].tolist(), strict=True):
        mass = Fraction(ticks_e, SCALE)
        load[s, u] += mass
        t = int(sigma[s])
        nexts = [int(v) for v in route.next_hop[route.dst_index[t], u] if v >= 0]
        for v in nexts:
            value = mass * capacity[u, v] / sum(capacity[u, w] for w in nexts)
            load[u, v] += value
            if v != t:
                load[v, t] += value
                branches[u, t, v] += value
    for path, value in zip(cols.arcs, ticks[cols.split:].tolist(), strict=True):
        a, b, c = [(int(g.arc_src[i]), int(g.nbr[i])) for i in path]
        for arc in (a, b, c):
            load[arc] += Fraction(value, SCALE)
        branches[b[0], c[1], b[1]] += Fraction(value, SCALE)
    assert peak == max(load[e] / capacity[e] for e in capacity)
    changed = Counter()
    for u, t in {(u, t) for u, t, _ in branches}:
        rates = {branches[u, t, v] / capacity[u, v] for v in route.next_hop[route.dst_index[t], u] if v >= 0}
        changed[u] += len(rates) > 1
    assert required == (sum(changed.values()), sum(v > 0 for v in changed.values()), max(changed.values()))
    values = sp.matrix(cols) @ ticks / SCALE
    assert np.array_equal(values[:g.n], g.capacity)
    assert np.allclose(values[g.n:], [float(load[k]) for k in sorted(capacity)], rtol=0, atol=1e-14)


def test_lp_can_use_only_the_exceptions_it_needs():
    edges = [(0, 2)] + [(0, 3)] * 2 + [(1, 2)] * 2 + [(1, 3)] * 6
    cols, _ = build(edges, np.array([2, 3, 0, 1]), 2)
    constraints = sp.matrix(cols)
    ticks = None
    for _ in range(3):
        cost = sp.costs(cols, 10, SCALE, ticks)
        values, duals, objective = sp.solve(cols, constraints, cost, 1024, threads=1, solver="pdlp",
                                            time_limit=30, tolerance=1e-7)
        ticks = sp.round_flows(cols, values, SCALE)
        assert sp.check_flow(cols, ticks, SCALE)[0] <= 1
        assert np.isfinite(duals).all()
        assert abs(cost @ ticks / SCALE - objective) < .001


@pytest.mark.parametrize("error", ["wrong_sum", "float", "negative", "enormous", "length", "scale"])
def test_reject_invalid_amounts(error):
    cols, _ = build([(0, 1), (1, 2), (2, 0)], np.array([1, 2, 0]), 1)
    ticks = sp.round_flows(cols, np.ones(len(cols.owner)), SCALE)
    assert sp.check_flow(cols, ticks, SCALE)[1] == (0, 0, 0)
    if error == "float":
        ticks = ticks.astype(float)
    if error in ("wrong_sum", "negative", "enormous"):
        ticks[0] = {"wrong_sum": 1, "negative": -1, "enormous": 2**32}[error]
    if error == "length":
        ticks = ticks[:-1]
    with pytest.raises(ValueError):
        sp.check_flow(cols, ticks, SCALE + (error == "scale"))
