"""Held-out and adversarial switch permutations: the matrices are what they claim, and the LP respects the
arc-count bound."""

import logging

import numpy as np

from rnglab import paths
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import permutation_audit as pa

# 512 GPUs on 32-port switches, rail placement, 40 ToRs: 5 rail groups over 64 servers, so 32 switches
# hold 13 NICs and 8 hold 12; d = 32 - 13 = 19.
DESIGN = {"gpus": 512, "ports": 32, "placement": "rail", "tors": 40, "h": 4}
CONFIG = {"seeds": [1], "workers": 2, "pass_tolerance": 1e-4, "lp": {"solver": "ipm", "tolerance": 1e-8},
          "design": DESIGN, "p": [4], "held_out_matrices": [2, 2], "new_graph_seeds": [2, 2],
          "adversarial": {"nonadjacent": 1, "cross_class": 1, "counting": 1}, "min_cut_seeds": [1], "cut_chunks": 2}


def fabric(seed=1):
    cand = pa._candidate(DESIGN)
    return cand, pa._fabric(*ns._cand_fields(cand).values(), seed, 4, 4)


def sent_and_received(tr, capacity):
    demand = tr.rate * capacity[tr.src]
    return np.bincount(tr.src, demand, minlength=capacity.size), np.bincount(tr.dst, demand, minlength=capacity.size)


def test_nonadjacent_and_counting_stay_inside_classes():
    cand, (topo, _, adj, cn) = fabric()
    capacity = topo.capacity
    assert sorted(set(capacity)) == [12, 13]
    for tr in (pa.nonadjacent_traffic(adj, capacity, np.random.default_rng(0)),
               pa.counting_traffic(adj, cn, capacity, np.random.default_rng(0))):
        sent, received = sent_and_received(tr, capacity)
        assert np.array_equal(sent, capacity) and np.array_equal(received, capacity)
        assert np.array_equal(capacity[tr.src], capacity[tr.dst])
    tr = pa.nonadjacent_traffic(adj, capacity, np.random.default_rng(0))
    assert not adj[tr.src, tr.dst].any()


def test_cross_class_keeps_every_nic_at_line_rate_on_non_neighbours():
    cand, (topo, _, adj, _) = fabric()
    capacity = topo.capacity
    tr = pa.cross_class_traffic(adj, capacity, np.random.default_rng(3))
    sent, received = sent_and_received(tr, capacity)
    assert np.array_equal(sent, capacity) and np.array_equal(received, capacity)
    assert not adj[tr.src, tr.dst].any() and not np.any(tr.src == tr.dst)
    assert np.any(capacity[tr.src] != capacity[tr.dst])  # some pairs cross the classes


def test_run_respects_the_counting_bound_and_reproduces_p3u1s_job():
    out = pa.run(CONFIG, logging.getLogger("test"))
    kinds = {r["kind"] for r in out["records"]}
    assert kinds == {"search", "held_out", "new_graph", "nonadjacent", "cross_class", "counting"}
    for r in out["records"]:
        assert r["status"] == "Optimal" and r["verify_ok"]
        assert r["r_split"] >= r["r_count"] * (1 - 1e-9)  # a realized split never beats the bound
        assert r["r_feasible"] >= r["r_count"] * (1 - 1e-6)
    search = next(r for r in out["records"] if r["kind"] == "search" and r["index"] == 1)
    again = ns._job({k: search[k] for k in ("n", "d", "c_lo", "c_hi", "count_hi", "p", "h", "seed")} | {"matrix": 1},
                    CONFIG["lp"])
    assert search["r_feasible"] == again["r_feasible"]
    row = out["by_p"][0]
    one_to_one = [r for r in out["records"] if r["kind"] in pa.ONE_TO_ONE_KINDS]
    assert row["worst_one_to_one_kinds"] == max(r["r_feasible"] for r in one_to_one)
    assert row["survives"] == (row["worst_one_to_one_kinds"] <= 1 + 1e-4 and row["cuts_ok"])


def test_cut_summary_matches_a_direct_min_cut():
    out = pa.run(CONFIG | {"adversarial": {}, "held_out_matrices": [2, 1], "new_graph_seeds": None,
                           "search": False}, logging.getLogger("test"))
    cand, (topo, routing, _, _) = fabric()
    capacity = cand.capacity()
    cut = paths.min_cut(topo, routing, np.arange(1, cand.n), np.zeros(cand.n - 1, dtype=np.int64))
    seed = out["min_cut"]["4"]["seeds"][0]
    assert seed["pairs"] == cand.n * (cand.n - 1)
    assert seed["min_cut"] <= cut.min()
    same = capacity[1:] == capacity[0]
    assert seed["worst_within_ratio"] >= (capacity[0] / cut[same]).max()
