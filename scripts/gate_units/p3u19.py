"""P3-U19 gates: htsim_graph against uet-htsim's recorded load-balancing validation.

The registered plan is phase3/notes/u19.md section 1; the config's canonical digest pins it.
The gate trusts no summary in result.json. It rebuilds each one from the record's raw per-run
fields, the registered config and git history, and only then reads the outcome:

  integrity   provenance (the commit exists, is an ancestor of HEAD and holds this config;
              the run name matches it), upstream sources (stored digests and recorded table
              against the config; also re-read from git when the upstream checkout exists),
              binaries, the exported fabric and its graph file digest, and for every job the
              binary, command arguments, input digests and checkpoint key the plan implies.
              Every run must also show 1024 connections, finished and physically possible FCT
              statistics, and simulator constants consistent across runs. The stored S2 summary
              must equal S2 recomputed from the raw per-run constants, and the stored verdicts must
              equal the verdicts recomputed from the raw statistics. With checkpoints on this
              machine, each run's statistics and digest are also replayed from its FCT vector.
  outcome     S2 recomputed from the raw constants (a registered outcome, FAIL by 1 ps on the
              real run), the L0 and L1 reproduction, determinism and C1-C4.

Any integrity failure withholds every outcome row except S2: one row reports the calibration
verdict as WITHHELD. An S2 difference alone is an outcome, so it never withholds C1-C4.
Without the upstream checkout or the checkpoints the gate checks what the record and git hold.

    uv run python scripts/gate_units/p3u19.py    # the rows for the newest run
"""

import hashlib
import json
import math
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np
import yaml

from rnglab import htsim_export as hx
from rnglab.experiments import reps_calibration as rc
from rnglab.experiments.fabric_lp import _fabric

UNIT = "P3-U19"
NAME = "p3u19-reps-calibration"
ROOT = Path(__file__).resolve().parents[2]
CONFIG_SHA256 = "2939da104fdaa08712bc9a7bb43b8c7f29917c6c0c184ca301c43ec69ae32e1a"
UPSTREAM_SRC = hx.HTSIM_DIR / "src"
FLOW_BYTES = 2_000_000  # every connection of the registered matrix (sha256 59fed7ae...)
LAYER_BINARY = {"L0": "recorded", "L1": "pinned", "L1b": "pinned", "L2": "graph", "D": "graph"}
HEX40, HEX64 = re.compile("[0-9a-f]{40}"), re.compile("[0-9a-f]{64}")
GRAPH_CONSTANTS = ("rtt_ps", "bdp_pkt", "queue_bytes", "mtu", "linkspeed_bps")
OUTCOME = "S2 derived constants (recomputed)"


def canonical(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- provenance and inputs


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def provenance(record: dict, config: dict, repo: Path = ROOT) -> list[str]:
    """The record names a real commit of this repository that holds the registered config."""
    problems = []
    for key, want in (("experiment", NAME), ("kind", config["kind"]), ("seeds", config["seeds"]),
                      ("config", config)):
        if record.get(key) != want:
            problems.append(f"{key} differs from the registered config")
    git = record.get("git") or {}
    commit = git.get("commit")
    if git.get("dirty") is not False:
        problems.append("run from a dirty code tree")
    if not isinstance(commit, str) or not HEX40.fullmatch(commit):
        return problems + ["commit is not a 40-hex id"]
    if _git(repo, "cat-file", "-e", f"{commit}^{{commit}}").returncode != 0:
        return problems + [f"commit {commit[:12]} is not in this repository"]
    if _git(repo, "merge-base", "--is-ancestor", commit, "HEAD").returncode != 0:
        problems.append(f"commit {commit[:12]} is not an ancestor of HEAD")
    shown = _git(repo, "show", f"{commit}:experiments/{NAME}.yaml")
    if shown.returncode != 0 or yaml.safe_load(shown.stdout) != config:
        problems.append(f"commit {commit[:12]} does not hold the registered config")
    if _git(repo, "cat-file", "-e", f"{commit}:src/rnglab/experiments/{config['kind']}.py").returncode != 0:
        problems.append(f"commit {commit[:12]} has no {config['kind']} module")
    try:
        started = datetime.fromisoformat(record["started_utc"])
        name = f"{started:%Y%m%dT%H%M%SZ}-{commit[:7]}"
    except (KeyError, TypeError, ValueError):
        name = None
    if record.get("run") != name:
        problems.append(f"run name {record.get('run')} does not match its start time and commit")
    return problems


def sources(result: dict, config: dict, upstream_src: Path | None) -> tuple[list[str], str]:
    """I1 offline: the stored digests and recorded table against the config. With the upstream
    checkout, the same files are also re-read from git at both commits."""
    up = config["upstream"]
    stored = result.get("sources") or {}
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    problems = []
    if stored.get("ok") is not True or stored.get("problems") != []:
        problems.append("stored source check is not clean")
    if stored.get("recorded_commit") != up["recorded_commit"] or stored.get("pinned_commit") != pinned:
        problems.append("stored source commits differ")
    want = {f"{name}@{label}": spec["sha256"] for name, spec in up["files"].items()
            for label in ("recorded", "pinned")}
    if stored.get("sha256") != want:
        problems.append("stored source digests differ from the registered ones")
    rows = stored.get("record") or []
    matrix = str(Path(up["files"]["matrix"]["path"]).relative_to("htsim/sim/datacenter"))
    if len(rows) != len(config["experiments"]):
        problems.append(f"{len(rows)} stored recorded rows, {len(config['experiments'])} registered")
    for e, row in zip(config["experiments"], rows):
        got = {"tail_us": row.get("tail_us"), "min_us": row.get("min_us"), **(row.get("summary") or {})}
        if (row.get("name") != e["name"] or row.get("connections_ok") is not True
                or row.get("command") != ["./htsim_uec", "-tm", matrix] + list(map(str, e["params"]))
                or any(got.get(k) != v for k, v in e["recorded"].items())):
            problems.append(f"stored recorded row {e['key']} differs from the registered one")
    mode = "stored record against the registered config (no upstream checkout)"
    if upstream_src is not None and (upstream_src / ".git").exists():
        fresh = rc.check_sources(config)
        mode = "re-read from git at both commits"
        if not fresh["ok"] or fresh["sha256"] != stored.get("sha256") or fresh["record"] != rows:
            problems.append("upstream checkout disagrees with the stored sources")
    return problems, mode


def binaries(result: dict, config: dict) -> list[str]:
    stored = result.get("binaries") or {}
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    problems = []
    if set(stored) != set(config["binaries"]):
        return [f"binaries {sorted(stored)} differ from the registered {sorted(config['binaries'])}"]
    for name, spec in config["binaries"].items():
        b = stored[name]
        commit = config["upstream"]["recorded_commit"] if spec["commit"] == "recorded" else pinned
        if (b.get("name") != name or b.get("kind") != spec["kind"] or b.get("commit") != commit
                or b.get("clean") is not True or not HEX64.fullmatch(str(b.get("sha256")))
                or not str(b.get("path", "")).endswith(spec["path"])):
            problems.append(f"binary {name} differs from its registered origin")
    return problems


def graph_digest(config: dict) -> str:
    """sha256 of the graph file the run exports, rebuilt from rnglab alone."""
    topo, routing = _fabric(config["fabric"], 0)
    hosts = hx.hosts_per_switch(topo, config["fabric"]["hosts_per_switch"])
    with tempfile.TemporaryDirectory(prefix="p3u19-gate-") as tmp:
        path = Path(tmp) / "graph.txt"
        hx.write_graph(path, topo, routing, hosts)
        return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_job(result: dict, config: dict, run: dict, graph_sha: str) -> dict:
    """The binary, arguments, inputs and checkpoint key the registered plan gives this job."""
    exp = rc.experiment(config, run["experiment"])
    name = LAYER_BINARY[run["layer"]]
    matrix = config["upstream"]["files"]["matrix"]["sha256"]
    if name == "graph":
        args = rc.graph_args(config, exp, run["seed"])
        inputs = {"graph": graph_sha, "matrix": matrix}
    else:
        args = list(map(str, exp["params"])) + ([] if run["seed"] is None else ["-seed", str(run["seed"])])
        inputs = {"matrix": matrix}
    binary = (result.get("binaries") or {}).get(name, {}).get("sha256")
    key = rc._key({"format": rc.RUN_FORMAT, "binary": binary, "inputs": inputs, "args": args,
                   "repeat": run["repeat"]})
    return {"binary": name, "binary_sha256": binary, "args": args, "inputs": inputs, "key": key}


# ---------------------------------------------------------------- per-run raw fields


def job_problems(result: dict, config: dict, graph_sha: str) -> list[str]:
    problems = []
    if result.get("graph_sha256") != graph_sha:
        problems.append("stored graph digest differs from the rebuilt graph file")
    if result.get("matrix_sha256") != config["upstream"]["files"]["matrix"]["sha256"]:
        problems.append("stored matrix digest differs from the registered one")
    keys = [r.get("key") for r in result["runs"]]
    if len(set(keys)) != len(keys):
        problems.append("checkpoint keys repeat")
    for i, run in enumerate(result["runs"]):
        want = expected_job(result, config, run, graph_sha)
        bad = [k for k, v in want.items() if run.get(k) != v]
        if bad or not isinstance(run.get("from_checkpoint"), bool):
            problems.append(f"run {i} ({run['layer']} {run['experiment']} {run['seed']}): {', '.join(bad) or 'flags'}")
    return problems


def fct_problems(result: dict, config: dict) -> list[str]:
    """1024 finished connections and statistics a 100 Gb/s link and a 1000 us run allow."""
    n = int(config["connections"])
    floor_us = FLOW_BYTES * 8 / config["static"]["linkspeed_bps"] * 1e6
    end_us = config["graph"]["end_us"]
    problems = []
    for i, run in enumerate(result["runs"]):
        s = run.get("stats") or {}
        values = [s.get(k) for k in ("min_us", "median_us", "p99_us", "tail_us", "spread_ratio")]
        ok = (n == 1024 and s.get("connections") == n and s.get("finished") == n
              and all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)
              and HEX64.fullmatch(str(run.get("fct_sha256"))))
        if ok:
            low, median, p99, tail, spread = values
            ok = (floor_us <= low <= median <= p99 <= tail <= end_us
                  and math.isclose(spread, tail / low, rel_tol=1e-12, abs_tol=0))
        if not ok:
            problems.append(f"run {i} ({run['layer']} {run['experiment']} {run['seed']})")
    return problems


def constant_problems(result: dict, config: dict) -> list[str]:
    """Each simulator family prints one set of constants; upstream's packet summary is whole."""
    problems = []
    graph = [r for r in result["runs"] if r.get("binary") == "graph"]
    upstream = [r for r in result["runs"] if r.get("binary") in ("recorded", "pinned")]
    if len({tuple(r.get(k) for k in GRAPH_CONSTANTS) for r in graph}) != 1:
        problems.append("htsim_graph runs disagree on rtt_ps, bdp_pkt, queue_bytes, mtu or linkspeed")
    for family, runs in (("htsim_graph", graph), ("htsim_uec", upstream)):
        if len({r.get("nscc_static") for r in runs}) != 1 or None in {r.get("nscc_static") for r in runs}:
            problems.append(f"{family} runs disagree on the static NSCC line")
    if {json.dumps(r.get("ecn")) for r in result["runs"]} != {json.dumps([[config["static"]["ecn_low"],
                                                                          config["static"]["ecn_high"]]])}:
        problems.append("a run printed other ECN thresholds")
    for i, run in enumerate(graph):
        if run.get("summary") is not None or not (isinstance(run.get("events"), int) and run["events"] > 0):
            problems.append(f"htsim_graph run {run['layer']} {run['experiment']} {run['seed']}: summary or events")
    for run in upstream:
        summary = run.get("summary") or {}
        new = rc.experiment(config, run["experiment"])["recorded"]["new"]
        s = run.get("stats") or {}
        if (set(summary) != set(rc.SUMMARY_KEYS) or not all(isinstance(v, int) and v >= 0 for v in summary.values())
                or summary.get("new") != new or summary.get("acks", 0) <= 0
                or run.get("first_line_us") != s.get("min_us") or run.get("last_line_us") != s.get("tail_us")):
            problems.append(f"htsim_uec run {run['layer']} {run['experiment']} {run['seed']}: summary or finish lines")
    return problems


def static_summary(result: dict, config: dict) -> tuple[dict, list[str]]:
    """S2 recomputed from the raw per-run constants, and whether the stored summary equals it."""
    fresh = json.loads(json.dumps(rc.static_check(result["runs"], config), default=rc._json))
    return fresh, ([] if result.get("static") == fresh else ["stored S2 summary differs from the raw runs"])


def replay(record: dict, config: dict, checkpoint: Path) -> tuple[int, int, list[str]]:
    """Recompute each run's statistics and digest from its checkpointed FCT vector."""
    checked, missing, problems = 0, 0, []
    for run in record["result"]["runs"]:
        path = checkpoint / f"{run['key']}.json"
        if not path.exists():
            missing += 1
            continue
        saved = json.loads(path.read_text())
        fct = np.array(saved["fct_us"], dtype=float)
        src = np.array(saved["src"], dtype=np.int64)
        stats = rc.fct_stats(fct, int(config["connections"]))
        same = all(stats[k] == run["stats"][k] or (math.isnan(stats[k]) and math.isnan(run["stats"][k]))
                   for k in stats)
        if not same or rc.fct_digest(fct, src) != run["fct_sha256"]:
            problems.append(run["key"])
        checked += 1
    return checked, missing, problems


# ---------------------------------------------------------------- rows


def rows(record: dict, config: dict, *, upstream_src: Path | None = UPSTREAM_SRC, checkpoint: Path | None = None,
         repo: Path = ROOT, run_dir: Path | None = None) -> list[tuple[str, bool, str, str]]:
    """Integrity rows, then S2, then the outcome rows or one WITHHELD row."""
    result = record["result"]
    runs = result["runs"]
    integrity = []

    def check(name, problems, measured, target):
        integrity.append((name, not problems, measured if not problems else "; ".join(problems[:4])
                          + (f" (+{len(problems) - 4} more)" if len(problems) > 4 else ""), target))

    if run_dir is not None and record.get("run") != run_dir.name:
        integrity.append(("run directory", False, f"record names {record.get('run')}, directory {run_dir.name}",
                          "run ID matches the directory containing result.json"))
    want = rc.jobs(config)
    got = [{k: r.get(k) for k in ("layer", "experiment", "seed", "repeat")} for r in runs]
    check("run plan", [] if got == want else ["jobs differ from the registered plan"], f"{len(got)} runs",
          f"{len(want)} registered runs in order")
    if got != want:  # the per-job checks below need the registered jobs
        return integrity + [("calibration verdict", False, "WITHHELD: run plan", "integrity rows pass")]
    check("provenance", provenance(record, config, repo), f"commit {record['git']['commit'][:8]}, run {record['run']}",
          "clean commit in history holding this config; run name matches")
    problems, mode = sources(result, config, upstream_src)
    check("I1 upstream sources", problems, f"4 files at 2 commits, 10 recorded rows; {mode}",
          "registered sha256 and recorded table")
    check("I2 binaries", binaries(result, config),
          ", ".join(f"{k} {v['commit'][:8]} {v['sha256'][:8]}" for k, v in result["binaries"].items()),
          "recorded 26582774, pinned COMMIT, clean checkouts")
    topo, routing = _fabric(config["fabric"], 0)
    fresh = rc.check_fabric(topo, routing, hx.hosts_per_switch(topo, config["fabric"]["hosts_per_switch"]),
                            config["fabric"])
    fabric = result.get("fabric") or {}
    check("S1 fabric", [] if fresh["ok"] and fresh == fabric else ["stored fabric check differs or fails"],
          f"{fresh['switches']} switches, {fresh['links']} links, {fresh['hosts']} hosts",
          "upstream k=16 wiring and ECMP candidates")
    graph_sha = graph_digest(config)
    check("jobs: binary, arguments, inputs, key", job_problems(result, config, graph_sha),
          f"{len(runs)} jobs; graph {graph_sha[:12]}, matrix {result['matrix_sha256'][:12]}",
          "what the plan gives each job; keys recompute")
    check("FCT validity", fct_problems(result, config), f"{len(runs)} runs, 1024/1024 finished",
          "connections 1024, finished, 160 us <= min <= median <= p99 <= tail <= 1000 us, spread = tail/min")
    check("simulator constants", constant_problems(result, config), "one constant set per simulator family",
          "consistent constants, ECN, packet summary and finish lines")
    s2, problems = static_summary(result, config)
    check("S2 summary = raw runs", problems, "stored S2 summary equals the recomputation", "no edited summary")
    verdicts = rc.verdicts(runs, config)
    stored = result.get("verdicts")
    check("verdict rule applied", [] if json.loads(json.dumps(verdicts, default=rc._json)) == stored
          else ["stored verdicts differ from the recomputation"], "stored verdicts match", "stored verdicts = recomputed")
    if checkpoint is not None and checkpoint.is_dir() and any(checkpoint.glob("p3u19-*.json")):
        checked, missing, differ = replay(record, config, checkpoint)
        check("checkpoint replay", [f"{missing} missing", f"{len(differ)} differ"] if missing or differ else [],
              f"{checked} runs replayed", "statistics and digests")

    rtts = sorted({r.get("rtt_ps") for r in runs if r.get("binary") == "graph"}, key=str)
    worst = max(s2["nscc_relative"].values(), default=0.0)
    outcome = [(OUTCOME, s2["ok"], f"htsim_graph rtt_ps {rtts}; largest NSCC constant gap {worst:.1e}",
                "exactly upstream's (rtt_ps 14022720, 43 packets, 178450 B, ECN 37350/145250)")]
    failed = [name for name, ok, _, _ in integrity if not ok]
    if failed:
        return integrity + outcome + [("calibration verdict", False, f"WITHHELD: {', '.join(failed)}",
                                       "integrity rows pass")]
    return integrity + outcome + outcome_rows(verdicts)


def outcome_rows(v: dict) -> list[tuple[str, bool, str, str]]:
    out = []
    for layer, label in (("L0", "recorded commit"), ("L1", "pinned commit")):
        rep = v["reproduction"][layer]
        differs = [k for k, row in rep["rows"].items() if not row["ok"]]
        worst = max((abs(row.get("tail_delta_us", 0)) for row in rep["rows"].values()), default=0)
        out.append((f"{layer} reproduces the record ({label})", rep["ok"],
                    f"{10 - len(differs)}/10 rows exact; differing {differs or 'none'}; largest tail gap {worst:.3f} us",
                    "tail, min, counters as printed"))
    det = v["determinism"]
    out.append(("D determinism", bool(det["seed13_equals_default"]) and det["graph_rerun_identical"],
                f"-seed 13 = default {det['seed13_equals_default']}, htsim_graph rerun {det['graph_rerun_identical']}",
                "identical FCT vectors"))
    for key, row in v["calibration"].items():
        if row["invalid"]:
            out.append((f"C {key}", False, "INVALID", "complete, valid runs"))
            continue
        c1 = row["c1"]
        out.append((f"C1 {key} tail FCT", c1["word"] == "PASS",
                    f"{c1['word']}{' (noise)' if c1['in_noise'] else ''} d {100 * c1['d']:+.2f}% "
                    f"[{100 * c1['ci'][0]:+.2f}, {100 * c1['ci'][1]:+.2f}]; graph {row['graph']['mean']:.2f} us, "
                    f"upstream {row['upstream']['mean']:.2f} us", "|d| <= 3% (NEAR <= 6%)"))
        out.append((f"C2 {key} tail/min", row["c2"]["ok"], f"{row['c2']['diff']:+.4f}", "|diff| <= 0.03"))
        out.append((f"C3 {key} median", row["c3"]["ok"], f"{100 * row['c3']['d']:+.2f}%", "|d| <= 2%"))
        if row["c4"] is not None:
            c4 = row["c4"]
            out.append((f"C4 {key} / oblivious", c4["ok"], f"graph {c4['rho_graph']:.4f}, upstream "
                        f"{c4['rho_upstream']:.4f}", "|diff| <= 0.03"))
    out.append(("calibration verdict", v["overall"] == "CALIBRATED", v["overall"], "registered C1-C4 rule"))
    return out


def checkpoint_dir(config: dict) -> Path:
    return ROOT / config["checkpoint"]


def newest_run_dir() -> Path | None:
    runs = sorted((ROOT / "results" / NAME).glob("*/result.json"))
    return runs[-1].parent if runs else None


def check(gate, newest_result, notes):
    record = newest_result(NAME)
    config = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    registered = canonical(config) == CONFIG_SHA256
    valid = bool(registered and record and record.get("config") == config)
    gate(UNIT, "registered design", valid, "present" if valid else "missing or changed",
         f"{NAME}, config sha256 {CONFIG_SHA256[:12]}")
    if not valid:
        return
    checkpoint = checkpoint_dir(config)
    try:
        table = rows(record, config, upstream_src=UPSTREAM_SRC, checkpoint=checkpoint, run_dir=newest_run_dir())
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as error:
        gate(UNIT, "record", False, f"{type(error).__name__}: {error}", "readable record")
        return
    for name, ok, measured, target in table:
        gate(UNIT, name, ok, measured, target)
    if not (UPSTREAM_SRC / ".git").exists():
        notes.append(f"{UNIT} upstream checkout absent: sources checked against the registered config only.")
    if not (checkpoint.is_dir() and any(checkpoint.glob("p3u19-*.json"))):
        notes.append(f"{UNIT} no checkpoints on this machine: FCT vectors were not replayed.")
    notes.append(f"{UNIT} calibrates htsim_graph on a fat tree against upstream htsim_uec at the same commit. "
                 "It does not test Spraypoint forwarding or any RNG result.")


if __name__ == "__main__":
    path = max((ROOT / "results" / NAME).glob("*/result.json"))
    record = json.loads(path.read_text())
    config = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    print(path)
    for name, ok, measured, target in rows(record, config, checkpoint=ROOT / config["checkpoint"], run_dir=path.parent):
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {measured}  [{target}]")
