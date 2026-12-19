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

def test_extension_requires_the_original_failed_holdout(gate, record):
    paths = sorted((ROOT / "results" / gate.EXTENSION).glob("*/result.json"))
    if not paths:
        pytest.skip("no D record")
    extension = json.loads(paths[-1].read_text())
    gate.check_extension(record, extension)
    bad = copy.deepcopy(record)
    bad["result"]["cases"][1]["holdout"]["verdict"] = "pass_sample"
    with pytest.raises(ValueError, match="skipped"):
        gate.check_extension(bad, extension)
    bad = copy.deepcopy(record)
    bad["result"]["cases"][0]["holdout"]["records"][0]["fabric_sha256"] = "wrong"
    with pytest.raises(ValueError, match="repeated input"):
        gate.check_extension(bad, extension)
    extension["config"]["holdout_seeds"][0] = 4
    with pytest.raises(ValueError, match="leaked"):
        gate.check_extension(record, extension)


@pytest.mark.parametrize("field", ["num", "den", "columns", "index", "seed"])
def test_lp_integer_metadata(gate, record, field):
    case = record["result"]["cases"][0]
    entry = case["holdout"]
    cand = gate.pc.candidate(case["case"], case["selected"])
    row = copy.deepcopy(entry["records"][0])
    g, rt, a, via, info = gate.pc.fabric(cand, row["seed"], record["config"])
    tr = gate.pc.matrix(g, a, via, row["seed"], row["kind"], row["index"])
    if field in ("num", "den"):
        row["upper"][field] = float(row["upper"][field])
    elif field == "columns":
        row["columns"] += 1
    else:
        row[field] = float(row[field])
    with pytest.raises(ValueError):
        gate.check_lp(row, g, rt, tr, info)


@pytest.fixture(scope="module")
def shared_record(gate):
    paths = sorted((ROOT / "results" / gate.SHARED).glob("*/result.json"))
    if not paths:
        pytest.skip("no P3-U20 E record")
    return json.loads(paths[-1].read_text())


@pytest.fixture(scope="module")
def stress_input(gate, shared_record):
    config = shared_record["config"]
    first = next(b for b in shared_record["result"]["blocks"] if "stress" in b)
    d = next(data for label, data in gate.sl.sources(config) if label == "D")
    settings = d["config"]
    case = next(c for c in settings["cases"] if c["gpus"] == first["gpus"])
    graph = gate.pc.plant(gate.pc.candidate(case, first["n"]), first["seed"], settings["plant"])
    return graph, first["stress"], config


@pytest.mark.parametrize("field", ["sigma", "prices", "num", "den", "status", "step", "weight",
                                    "costs", "distinct", "r"])
def test_stress_evidence_is_checked(gate, stress_input, field):
    graph, reference, config = stress_input
    proof = copy.deepcopy(reference)
    gate.inspect_stress(graph, proof, config["stress"])
    if field == "sigma":
        proof["sigma"][0] = 0
    if field == "prices":
        proof["prices"] = gate.aa.pack([2]*graph.nbr.size, "<u1")
    if field in ("num", "den"):
        proof[field] += 1
    if field == "status":
        proof[field] = "pass"
    if field in ("step", "weight", "distinct"):
        proof[field] = -1
    if field == "costs":
        proof["costs"][0] = 1
    if field == "r":
        proof["r"] = float("nan")
    with pytest.raises(ValueError):
        gate.inspect_stress(graph, proof, config["stress"])

def test_f_allows_an_unproved_excess_without_counting_it_as_a_failure(gate, record):
    cfg = record["config"]
    case = record["result"]["cases"][1]
    entry = next(x for x in case["attempts"] if x["verdict"] == "proven_fail")
    cand = gate.pc.candidate(case["case"], entry["n"])
    row = copy.deepcopy(entry["records"][0])
    g, rt, a, via, info = gate.pc.fabric(cand, row["seed"], cfg)
    tr = gate.pc.matrix(g, a, via, row["seed"], row["kind"], row["index"])
    row.pop("lower")
    with pytest.raises(ValueError, match="uncertified"):
        gate.check_lp(row, g, rt, tr, info, allow_unproven=True)
    row["verdict"] = "fail_unproven"
    gate.check_lp(row, g, rt, tr, info, allow_unproven=True)
    with pytest.raises(ValueError, match="uncertified"):
        gate.check_lp(row, g, rt, tr, info)


@pytest.fixture(scope="module")
def reassignment(gate):
    paths = sorted((ROOT / "results" / gate.REASSIGNED).glob("*/result.json"))
    if not paths:
        pytest.skip("no P3-U20 F record")
    run = json.loads(paths[-1].read_text())
    cfg = run["config"]
    return cfg, run["result"]["cases"][0], gate.follow.inventory(cfg)


@pytest.mark.parametrize("field", ["seed", "kind", "plant", "source", "price", "demand", "flow"])
def test_bad_reassignment_record(gate, reassignment, field):
    cfg, batch, winners = reassignment
    altered = copy.deepcopy(batch)
    row = altered["records"][0]
    if field == "seed":
        row["seed"] = 2
    if field == "kind":
        row["kind"] = "counting"
    if field == "plant":
        row["plant"]["trunks"] += 1
    if field == "source":
        winners = copy.deepcopy(winners)
        winners[20480, 1]["sigma"][0] = 0
    if field == "price":
        row["unrestricted_lower"] = "0"
    if field == "demand":
        row["traffic_sha"] = "not-a-demand"
    if field == "flow":
        row["upper"]["num"] += 1
    with pytest.raises(ValueError):
        gate.reassigned_sample(cfg["cases"][0], cfg, altered, winners)
