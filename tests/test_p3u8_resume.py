import importlib.util
import json
import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from rnglab import cli
from rnglab.experiments import lp_checkpoint as cp
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import tier_crossover as tc

ROOT = Path(__file__).resolve().parents[1]
gate_spec = importlib.util.spec_from_file_location("p3u8_gate", ROOT / "scripts/gate_units/p3u8.py")
p3u8 = importlib.util.module_from_spec(gate_spec)
gate_spec.loader.exec_module(p3u8)
SPEC = dict(n=64, d=12, c_lo=4, c_hi=4, count_hi=0, p=12, h=4, seed=1, matrix=0)
OPTIONS = dict(solver="pdlp", threads=1, tolerance=1e-5, time_limit=3600)


def test_restart_from_partial_screen_solves_only_missing_lp(tmp_path, monkeypatch):
    cfg = dict(experiment="test", kind="tier_crossover", seeds=[1], matrices=1, workers=1,
               routing={"spraypoint": {"h": [4]}}, ports=[16], gpus=[256],
               curve={"lo": 256, "hi": 256, "per_octave": 1}, step=0.03, pass_tolerance=1e-4,
               prune_model_above=1.1, lp=OPTIONS, lp_checks=[dict(ports=16, endpoints=256, rng="all_rail", h=[4])])
    config = tmp_path / "test.yaml"
    config.write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(cli, "_git_state", lambda cwd: ("0" * 40, False))
    first = cli.run(config, tmp_path / "first")
    original = json.loads((first / "result.json").read_text())["result"]
    assert len(original["lps"]) == 2 and all(r["status"] == "Optimal" for r in original["lps"])
    # Simulate termination before a complete screen or final result has been persisted.
    (first / "result.json").unlink()
    next((first / "lp").glob("*.json")).unlink()
    rerun = cli.run(config, tmp_path / "second", resume_from=first)
    resumed = json.loads((rerun / "result.json").read_text())["result"]
    assert resumed["checks"] == original["checks"]
    assert sum(r.get("reused_from") == first.name for r in resumed["lps"]) == 1
    assert len(list((rerun / "lp").glob("*.json"))) == 2


@pytest.mark.parametrize("change", [{"status": "Time limit reached"}, {"verify_ok": False}, {"lp_s": 3600.0},
                                    {"r_feasible": float("inf")}, {"seed": 2}])
def test_cache_rejects_unverified_and_mismatched_rows(change):
    row = {**SPEC, "status": "Optimal", "lp_s": 3.0, "r_feasible": 0.98, "verify_ok": True}
    assert cp._reusable(row, SPEC, 3600)
    assert not cp._reusable({**row, **change}, SPEC, 3600)


def test_cache_keys_include_solver_options_and_code(tmp_path, monkeypatch):
    calls = []

    def solve(spec, options, limit):
        calls.append(options)
        return {**spec, "status": "Optimal", "lp_s": 1, "r_feasible": 1.03, "verify_ok": True}

    monkeypatch.setattr(cp, "_execute", solve)
    cp.LPWorker(tmp_path, None)(SPEC, OPTIONS)
    worker = cp.LPWorker(None, tmp_path)
    assert worker(SPEC, OPTIONS)["reused_from"] == tmp_path.name
    worker(SPEC, {**OPTIONS, "tolerance": 1e-6})
    worker({**SPEC, "matrix": 1}, OPTIONS)
    worker.code = "other source"
    worker(SPEC, OPTIONS)
    assert len(calls) == 4


def test_worker_timeout_is_inconclusive_and_stops_serial_screen(tmp_path):
    worker = cp.LPWorker(tmp_path, None)
    with ThreadPoolExecutor(1) as pool:
        jobs = ns.Jobs(pool, {**OPTIONS, "time_limit": 0.001}, logging.getLogger(), job=worker, serial=True)
        cfg = dict(seeds=[1], matrices=1, prune_model_above=1.1, pass_tolerance=1e-4, step=0.03)
        check = tc.check(dict(ports=16, endpoints=256, rng="all_rail", h=[4]), cfg, jobs, logging.getLogger())
        assert len(jobs.records()) == 1
        assert jobs.records()[0]["r_feasible"] is None
    assert check["found"] is None and not check["tried"] and "Time limit reached" in check["error"]
    rows = []
    p3u8._check_rows(lambda *args: rows.append(args), "test", [check], [check])
    assert not rows[0][2] and "inconclusive" in rows[0][3] and "no 1:1 design" not in rows[0][3]


def test_deadline_leaves_time_to_reap_large_worker(monkeypatch):
    def expire(command, **kwargs):
        assert kwargs["timeout"] == 3595
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", expire)
    row = cp._execute(SPEC, OPTIONS, 3600)
    assert row["status"] == "Time limit reached" and row["r_feasible"] is None
    assert row["wall_s"] == row["lp_s"]


@pytest.mark.parametrize(("endpoints", "expected"), [(131072, 4176), (262144, 8184)])
def test_retry_begins_at_first_unfinished_candidate(endpoints, expected):
    cfg = yaml.safe_load((ROOT / f"experiments/p3u8-resume-{endpoints}.yaml").read_text())
    class Stop:
        def run(self, specs):
            assert {r["n"] for r in specs} == {expected}
            raise RuntimeError("stop before solving")

    result = tc.check(cfg["lp_checks"][0], cfg, Stop(), logging.getLogger())
    assert result["error"] == "stop before solving"


def test_gate_prefers_unrounded_lp_timing_and_retains_archived_timeout():
    path = ROOT / "results/p3u8-large/20261209T031946Z-81058d9/result.json"
    record = json.loads(path.read_text())
    assert max(t for _, t, _ in p3u8._lp_lines(record)) == 3652
    record["result"]["lps"] = [{"status": "Optimal", "lp_s": 3599.99, "verify_ok": True}]
    assert p3u8._lp_lines(record) == [("Optimal", 3599.99, True)]


def test_retry_must_replay_every_lp_before_it_can_close_an_interrupted_check():
    cfg = yaml.safe_load((ROOT / "experiments/p3u8-resume-131072.yaml").read_text())
    lps = {}

    class FixtureJobs:
        def run(self, specs):
            return [lps.setdefault(tuple(sorted(spec.items())),
                                   {**spec, "status": "Optimal", "lp_s": 50.0, "verify_ok": True,
                                    "r_feasible": 0.98, "ecmp_r": 12.0, "routing_sha": "fixture"})
                    for spec in specs]

    check = tc.check(cfg["lp_checks"][0], cfg, FixtureJobs(), logging.getLogger())
    assert check["found"]["routing"]["lps"] == 6
    result = {"checks": [check], "lps": list(lps.values())}
    record = {"experiment": cfg["experiment"], "git": {"dirty": False}, "config": cfg, "result": result}
    assert p3u8._retry_checks(record, []) == [check]
    record["git"]["dirty"] = True
    assert not p3u8._retry_checks(record, [])
    record["git"]["dirty"] = False
    result["lps"][-1]["lp_s"] = 3600.0
    assert not p3u8._retry_checks(record, [])
    result["lps"].pop()
    assert not p3u8._retry_checks(record, [])


def test_stopped_and_exhausted_checks_have_distinct_messages():
    template = dict(endpoints=256, ports=16, rng="all_rail", h=[4], clos={"switches": 80}, model={"n": 64},
                    tried=[{"n": 64, "screen_pass": False, "confirmed": None}], found=None)
    stopped = dict(template, error="stopped")
    rows = []
    p3u8._check_rows(lambda *args: rows.append(args), "test", [stopped, template], [stopped, template])
    assert rows[0][2] and "inconclusive" in rows[0][3] and "exhausted in another run" in rows[0][3]
    assert rows[1][2] and "all sampled steps" in rows[1][3]
