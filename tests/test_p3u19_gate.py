"""P3-U19 gate unit: integrity checks, tampering and the independence of S2 from C1-C4.

Two genuine records are checked: the committed run (read once, never used as a reference to
compare against) and a synthetic record built here from the registered config and the
measurement code's own helpers. The tampering cases edit one field of either record in memory.
The gate must reject each edit through its own consistency checks, without a checkpoint and
without the upstream checkout.
"""

import copy
import hashlib
import importlib.util
import json
import math
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from rnglab import htsim_export as hx
from rnglab.experiments import reps_calibration as rc
from rnglab.experiments.fabric_lp import _fabric

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "experiments" / "p3u19-reps-calibration.yaml").read_text())
RUN = ROOT / "results" / "p3u19-reps-calibration" / "20261216T172615Z-fee828e" / "result.json"
COMMIT = "fee828e7755559b01db53e695e90e1da17338a41"  # the clean tree the registered run used
NSCC = "Initializing static NSCC parameters: _network_rtt={} _alpha=0.0015915{}"


@pytest.fixture(scope="module")
def gate():
    path = ROOT / "scripts" / "gate_units" / "p3u19.py"
    spec = importlib.util.spec_from_file_location("p3u19_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def real():
    return json.loads(RUN.read_text())


def digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def synthetic(graph_rtt: int = 14022719) -> dict:
    """A genuine-looking record built from the config: L0/L1 reproduce the registered table, L1b and
    L2 tails sit near each other, and every provenance field follows the measurement code."""
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    topo, routing = _fabric(CONFIG["fabric"], 0)
    hosts = hx.hosts_per_switch(topo, CONFIG["fabric"]["hosts_per_switch"])
    with tempfile.TemporaryDirectory(prefix="p3u19-test-") as tmp:
        graph_file = Path(tmp) / "graph.txt"
        hx.write_graph(graph_file, topo, routing, hosts)
        graph_sha = hashlib.sha256(graph_file.read_bytes()).hexdigest()
    matrix = CONFIG["upstream"]["files"]["matrix"]["sha256"]
    binaries = {name: {"name": name, "kind": spec["kind"], "path": str(ROOT / spec["path"]),
                       "sha256": digest(f"binary-{name}"), "clean": True, "compiler": "c++ (test)",
                       "commit": CONFIG["upstream"]["recorded_commit"] if spec["commit"] == "recorded" else pinned}
                for name, spec in CONFIG["binaries"].items()}
    base = {"oblivious": 212.0, "bitmap": 201.0, "reps": 206.0, "mixed": 200.0}
    runs = []
    for job in rc.jobs(CONFIG):
        e = rc.experiment(CONFIG, job["experiment"])
        rec, seed, layer = e["recorded"], job["seed"], job["layer"]
        graph = layer in ("L2", "D")
        if layer in ("L0", "L1") or (layer == "L1b" and seed == 13):
            tail, low, label = rec["tail_us"], rec["min_us"], f"{e['key']}-13"
        elif graph:
            s = 1 if layer == "D" else seed
            tail, low, label = base[e["key"]] + 2 * math.cos(1.3 * s + len(e["key"])), 168.0, f"g-{e['key']}-{s}"
        else:
            tail, low, label = base[e["key"]] + 2 * math.sin(1.7 * seed + len(e["key"])), 168.0, f"{e['key']}-{seed}"
        binary = "graph" if graph else "recorded" if layer == "L0" else "pinned"
        if graph:
            args, inputs = rc.graph_args(CONFIG, e, seed), {"graph": graph_sha, "matrix": matrix}
        else:
            args = list(map(str, e["params"])) + ([] if seed is None else ["-seed", str(seed)])
            inputs = {"matrix": matrix}
        run = {**job, "binary": binary, "binary_sha256": binaries[binary]["sha256"], "args": args, "inputs": inputs,
               "key": rc._key({"format": rc.RUN_FORMAT, "binary": binaries[binary]["sha256"], "inputs": inputs,
                               "args": args, "repeat": job["repeat"]}),
               "wall_s": 1.0, "maxrss_kb": 1, "fct_sha256": digest(label), "from_checkpoint": False,
               "stats": {"connections": 1024, "finished": 1024, "tail_us": tail, "min_us": low,
                         "median_us": (tail + low) / 2, "p99_us": tail - 0.5, "spread_ratio": tail / low},
               "ecn": [[37350, 145250]]}
        if graph:
            run |= {"summary": None, "events": 7, "rtt_ps": graph_rtt, "bdp_pkt": 43, "queue_bytes": 178450,
                    "mtu": 4150, "linkspeed_bps": 100000000000, "nscc_static": NSCC.format(graph_rtt, 7)}
        else:
            run |= {"summary": {k: rec.get(k, 0) for k in rc.SUMMARY_KEYS} if label.endswith("-13") or layer != "L1b"
                    else {k: rec.get(k, 0) for k in rc.SUMMARY_KEYS} | {"rtx": seed},
                    "first_line_us": low, "last_line_us": tail, "nscc_static": NSCC.format(14022720, 8)}
        runs.append(run)
    matrix_path = str(Path(CONFIG["upstream"]["files"]["matrix"]["path"]).relative_to("htsim/sim/datacenter"))
    record_rows = [{"name": e["name"], "command": ["./htsim_uec", "-tm", matrix_path] + list(map(str, e["params"])),
                    "tail_us": e["recorded"]["tail_us"], "min_us": e["recorded"]["min_us"], "connections_ok": True,
                    "summary": {k: v for k, v in e["recorded"].items() if k not in ("tail_us", "min_us")}}
                   for e in CONFIG["experiments"]]
    result = {
        "sources": {"ok": True, "problems": [], "pinned_commit": pinned,
                    "recorded_commit": CONFIG["upstream"]["recorded_commit"], "record": record_rows,
                    "sha256": {f"{n}@{label}": s["sha256"] for n, s in CONFIG["upstream"]["files"].items()
                               for label in ("recorded", "pinned")}},
        "binaries": binaries, "fabric": rc.check_fabric(topo, routing, hosts, CONFIG["fabric"]),
        "graph_sha256": graph_sha, "matrix_sha256": matrix, "runs": runs,
    }
    result["static"] = json.loads(json.dumps(rc.static_check(runs, CONFIG), default=rc._json))
    result["verdicts"] = json.loads(json.dumps(rc.verdicts(runs, CONFIG), default=rc._json))
    started = datetime.fromisoformat("2026-12-16T17:26:15+00:00")
    return {"experiment": CONFIG["experiment"], "kind": CONFIG["kind"], "seeds": CONFIG["seeds"], "config": CONFIG,
            "git": {"commit": COMMIT, "dirty": False}, "started_utc": started.isoformat(),
            "run": f"{started:%Y%m%dT%H%M%SZ}-{COMMIT[:7]}", "result": result}


@pytest.fixture(scope="module")
def fake():
    return synthetic()


def table(gate, record, **kw):
    """Rows without the upstream checkout or any checkpoint unless a test asks for them."""
    kw.setdefault("upstream_src", None)
    kw.setdefault("checkpoint", None)
    return {name: (ok, measured) for name, ok, measured, _ in gate.rows(record, CONFIG, **kw)}


def assert_genuine(gate, rows):
    integrity = [n for n in rows if n not in (gate.OUTCOME, "calibration verdict") and not n.startswith(("L0", "L1 ", "D ", "C"))]
    assert all(rows[n][0] for n in integrity), {n: rows[n] for n in integrity if not rows[n][0]}
    assert rows["calibration verdict"] == (True, "CALIBRATED")
    assert all(rows[n][0] for n in rows if n.startswith(("C1", "C2", "C3", "C4")))


# ---------------------------------------------------------------- genuine records


def test_committed_run_is_calibrated_with_s2_failing_on_its_own(gate, real):
    rows = table(gate, real)
    assert_genuine(gate, rows)
    assert rows[gate.OUTCOME][0] is False and "14022719" in rows[gate.OUTCOME][1]
    assert "no upstream checkout" in rows["I1 upstream sources"][1] and "checkpoint replay" not in rows


def test_synthetic_record_passes_without_the_result_file(gate, fake):
    rows = table(gate, fake)
    assert_genuine(gate, rows)
    assert rows[gate.OUTCOME][0] is False


def test_s2_and_calibration_are_independent(gate):
    """With upstream's 14022720 and one NSCC line per family the outcome S2 passes; the verdict
    does not move. With only the 1 ps gap it fails and the verdict still does not move."""
    same = synthetic(graph_rtt=14022720)
    for run in same["result"]["runs"]:
        run["nscc_static"] = NSCC.format(14022720, 8)
    same["result"]["static"] = json.loads(json.dumps(rc.static_check(same["result"]["runs"], CONFIG), default=rc._json))
    rows = table(gate, same)
    assert rows[gate.OUTCOME][0] is True and rows["calibration verdict"] == (True, "CALIBRATED")


@pytest.mark.skipif(not (hx.HTSIM_DIR / "src" / ".git").exists(), reason="needs the upstream checkout")
def test_upstream_checkout_is_used_when_present(gate, real):
    rows = table(gate, real, upstream_src=hx.HTSIM_DIR / "src")
    assert rows["I1 upstream sources"] == (True, "4 files at 2 commits, 10 recorded rows; re-read from git at both commits")
    assert rows["calibration verdict"] == (True, "CALIBRATED")


# ---------------------------------------------------------------- tampering, one field at a time

L2 = 51  # L2 mixed seed 4
UP = 5  # L0 reps-sack1-q500
B = 60  # L1b oblivious seed 6 (pinned htsim_uec)


def _set(path, value):
    def apply(record):
        node = record
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value(node[path[-1]]) if callable(value) else value
    return apply


def _stats(i, **changes):
    def apply(record):
        record["result"]["runs"][i]["stats"].update(changes)
    return apply


def _drop(record):
    record["result"]["runs"].pop(100)


def _duplicate_key(record):
    runs = record["result"]["runs"]
    runs[L2 + 1]["key"] = runs[L2]["key"]


def _consistent_tail(record):
    """A tail scaled together with its spread, so only the recomputed verdict can disagree."""
    s = record["result"]["runs"][L2]["stats"]
    s["tail_us"] *= 1.5
    s["p99_us"] = min(s["p99_us"], s["tail_us"])
    s["spread_ratio"] = s["tail_us"] / s["min_us"]


TAMPER = {
    "static.ok": _set(("result", "static", "ok"), True),
    "static.problems": _set(("result", "static", "problems"), []),
    "inputs.matrix": _set(("result", "runs", L2, "inputs", "matrix"), "f" * 64),
    "inputs.graph": _set(("result", "runs", L2, "inputs", "graph"), "f" * 64),
    "binary_sha256": _set(("result", "runs", L2, "binary_sha256"), "e" * 64),
    "binary label": _set(("result", "runs", L2, "binary"), "pinned"),
    "args": _set(("result", "runs", L2, "args"), lambda a: a[:3] + ["reps"] + a[4:]),
    "seed arg": _set(("result", "runs", B, "args"), lambda a: a[:-1] + ["7"]),
    "key": _set(("result", "runs", L2, "key"), "p3u19-" + "0" * 24),
    "duplicate key": _duplicate_key,
    "rtt_ps": _set(("result", "runs", L2, "rtt_ps"), 14022720),
    "nscc line": _set(("result", "runs", L2, "nscc_static"), lambda s: s + " x=1"),
    "ecn": _set(("result", "runs", B, "ecn"), [[37350, 145251]]),
    "events": _set(("result", "runs", L2, "events"), 0),
    "git.commit zeros": _set(("git", "commit"), "0" * 40),
    "git.commit without config": _set(("git", "commit"), "d0b9e9f59359f3a6338ad061401c17c60e1f9ff5"),
    "git.dirty": _set(("git", "dirty"), True),
    "run name": _set(("run",), "20261216T172615Z-0000000"),
    "started_utc": _set(("started_utc",), "2026-12-16T17:26:16+00:00"),
    "seeds": _set(("seeds",), list(range(1, 20))),
    "connections": _stats(L2, connections=1023, finished=1023),
    "unfinished": _stats(B, finished=1000),
    "below line rate": _stats(B, min_us=100.0, spread_ratio=None),
    "spread": _stats(B, spread_ratio=1.3),
    "median above p99": _stats(B, median_us=1e9),
    "tail beyond end": _stats(B, tail_us=1500.0),
    "fct digest": _set(("result", "runs", B, "fct_sha256"), "not-hex"),
    "consistent tail": _consistent_tail,
    "summary new": _set(("result", "runs", UP, "summary", "new"), 501759),
    "first line": _set(("result", "runs", UP, "first_line_us"), 1.0),
    "from_checkpoint": _set(("result", "runs", B, "from_checkpoint"), "no"),
    "graph digest": _set(("result", "graph_sha256"), "a" * 64),
    "matrix digest": _set(("result", "matrix_sha256"), "a" * 64),
    "binary origin": _set(("result", "binaries", "recorded", "commit"), "65ea315b25725df9791a5b93b61cbd6938cba0a8"),
    "binary digest": _set(("result", "binaries", "graph", "sha256"), "c" * 64),
    "source digest": _set(("result", "sources", "sha256", "record@recorded"), "b" * 64),
    "recorded table": _set(("result", "sources", "record", 6, "tail_us"), 208.24),
    "fabric": _set(("result", "fabric", "ok"), False),
    "verdict": _set(("result", "verdicts", "overall"), "NOT CALIBRATED"),
    "run dropped": _drop,
}


def _fix_spread(record):
    s = record["result"]["runs"][B]["stats"]
    if s["spread_ratio"] is None:
        s["spread_ratio"] = s["tail_us"] / s["min_us"]


@pytest.mark.parametrize("which", ["real", "fake"])
@pytest.mark.parametrize("name", list(TAMPER))
def test_each_tamper_withholds_the_calibration(gate, real, fake, which, name):
    record = copy.deepcopy(real if which == "real" else fake)
    TAMPER[name](record)
    _fix_spread(record)
    rows = table(gate, record)
    failed = [n for n, (ok, _) in rows.items() if not ok and n not in (gate.OUTCOME, "calibration verdict")]
    assert failed, f"{name} was not rejected"
    ok, measured = rows["calibration verdict"]
    assert ok is False and measured.startswith("WITHHELD")
    assert not any(n.startswith(("C1", "C2", "C3", "C4", "L0 ", "L1 ", "D ")) for n in rows)


def test_flipped_s2_summary_still_reads_s2_from_the_raw_runs(gate, real):
    record = copy.deepcopy(real)
    record["result"]["static"]["ok"] = True
    rows = table(gate, record)
    assert rows["S2 summary = raw runs"][0] is False and rows[gate.OUTCOME][0] is False
    assert all(message != "CALIBRATED" for _, message in rows.values())
    passed = sum(ok for ok, _ in rows.values())
    assert passed < len(rows) - 2


# ---------------------------------------------------------------- environments


def test_wrong_run_directory_withholds_the_verdict(gate, real, monkeypatch, tmp_path):
    monkeypatch.setattr(gate, "newest_run_dir", lambda: tmp_path / "incorrect-run-id")
    rows = []
    gate.check(lambda *a: rows.append(a), lambda name: real, [])
    named = {r[1]: (r[2], r[3]) for r in rows}
    assert not named["run directory"][0] and not named[gate.OUTCOME][0]
    ok, measured = named["calibration verdict"]
    assert not ok and measured.startswith("WITHHELD") and "run directory" in measured
    assert all(message != "CALIBRATED" for _, message in named.values())
    assert not any(name.startswith(("C1", "C2", "C3", "C4", "L0 ", "L1 ", "D ")) for name in named)


def test_check_runs_without_checkout_or_checkpoints(gate, real, monkeypatch, tmp_path):
    monkeypatch.setattr(gate, "UPSTREAM_SRC", tmp_path / "absent-src")
    monkeypatch.setattr(gate, "checkpoint_dir", lambda config: tmp_path / "absent-checkpoints")
    rows, notes = [], []
    gate.check(lambda *a: rows.append(a), lambda name: copy.deepcopy(real), notes)
    named = {r[1]: (r[2], r[3]) for r in rows}
    assert named["calibration verdict"] == (True, "CALIBRATED") and named[gate.OUTCOME][0] is False
    assert "checkpoint replay" not in named
    assert any("upstream checkout absent" in n for n in notes) and any("no checkpoints" in n for n in notes)
    assert sum(r[2] for r in rows) == len(rows) - 1


@pytest.mark.skipif(not any((ROOT / CONFIG["checkpoint"]).glob("p3u19-*.json")), reason="needs this machine's checkpoints")
def test_checkpoint_replay_catches_a_consistent_forgery(gate, real):
    """Statistics and stored verdicts edited together pass every offline check; the FCT vectors do not."""
    record = copy.deepcopy(real)
    _consistent_tail(record)
    record["result"]["verdicts"] = json.loads(json.dumps(rc.verdicts(record["result"]["runs"], CONFIG), default=rc._json))
    offline = table(gate, record)
    assert offline["calibration verdict"] == (True, "CALIBRATED")
    replayed = table(gate, record, checkpoint=ROOT / CONFIG["checkpoint"])
    assert replayed["checkpoint replay"][0] is False and replayed["calibration verdict"][1].startswith("WITHHELD")


def test_registered_design_row(gate, real):
    rows = []
    changed = copy.deepcopy(real)
    changed["config"] = {**changed["config"], "seeds": [1]}
    gate.check(lambda *a: rows.append(a), lambda name: changed, [])
    assert rows == [(gate.UNIT, "registered design", False, "missing or changed", rows[0][4])]
    assert gate.canonical(CONFIG) == gate.CONFIG_SHA256


def test_provenance_needs_the_commit_in_history(gate, real):
    assert gate.provenance(real, CONFIG) == []
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    later = copy.deepcopy(real)
    later["git"]["commit"] = head
    assert any("run name" in p for p in gate.provenance(later, CONFIG))
