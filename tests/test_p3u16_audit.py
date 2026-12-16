"""P3-U16 gate audit on the stored runs: the clean pilot and full records pass every row, and each
in-memory tampering of a real record is refused by a check that names it, with the verdict withheld.

The check that catches each case must not be the comparison with result.json on disk, nor the
git-ignored checkpoint (absent on another machine), so the rebuilt inputs, the record's own
arithmetic, provenance and run.log carry these tests."""

import copy
import importlib.util
import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u16_gate_audit", ROOT / "scripts/gate_units/p3u16.py")
g = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)
FULL = ROOT / "results/p3u16-weight-precision/20261216T130822Z-baf6367/result.json"
PILOT = ROOT / "results/p3u16-pilot/20261216T125822Z-5cbff88/result.json"
U5 = json.loads(g.U5_STORED.read_text())["result"]
STORED = {"full": json.loads(FULL.read_text()), "pilot": json.loads(PILOT.read_text())}
REGISTERED = {"full": g.REGISTERED, "pilot": g.PILOT}
VERDICT_ROWS = [f"scale-{b} verdict applied (pre-registered)" for b in g.BITS] + \
               [f"U5 W clause at {b} bits (pre-registered)" for b in (16,) + g.BITS]


def rows_for(full, pilot):
    rows = []
    g.check(lambda *a: rows.append(a), {"p3u16-weight-precision": full, "p3u16-pilot": pilot}.get, [])
    return {name: (ok, measured) for _, name, ok, measured, _ in rows}


def meaningful(found: dict) -> dict:
    """Problems outside the disk comparison and the checkpoint."""
    return {k: [x for x in v if "differs from results/" not in x] for k, v in found.items() if k != "checkpoint"}


@pytest.mark.parametrize("which", ["full", "pilot"])
def test_the_stored_record_passes_every_audit(which):
    found = g.audit(STORED[which], REGISTERED[which], U5)
    assert found == {k: [] for k in g.AUDITS}


def test_every_gate_row_passes_on_the_stored_runs():
    rows = rows_for(STORED["full"], STORED["pilot"])
    assert len(rows) == 19 and all(ok for ok, _ in rows.values()), [n for n, (ok, _) in rows.items() if not ok]
    assert rows["scale-6 verdict applied (pre-registered)"][1].startswith("PRESERVED")


def edit(*path, to):
    def apply(record):
        target = record
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = to(target[path[-1]])
    return apply


def both(*edits):
    def apply(record):
        for e in edits:
            e(record)
    return apply


R3 = ("result", "records", 3)  # ring seed 1 scale6
FULL_CASES = {
    # the six cases reported against 2043e79
    "git dirty": (edit("git", "dirty", to=lambda v: True), "provenance", "git.dirty"),
    "lp_s 3601": (edit("result", "statics", 0, "lp_s", to=lambda v: 3601.0), "lp", "outside (0, 3600]"),
    "graph sha256": (edit(*R3, "inputs", "graph_sha256", to=lambda v: "0" * 64), "inputs", "rebuilt graph"),
    "matrix sha256": (edit(*R3, "inputs", "matrix_sha256", to=lambda v: "1" * 64), "inputs", "rebuilt matrix"),
    "phase lp_r": (edit(*R3, "phases", 0, "lp_r", to=lambda v: v * 0.9), "times", "phases differ"),
    "t_nic_s x2": (edit(*R3, "completion", "t_nic_s", to=lambda v: 2 * v), "inputs", "rebuilt NIC bound"),
    "t_over_nic x1.25": (edit(*R3, "completion", "t_over_nic", to=lambda v: 1.25 * v), "times", "t_s / t_nic_s"),
    # more of the same kinds
    "t_s and T x1.25 together": (both(edit(*R3, "completion", "t_over_nic", to=lambda v: 1.25 * v),
                                      edit(*R3, "completion", "t_s", to=lambda v: 1.25 * v)), "log", "T/t_nic"),
    "pair t_nic_s x2": (both(*[edit("result", "records", i, "completion", "t_nic_s", to=lambda v: 2 * v)
                               for i in range(5)]), "inputs", "P3-U5"),
    "T below the NIC bound": (both(edit(*R3, "completion", "t_over_nic", to=lambda v: 0.9),
                                   edit(*R3, "completion", "t_s", to=lambda v: 0.0018281594888)), "times", "below"),
    "NaN t_s": (edit(*R3, "completion", "t_s", to=lambda v: math.nan), "times", "finite"),
    "solver slower than lp_s": (edit("result", "statics", 1, "lp_timing", "solve_s", to=lambda v: 99.0), "lp",
                                "solver time"),
    "static lp_r": (edit("result", "statics", 2, "lp_r", to=lambda v: v - 0.01), "lp", "disagree"),
    "static pairs": (edit("result", "statics", 2, "pairs", to=lambda v: v + 1), "lp", "rebuilt"),
    "r_hat": (edit("result", "statics", 0, "conditions", "scale6", "r_hat", to=lambda v: 0.71), "lp", "split_r"),
    "split_over_nic": (edit(*R3, "completion", "split_over_nic", to=lambda v: 1.07), "times", "split_over_nic"),
    "run hosts": (edit(*R3, "hosts", to=lambda v: 1024), "inputs", "hosts"),
    "events": (edit(*R3, "sim", "events", to=lambda v: v + 10**6), "log", "events"),
    "from_checkpoint": (edit(*R3, "from_checkpoint", to=lambda v: True), "log", "checkpoint"),
    "start time": (edit("started_utc", to=lambda v: "2026-12-16T13:09:22+00:00"), "provenance", "run name"),
    "commit": (edit("git", "commit", to=lambda v: "5cbff882095ae3ff31a124d7966e75a926f98ce1"), "provenance",
               "run name"),
    "unknown commit": (edit("git", "commit", to=lambda v: "f" * 40), "provenance", "not in this repository"),
    "config": (edit("config", "transport", "paths", to=lambda v: 256), "provenance", "config"),
    "elapsed": (edit("elapsed_s", to=lambda v: v / 2), "log", "elapsed"),
    "htsim commit": (edit("result", "htsim_commit", to=lambda v: "0" * 40), "provenance", "pinned"),
}


@pytest.mark.parametrize("name", FULL_CASES)
def test_each_tampering_of_the_full_record_is_refused(name):
    mutate, key, words = FULL_CASES[name]
    record = copy.deepcopy(STORED["full"])
    mutate(record)
    found = meaningful(g.audit(record, g.REGISTERED, U5))
    assert any(words in x for x in found[key]), (name, found)
    rows = rows_for(record, STORED["pilot"])
    assert not any(rows[r][0] for r in VERDICT_ROWS) and all("not applied" in rows[r][1] for r in VERDICT_ROWS)


PILOT_CASES = {
    "git dirty": (edit("git", "dirty", to=lambda v: True), "provenance", "git.dirty"),
    "lp_s 3601": (edit("result", "statics", 0, "lp_s", to=lambda v: 3601.0), "lp", "outside"),
    "graph sha256": (edit("result", "records", 0, "inputs", "graph_sha256", to=lambda v: "0" * 64), "inputs", "graph"),
    "matrix sha256": (edit("result", "records", 0, "inputs", "matrix_sha256", to=lambda v: "0" * 64), "inputs",
                      "matrix"),
    "phase lp_r": (edit("result", "records", 0, "phases", 1, "lp_r", to=lambda v: v * 0.9), "times", "phases"),
    "t_nic_s x2": (edit("result", "records", 0, "completion", "t_nic_s", to=lambda v: 2 * v), "inputs", "NIC bound"),
    "t_over_nic x1.25": (edit("result", "records", 0, "completion", "t_over_nic", to=lambda v: 1.25 * v), "times",
                         "t_s / t_nic_s"),
}


@pytest.mark.parametrize("name", PILOT_CASES)
def test_each_tampering_of_the_pilot_is_refused(name):
    mutate, key, words = PILOT_CASES[name]
    record = copy.deepcopy(STORED["pilot"])
    mutate(record)
    found = meaningful(g.audit(record, g.PILOT, U5))
    assert any(words in x for x in found[key]), (name, found)
    rows = rows_for(STORED["full"], record)
    assert not rows["P pilot fits the memory scope and passes the audit"][0]
    assert all(not rows[r][0] and "not applied" in rows[r][1] for r in VERDICT_ROWS)


def test_missing_pilot_withholds_the_verdict_even_with_valid_full_data():
    rows = rows_for(STORED["full"], None)
    assert not rows["P pilot run"][0]
    assert all(not rows[r][0] and "not applied" in rows[r][1] for r in VERDICT_ROWS)


def test_t_over_nic_tampering_no_longer_turns_the_verdict():
    """The reported case: x1.25 on one scale6 ring run read DEGRADED; the gate now withholds."""
    record = copy.deepcopy(STORED["full"])
    FULL_CASES["t_over_nic x1.25"][0](record)
    cells, overall = g.verdict(g.valid_times(record))
    assert overall[6] == "DEGRADED"  # what the old gate would have reported
    ok, measured = rows_for(record, STORED["pilot"])["scale-6 verdict applied (pre-registered)"]
    assert not ok and measured.startswith("not applied") and "DEGRADED" not in measured


def test_without_a_checkpoint_folder_the_copies_are_not_compared(tmp_path):
    record = copy.deepcopy(STORED["full"])
    record["config"]["checkpoint"] = str(tmp_path / "absent")
    info = {}
    assert g._checkpoint_audit(record, g.REGISTERED, info) == []
    assert "absent here" in info["checkpoint"]


def test_rebuilt_inputs_equal_the_stored_runs():
    for which in ("full", "pilot"):
        for r in STORED[which]["result"]["records"]:
            rb = g._rebuild(STORED[which], r["workload"], r["seed"])
            assert (r["inputs"]["graph_sha256"], r["inputs"]["matrix_sha256"]) == (rb["graph_sha256"], rb["matrix_sha256"])
            assert r["completion"]["t_nic_s"] == rb["t_nic_s"]
