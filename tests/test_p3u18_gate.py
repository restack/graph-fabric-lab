"""The P3-U18 gate: its exact checks agree with rnglab.mcflow and reject damaged records.

The record here is synthetic: real U14 inputs for seed 1, with cheap but valid certificates (one
shortest path per pair, unit lengths) instead of LP answers, so no 128-rack LP runs.
"""

import copy
import importlib.util
import json
from collections import deque
from fractions import Fraction
from pathlib import Path

import networkx as nx
import numpy as np
import pytest
import yaml

from rnglab import mcflow
from rnglab.experiments import unrestricted_flow as study
from rnglab.topology import from_edges
from rnglab.traffic import derangement

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u18", ROOT / "scripts/gate_units/p3u18.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
SUBSET = {**gate.PLAN, "seeds": [1], "policies": ["full", "outside"], "permutations": [1, 2]}
EPS, GAP = Fraction(1, 10**4), Fraction(1, 10**6)


def test_yaml_matches_preregistration():
    assert yaml.safe_load((ROOT / "experiments/p3u18-unrestricted-flow.yaml").read_text()) == gate.PLAN


def shortest_paths(net):
    succ = {}
    for u, v in zip(net.tail.tolist(), net.head.tolist()):
        succ.setdefault(u, []).append(v)
    out = []
    for s, t in zip(net.src.tolist(), net.dst.tolist()):
        parent, queue = {s: None}, deque([s])
        while t not in parent:
            u = queue.popleft()
            for v in succ[u]:
                parent.setdefault(v, u)
                queue.append(v)
        path = [t]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])
        out.append(f"1@{'.'.join(map(str, path[::-1]))}")
    return out


def cheap_row(net):
    cert = {"paths": shortest_paths(net), "exact_commodities": 0,
            "lengths": ";".join(f"{u}>{v}:1" for u, v in zip(net.tail.tolist(), net.head.tolist()))}
    row = {"status": "Optimal", "dual_objective": 0.0, "size": {}, "stats": {"solve_s": 0.5, "peak_rss_mb": 1.0}}
    row.update(study.bounds(net, cert, EPS))
    row["refine"] = None
    row.update(study.verdict(row, EPS, GAP))
    row["r_lp"] = float(row["r_lo"])
    row["certificate"] = cert
    return {k: study._text(v) for k, v in row.items()}


@pytest.fixture(scope="module")
def synthetic():
    u14 = gate.source(SUBSET)
    cases = []
    for case, net, facts in study.inputs(u14, SUBSET):
        cases.append({**case, "checkpoint": "x", "origin": "fresh", "inputs": facts, **cheap_row(net)})
    cases = json.loads(json.dumps(cases))
    return {"experiment": gate.NAME, "kind": "unrestricted_flow", "git": {"commit": "a" * 40, "dirty": False},
            "config": SUBSET, "result": {"source_run": u14["run"], "summary": study.summary(cases, SUBSET),
                                         "cases": cases}}


def test_synthetic_record_passes(synthetic):
    counts = gate.audit(synthetic, SUBSET)
    assert counts["fresh"] == 4 and counts["full unresolved"] == 2 and counts["outside unresolved"] == 2


def damage_case(record, index, **changes):
    record = copy.deepcopy(record)
    record["result"]["cases"][index].update(changes)
    return record


@pytest.mark.parametrize("mutate, message", [
    (lambda r: r["git"].__setitem__("dirty", True), "provenance"),
    (lambda r: r["config"].__setitem__("epsilon", 1e-3), "provenance"),
    (lambda r: r["result"]["cases"].pop(), "missing"),
    (lambda r: r["result"]["cases"].append(r["result"]["cases"][0]), "missing"),
    (lambda r: r["result"].__setitem__("source_run", "other"), "source run"),
    (lambda r: r["result"]["summary"]["full"].__setitem__("permutations_passing", 2), "summary"),
    (lambda r: r["result"]["cases"][2]["inputs"].__setitem__("removed_sha256", "0" * 64), "inputs"),
    (lambda r: r["result"]["cases"][2]["inputs"]["u14"].__setitem__("r_split", 0.5), "inputs"),
    (lambda r: r["result"]["cases"][0].__setitem__("r_up", "1"), "r_up"),
    (lambda r: r["result"]["cases"][0].__setitem__("r_lo_dual", "1/3"), "r_lo_dual"),
    (lambda r: r["result"]["cases"][0].__setitem__("verdict", "pass"), "verdict"),
    (lambda r: r["result"]["cases"][0].__setitem__("optimal", True), "verdict"),
    (lambda r: r["result"]["cases"][0]["stats"].__setitem__("solve_s", 3600.0), "budget"),
    (lambda r: r["result"]["cases"][0].__setitem__("r_lp", 0.1), "bracket"),
])
def test_damaged_records_fail(synthetic, mutate, message):
    record = copy.deepcopy(synthetic)
    mutate(record)
    with pytest.raises(ValueError, match=message):
        gate.audit(record, SUBSET)


def test_damaged_certificates_fail(synthetic):
    first = synthetic["result"]["cases"][2]  # outside: some full-graph links are reserved
    paths = first["certificate"]["paths"]
    s = int(paths[0].split("@")[1].split(".")[0])
    u14 = gate.source(SUBSET)
    arms = next(c for c in u14["result"]["cases"] if (c["seed"], c["racks"], c["policy"]) == (1, 16, "outside"))
    reserved = {tuple(sorted(hop)) for arm in arms["plan"]["arms"] for path in arm for hop in zip(path, path[1:])}
    for change, message in [
        (lambda p: [p[0].replace("1@", "0@")] + p[1:], "non-positive"),
        (lambda p: [p[0].split("@")[0] + "@" + ".".join(p[0].split("@")[1].split(".")[::-1])] + p[1:], "endpoints"),
        (lambda p: p[1:], "differ in number"),
        (lambda p: [f"{p[0]};1@{s}.{s}"] + p[1:], "endpoints"),
    ]:
        record = copy.deepcopy(synthetic)
        record["result"]["cases"][2]["certificate"]["paths"] = change(paths)
        with pytest.raises(ValueError, match=message):
            gate.audit(record, SUBSET)
    u, v = next(iter(reserved))
    arcs = gate.rebuild(u14, SUBSET)[(1, "outside", 1)][0]
    assert (u, v) not in arcs and (v, u) not in arcs
    with pytest.raises(ValueError, match="residual arc"):  # a reserved GPU link, in the full graph only
        gate.peak_load(128, arcs, [(u, v, 8)], [f"8@{u}.{v}"])
    record = copy.deepcopy(synthetic)
    record["result"]["cases"][2]["certificate"]["lengths"] += f";{u}>{v}:1"
    with pytest.raises(ValueError, match="length"):
        gate.audit(record, SUBSET)
    record = copy.deepcopy(synthetic)
    record["result"]["cases"][2]["certificate"]["lengths"] = "0>1:-1" if (0, 1) in arcs else f"{min(arcs)[0]}>{min(arcs)[1]}:-1"
    with pytest.raises(ValueError, match="length"):
        gate.audit(record, SUBSET)


def test_lower_bound_above_the_spraypoint_load_is_rejected(synthetic):
    u14 = gate.source(SUBSET)
    built = gate.rebuild(u14, SUBSET)
    case = copy.deepcopy(synthetic["result"]["cases"][0])
    arcs, commodities, facts = built[(1, "full", 1)]
    facts = copy.deepcopy(facts)
    facts["u14"]["r_split"] = 0.1
    case["inputs"] = facts
    with pytest.raises(ValueError, match="Spraypoint"):
        gate.audit_case(case, (arcs, commodities, facts), SUBSET, 128)


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_gate_arithmetic_matches_mcflow_on_lp_answers(seed):
    graph = nx.random_regular_graph(4, 12, seed=seed)
    perm = derangement(12, np.random.default_rng(seed))
    topo = from_edges(12, list(graph.edges()))
    net = mcflow.from_topology(topo, np.arange(12), perm, np.full(12, 4))
    cert = mcflow.certify(net, mcflow.solve(net, solver="ipm", crossover=True, tolerance=1e-9, threads=1,
                                            time_limit=60))
    arcs = set(net.arcs)
    commodities = list(zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist()))
    assert gate.peak_load(12, arcs, commodities, cert["paths"]) == mcflow.primal(net, cert["paths"])["r_up"]
    assert gate.length_bound(12, arcs, commodities, cert["lengths"]) == mcflow.dual(net, cert["lengths"])
    assert gate.node_cut(12, arcs, commodities) == mcflow.cut(net)
