"""P3-U19 gate unit on a synthetic record: tampering with a stored verdict, a run or the
provenance must flip the matching row."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import reps_calibration as rc
from test_p3u19_reps_calibration import synthetic_runs

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "experiments" / "p3u19-reps-calibration.yaml").read_text())


@pytest.fixture(scope="module")
def gate():
    path = ROOT / "scripts" / "gate_units" / "p3u19.py"
    spec = importlib.util.spec_from_file_location("p3u19_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(runs=None):
    runs = runs or synthetic_runs()
    for r, job in zip(runs, rc.jobs(CONFIG)):
        r.update(job)
    pinned = (rc.hx.HTSIM_DIR / "COMMIT").read_text().strip()
    for r in runs:
        r.setdefault("rtt_ps", 14022719)
        r["key"] = f"k{id(r)}"
    result = {
        "sources": {"ok": True}, "fabric": {"ok": True, "switches": 320, "links": 2048, "hosts": 1024},
        "binaries": {"recorded": {"commit": CONFIG["upstream"]["recorded_commit"], "sha256": "a" * 64, "clean": True},
                     "pinned": {"commit": pinned, "sha256": "b" * 64, "clean": True},
                     "graph": {"commit": pinned, "sha256": "c" * 64, "clean": True}},
        "static": {"ok": False, "nscc_relative": {"_network_rtt": 7.1e-8}},
        "runs": runs,
    }
    result["verdicts"] = json.loads(json.dumps(rc.verdicts(runs, CONFIG), default=rc._json))
    return {"config": CONFIG, "git": {"commit": "0" * 40, "dirty": False}, "result": result}


def by_name(table):
    return {name: (ok, measured) for name, ok, measured, _ in table}


def ordered_runs():
    """synthetic_runs in the registered job order (L0, L1, then L1b and L2 interleaved by seed, D)."""
    runs = synthetic_runs()
    index = {(r["layer"], r["experiment"], r["seed"]): r for r in runs}
    return [index[(j["layer"], j["experiment"], j["seed"])] for j in rc.jobs(CONFIG)]


def test_rows_on_a_consistent_record(gate):
    table = by_name(gate.rows(record(ordered_runs()), CONFIG, recompute_inputs=False))
    assert table["run plan"][0] and table["verdict rule applied"] == (True, "CALIBRATED")
    assert table["L0 reproduces the record (recorded commit)"][0] and table["D determinism"][0]
    assert table["C1 reps tail FCT"][0] and not table["S2 derived constants"][0]
    assert "14022719" in table["S2 derived constants"][1]


def test_tampered_verdict_or_run_is_caught(gate):
    rec = record(ordered_runs())
    rec["result"]["verdicts"]["overall"] = "NOT CALIBRATED"
    assert not by_name(gate.rows(rec, CONFIG, recompute_inputs=False))["verdict rule applied"][0]
    rec = record(ordered_runs())
    rec["result"]["runs"][30]["stats"]["tail_us"] *= 1.5
    assert not by_name(gate.rows(rec, CONFIG, recompute_inputs=False))["verdict rule applied"][0]
    rec = record(ordered_runs())
    rec["result"]["runs"].pop(40)
    assert not by_name(gate.rows(rec, CONFIG, recompute_inputs=False))["run plan"][0]


def test_provenance_and_registration_rows(gate):
    rows = []
    rec = record(ordered_runs())
    gate.check(lambda *a: rows.append(a), lambda name: copy.deepcopy(rec) | {"git": {"commit": "0" * 40, "dirty": True}},
               [])
    assert rows == [(gate.UNIT, "registered design and provenance", False, "missing, changed or from a dirty tree",
                     rows[0][4])]
    assert gate.canonical(CONFIG) == gate.CONFIG_SHA256
