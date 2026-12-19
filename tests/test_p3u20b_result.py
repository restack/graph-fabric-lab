"""P3-U20 B registered run: the committed record passes the gate and reproduces at its key points.

Only a few points are rebuilt here; `python scripts/gate_units/p3u20b.py --replay` rebuilds all 1,095.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from rnglab.experiments import physical_screen as ps

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "results" / "p3u20-screen" / "20261219T030918Z-924721e"
COMMIT = "924721ef622f4fe5af3b06062bbbfe667f9595be"


@pytest.fixture(scope="module")
def gate():
    spec = importlib.util.spec_from_file_location("p3u20b_gate", ROOT / "scripts" / "gate_units" / "p3u20b.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def record():
    return json.loads((RUN / "result.json").read_text())


@pytest.fixture(scope="module")
def checked(gate, record):
    gate.provenance(record)
    return gate.audit(record, gate.PLAN)


def test_record_is_the_registered_clean_run(record, gate):
    assert record["git"] == {"commit": COMMIT, "dirty": False}
    assert record["config"] == gate.PLAN
    assert len(record["result"]["points"]) == (123 + 242) * 3


def test_summaries_as_reported(checked):
    s20, s81 = checked["summaries"][20480], checked["summaries"][81920]
    assert s20["first_not_excluded"] == 160 and s20["excluded_above_first"] == [167, 197]
    assert s81["first_not_excluded"] == 294 and s81["excluded_above_first"] == []
    assert s20["mixed_seed_n"] == s81["mixed_seed_n"] == []
    assert s20["n_status"] == {"ineligible": 1, "wiring_failed": 29, "overloaded": 52, "not_excluded": 41}
    assert s81["n_status"] == {"ineligible": 1, "wiring_failed": 0, "overloaded": 133, "not_excluded": 108}


def test_u8_sizes_are_overloaded_on_every_seed(checked):
    rows = {(r["gpus"], r["n"], r["seed"]): r for r in checked["rows"]}
    for gpus, n, d in ((20480, 147, 44), (81920, 291, 92)):
        for seed in (1, 2, 3):
            r = rows[(gpus, n, seed)]
            assert r["d"] == d and r["status"] == "overloaded" and r["R1"] > r["U"]


def test_key_points_replay_with_separate_code_and_with_the_module(gate, checked, record):
    scales = {s["gpus"]: s for s in gate.PLAN["scales"]}
    targets = [(scales[20480], n, 1) for n in (159, 160, 167, 197)] + [(scales[81920], n, 2) for n in (293, 294)]
    assert gate.replay_rows(checked["rows"], targets, gate.PLAN) == len(targets)
    lines = {tuple(int(x) for x in line.split("\t")[3:5]) + (int(line.split("\t")[0]),): line
             for line in record["result"]["points"]}
    for scale, n, seed in targets[:2]:
        assert ps.line(ps.point(scale, n, seed, gate.PLAN)) == lines[(n, seed, scale["gpus"])]


def test_export_identifies_every_point(record):
    rows = ps.tsv(record).splitlines()
    assert rows[0].split("\t") == list(ps.COLUMNS)
    keys = {tuple(r.split("\t")[i] for i in (0, 3, 4)) for r in rows[1:]}
    assert len(keys) == len(rows) - 1 == 1095

@pytest.mark.parametrize("field", ["experiment", "commit", "started_utc", "elapsed_s", "ancestor", "renamed"])
def test_registered_archive_rejects_mismatched_identity(gate, record, field):
    rows = gate.parse(record, gate.PLAN)
    gate.archive(record, rows)
    bad = dict(record)
    if field == "experiment":
        bad[field] = "p3u20-expanded-sample"
    if field == "commit":
        bad["git"] = {"commit": "a"*39 + "?", "dirty": False}
        bad["run"] = record["run"][:-7] + "a"*7
    if field == "ancestor":
        sha = "a07947cf7b916f3beea4ce7055a872a09fa6d5fc"
        bad["git"] = {"commit": sha, "dirty": False}
        bad["run"] = record["run"][:-7] + sha[:7]
    if field == "renamed":
        bad["run"] = "other-" + record["git"]["commit"][:7]
    if field == "started_utc":
        bad[field] = "2026-12-19T09:30:00+00:00"
    if field == "elapsed_s":
        bad[field] = float("nan")
    with pytest.raises(gate.Invalid):
        gate.archive(bad, rows)


def test_log_matches_every_point_including_non_spot_seeds(gate, record):
    rows = gate.parse(record, gate.PLAN)
    row = next(r for r in rows if r["seed"] == 3 and r["status"] == "not_excluded")
    row["r_star_float"] += 1e-3
    with pytest.raises(gate.Invalid, match="run.log"):
        gate.archive(record, rows)
