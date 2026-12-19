"""Regression against P3-U20 C records, including independently falsified fields."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gate():
    path = ROOT / "scripts/gate_units/p3u20.py"
    spec = importlib.util.spec_from_file_location("p3u20_check", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def record(gate):
    paths = sorted((ROOT / "results" / gate.NAME).glob("*/result.json"))
    if not paths:
        pytest.skip("no P3-U20 C record")
    return json.loads(paths[-1].read_text())


@pytest.mark.parametrize("field", ["dirty", "wrong_commit", "duplicate_seed", "tolerance", "plant", "time"])
def test_registration_gates(gate, record, field):
    altered = copy.deepcopy(record)
    if field == "dirty":
        altered["git"]["dirty"] = True
    if field == "wrong_commit":
        altered["git"]["commit"] = "0"*40
    if field == "duplicate_seed":
        altered["config"]["holdout_seeds"][0] = 1
    if field == "tolerance":
        altered["config"]["pass_tolerance"] = 0.01
    if field == "plant":
        altered["config"]["plant"]["keep_parallel"] = False
    if field == "time":
        altered["elapsed_s"] = float("nan")
    with pytest.raises(ValueError):
        gate.provenance(altered)


def test_skipped_candidate_and_forged_lower_bound(gate, record):
    cfg = record["config"]
    first = copy.deepcopy(record["result"]["cases"][0])
    case = cfg["cases"][0]
    first["attempts"].pop(0)
    with pytest.raises(ValueError, match="gap"):
        gate.verify_case(case, cfg, first, [])
    entry = next(e for e in first["attempts"] if e["verdict"] == "capacity")
    cand = gate.pc.candidate(case, entry["n"])
    entry["bound"]["needed"] += 1
    with pytest.raises(ValueError, match="counting"):
        gate.check_bound(cand, cfg, entry["bound"])


@pytest.mark.parametrize("what", ["drop", "duplicate", "seed", "status", "fake_flow", "denominator",
                                  "time", "summary", "nan", "input", "holdout", "wiring"])
def test_incomplete_or_edited_sample(gate, record, what):
    cfg = record["config"]
    case = record["result"]["cases"][0]
    entry = copy.deepcopy(case["holdout"])
    cand = gate.pc.candidate(case["case"], case["selected"])
    rows = entry["records"]
    if what == "drop":
        rows.pop()
    if what == "duplicate":
        rows.append(rows[-1])
    if what == "seed":
        rows[0]["seed"] = 1
    if what == "status":
        rows[0]["status"] = "Unknown"
    if what == "fake_flow":
        rows[0]["upper"] = rows[1]["upper"]
    if what == "denominator":
        rows[0]["upper"]["den"] += 1
    if what == "time":
        rows[0]["elapsed_s"] = 3601
    if what == "summary":
        entry["summary"]["search"]["r_split"]["max"] = 0
    if what == "nan":
        rows[0]["r_split"] = float("nan")
    if what == "input":
        rows[0]["traffic_sha"] = "bad"
    if what == "holdout":
        entry["stage"] = "search"
    if what == "wiring":
        entry["plants"][0]["active_links"] += 1
    with pytest.raises(ValueError):
        gate.sample(cand, cfg, entry, "holdout", [])


def test_dual_proof_and_classification(gate, record):
    cfg = record["config"]
    case = record["result"]["cases"][1]
    entry = next(x for x in case["attempts"] if x["verdict"] == "proven_fail")
    cand = gate.pc.candidate(case["case"], entry["n"])
    row = copy.deepcopy(next(x for x in entry["records"] if "lower" in x))
    g, rt, a, via, info = gate.pc.fabric(cand, row["seed"], cfg)
    tr = gate.pc.matrix(g, a, via, row["seed"], row["kind"], row["index"])
    gate.check_lp(row, g, rt, tr, info)
    row["lower"]["num"] += 1
    with pytest.raises(ValueError, match="dual overload"):
        gate.check_lp(row, g, rt, tr, info)


def test_bad_json_gate_result_withheld(gate):
    events, notes = [], []
    gate.check(lambda *row: events.append(row), lambda _: None, notes)
    assert events[0][2] is False and not notes
