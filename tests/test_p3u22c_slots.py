from fractions import Fraction
from itertools import combinations, combinations_with_replacement

import numpy as np
import pytest

from rnglab import equal_slots as es
from rnglab import spraypoint, topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness


def example(n=4, lanes=1, demand=2):
    g = topology.from_edges(n, list(combinations(range(n), 2)) * lanes, capacity=np.full(n, demand))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.roll(np.arange(n), -1)
    return g, route, pc.full_permutation(g, sigma), es.paths(g, route, sigma)


def test_one_lane_paths_and_exact_width_bound():
    g, _, tr, table = example()
    assert np.array_equal(es.local_capacity(g, table), np.ones(12))
    # Direct and via the preceding switch in the cycle cover each arc once.
    u = g.nbr[table.arcs[:, 0]]
    s = g.arc_src[table.arcs[:, 0]]
    use = ((u == tr.dst[s]) | (u == (s - 1) % g.n)).astype(int)
    assert es.check_counts(g, table, use) == 0
    assert es.screen(g, table, 1)["variable_rejected"] == 4
    at_two = es.screen(g, table, 2)
    assert at_two["witnesses"] == 4 and at_two["variable_rejected"] == 0
    assert at_two["histogram"] == [3] + [0] * 8


def test_failure_at_exact_width_does_not_rule_out_narrower_groups():
    # k=3 fails because every slot carries 4/3 units. k=2 fits two lanes per neighbor.
    g, _, _, table = example(n=3, lanes=2, demand=4)
    out = es.screen(g, table, 3)
    assert out["fixed_rejected"] == 3 and out["variable_rejected"] == 0
    assert out["source"] is out["histogram"] is None and out["witnesses"] == 0


def test_suffix_limits_capacity_even_when_the_first_neighbor_has_many_lanes():
    g = topology.from_edges(4, [(0, 1)] * 6 + [(1, 2)] * 2 + [(2, 3), (3, 0)], capacity=np.ones(4))
    r = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    tab = es.paths(g, r, np.array([3, 0, 1, 2]))
    # 0->1 can go via 0 or 2 to 3. Each continuation hits one final lane.
    assert es.local_capacity(g, tab)[0] == 2
    assert np.count_nonzero(tab.arcs[:, 0] == 0) == 2


@pytest.mark.parametrize("seed", range(12))
def test_lower_bound_against_exhaustive_slot_assignments(seed):
    rng = np.random.default_rng(seed)
    n = 4
    edges = [e for e in combinations(range(n), 2) for _ in range(int(rng.integers(1, 4)))]
    g = topology.from_edges(n, edges, capacity=np.full(4, 5))
    r = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=seed))
    table = es.paths(g, r, np.array([3, 0, 1, 2]))
    caps = es.local_capacity(g, table).reshape(4, 3)
    possible = set()
    witness_set = set()
    minima = [[] for _ in range(n)]
    for width in range(1, 6):
        ratios = [min(max(Fraction(choice.count(j) * 5, width * int(c[j])) for j in range(3))
                      for choice in combinations_with_replacement(range(3), width)) for c in caps]
        possible.update(i for i, value in enumerate(ratios) if value <= 1)
        for seq, value in zip(minima, ratios, strict=True):
            seq.append(value)
        expected = {s for s in range(n) if min(minima[s]) >= Fraction(5, width)}
        out = es.screen(g, table, width)
        assert out["fixed_rejected"] == sum(value > 1 for value in ratios)
        assert out["variable_rejected"] == n - len(possible)
        assert out["witnesses"] == len(expected) and out["source"] == min(expected, default=None)
        if width > 1:
            assert witness_set <= expected
        witness_set = expected


@pytest.mark.parametrize("width", [0, 3, 1.5, True])
def test_invalid_width(width):
    g, _, _, table = example()
    with pytest.raises(ValueError, match="width"):
        es.screen(g, table, width)


def test_fractional_reference_and_packing():
    g, route, tr, table = example()
    _, x, cm, idx, _, _ = aa.solve(g, route, tr, solver="simplex", time_limit=30)
    proof = witness.primal(g, route, tr, cm, x, idx, 1)
    amount = es.reference_amounts(g, route, tr, table, proof)
    assert amount.sum() == 8 * proof["scale"]
    result, _, _, left = es.pack(g, table, amount, proof["scale"], seed=1, limit=100)
    assert es.check_counts(g, table, result) == left == 0
    with pytest.raises(ValueError, match="H witness"):
        es.reference_amounts(g, route, tr, table, {**proof, "num": 2 * proof["num"]})


def test_queue_limit_preserves_incomplete_packing():
    g, _, _, table = example(n=3, lanes=1, demand=3)
    amount = np.zeros(len(table.arcs), dtype=int)
    result, start, steps, left = es.pack(g, table, amount, 1, seed=1, limit=5)
    assert start > 0 and steps == 5 and left > 0
    assert es.check_counts(g, table, result) == left
    with pytest.raises(ValueError, match="exceeds"):
        es.check_counts(g, table, np.ones_like(result) * 3)


@pytest.mark.parametrize("value", [-1, 10, 1.1])
def test_invalid_count(value):
    g, _, _, table = example()
    with pytest.raises(ValueError, match="invalid"):
        es.check_counts(g, table, np.full(len(table.arcs), value))
