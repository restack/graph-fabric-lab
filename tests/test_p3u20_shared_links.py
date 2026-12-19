"""Independent checks for the P3-U20 E all-routing obstruction."""

from dataclasses import replace
from fractions import Fraction
from itertools import product

import numpy as np
import pytest
from scipy.sparse.csgraph import shortest_path

from rnglab import mcflow, topology
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import shared_links as sl


@pytest.mark.parametrize("cap,edges", [
    ([1, 1, 1], [(0, 1), (1, 2), (2, 0)]),  # odd cycle
    ([3, 2, 7, 1], [(0, 1), (1, 2), (2, 3)]),
    ([3, 1, 1, 5, 2], [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)]),
    ([2, 1, 2, 7], [(0, 1), (2, 3)]),
])
def test_double_cover_agrees_with_exhaustive_prices(cap, edges):
    cap = np.array(cap)
    got = sl.cover(cap, *np.array(edges).T)
    brute = min(x @ cap for x in product(range(3), repeat=len(cap))
                if all(x[i] + x[j] >= 2 for i, j in edges))
    assert got @ cap == brute


def test_triangle_needs_half_cover():
    graph = topology.from_edges(3, [(0, 1), (1, 2), (2, 0)])
    sigma = np.array([1, 2, 0])
    lengths = sl.prices(graph, sigma)
    assert sorted(lengths) == [3, 3, 3, 6, 6, 6]
    assert sl.exact(graph, sigma, lengths) == Fraction(4, 3)


@pytest.mark.parametrize("seed", range(6))
def test_prices_cover_all_paths_and_parallel_links(seed):
    rng = np.random.default_rng(seed)
    n = 13
    edges = [(i, (i+1) % n) for i in range(n)] * 2
    edges += [tuple(rng.choice(n, 2, replace=False)) for _ in range(30)]
    graph = topology.from_edges(n, edges, capacity=np.ones(n))
    sigma = np.roll(np.arange(n), seed + 1)
    prices = sl.prices(graph, sigma)
    bound = sl.exact(graph, sigma, prices)
    dense = np.zeros((n, n))
    dense[graph.arc_src, graph.nbr] = prices
    assert np.all(shortest_path(dense, directed=True)[np.arange(n), sigma] >= 6)
    cost = sum(int(dense[i, j] + dense[j, i]) for i, j in edges)
    assert bound == Fraction(6*n, cost)


@pytest.mark.parametrize("damage", ["direct", "via", "one", "float", "destination", "size", "price"])
def test_reject_damaged_proof(damage):
    graph = topology.from_edges(3, [(0, 1), (1, 2), (2, 0)])
    sigma = np.array([1, 2, 0])
    lengths = sl.prices(graph, sigma)
    if damage == "direct":
        lengths[lengths == 6] = 5
    if damage == "via":
        lengths[lengths == 3] = 2
    if damage == "one":
        lengths[0] = 1
    if damage == "float":
        lengths = lengths.astype(float)
    if damage == "destination":
        sigma[1] = 0
    if damage == "size":
        lengths = lengths[:-1]
    if damage == "price":
        lengths[0] = 999
    with pytest.raises(ValueError):
        sl.exact(graph, sigma, lengths)


def test_without_two_hop_options():
    graph = topology.from_edges(2, [(0, 1)] * 3)
    sigma = np.array([1, 0])
    assert sl.exact(graph, sigma, sl.prices(graph, sigma)) == 1


def test_directed_residual_by_enumeration():
    graph = topology.from_edges(4, [(0, 1), (0, 1), (1, 2), (2, 3), (3, 0), (0, 2)])
    a, _ = pc.structure(graph)
    sigma, fixed = np.array([2, 3, 1, 0]), np.array([True, True, False, False])
    got = sl.residual_via(a, sigma, fixed)
    residual = a.copy()
    for s in np.flatnonzero(fixed):
        for v in range(4):
            flow = min(a[s, v], a[v, sigma[s]])
            residual[s, v] -= flow
            residual[v, sigma[s]] -= flow
    residual = np.maximum(residual, 0)
    assert not np.array_equal(residual, residual.T)
    assert np.array_equal(got, np.minimum(residual[:, :, None], residual[None, :, :]).sum(axis=1))


def test_attack_preserves_classes_and_proves_only_the_best_bound():
    graph = topology.from_edges(8, [(i, (i+k) % 8) for i in range(8) for k in (1, 2)],
                                capacity=[1]*4 + [2]*4)
    a, via = pc.structure(graph)
    starts = [np.r_[np.roll(np.arange(4), i), np.roll(np.arange(4), i) + 4] for i in range(1, 4)]
    options = {"stream": 91, "weights": [1, 2], "rounds": 3}
    record = sl.stress(graph, a, via, starts, 2, options)
    assert record == sl.stress(graph, a, via, starts, 2, options)
    assert len(record["costs"]) == 21
    sigma = np.array(record["sigma"])
    assert np.all(graph.capacity[sigma] == graph.capacity)
    r = sl.exact(graph, sigma, sl.aa.unpack(record["prices"], "<u1"))
    assert r == Fraction(6*12, min(record["costs"]))


@pytest.mark.parametrize("seed", range(4))
def test_price_below_unrestricted_optimum(seed):
    # Tiny graphs only. Check the lower bound against an independently
    # formulated multicommodity LP with no Spraypoint restriction.
    rng = np.random.default_rng(seed)
    n = 8
    edges = [(i, (i+1) % n) for i in range(n)]
    edges.extend(tuple(rng.choice(n, 2, replace=False)) for _ in range(6))
    graph = topology.from_edges(n, edges, capacity=np.full(n, 2))
    sigma = np.roll(np.arange(n), 1 + seed)
    lengths = sl.prices(graph, sigma)
    lower = sl.exact(graph, sigma, lengths)
    net = mcflow.from_topology(graph, np.arange(n), sigma, graph.capacity)
    flow = mcflow.solve(net)
    assert flow.status == "Optimal"
    assert float(lower) <= flow.r + 1e-9


@pytest.mark.parametrize("damage", ["plant", "fabric", "rate", "traffic"])
def test_source_linkage(monkeypatch, damage):
    settings = dict(plant=dict(rooms=2, alpha=1., spare=0., max_connectors=7, keep_parallel=True, wiring="xor"),
                    spraypoint=dict(p=3, h=4))
    case = {"gpus": 8*16, "ports": 13}  # 16 ToRs, 12 uplinks and one NIC each
    cand = pc.candidate(case, 16)
    graph, _, a, via, plant = pc.fabric(cand, 3, settings)
    tr = pc.matrix(graph, a, via, 3, "search", 0)
    row = dict(seed=3, kind="search", index=0, traffic_sha=sl.aa.traffic_sha(tr, graph.capacity),
               fabric_sha256=plant["sha256"])
    block = dict(n=16, stage="search", records=[row], plants=[dict(plant)])
    sample = dict(case=case, attempts=[block], holdout=None)
    fixture = {"config": settings, "result": {"cases": [sample]}}
    monkeypatch.setattr(sl, "sources", lambda _: [("C", fixture)])
    assert len(list(sl.batches({}))) == 1
    if damage == "plant":
        block["plants"][0]["sha256"] = "0"*64
    if damage == "fabric":
        row["fabric_sha256"] = "0"*64
    if damage == "traffic":
        row["traffic_sha"] = "0"*12
    if damage == "rate":
        altered = replace(tr, rate=tr.rate * 2)
        row["traffic_sha"] = sl.aa.traffic_sha(altered, graph.capacity)
        monkeypatch.setattr(pc, "matrix", lambda *_: altered)
    with pytest.raises(ValueError):
        list(sl.batches({}))
