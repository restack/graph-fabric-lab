"""The P3-U20 A gate passes an honest record and refuses tampered or malformed ones.

The record is a real run of the experiment on a subset (graph seed 1, the 20,480-GPU design: 5 replays on the
44-link plant, the plant and template witnesses, 2 logical controls), so every check sees solver output.
"""

import base64
import copy
import importlib.util
import json
import logging
import math
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import physical_baseline as pb

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u20a", ROOT / "scripts/gate_units/p3u20a.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def subset() -> dict:
    config = copy.deepcopy(gate.PLAN)
    config["seeds"] = [1]
    config["designs"] = config["designs"][:1]
    config["plants"] = config["plants"][:2]
    return config


@pytest.fixture(scope="module")
def honest():
    """A tiny synthetic record: the subset's real output with the fields rnglab.cli adds around it."""
    config = subset()
    started = datetime.now(UTC).replace(microsecond=0)
    t0 = time.perf_counter()
    out = pb.run(config, logging.getLogger("test_p3u20a_gate"))
    commit = "b" * 40
    return {"experiment": gate.NAME, "kind": "physical_baseline", "run": f"{started:%Y%m%dT%H%M%SZ}-{commit[:7]}",
            "seeds": config["seeds"], "git": {"commit": commit, "dirty": False},
            "started_utc": started.isoformat(timespec="seconds"), "elapsed_s": round(time.perf_counter() - t0, 3),
            "config": config, "result": json.loads(json.dumps(out))}


def row(record, group, kind=None, witness=None):
    return next(r for r in record["result"]["lps"] if r["group"] == group
                and (kind is None or (r["kind"], r["index"]) == kind) and (witness is None or r["witness"] == witness))


def test_honest_subset_passes(honest):
    facts = gate.audit(honest, subset())
    assert facts["classes"] == "{'pass': 2, 'proven_overload': 5}"
    assert facts["witnesses"] == "20480/plant/1 7680/7091, 20480/template/1 7680/7630"
    s = honest["result"]["summary"]
    assert s["replay"]["20480"]["verdict"] == "proven_fail" and s["controls"]["20480/plant"]["verdict"] == "pass_sample"


def flip_length(cert):
    lengths = np.frombuffer(zlib.decompress(base64.b64decode(cert["lengths"])), dtype=np.uint32).copy()
    lengths[np.argmax(lengths)] -= 12345
    cert["lengths"] = base64.b64encode(zlib.compress(lengths.tobytes(), 9)).decode()


def bump(values, i=0):
    values[i] += 1


def rotate_class(w, loads):
    """Move the witness to another derangement inside one NIC class: still valid, not the registered one."""
    sigma = np.frombuffer(zlib.decompress(base64.b64decode(w["sigma"])), dtype=np.uint16).astype(np.int64)
    nodes = np.flatnonzero(loads == loads[0])
    a, b = nodes[0], nodes[1]
    sigma[[a, b]] = sigma[[b, a]]
    assert np.all(sigma != np.arange(sigma.size))
    w["sigma"] = base64.b64encode(zlib.compress(sigma.astype(np.uint16).tobytes(), 9)).decode()


LOADS = gate.nic_loads(gate.PLAN["designs"][0])
CNT0 = ("counting", 0)


def shift_start(r, seconds=1, offset="+00:00"):
    started = datetime.fromisoformat(r["started_utc"]).timestamp() + seconds
    r["started_utc"] = datetime.fromtimestamp(started, UTC).isoformat(timespec="seconds").replace("+00:00", offset)


@pytest.mark.parametrize("damage, step, message", [
    # the coordinator's five records that passed 11/11 before the hardening, then others of their kind
    (lambda r: r.__setitem__("seeds", [1, 2]), "config", "seed inventory"),
    (lambda r: r.__setitem__("run", "not-the-run"), "config", "run name"),
    (lambda r: r["git"].__setitem__("commit", "0" * 40), "config", "run name"),
    (lambda r: r["result"]["fabrics"].append(copy.deepcopy(r["result"]["fabrics"][0])), "demands", "one per design"),
    (lambda r: r.__setitem__("elapsed_s", 0), "config", "elapsed"),
    (lambda r: r.pop("seeds"), "config", "seed inventory"),
    (lambda r: r.__setitem__("seeds", []), "config", "seed inventory"),
    (lambda r: shift_start(r), "config", "run name"),
    (lambda r: shift_start(r, 0, "+09:00"), "config", "not UTC"),
    (lambda r: r.__setitem__("started_utc", "yesterday"), "config", "start stamp"),
    (lambda r: r.__setitem__("elapsed_s", math.nan), "config", "elapsed"),
    (lambda r: r.__setitem__("elapsed_s", math.inf), "config", "elapsed"),
    (lambda r: r.__setitem__("elapsed_s", -3.0), "config", "elapsed"),
    (lambda r: r.__setitem__("elapsed_s", "20.0"), "config", "elapsed"),
    (lambda r: r.__setitem__("elapsed_s", 1.0), "budget", "LP process"),  # shorter than an LP inside it
    (lambda r: row(r, "control", witness="plant").__setitem__("u8", {"r_split": 0.1}), "demands", "identity"),
    (lambda r: row(r, "control", witness="plant").__setitem__("index", 0), "demands", "identity"),
    (lambda r: row(r, "replay", CNT0).__setitem__("witness", "plant"), "demands", "identity"),
    (lambda r: row(r, "replay", CNT0).__setitem__("u8", None), "demands", "identity"),
    (lambda r: row(r, "control", witness="template").__setitem__("graph", "plant"), "demands", "identity"),
    (lambda r: row(r, "control", witness="plant").__setitem__("wall_s", math.nan), "bounds", "malformed numbers"),
    (lambda r: row(r, "control", witness="plant").__setitem__("solve_s", -1.0), "bounds", "malformed numbers"),
    (lambda r: row(r, "control", witness="plant").__setitem__("solve_s", 0.0), "bounds", "malformed numbers"),
    (lambda r: row(r, "replay", CNT0).__setitem__("build_s", -0.5), "bounds", "malformed numbers"),
    (lambda r: row(r, "replay", CNT0).__setitem__("r_split", math.inf), "bounds", "malformed numbers"),
    (lambda r: r["result"]["summary"]["replay"].__setitem__("99999", {}), "summary", "groups"),
    (lambda r: r["result"]["summary"]["controls"].__setitem__("20480/spare", {}), "summary", "groups"),
    (lambda r: r["result"]["summary"].__setitem__("extra", 1), "summary", "groups"),
    (lambda r: r["git"].__setitem__("dirty", True), "config", "clean"),
    (lambda r: r["config"].__setitem__("pass_tolerance", 1e-3), "config", "plan"),
    (lambda r: r.__setitem__("kind", "adversarial_audit"), "config", "plan"),
    (lambda r: r["result"]["source"].__setitem__("run", "other"), "source", "source"),
    (lambda r: r["result"]["designs"][0].__setitem__("count_hi", 60), "source", "designs"),
    (lambda r: row(r, "replay", CNT0).__setitem__("traffic_sha", "0" * 12), "demands", "demand hash"),
    (lambda r: row(r, "replay", CNT0)["u8"].__setitem__("r_split", 0.5), "demands", "U8 values"),
    (lambda r: r["result"]["lps"].remove(row(r, "replay", CNT0)), "demands", "once each"),
    (lambda r: r["result"]["lps"].append(copy.deepcopy(row(r, "replay", CNT0))), "demands", "once each"),
    (lambda r: row(r, "replay", CNT0).__setitem__("group", "extra"), "demands", "outside"),
    (lambda r: r["result"]["fabrics"][0]["plant"].__setitem__("links", 3181), "plants", "rebuilt plant"),
    (lambda r: r["result"]["fabrics"][0]["template"].__setitem__("adjacency_sha", "0" * 12), "plants", "rebuilt"),
    (lambda r: r["result"]["fabrics"][0]["plant"].__setitem__("routing_sha", "0" * 12), "plants", "plant routing"),
    (lambda r: r["result"]["fabrics"][0]["logical"].__setitem__("verify_ok", False), "plants", "logical routing"),
    (lambda r: rotate_class(r["result"]["witnesses"][0], LOADS), "witnesses", "registered counting"),
    (lambda r: r["result"]["witnesses"][1].__setitem__("units", 6894), "witnesses", "recomputation"),
    (lambda r: r["result"]["witnesses"][0].__setitem__("den", 7700), "witnesses", "recomputation"),
    (lambda r: r["result"]["witnesses"][0].__setitem__("excess", 0), "witnesses", "recomputation"),
    (lambda r: bump(r["result"]["witnesses"][0]["two_hop"]), "witnesses", "recomputation"),
    (lambda r: bump(r["result"]["witnesses"][1]["direct"], 5), "witnesses", "recomputation"),
    (lambda r: r["result"]["witnesses"][1].__setitem__("class", "no_proof"), "witnesses", "class"),
    (lambda r: r["result"]["witnesses"].pop(), "witnesses", "witness rows"),
    (lambda r: row(r, "replay", CNT0)["certificate"].__setitem__("num", 10**13), "bounds", "recorded bound"),
    (lambda r: flip_length(row(r, "replay", CNT0)["certificate"]), "bounds", "recorded bound"),
    (lambda r: row(r, "replay", CNT0)["certificate"].__setitem__("scale_bits", 16), "bounds", "scale"),
    (lambda r: row(r, "replay", CNT0).update(r_split=0.97, r_feasible=0.97), "bounds", "weak duality"),
    (lambda r: row(r, "replay", CNT0).__setitem__("class", "pass"), "bounds", "class"),
    (lambda r: row(r, "control", witness="plant").__setitem__("class", "proven_overload"), "bounds", "class"),
    (lambda r: row(r, "control", witness="plant").__setitem__("status", "Time limit reached"), "bounds", "class"),
    (lambda r: row(r, "control", witness="plant").__setitem__("r_split", 1.01), "bounds", "class"),
    (lambda r: row(r, "control", witness="plant").__setitem__("verify_ok", False), "bounds", "verification"),
    (lambda r: row(r, "control", witness="plant").__setitem__("routing_sha", "0" * 12), "bounds", "routing"),
    (lambda r: row(r, "control", witness="plant").__setitem__("traffic_sha", "0" * 12), "bounds", "demand"),
    (lambda r: row(r, "replay", CNT0).__setitem__("plant_d", 46), "bounds", "registered plant"),
    (lambda r: row(r, "replay", CNT0).__setitem__("plant_ok", False), "bounds", "plant"),
    (lambda r: [row(r, "replay", CNT0).pop(k) for k in list(row(r, "replay", CNT0))
                if k not in ("group", "gpus", "seed", "graph", "plant_d", "witness", "kind", "index",
                             "traffic_sha", "u8", "class")], "bounds", "stop reason"),
    (lambda r: r["result"]["summary"].__setitem__("inconsistent", True), "classes", "void"),
    (lambda r: row(r, "control", witness="plant").__setitem__("wall_s", 3601.0), "budget", "LP process"),
    (lambda r: row(r, "control", witness="plant").__setitem__("solve_s", 4000.0), "budget", "limit"),
    (lambda r: r["result"]["summary"]["replay"]["20480"]["classes"].__setitem__("pass", 1), "summary", "replay"),
    (lambda r: r["result"]["summary"]["witnesses"]["20480/plant"].__setitem__("excess", [1]), "summary", "witness"),
    (lambda r: r["result"]["summary"]["controls"]["20480/template"].__setitem__("verdict", "fail"), "summary",
     "controls"),
    (lambda r: r["result"]["summary"]["lps"].__setitem__("count", 8), "summary", "LP counts"),
])
def test_damaged_records_fail(honest, damage, step, message):
    record = copy.deepcopy(honest)
    damage(record)
    with pytest.raises(gate.AuditError, match=message) as error:
        gate.audit(record, subset())
    assert error.value.step == step


@pytest.mark.parametrize("damage", [
    lambda r: r["result"].pop("lps"),
    lambda r: r["result"]["witnesses"][0].__setitem__("sigma", "not base64!"),
    lambda r: row(r, "replay", CNT0)["certificate"].__setitem__("lengths", "eJw="),
    lambda r: row(r, "control", witness="plant").__setitem__("r_split", "0.93"),
    lambda r: r["result"]["fabrics"][0].pop("template"),
    lambda r: r.__setitem__("result", []),
])
def test_malformed_records_fail(honest, damage):
    record = copy.deepcopy(honest)
    damage(record)
    with pytest.raises(gate.ERRORS):
        gate.audit(record, subset())


WITHHELD = ("replicates the pre-check", False)


def test_check_reports_rows(honest, monkeypatch):
    """With the subset standing in for the plan: the yaml row fails (it holds the full plan), every content
    step passes, the provenance step fails (the synthetic commit and run directory do not exist), and the
    replication row is withheld with no notes."""
    rows, notes = [], []

    def collect(unit, name, ok, measured, target):
        rows.append((name, ok))

    steps = list(gate.STEPS.values())
    monkeypatch.setattr(gate, "PLAN", honest["config"])
    gate.check(collect, lambda name: honest, notes)
    assert rows[0] == ("registered plan", False)
    assert rows[1:] == [(name, True) for name in steps[:steps.index(gate.STEPS["provenance"])]] + \
        [(gate.STEPS["provenance"], False), WITHHELD]
    assert notes == []

    rows.clear()
    broken = copy.deepcopy(honest)
    row(broken, "replay", CNT0)["certificate"]["num"] += 1
    gate.check(collect, lambda name: broken, notes)
    assert rows[1:] == [(name, True) for name in steps[:steps.index(gate.STEPS["bounds"])]] + \
        [(gate.STEPS["bounds"], False), WITHHELD]

    rows.clear()
    malformed = copy.deepcopy(honest)
    malformed["result"].pop("summary")
    gate.check(collect, lambda name: malformed, notes)
    assert rows[1:] == [("record readable", False), WITHHELD]

    rows.clear()
    gate.check(collect, lambda name: None, notes)
    assert rows[1:] == [("baseline run recorded", False)] and notes == []


def test_replication_needs_every_group(honest):
    ok, measured = gate.replication(honest["result"])
    assert not ok and "replay 20480 {'proven_overload': 5}" in measured and "81920/plant excess []" in measured


@pytest.mark.parametrize("change, step, message", [
    (lambda p: p["plants"][1].__setitem__("budget_d", 48), "plants", "round-up"),
    (lambda p: p["plants"][0].__setitem__("d", 46), "plants", "four-lane cut"),
    (lambda p: p["plants"].pop(0), "plants", "one plant"),
    (lambda p: p["plants"].pop(), "plants", "unregistered template"),
    (lambda p: p["source"].__setitem__("sha256", "0" * 64), "source", "bytes changed"),
    (lambda p: p["designs"][0].__setitem__("c_hi", 19), "source", "passing design"),
    (lambda p: p["lp"].__setitem__("tolerance", 1e-6), "source", "LP options"),
])
def test_plans_off_the_registered_rules_fail(honest, change, step, message):
    """A record whose own config states other cabling or inputs is refused even when plan and config agree."""
    plan = subset()
    change(plan)
    record = copy.deepcopy(honest)
    record["config"] = plan
    with pytest.raises(gate.AuditError, match=message) as error:
        gate.audit(record, plan)
    assert error.value.step == step


def test_unknown_audit_step_still_fails_a_row(honest, monkeypatch):
    rows = []
    monkeypatch.setattr(gate, "PLAN", honest["config"])
    monkeypatch.setattr(gate, "audit", lambda record, plan: gate.need(False, "elsewhere", "odd"))
    gate.check(lambda unit, name, ok, measured, target: rows.append((name, ok)), lambda name: honest, [])
    assert rows[-2:] == [("record readable", False), WITHHELD]


def test_registered_yaml_is_the_plan():
    assert yaml.safe_load((ROOT / "experiments/p3u20-baseline.yaml").read_text()) == gate.PLAN
