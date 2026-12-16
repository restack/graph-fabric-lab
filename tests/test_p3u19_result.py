"""P3-U19 committed run, pinned: the registered verdict, the exact reproduction of upstream's
record, the 1 ps S2 failure and the post-hoc numbers quoted in phase3/notes/u19.md section 2."""

import importlib.util
import json
import math
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import reps_calibration as rc

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results" / "p3u19-reps-calibration" / "20261216T172615Z-fee828e" / "result.json"
CONFIG = yaml.safe_load((ROOT / "experiments" / "p3u19-reps-calibration.yaml").read_text())


@pytest.fixture(scope="module")
def record():
    return json.loads(RUN.read_text())


def test_provenance_and_plan(record):
    assert record["git"] == {"commit": "fee828e7755559b01db53e695e90e1da17338a41", "dirty": False}
    assert record["config"] == CONFIG
    runs = record["result"]["runs"]
    assert [{k: r[k] for k in ("layer", "experiment", "seed", "repeat")} for r in runs] == rc.jobs(CONFIG)
    assert all(rc.valid(r) and not r["from_checkpoint"] for r in runs)
    assert len({r["key"] for r in runs}) == 181


def test_registered_verdicts_recompute(record):
    runs = record["result"]["runs"]
    stored = record["result"]["verdicts"]
    assert json.loads(json.dumps(rc.verdicts(runs, CONFIG), default=rc._json)) == stored
    assert stored["overall"] == "CALIBRATED"
    assert stored["reproduction"]["L0"]["ok"] and stored["reproduction"]["L1"]["ok"]
    assert stored["determinism"] == {"seed13_equals_default": True, "graph_rerun_identical": True}
    pinned = {"oblivious": 0.009819123450448553, "bitmap": 0.0022863195169147144,
              "reps": -0.006696773270941869, "mixed": -0.001056804085504126}
    for key, d in pinned.items():
        c1 = stored["calibration"][key]["c1"]
        assert math.isclose(c1["d"], d, rel_tol=0, abs_tol=1e-12)
        assert c1["word"] == "PASS" and not c1["in_noise"] and -0.03 < c1["ci"][0] < c1["ci"][1] < 0.03


def test_s2_fails_by_one_picosecond(record):
    static = record["result"]["static"]
    assert not static["ok"]
    assert static["problems"] == ["htsim_graph rtt_ps [14022719] != 14022720",
                                  "2 different static NSCC lines across htsim_graph and pinned htsim_uec"]
    assert math.isclose(max(static["nscc_relative"].values()), 8.56e-6, rel_tol=0.01)


def test_recorded_rss_field_is_the_parent_bound(record):
    """2.6: the committed record predates sim_maxrss_kb; its wait4 field reads the Python image."""
    runs = record["result"]["runs"]
    assert all("sim_maxrss_kb" not in r for r in runs)
    assert min(r["maxrss_kb"] for r in runs) > 150_000


def test_posthoc_numbers_in_the_note(record):
    path = ROOT / "scripts" / "p3u19_posthoc.py"
    spec = importlib.util.spec_from_file_location("p3u19_posthoc", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = module.posthoc(record)
    e = out["experiments"]
    assert all(abs(e[k]["p99_diff_us"]) < 0.21 for k in e)
    assert min(e[k]["levene_p"] for k in e) > 0.18 and min(e[k]["ks_p"] for k in e) > 0.17
    assert round(e["reps"]["upstream"]["tail_sd"], 2) == 4.99 and round(e["oblivious"]["graph"]["tail_sd"], 2) == 8.06
    assert out["p_ahead_of_oblivious"]["upstream"]["reps"] == 0.9075
    assert out["p_ahead_of_oblivious"]["graph"]["reps"] == 0.9725
    assert round(out["rtx_vs_tail"]["reps"]["spearman"], 2) == 0.27
