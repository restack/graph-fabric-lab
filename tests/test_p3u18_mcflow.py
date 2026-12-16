"""P3-U18 small-graph checks of the unrestricted arc-flow LP and its exact certificates."""

from fractions import Fraction

import networkx as nx
import numpy as np
import pytest
import scipy.sparse
from scipy.optimize import linprog

from rnglab import mcflow
from rnglab.topology import from_edges
from rnglab.traffic import derangement

OPTIONS = {"solver": "ipm", "crossover": True, "tolerance": 1e-9, "threads": 1, "time_limit": 60}


def network(n, links, pairs, demand):
    topo = from_edges(n, links)
    src, dst = zip(*pairs)
    return mcflow.from_topology(topo, src, dst, [demand] * len(pairs))


def bracket(net):
    sol = mcflow.solve(net, **OPTIONS)
    cert = mcflow.certify(net, sol)
    up = mcflow.primal(net, cert["paths"])["r_up"]
    lo = max(mcflow.dual(net, cert["lengths"]), mcflow.cut(net))
    assert sol.status == "Optimal" and lo <= up
    return sol, cert, up, lo


def path_lp(net):
    """Independent reference: one column per simple path, solved by scipy's linprog."""
    graph = nx.DiGraph(list(net.arcs))
    arc_row = {arc: i for i, arc in enumerate(net.arcs)}
    cols, rows, vals, demand_rows = [], [], [], []
    col = 1
    for k, (s, t) in enumerate(zip(net.src.tolist(), net.dst.tolist())):
        for path in nx.all_simple_paths(graph, s, t):
            demand_rows.append((k, col))
            for hop in zip(path, path[1:]):
                rows.append(arc_row[hop])
                cols.append(col)
                vals.append(1.0)
            col += 1
    a_count = len(arc_row)
    rows += list(range(a_count))
    cols += [0] * a_count
    vals += [-float(c) for c in net.arcs.values()]
    a_ub = scipy.sparse.csr_array((vals, (rows, cols)), shape=(a_count, col))
    k_idx, c_idx = zip(*demand_rows)
    a_eq = scipy.sparse.csr_array((np.ones(len(k_idx)), (k_idx, c_idx)), shape=(net.src.size, col))
    cost = np.zeros(col)
    cost[0] = 1.0
    res = linprog(cost, A_ub=a_ub, b_ub=np.zeros(a_count), A_eq=a_eq, b_eq=net.demand.astype(float),
                  bounds=(0, None), method="highs")
    assert res.status == 0
    return res.fun


@pytest.mark.parametrize("n", [3, 5, 8])
def test_cycle_shift_matches_closed_form_exactly(n):
    # Every node sends 1 to its clockwise neighbour: a share 1/n goes the long way, r* = (n - 1) / n.
    net = network(n, [(i, (i + 1) % n) for i in range(n)], [(i, (i + 1) % n) for i in range(n)], 1)
    sol, cert, up, lo = bracket(net)
    assert abs(sol.r - (n - 1) / n) < 1e-8
    assert up == lo == Fraction(n - 1, n)
    assert cert["exact_commodities"] == n


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_regular_matches_path_enumeration(seed):
    graph = nx.random_regular_graph(3, 10, seed=seed)
    perm = derangement(10, np.random.default_rng(seed))
    net = network(10, list(graph.edges()), [(i, int(perm[i])) for i in range(10)], 3)
    sol, _, up, lo = bracket(net)
    reference = path_lp(net)
    assert abs(sol.r - reference) < 1e-7
    assert lo - Fraction(1, 10**7) <= Fraction(reference) <= up + Fraction(1, 10**7)
    assert float(up - lo) < 1e-8


def test_tight_cut_is_certified_exactly_at_one():
    # Node 0 sends 2 over its only 2 links: the cut gives r >= 1 and the split 1 + 1 meets it.
    net = network(4, [(0, 1), (1, 2), (2, 3), (3, 0)], [(0, 2)], 2)
    _, cert, up, lo = bracket(net)
    assert mcflow.cut(net) == 1 and up == 1 and lo == 1
    assert cert["exact_commodities"] == 1


def test_overloaded_permutation_fails_on_a_valid_lower_bound():
    # Petersen graph, each node sends its full degree 3 to another node: more than the links can carry.
    graph = nx.petersen_graph()
    perm = derangement(10, np.random.default_rng(7))
    net = network(10, list(graph.edges()), [(i, int(perm[i])) for i in range(10)], 3)
    _, _, up, lo = bracket(net)
    assert lo > 1 + Fraction(1, 10**4)
    assert float(up - lo) < 1e-8


def test_lp_rows_and_columns():
    net = network(4, [(0, 1), (1, 2), (2, 3), (3, 0)], [(0, 2), (1, 3)], 1)
    matrix, lower, upper = mcflow.lp_matrix(net)
    assert matrix.shape == (2 * 3 + 8, 1 + 2 * 8)
    assert np.array_equal(lower[:6], upper[:6]) and sorted(lower[:6]) == [0, 0, 0, 0, 1, 1]
    sol = mcflow.solve(net, **OPTIONS)
    assert abs(sol.r - sol.dual_objective) < 1e-9 and abs(sol.lengths.sum() - 1) < 1e-9


def test_fixed_r_finds_a_feasible_point_at_that_load():
    net = network(4, [(0, 1), (1, 2), (2, 3), (3, 0)], [(0, 2)], 2)
    sol = mcflow.solve(net, **OPTIONS, fixed_r=1.0)
    cert = mcflow.certify(net, sol)
    assert sol.status == "Optimal" and mcflow.primal(net, cert["paths"])["r_up"] == 1


@pytest.fixture
def square():
    net = network(4, [(0, 1), (1, 2), (2, 3), (3, 0)], [(0, 2)], 2)
    return net, mcflow.certify(net, mcflow.solve(net, **OPTIONS))


@pytest.mark.parametrize("paths, message", [
    (["1@0.1.2;1@0.3"], "does not join"),
    (["1@0.2"], "missing arc"),
    (["0@0.1.2;1@0.3.2"], "non-positive"),
    (["-1@0.1.2;3@0.3.2"], "non-positive"),
    ([""], "no path"),
    (["1@0.1.2", "1@0.3.2"], "one path list"),
])
def test_primal_rejects_broken_paths(square, paths, message):
    with pytest.raises(ValueError, match=message):
        mcflow.primal(square[0], paths)


def test_primal_scales_to_the_demand_exactly(square):
    net, _ = square
    # Weights 3 and 1 sum to 4; scaled to the demand 2 they become 3/2 and 1/2.
    checked = mcflow.primal(net, ["3@0.1.2;1@0.3.2"])
    assert checked["r_up"] == Fraction(3, 2) and checked["scaled_commodities"] == 1


@pytest.mark.parametrize("lengths, message", [("0>2:1", "missing arc"), ("0>1:-1", "negative"),
                                              ("0>1:1;0>1:1", "twice")])
def test_dual_rejects_broken_lengths(square, lengths, message):
    with pytest.raises(ValueError, match=message):
        mcflow.dual(square[0], lengths)


def test_any_nonnegative_lengths_give_a_valid_lower_bound(square):
    net, _ = square
    # Unit length on node 0's two out-arcs: sum c l = 2, demand 2 at distance 1, so r >= 1.
    assert mcflow.dual(net, "0>1:1;0>3:1") == 1
    assert mcflow.dual(net, "1>2:5") == Fraction(2 * 0, 5)  # route 0-3-2 avoids it at length 0
    assert mcflow.dual(net, "") == 0


def test_network_rejects_parallel_arcs_and_self_loops():
    with pytest.raises(ValueError, match="repeated arc"):
        mcflow.Network(3, np.array([0, 0]), np.array([1, 1]), np.array([1, 1]),
                       np.array([0]), np.array([1]), np.array([1]))
    with pytest.raises(ValueError, match="self-loop"):
        mcflow.Network(3, np.array([0]), np.array([0]), np.array([1]),
                       np.array([0]), np.array([1]), np.array([1]))
