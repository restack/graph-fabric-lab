"""Pin the clean P3-U18 runs to the numbers in phase3/notes/u18.md sections 8-9."""

import importlib.util
import json
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load("p3u18", "scripts/gate_units/p3u18.py")
report = load("p3u18_report", "scripts/p3u18_report.py")
RUN = "20261216T150045Z-f903331"


@pytest.fixture(scope="module")
def record():
    return json.loads((ROOT / "results" / gate.NAME / RUN / "result.json").read_text())


@pytest.fixture(scope="module")
def analysis(record):
    u14 = json.loads((ROOT / record["config"]["source"]["record"]).read_text())
    return report.analyse(record, u14)


def test_gate_audit_passes_on_the_registered_run(record):
    counts = gate.audit(record, gate.PLAN)
    assert counts == {"fresh": 45, "full pass": 15, "outside pass": 15, "inside pass": 15}
    assert record["git"] == {"commit": "f903331aeb273dee28bdd6cd21b205cefb61834b", "dirty": False}


def test_registered_verdicts(record):
    summary = record["result"]["summary"]
    for policy in ("full", "outside", "inside"):
        assert summary[policy]["verdicts"] == {"pass": 15}
        assert summary[policy]["graphs_passing"] == 5 and summary[policy]["permutations_passing"] == 15
        assert summary[policy]["optimal"] == 15 and summary[policy]["above_one"] == 0
    assert [summary[p]["exact_le_one"] for p in ("full", "outside", "inside")] == [15, 0, 15]


def stat(spread, digits=3):
    return tuple(round(spread[k], digits) for k in ("mean", "min", "max"))


def test_bounds_and_paired_ratios(analysis):
    full, outside, inside = (analysis["policies"][p] for p in ("full", "outside", "inside"))
    assert stat(full["r_up"]) == (0.761, 0.756, 0.771)
    assert stat(inside["r_up"]) == (0.916, 0.903, 0.926)
    assert outside["r_lo"] == {"mean": 1.0, "min": 1.0, "max": 1.0}
    assert 1.1e-10 < outside["r_up"]["min"] - 1 and outside["r_up"]["max"] - 1 < 2.0e-10
    assert full["gap_max"] < 9e-7 and inside["gap_max"] < 5e-7 and outside["gap_max"] < 2e-10
    assert stat(outside["ratio_full"]) == (1.313, 1.297, 1.323)
    assert stat(inside["ratio_full"]) == (1.202, 1.194, 1.211)
    assert stat(outside["u14_ratio_full"]) == (1.311, 1.212, 1.374)
    assert stat(inside["u14_ratio_full"]) == (1.192, 1.18, 1.207)
    assert stat(full["split_over_r"]) == (1.104, 1.094, 1.111)
    assert stat(outside["split_over_r"]) == (1.102, 1.02, 1.143)
    assert stat(inside["split_over_r"]) == (1.094, 1.085, 1.101)


def test_u14_to_u18_transitions(analysis):
    assert analysis["policies"]["full"]["transitions"] == {"pass->pass": 15}
    assert analysis["policies"]["outside"]["transitions"] == {"fail->pass": 15}
    assert analysis["policies"]["inside"]["transitions"] == {"fail->pass": 10, "pass->pass": 5}


def test_relays_carry_only_their_own_traffic(analysis):
    relays = analysis["policies"]["outside"]["relays"]
    assert len(relays) == 15
    for row in relays:
        assert abs(row["out_min"] - 8) < 1e-8 and abs(row["in_min"] - 8) < 1e-8 and row["through"] < 1e-8


def test_refine_and_solver(record, analysis):
    outside = analysis["policies"]["outside"]
    assert outside["refined"] == 15 and outside["refine_adopted"] == 1
    assert analysis["policies"]["full"]["refined"] == analysis["policies"]["inside"]["refined"] == 0
    solver = analysis["solver"]
    assert solver["lps"] == 60 and solver["statuses"] == {"Optimal": 45} and solver["refine_statuses"] == {"Optimal": 15}
    assert 119 < solver["solve_s_max"] < 120 and solver["peak_rss_mb_max"] < 432
    assert all(c["r_lo"] == c["r_lo_cut"] == "1" for c in record["result"]["cases"] if c["policy"] == "outside")
    assert all(Fraction(c["r_lo"]) <= Fraction(c["inputs"]["u14"]["r_split"]) for c in record["result"]["cases"])


EXACT_RUN = "20261216T154754Z-f178da5"


@pytest.fixture(scope="module")
def exact_record():
    return json.loads((ROOT / "results" / gate.EXACT / EXACT_RUN / "result.json").read_text())


def test_post_hoc_relay_flows_are_exactly_one(exact_record):
    assert gate.audit_exact(exact_record, gate.EXACT_PLAN) == 15
    assert exact_record["git"] == {"commit": "f178da5ba51bcbcc78176023499d6aa6c102be33", "dirty": False}
    cases = exact_record["result"]["cases"]
    assert all(c["status"] == "Optimal" and c["r_up"] == "1" and c["r_lo_cut"] == "1" for c in cases)
    rho = [Fraction(c["rho_up"]) for c in cases]
    assert stat({"mean": float(sum(rho) / 15), "min": float(min(rho)), "max": float(max(rho))}) == (0.905, 0.895, 0.917)
    assert max(Fraction(c["rho_up"]) - Fraction(c["rho_lo"]) for c in cases) < Fraction(84, 10**8)
    assert 30 < min(c["stats"]["solve_s"] for c in cases) and max(c["stats"]["solve_s"] for c in cases) < 68


def test_post_hoc_uses_the_registered_inputs(record, exact_record):
    registered = {(c["seed"], c["draw"]): c["inputs"] for c in record["result"]["cases"] if c["policy"] == "outside"}
    assert {(c["seed"], c["draw"]): c["inputs"] for c in exact_record["result"]["cases"]} == registered
