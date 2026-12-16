"""Pin the clean P3-U14 run to the numbers in phase3/notes/u14.md sections 4-6."""

import importlib.util
import json
from collections import Counter, defaultdict
from itertools import pairwise, permutations
from pathlib import Path
from statistics import mean

import numpy as np
import pytest
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import shortest_path

from rnglab.experiments import gpu_slice as study

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u14", ROOT / "scripts/gate_units/p3u14.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
RUN = "20261216T004522Z-5cf7f75"
K, D = gate.PLAN["fabric"]["nics"], gate.PLAN["fabric"]["d"]


@pytest.fixture(scope="module")
def record():
    return json.loads((ROOT / "results" / gate.NAME / RUN / "result.json").read_text())


def stat(values):
    values = list(values)
    return tuple(round(v, 3) for v in (mean(values), min(values), max(values)))


def admitted(row):
    return max(row[k] for k in ("r", "r_dual", "r_feasible", "r_split")) <= 1 + gate.EPS


# (racks, policy): links, GPU uplinks per rack, r_split, r_split / full, ECMP r, ECMP r / full,
# graphs passing, permutations passing
EXPECTED = {
    (4, "full"): (None, None, (0.901, 0.894, 0.907), None, (2.806, 2.5, 3.25), None, 5, 15),
    (4, "outside"): ((46.0, 45, 48), {8}, (0.931, 0.922, 0.938), (1.034, 1.03, 1.039),
                    (2.996, 2.564, 3.467), (1.069, 0.971, 1.224), 5, 15),
    (4, "inside"): ((53.4, 51, 55), {12}, (0.935, 0.927, 0.943), (1.038, 1.035, 1.042),
                   (2.941, 2.614, 3.333), (1.05, 0.953, 1.143), 5, 15),
    (8, "full"): (None, None, (0.879, 0.872, 0.885), None, (2.706, 2.25, 3.5), None, 5, 15),
    (8, "outside"): ((98.6, 96, 100), {8}, (0.947, 0.94, 0.957), (1.078, 1.071, 1.084),
                    (3.025, 2.614, 3.674), (1.123, 1.0, 1.248), 5, 15),
    (8, "inside"): ((113.6, 109, 119), {14}, (0.951, 0.94, 0.965), (1.082, 1.073, 1.09),
                   (2.977, 2.697, 3.508), (1.107, 0.976, 1.293), 5, 15),
    (12, "full"): (None, None, (0.86, 0.853, 0.864), None, (2.756, 2.333, 3.25), None, 5, 15),
    (12, "outside"): ((156.6, 153, 160), {8}, (0.978, 0.971, 0.989), (1.138, 1.127, 1.148),
                     (3.159, 2.848, 3.773), (1.153, 0.902, 1.337), 5, 15),
    (12, "inside"): ((178.6, 175, 184), {8, 18}, (0.974, 0.963, 0.981), (1.132, 1.124, 1.14),
                    (2.986, 2.447, 3.738), (1.083, 0.987, 1.188), 5, 15),
    (16, "full"): (None, None, (0.84, 0.832, 0.848), None, (2.733, 2.333, 3.25), None, 5, 15),
    (16, "outside"): ((220.0, 216, 224), {8}, (1.102, 1.02, 1.143), (1.311, 1.212, 1.374),
                     (3.473, 2.968, 4.242), (1.282, 1.064, 1.643), 0, 0),
    (16, "inside"): ((252.2, 250, 256), {8, 22}, (1.002, 0.989, 1.011), (1.192, 1.18, 1.207),
                    (3.182, 2.541, 3.891), (1.172, 1.03, 1.5), 1, 5),
    (20, "full"): (None, None, (0.821, 0.814, 0.827), None, (2.689, 2.333, 3.0), None, 5, 15),
    (20, "outside"): ((285.6, 281, 292), {8}, (2.241, 2.0, 2.667), (2.729, 2.423, 3.271),
                     (4.89, 3.727, 6.382), (1.833, 1.316, 2.553), 0, 0),
}


def test_recorded_run_passes_gate(record):
    assert record["git"] == {"commit": "5cf7f754f825bb9efd0bd87d5547444ef16ba14b", "dirty": False}
    assert gate.audit(record, gate.PLAN) == {"LP": 210, "certified": 45, "baseline": 25, "degree_bound": 5}
    outcomes = []
    gate.check(lambda unit, label, ok, *rest: outcomes.append(ok), lambda name: record, [])
    assert outcomes == [True, True]


def test_reported_summary(record):
    cases = record["result"]["cases"]
    states = Counter((c["racks"], c["policy"], c["plan"]["state"]) for c in cases)
    assert all(states[m, "outside", "certified"] == 5 for m in gate.PLAN["gpu_racks"])
    assert all(states[m, "inside", "certified"] == 5 for m in (4, 8, 12, 16))
    assert states[20, "inside", "degree_bound"] == 5
    assert {c["plan"]["required"] for c in cases if c["plan"]["state"] == "degree_bound"} == {26}
    assert {c["plan"]["attempt"] for c in cases if c["plan"]["state"] == "certified"} == {1}
    rows = [r for c in cases for r in c["rows"]]
    assert Counter(r["status"] for r in rows) == {"Optimal": 210}
    assert max(r["solve_s"] for r in rows) < 0.5
    base = {(c["seed"], c["racks"], r["draw"]): r for c in cases if c["policy"] == "full" for r in c["rows"]}
    found = {}
    for (m, policy) in EXPECTED:
        live = [c for c in cases if c["racks"] == m and c["policy"] == policy]
        pairs = [(r, base[c["seed"], m, r["draw"]]) for c in live for r in c["rows"]]
        reserved = policy != "full"
        found[m, policy] = (
            stat(c["plan"]["links"] for c in live) if reserved else None,
            {p for c in live for p in c["plan"]["gpu_ports"]} if reserved else None,
            stat(r["r_split"] for r, _ in pairs),
            stat(r["r_split"] / b["r_split"] for r, b in pairs) if reserved else None,
            stat(r["r_ecmp"] for r, _ in pairs),
            stat(r["r_ecmp"] / b["r_ecmp"] for r, b in pairs) if reserved else None,
            sum(all(admitted(r) for r in c["rows"]) for c in live),
            sum(admitted(r) for r, _ in pairs),
        )
    assert found == EXPECTED


def star_walks(plan, m):
    """One walk per ordered GPU pair per star. A GPU center has a zero-length arm."""
    for root, arms in zip(plan["centers"], plan["arms"], strict=True):
        arm = {p[0]: p for p in arms}
        arm[root] = [root]
        for s, t in permutations(range(m), 2):
            yield s, t, arm[s] + arm[t][::-1][1:]


def test_each_directed_link_carries_at_most_one_row_or_column(record):
    """Each demand contributes once at most, so the 1/K split bounds every arc by K/K."""
    for case in record["result"]["cases"]:
        plan, m = case["plan"], case["racks"]
        if plan["state"] != "certified":
            continue
        by_arc = defaultdict(set)
        for s, t, walk in star_walks(plan, m):
            assert walk[0] == s and walk[-1] == t
            for arc in pairwise(walk):
                assert (s, t) not in by_arc[arc]
                by_arc[arc].add((s, t))
        assert len(by_arc) == 2 * plan["links"]
        for pairs in by_arc.values():
            assert len({s for s, _ in pairs}) == 1 or len({t for _, t in pairs}) == 1


def route(plan, m, matrix):
    """Directed physical load when every GPU demand is split evenly over the stored stars."""
    load = Counter()
    for s, t, walk in star_walks(plan, m):
        if matrix[s, t]:
            for hop in pairwise(walk):
                load[hop] += matrix[s, t] / K
    return load


def test_stored_stars_carry_admissible_gpu_matrices(record):
    """Section 2 on the stored witnesses: any mix of derangements, at full NIC rate, fits."""
    rng = np.random.default_rng(14)
    certified = [c for c in record["result"]["cases"] if c["plan"]["state"] == "certified"]
    assert len(certified) == 45
    for case in certified:
        m, plan = case["racks"], case["plan"]
        links = {(min(a, b), max(a, b)) for arms in plan["arms"] for p in arms for a, b in pairwise(p)}
        assert len(links) == plan["links"]
        mix = np.zeros((m, m))
        for weight in rng.dirichlet(np.ones(4)):
            perm = rng.permutation(m)
            while np.any(perm == np.arange(m)):
                perm = rng.permutation(m)
            mix[np.arange(m), perm] += K * weight
        uniform = np.full((m, m), K / (m - 1)) - np.eye(m) * K / (m - 1)
        single = np.zeros((m, m))
        single[np.arange(m), np.roll(np.arange(m), 1)] = K
        for matrix in (mix, uniform, single):
            load = route(plan, m, matrix)
            assert {(min(a, b), max(a, b)) for a, b in load} <= links
            assert max(load.values()) <= 1 + 1e-9
        assert max(route(plan, m, single).values()) == pytest.approx(1)


def test_post_hoc_background_bounds(record):
    """Outside centers keep 24 - m links (registered bound). A volume bound does not force r > 1."""
    cases = record["result"]["cases"]
    for c in cases:
        if c["policy"] == "outside":
            m = c["racks"]
            assert c["plan"]["peak_background_ports"] == m
            assert min(r["r_split"] for r in c["rows"]) >= K / (D - m) - gate.EPS
    graphs = {s: study.fabric(gate.PLAN, s) for s in gate.PLAN["seeds"]}
    bound = defaultdict(list)
    for c in cases:
        if c["racks"] != 16:
            continue
        topo, plan = graphs[c["seed"]], c["plan"]
        reserved = {(min(a, b), max(a, b)) for arms in plan.get("arms", []) for p in arms for a, b in pairwise(p)}
        u, v = np.array(sorted(study.edges(topo) - reserved)).T
        adjacency = csr_matrix((np.ones(u.size), (u, v)), shape=(topo.n, topo.n))
        hops = shortest_path(adjacency, directed=False, unweighted=True)
        for r in c["rows"]:
            matrix = study.background(topo, c["seed"], 16, r["draw"])
            # Each unit uses at least its hop count of unit arcs, out of 2|E| arcs.
            bound[c["policy"]].append(float(np.sum(K * matrix.rate * hops[matrix.src, matrix.dst])) / (2 * u.size))
    assert {p: stat(v) for p, v in bound.items()} == {
        "full": (0.529, 0.5, 0.555), "outside": (0.63, 0.595, 0.657), "inside": (0.638, 0.603, 0.664)}
