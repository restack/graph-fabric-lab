"""Pin the clean P3-U16 run to the numbers in phase3/notes/u16.md (results sections 2-5), and
rebuild one cell from scratch to show the stored statics and weights files are reproducible."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from rnglab.experiments import weight_precision as ex

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u16", ROOT / "scripts/gate_units/p3u16.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
RUN = ROOT / "results/p3u16-weight-precision/20261216T130822Z-baf6367"
PILOT = ROOT / "results/p3u16-pilot/20261216T125822Z-5cbff88"

# (workload, seed): r_hat of q16, scale7, scale6, slots7, slots6 (notes section 3)
R_HAT = {
    ("ring", 1): (0.7010, 0.7228, 0.7500, 0.7266, 0.7812),
    ("ring", 2): (0.7026, 0.7329, 0.7520, 0.7266, 0.7656),
    ("ring", 3): (0.7173, 0.7478, 0.7835, 0.7500, 0.7656),
    ("all_to_all", 1): (0.6787, 0.7005, 0.7143, 0.6998, 0.7254),
    ("all_to_all", 2): (0.6778, 0.7038, 0.7409, 0.6998, 0.7188),
    ("all_to_all", 3): (0.6808, 0.6994, 0.7178, 0.7020, 0.7299),
}
# (bits, workload): seed 1-3 paired D and the cell label (notes section 5)
D = {
    (7, "ring"): ((1.0151, 0.9987, 1.0059), "PRESERVED"),
    (7, "all_to_all"): ((0.9998, 0.9997, 1.0000), "PRESERVED"),
    (6, "ring"): ((1.0008, 1.0264, 1.0102), "PRESERVED"),
    (6, "all_to_all"): ((0.9998, 0.9997, 1.0001), "PRESERVED"),
}
NOISE = {"ring": (0.0051, -0.0112, 0.0094), "all_to_all": (-0.0001, 0.0003, 0.0000)}


@pytest.fixture(scope="module")
def record():
    return json.loads((RUN / "result.json").read_text())


@pytest.fixture(scope="module")
def u5():
    return json.loads(gate.U5_STORED.read_text())["result"]


def test_the_run_is_the_registered_plan_and_every_run_is_valid(record):
    assert gate.problems(record, gate.REGISTERED) == []
    assert record["git"] == {"commit": "baf6367c5e1a99ed619cad228c81dc5009a1029e", "dirty": False}
    assert len(record["result"]["records"]) == 30
    assert all(not gate.run_issues(r, gate._static_of(record, r)) for r in record["result"]["records"])
    assert {k: v["fires"] for k, v in record["result"]["slot_trigger"].items()} == {"slots7": False, "slots6": True}
    gaps = [r["q_gap"]["l1"] for r in record["result"]["records"]]
    assert (round(min(gaps), 4), round(max(gaps), 4)) == (0.0095, 0.0100)  # notes section 2, G4


def test_statics_match_the_notes(record):
    for st in record["result"]["statics"]:
        assert st["lp_status"] == "Optimal"
        got = tuple(round(st["conditions"][n]["r_hat"], 4) for n in ("q16", "scale7", "scale6", "slots7", "slots6"))
        assert got == R_HAT[st["workload"], st["seed"]]
        assert all(c["matches_rule"] for c in st["conditions"].values())
        assert max(c["r_hat"] for c in st["conditions"].values()) < 0.79


def test_verdict_and_u5_clause_match_the_notes(record, u5):
    t = gate.valid_times(record)
    cells, overall = gate.verdict(t)
    assert overall == {7: "PRESERVED", 6: "PRESERVED"}
    for key, (d, label) in D.items():
        assert tuple(round(x, 4) for x in cells[key]["d"]) == d
        assert cells[key]["label"] == label and cells[key]["flags"] == ""
        assert tuple(round(x, 4) for x in cells[key]["noise"]) == NOISE[key[1]]
    clause = gate.u5_clause(t, u5)
    assert all(clause[b]["holds"] for b in (16, 7, 6))
    assert [round(clause[b]["ring"]["ratio"], 3) for b in (16, 7, 6)] == [0.981, 0.987, 0.993]
    assert [round(clause[b]["all_to_all"]["ratio"], 3) for b in (16, 7, 6)] == [0.916, 0.916, 0.916]


def test_lps_and_16_bit_controls_replay_u5_bit_for_bit(record, u5):
    assert all(c["match"] for c in gate.provenance_lp(record["result"]["statics"], u5))
    c1 = gate.provenance_control(record["result"]["records"], u5)
    assert len(c1) == 6 and all(c["match"] for c in c1)


def test_pilot_equals_the_full_runs_control(record):
    pilot = json.loads((PILOT / "result.json").read_text())
    (p,) = pilot["result"]["records"]
    full = next(r for r in record["result"]["records"]
                if (r["workload"], r["seed"], r["condition"]) == ("all_to_all", 1, "q16"))
    # Same inputs give the same key; separate checkpoint folders mean both were simulated.
    assert p["key"] == full["key"] and not p["from_checkpoint"] and not full["from_checkpoint"]
    assert p["completion"] == full["completion"] and p["sim"]["events"] == full["sim"]["events"]
    assert pilot["result"]["resources"]["cgroup_memory_peak_bytes"] <= gate.MEMORY_MAX


def test_run_log_lines_match_the_record(record):
    lines = [x for x in (RUN / "run.log").read_text().splitlines() if "INFO [" in x]
    assert len(lines) == 30
    for line, r in zip(lines, record["result"]["records"]):
        m = re.search(r"\] (\S+) seed (\d) (\S+): T/t_nic ([0-9.]+) .* off-support (\d+)", line)
        assert (m[1], int(m[2]), m[3]) == (r["workload"], r["seed"], r["condition"])
        assert float(m[4]) == round(r["completion"]["t_over_nic"], 4) and int(m[5]) == 0


def test_one_cell_rebuilds_to_the_stored_statics(record, tmp_path):
    """Solve all-to-all seed 1 again (PDLP, about 15 s) and rewrite its q16 and scale6 files."""
    config = dict(record["config"]) | {"conditions": {n: gate.CONDITIONS[n] for n in ("q16", "scale6")}}
    (tmp_path / "static").mkdir()
    again = ex._static(config, "all_to_all", 1, tmp_path)
    stored = next(st for st in record["result"]["statics"] if (st["workload"], st["seed"]) == ("all_to_all", 1))
    assert again["lp_r"] == stored["lp_r"] and again["full_r"] == stored["full_r"]
    for name in ("q16", "scale6"):
        a, b = again["conditions"][name], stored["conditions"][name]
        assert (a["sha256"], a["table_sha256"], a["r_hat"]) == (b["sha256"], b["table_sha256"], b["r_hat"])
        assert a["support"] == b["support"]
