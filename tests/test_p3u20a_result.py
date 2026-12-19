"""Pin the registered P3-U20 A run to the numbers in phase3/notes/u20a.md section 5."""

import copy
import importlib.util
import json
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u20a", ROOT / "scripts/gate_units/p3u20a.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
RUN = "20261219T032106Z-3825a90"


@pytest.fixture(scope="module")
def record():
    return json.loads((ROOT / "results" / gate.NAME / RUN / "result.json").read_text())


def test_gate_audit_passes_on_the_registered_run(record):
    facts = gate.audit(record, gate.PLAN)
    assert facts["classes"] == "{'pass': 24, 'proven_overload': 15}"
    assert "0 at a time limit" in facts["budget"]
    assert record["git"]["dirty"] is False and record["result"]["early_stop"] == []


def test_the_run_replicates_the_pre_check(record):
    ok, measured = gate.replication(record["result"])
    assert ok, measured


def test_gate_rows_all_pass(record):
    rows, notes = [], []
    gate.check(lambda unit, name, ok, measured, target: rows.append((name, ok)), lambda name: record, notes)
    assert rows == [("registered plan", True)] + [(name, True) for name in gate.STEPS.values()] + \
        [("replicates the pre-check", True)]


def span(rows, key):
    values = [r[key] for r in rows]
    return round(min(values), 4), round(max(values), 4)


def test_replay_ranges(record):
    lps = record["result"]["lps"]
    small = [r for r in lps if r["group"] == "replay" and r["gpus"] == 20480]
    large = [r for r in lps if r["group"] == "replay" and r["gpus"] == 81920]
    assert span(small, "r_split") == (1.0304, 1.0427) and span(large, "r_split") == (0.9799, 0.9856)
    assert min(Fraction(r["certificate"]["num"], r["certificate"]["den"]) for r in small) > Fraction(10301, 10000)
    assert max(r["r_split"] - r["certificate"]["r_lb"] for r in small + large) < 2e-4
    assert span([r["u8"] for r in small], "r_split") == (0.9227, 0.9845)
    assert span([r["u8"] for r in large], "r_split") == (0.9365, 0.9809)


def test_witnesses_and_controls(record):
    out = record["result"]
    got = {(w["gpus"], w["role"], w["seed"]): (w["units"], w["required_at_r1"], Fraction(w["num"], w["den"]))
           for w in out["witnesses"]}
    assert got[(20480, "plant", 1)] == (6360, 6949, Fraction(7680, 7091))
    assert got[(20480, "template", 2)] == (6762, 6846, Fraction(640, 633))
    assert got[(81920, "plant", 1)] == (26662, 26776, Fraction(5120, 5101))
    assert all(w["short_above_demand"] == 0 for w in out["witnesses"])
    controls = [r for r in out["lps"] if r["group"] == "control"]
    assert {r["class"] for r in controls} == {"pass"} and span(controls, "r_split") == (0.9274, 0.941)


@pytest.mark.parametrize("damage, step", [
    (lambda out: next(w for w in out["witnesses"] if w["gpus"] == 81920).__setitem__("den", 30721), "witnesses"),
    (lambda out: next(r for r in out["lps"] if r["gpus"] == 81920 and r["group"] == "replay")
     .__setitem__("r_split", 0.5), "bounds"),
    (lambda out: next(r for r in out["lps"] if r["gpus"] == 20480 and r["group"] == "replay")
     .__setitem__("class", "pass"), "bounds"),
])
def test_the_registered_record_refuses_damage(record, damage, step):
    broken = copy.deepcopy(record)
    damage(broken["result"])
    with pytest.raises(gate.AuditError) as error:
        gate.audit(broken, gate.PLAN)
    assert error.value.step == step
