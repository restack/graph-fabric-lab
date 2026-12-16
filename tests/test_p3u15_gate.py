"""P3-U15 gate: the audits pass on consistent records and fail on each kind of corruption."""

import copy
import hashlib
import importlib.util
from pathlib import Path

import pytest

from rnglab import transfer_weights as tw
from rnglab.experiments import placement_transfer as pt

T = {"ring": {"oracle": 1.14, "oblivious": 1.95, "agnostic": 4.8, "transfer": 1.50},
     "all_to_all": {"oracle": 1.01, "oblivious": 1.75, "agnostic": 2.6, "transfer": 1.05}}


@pytest.fixture(scope="module")
def gate():
    path = Path(__file__).resolve().parents[1] / "scripts" / "gate_units" / "p3u15.py"
    spec = importlib.util.spec_from_file_location("p3u15_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(*parts) -> str:
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def fluid_record(gate) -> dict:
    plan = copy.deepcopy(gate.PLANS[gate.FLUID])
    cells = [(w, s, src) for w in plan["workloads"] for s, src in zip(plan["seeds"], plan["source_seeds"])]
    builds, evals, statics = [], [], []
    for w, s, src in cells:
        builds.append({"workload": w, "seed": s, "source_seed": src, "theta": 1e-5,
                       "lp": {"status": "Optimal", "solve_s": 30.0, "r": 0.70},
                       "weights_sha256": sha("transfer", w, s), "source_sha256": sha("source", w, s)})
        fluid = {"lp": 0.70, "oracle": 0.7001, "transfer": 1.2, "transfer_side": 1.3, "written": 1.2, "even": 1.5,
                 "agnostic": 4.0, "self": 0.7002}
        evals.append({"workload": w, "seed": s, "source_seed": src, "fluid": fluid,
                      "matrices": {"source_sha256": sha("source", w, s), "target_sha256": sha("target", w, s),
                                   "l1_over_target": 1.0, "jaccard": 0.3},
                      "transfer_weights_sha256": sha("transfer", w, s), "oracle_weights_sha256": sha("oracle", w, s),
                      "checks": {"self": True, "written": True, "delivered": True, "load": True},
                      "coverage": {"pair_share": 0.5, "demand_share": 0.5, "point_share": 0.4, "full_share": 0.4,
                                   "delivered": 1.0}})
        statics.append({"workload": w, "seed": s, "phases": [{"lp_r": 0.70, "lp_status": "Optimal", "lp_s": 40.0,
                                                              "ecmp_r": 1.5, "split_r": {"oracle": 0.7001,
                                                                                         "agnostic": 4.0}}]})
    prediction = pt.fluid_words({(e["workload"], e["seed"]): e for e in evals})
    result = {"stage": "fluid", "agnostic": {str(s): {"status": "Optimal", "lp_s": 170.0} for s in plan["seeds"]},
              "statics": statics, "builds": builds, "evaluations": evals, "fluid_prediction": prediction,
              "static_match": [{"workload": w, "seed": s, "equal": True, "differences": []} for w, s, _ in cells]}
    return {"experiment": plan["experiment"], "kind": plan["kind"], "seeds": plan["seeds"],
            "git": {"commit": "a" * 40, "dirty": False}, "config": plan, "result": result}


def run_record(workload, mode, seed, t, *, weights=None, split=1.0, events=1000):
    return {"fabric": "rng", "workload": workload, "mode": mode, "seed": seed, "weights": weights or mode,
            "phases": [{"lp_r": 0.7}], "forwarding": {"illegal": 0, "untraced": 0, "multipath": 0},
            "completion": {"t_over_nic": t, "unfinished": 0, "split_over_nic": split}, "sim": {"events": events}}


def packets(gate):
    fluid = fluid_record(gate)
    plan = copy.deepcopy(gate.PLANS[gate.PACKETS])
    archive = [run_record(w, m, s, T[w][m]) for w in T for m in pt.CONTROL_MODES for s in plan["seeds"]]
    evals = {(e["workload"], e["seed"]): e for e in fluid["result"]["evaluations"]}
    runs = [run_record(w, "transfer", s, T[w]["transfer"] + 0.01 * s,
                       split=max(1.0, evals[w, s]["fluid"]["transfer"])) for w in T for s in plan["seeds"]]
    replays = []
    for w, m, s in plan["controls"]["replay"]:
        rec = copy.deepcopy(pt._archived(archive, w, m, s)) | {"variant": "base"}
        replays.append({"workload": w, "mode": m, "seed": s, "differences": [], "events": [1000, 1000], "record": rec})
    cells = [pt.paired_cell(runs, archive, w, s, evals[w, s]) for w in T for s in plan["seeds"]]
    words = {w: tw.word([c["rho"] for c in cells if c["workload"] == w], [c["kappa"] for c in cells if c["workload"] == w])
             for w in T}
    result = {k: copy.deepcopy(v) for k, v in fluid["result"].items()} | {
        "stage": "packets", "replays": replays, "controls": "archive", "records": runs, "cells": cells,
        "verdict": {"words": words, "overall": tw.overall(words)}}
    record = {"experiment": plan["experiment"], "kind": plan["kind"], "seeds": plan["seeds"],
              "git": {"commit": "b" * 40, "dirty": False}, "config": plan, "result": result}
    return record, fluid, archive


def test_consistent_fluid_record_passes(gate):
    out = gate.audit_fluid(fluid_record(gate), gate.PLANS[gate.FLUID])
    assert out["cells"] == 6 and out["lps"] == 15
    assert out["prediction"] == "PARTLY"  # bounds 1.2 against oracle 1 and even 1.5


def mutate_build(field, value):
    def apply(rec):
        rec["result"]["builds"][0][field] = value
    return apply


def mutate_eval(path, value):
    def apply(rec):
        target = rec["result"]["evaluations"][0]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return apply


@pytest.mark.parametrize("corrupt", [
    mutate_build("source_seed", 1),                                     # trained on the target placement
    mutate_build("source_seed", 3),                                     # not the registered pairing
    mutate_eval(("matrices", "target_sha256"), sha("source", "ring", 1)),  # matrices equal
    mutate_eval(("matrices", "l1_over_target"), 0.0),
    mutate_eval(("oracle_weights_sha256",), sha("transfer", "ring", 1)),   # transfer weights are the oracle's
    mutate_eval(("transfer_weights_sha256",), sha("other")),
    mutate_eval(("fluid", "self"), 0.71),
    mutate_eval(("fluid", "written"), 1.21),
    mutate_eval(("fluid", "even"), 1.4),                                # not the target's ECMP r
    mutate_eval(("checks", "load"), False),
    mutate_eval(("coverage", "full_share"), 0.6),                       # more fully covered than covered demand
    lambda r: r["result"]["builds"][2]["lp"].update(status="Time limit reached"),
    lambda r: r["result"]["statics"][1]["phases"][0].update(lp_s=4000.0),
    lambda r: r["result"]["agnostic"]["2"].update(status="Infeasible"),
    lambda r: r["result"]["evaluations"].pop(),
    lambda r: r["result"]["fluid_prediction"].update(overall="TRANSFERS"),
    lambda r: r["git"].update(dirty=True),
    lambda r: r["config"]["transfer"].update(theta=0.0),
])
def test_fluid_audit_catches_each_corruption(gate, corrupt):
    record = fluid_record(gate)
    corrupt(record)
    with pytest.raises((ValueError, KeyError)):
        gate.audit_fluid(record, gate.PLANS[gate.FLUID])


def test_fluid_audit_rederives_the_matrices(gate):
    record = fluid_record(gate)
    honest = {(e["workload"], e["seed"]): (e["matrices"]["source_sha256"], e["matrices"]["target_sha256"])
              for e in record["result"]["evaluations"]}
    gate.audit_fluid(record, gate.PLANS[gate.FLUID], rederive=lambda c, w, s, src: honest[w, s])
    with pytest.raises(ValueError, match="re-derived"):
        gate.audit_fluid(record, gate.PLANS[gate.FLUID], rederive=lambda c, w, s, src: (sha("x"), sha("y")))


def test_consistent_packet_record_passes_and_reads_the_rule(gate):
    record, fluid, archive = packets(gate)
    out = gate.audit_packets(record, fluid, archive, gate.PLANS[gate.PACKETS])
    assert out["verdict"]["words"]["all_to_all"]["word"] == "TRANSFERS"
    assert out["verdict"]["words"]["ring"]["word"] == "PARTLY"
    assert out["verdict"]["overall"] == "MIXED (ring PARTLY, all_to_all TRANSFERS)"


@pytest.mark.parametrize("corrupt", [
    lambda rec, arc: pt._archived(arc, "ring", "oracle", 1)["sim"].update(events=999),  # replay differs
    lambda rec, arc: rec["result"]["replays"][1]["record"]["phases"][0].update(lp_r=0.71),
    lambda rec, arc: rec["result"].update(controls="fresh"),
    lambda rec, arc: rec["result"]["static_match"][0].update(equal=False),    # archive used though unmatched
    lambda rec, arc: rec["result"]["records"][0]["forwarding"].update(illegal=1),
    lambda rec, arc: rec["result"]["records"][1]["completion"].update(unfinished=3),
    lambda rec, arc: rec["result"]["records"][2]["completion"].update(split_over_nic=1.5),
    lambda rec, arc: rec["result"]["records"].pop(),
    lambda rec, arc: rec["result"]["cells"][0].update(rho=1.0),
    lambda rec, arc: rec["result"]["verdict"].update(overall="TRANSFERS"),
    lambda rec, arc: rec["result"]["evaluations"][0]["fluid"].update(transfer=1.25),  # differs from the fluid stage
    lambda rec, arc: rec["result"]["replays"].pop(),
])
def test_packet_audit_catches_each_corruption(gate, corrupt):
    record, fluid, archive = packets(gate)
    corrupt(record, archive)
    with pytest.raises((ValueError, KeyError)):
        gate.audit_packets(record, fluid, archive, gate.PLANS[gate.PACKETS])


def test_fresh_controls_replace_the_archive_when_a_replay_differs(gate):
    record, fluid, archive = packets(gate)
    rep = record["result"]["replays"][0]
    rep["record"]["sim"]["events"] = 1001
    rep["differences"] = pt.diff(rep["record"], pt._archived(archive, rep["workload"], rep["mode"], rep["seed"]))
    record["result"]["controls"] = "fresh"
    fresh = [run_record(w, m, s, T[w][m] + 0.02) for m in pt.CONTROL_MODES for w in T for s in (1, 2, 3)]
    record["result"]["records"] += fresh
    evals = {(e["workload"], e["seed"]): e for e in record["result"]["evaluations"]}
    runs = record["result"]["records"]
    record["result"]["cells"] = [pt.paired_cell(runs, fresh, w, s, evals[w, s]) for w in T for s in (1, 2, 3)]
    words = {w: tw.word([c["rho"] for c in record["result"]["cells"] if c["workload"] == w],
                        [c["kappa"] for c in record["result"]["cells"] if c["workload"] == w]) for w in T}
    record["result"]["verdict"] = {"words": words, "overall": tw.overall(words)}
    out = gate.audit_packets(record, fluid, archive, gate.PLANS[gate.PACKETS])
    assert out["replay"].startswith("controls fresh")
    record["result"]["records"].pop()  # one fresh control missing
    with pytest.raises(ValueError):
        gate.audit_packets(record, fluid, archive, gate.PLANS[gate.PACKETS])


def test_check_reports_missing_runs(gate):
    rows = []
    gate.check(lambda *a: rows.append(a), lambda name: None, [])
    assert [r[1] for r in rows][:2] == ["registered config p3u15-fluid", "registered config p3u15-placement-transfer"]
    assert all(r[2] for r in rows[:2]) and rows[-1][1] == "p3u15-fluid run" and not rows[-1][2]
