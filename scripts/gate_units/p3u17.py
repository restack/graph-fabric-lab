"""P3-U17 gates: REPS on the wired Clos of P3-U11, paired with U11's stored records.

The rule was fixed in phase3/notes/u17.md ("실험 전 계획") and decisions.tsv (p3u17, commit c223477)
before any U17 run. Run first (needs third_party/uet-htsim/build.sh):
    uv run --frozen rnglab run experiments/p3u17-clos-reps-20480.yaml
    uv run --frozen rnglab run experiments/p3u17-clos-reps-81920.yaml   # only once the coordinator authorizes it

Per scale a U17 run counts only if its settings are the registered ones (U11's plan with the U17 modes),
it has the planned runs once each (Clos REPS for both workloads and seeds 1-3, plus the Clos even-spray
control reruns), every collective finished, traced and on the routing, a clean tree, the six Clos
stage-1 LPs once each, Optimal and equal to U11's, and the runs pair with the stored U11 records
(CONTROLS): same NIC bound, connections and Clos transport values, a U11 record that passes the P3-U11
checks, and control reruns equal to the U11 Clos records in every field but key, timing and checkpoint.

Both the U17 record and the U11 record it pairs with must also hold together on their own:
  structure   every field the checks and rules read is present, of its type, and finite
  timing      per run 0 < t_nic < T <= simulated time and T/t_nic = T / t_nic; every LP time finite,
              non-negative and within the one-hour budget
  provenance  a clean run of a commit in this repository whose experiments/<experiment>.yaml is the
              record's config; the run name is the start time and that commit; results/<experiment>/<run>/
              holds the same config.yaml and the run.log
  log         run.log names the experiment, its seeds and that commit (not dirty), has one line per stage-1
              LP and per run that matches the record at the logged precision, and the record's elapsed time
  digest      the U11 control and the two archived U17 runs match their pinned canonical JSON
A scale whose records fail any check, or whose input is missing, zero, NaN or of the wrong type, gets
INVALID on both rules and no ratio is computed.

Then per scale, seed s pairs A(s) = T(Clos REPS)/T(Clos even) and B_m(s) = T(RNG m)/T(Clos REPS) for the
RNG modes m of U11. Rule 1 is U11's rule on B: a mean of at most 1.15 is WITHIN, a mode MEETS when both
workloads are; the word is compared with U11's. Rule 2 classes A per workload: FASTER (mean <= 0.95,
every seed < 1), SLOWER (mean >= 1.05, every seed > 1), SIMILAR (mean strictly inside the 5% band),
else MIXED. `judge` applies them as written; its rule rows pass once the rule could be applied.
"""

import fnmatch
import hashlib
import importlib.util
import json
import math
import re
import subprocess
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

import numpy as np
import yaml

UNIT = "P3-U17"
REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "results"
EXPERIMENTS = {20480: "p3u17-clos-reps-20480", 81920: "p3u17-clos-reps-81920"}
# The stored U11 runs U17 pairs with, by directory: a later U11 rerun does not move the pairing.
CONTROLS = {20480: REPO / "results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json",
            81920: REPO / "results/p3u11-packets-81920/20261215T095631Z-62a2b3a/result.json"}
# sha256 of each control's canonical JSON (record_digest): any change to the U11 record, on disk or in
# memory, invalidates the scale.
CONTROL_DIGESTS = {20480: "e983ed419f40eae0771f55f6811f7c149340492df5c9ce7f1ffc191b057bbde0",
                   81920: "fce48fa64c8eecc9f31f43dae9208364a40906bfaca353e301e4d9c5de705f3e"}
# A new U17 measurement has its own run name and may yield different times.
ARCHIVED_DIGESTS = {
    "20261216T124910Z-de95006": "932c69752566a6dab2816d99d68441f2ccc649832723db8bea6004a1c69d6e1d",
    "20261216T140556Z-1d17607": "12d612f8370751a519cd461ac6cf36e570e57419848b58f7cb4fd417b98be7d9",
}
THRESHOLD = 1.15
BAND = 0.05
WORKLOADS = ("ring", "all_to_all")
RNG_MODES = ("oblivious", "oracle")
SEEDS = (1, 2, 3)
CLOS = "fat_tree"
REPS = {"lb": "reps", "paths": 256}  # P3-U5's mode (experiments/p3u5-weighted.yaml), also U4's and U9's
EVEN = {"lb": "oblivious", "paths": 32768}  # U11's Clos mode
# Control reruns of the U11 Clos even spray: (workload, seed). 81920 leaves out all-to-all (40 GB parse).
CONTROL_RUNS = {20480: {("ring", 1), ("all_to_all", 1)}, 81920: {("ring", 1)}}
RUN_KEYS = {"experiment", "workers", "lp_workers", "checkpoint"}
# A control rerun equals the U11 record in every field but these: the job key (it digests the overlay,
# changed since U11), timing and the checkpoint flag.
VOLATILE = ("key", "from_checkpoint", "sim.wall_s", "sim.process_s", "phases.*.lp_s")
TRANSPORT = ("rtt_ps", "bdp_pkt", "queue_bytes")
LP_BUDGET_S = 3600.0
RATIO_TOLERANCE = 1e-12  # T/t_nic is stored as T / t_nic; allow rounding only
MALFORMED = (KeyError, TypeError, ValueError, ZeroDivisionError, AttributeError, IndexError, OverflowError)


@cache
def u11():
    """scripts/gate_units/p3u11.py: its plan, scales, checks and rule are U17's controls."""
    spec = importlib.util.spec_from_file_location("p3u11_for_p3u17", Path(__file__).with_name("p3u11.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def modes(gpus: int) -> dict:
    control = {**EVEN, "fabrics": [CLOS], "seeds": [1]}
    if {w for w, _ in CONTROL_RUNS[gpus]} != set(WORKLOADS):
        control["workloads"] = sorted({w for w, _ in CONTROL_RUNS[gpus]})
    return {"reps": {**REPS, "fabrics": [CLOS]}, "oblivious": control}


def plan(gpus: int) -> dict:
    """The registered settings: U11's for this scale with the U17 modes."""
    p = u11()
    return ({k: v for k, v in p.PLAN.items() if k != "modes"}
            | {"design": p.SCALES[gpus]["design"], "modes": modes(gpus), "experiment": EXPERIMENTS[gpus]})


def expected_jobs(gpus: int) -> set:
    """(fabric, workload, mode, seed) of the planned runs, from the plan and not from the run's config."""
    reps = {(CLOS, w, "reps", s) for w in WORKLOADS for s in SEEDS}
    return reps | {(CLOS, w, "oblivious", s) for w, s in CONTROL_RUNS[gpus]}


def config_diff(record: dict, gpus: int) -> list[str]:
    config, registered = record["config"], plan(gpus)
    keys = sorted((set(config) | set(registered)) - (RUN_KEYS - {"experiment"}))
    out = [k for k in keys
           if json.dumps(config.get(k), sort_keys=True) != json.dumps(registered.get(k), sort_keys=True)]
    if record.get("experiment") != EXPERIMENTS[gpus]:
        out.append("record experiment")
    return out


def foreign_runs(runs: list[dict], gpus: int) -> list[tuple]:
    """Runs whose plane, transport mode or connection count are not this scale's planned ones."""
    p = u11()
    hosts = p.SCALES[gpus]["design"]["gpus"] // 8
    out = []
    for r in runs:
        mode = modes(gpus).get(r["mode"], {})
        want = {"fabric": CLOS, "variant": "base", "switches": p.SCALES[gpus]["switches"][CLOS], "hosts": hosts,
                "lb": mode.get("lb"), "paths": mode.get("paths"), "weights": "even", "connections_per_pair": 1,
                "connections": p.CONNECTIONS.get(r["workload"], 0) * hosts}
        if any(r.get(k) != v for k, v in want.items()):
            out.append((r["fabric"], r["workload"], r["mode"], r["seed"]))
    return out


def _volatile(path: str) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in VOLATILE)


def differing(a, b, path: str = "") -> list[str]:
    """Dotted paths where two records differ, VOLATILE fields left out."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else str(k)
            if _volatile(p):
                continue
            out += differing(a[k], b[k], p) if k in a and k in b else [p]
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [path]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differing(x, y, f"{path}.{i}")]
    return [] if json.dumps(a) == json.dumps(b) else [path]


def _by_job(runs: list[dict]) -> dict:
    return {(r["fabric"], r["workload"], r["mode"], r["seed"]): r for r in runs}


def _static_view(st: dict) -> dict:
    return {"static_key": st["static_key"], "size_scale": st.get("size_scale"), "weights": st.get("weights"),
            "phases": [{k: v for k, v in p.items() if k != "lp_s"} for p in st["phases"]]}


# --- the records on their own: structure, timing, provenance, log, digest --------------------------------


def record_digest(record: dict) -> str:
    """sha256 of a record's canonical JSON (sorted keys, no whitespace)."""
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _integer(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


# Fields the checks and rules read, by section: (path, kind). kind: str, int, num (finite), bool, dict, list.
TOP = (("experiment", str), ("run", str), ("started_utc", str), ("elapsed_s", "num"), ("git", dict),
       ("git.commit", str), ("git.dirty", bool), ("config", dict), ("config.kind", str), ("config.seeds", list),
       ("result", dict), ("result.records", list), ("result.statics", list))
RUN = (("fabric", str), ("workload", str), ("mode", str), ("variant", str), ("seed", int), ("connections", int),
       ("from_checkpoint", bool), ("completion.t_s", "num"), ("completion.t_nic_s", "num"),
       ("completion.t_over_nic", "num"), ("completion.lp_over_nic", "num"), ("completion.ecmp_over_nic", "num"),
       ("completion.split_over_nic", "num"), ("completion.fluid_over_nic", "num"), ("completion.unfinished", int),
       ("forwarding.untraced", int), ("forwarding.illegal", int), ("forwarding.multipath", int),
       ("lp_gap.l1", "num"), ("slowest.sim", "num"), ("imbalance.sim", "num"), ("sim.events", int), ("sim.wall_s", "num"),
       ("sim.simulated_s", "num"), ("sim.rtt_ps", int), ("sim.bdp_pkt", int), ("sim.queue_bytes", int),
       ("phases", list))
STATIC = (("fabric", str), ("workload", str), ("seed", int), ("static_key", str), ("phases", list))
PHASE = (("lp_status", str), ("lp_s", "num"), ("lp_r", "num"), ("ecmp_r", "num"), ("pairs", int))


def _get(record, path: str):
    value = record
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            raise KeyError(path)
        value = value[key]
    return value


def _fields(record, spec, where: str) -> list[str]:
    out = []
    for path, kind in spec:
        try:
            value = _get(record, path)
        except KeyError:
            out.append(f"{where}: {path} missing")
            continue
        ok = {"num": _number, int: _integer, bool: lambda x: isinstance(x, bool)}.get(
            kind, lambda x: isinstance(x, kind))(value)
        if not ok:
            out.append(f"{where}: {path} is {value!r}")
    return out


def structure(record, label: str) -> list[str]:
    """Every field the checks and rules read: present, of its type, numbers finite."""
    if not isinstance(record, dict):
        return [f"{label}: not a record"]
    out = _fields(record, TOP, label)
    if out:
        return out
    for i, r in enumerate(record["result"]["records"]):
        where = f"{label} run {i}"
        if not isinstance(r, dict):
            out.append(f"{where}: not a record")
            continue
        out += _fields(r, RUN, where)
        if isinstance(r.get("phases"), list):
            out += [p for j, ph in enumerate(r["phases"]) for p in
                    (_fields(ph, PHASE, f"{where} phase {j}") if isinstance(ph, dict) else [f"{where} phase {j}: bad"])]
            if not r["phases"]:
                out.append(f"{where}: no phases")
    for i, st in enumerate(record["result"]["statics"]):
        where = f"{label} stage-1 LP {i}"
        if not isinstance(st, dict):
            out.append(f"{where}: not a record")
            continue
        out += _fields(st, STATIC, where)
        if isinstance(st.get("phases"), list):
            out += [p for j, ph in enumerate(st["phases"]) for p in
                    (_fields(ph, PHASE, f"{where} phase {j}") if isinstance(ph, dict) else [f"{where} phase {j}: bad"])]
            if not st["phases"]:
                out.append(f"{where}: no phases")
    return out


def timing(record: dict, label: str) -> list[str]:
    """0 < t_nic < T <= simulated time, T/t_nic = T / t_nic, and finite LP times within budget."""
    out = []
    if not record["elapsed_s"] > 0:
        out.append(f"{label}: elapsed {record['elapsed_s']!r}")
    for r in record["result"]["records"]:
        c, key = r["completion"], (r["fabric"], r["workload"], r["mode"], r["seed"])
        t, nic, ratio = c["t_s"], c["t_nic_s"], c["t_over_nic"]
        if not 0 < nic < t <= r["sim"]["simulated_s"]:
            out.append(f"{label} {key}: t_nic {nic!r}, T {t!r}, simulated {r['sim']['simulated_s']!r}")
        elif not math.isclose(ratio, t / nic, rel_tol=RATIO_TOLERANCE, abs_tol=0):
            out.append(f"{label} {key}: T/t_nic {ratio!r} but T / t_nic = {t / nic!r}")
    phases = [p for st in record["result"]["statics"] for p in st["phases"]]
    phases += [p for r in record["result"]["records"] for p in r["phases"]]
    bad = [p["lp_s"] for p in phases if not 0 <= p["lp_s"] <= LP_BUDGET_S]
    if bad:
        out.append(f"{label}: {len(bad)} LP times outside [0, {LP_BUDGET_S:.0f}] s, e.g. {bad[0]!r}")
    return out


@cache
def _commit_exists(sha: str) -> bool:
    done = subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True)
    return done.returncode == 0


@cache
def _committed_config(sha: str, experiment: str):
    done = subprocess.run(["git", "-C", str(REPO), "show", f"{sha}:experiments/{experiment}.yaml"],
                          capture_output=True, text=True)
    return yaml.safe_load(done.stdout) if done.returncode == 0 else None


def _same(a, b) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def run_dir(record: dict, results: Path = RESULTS) -> Path:
    return Path(results) / record["experiment"] / record["run"]


def provenance(record: dict, label: str, results: Path = RESULTS) -> list[str]:
    """A clean run of a real commit whose committed config is the record's, under its own run name."""
    out = []
    git, experiment, run = record["git"], record["experiment"], record["run"]
    sha = git["commit"]
    if git["dirty"] is not False:
        out.append(f"{label}: dirty code tree")
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or not _commit_exists(sha):
        return out + [f"{label}: commit {sha!r} is not a commit of this repository"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", experiment):
        return out + [f"{label}: experiment name {experiment!r}"]
    for key in ("kind", "seeds"):
        if not _same(record.get(key), record["config"][key]):
            out.append(f"{label}: {key} differs from config")
    committed = _committed_config(sha, experiment)
    if committed is None or not _same(committed, record["config"]):
        out.append(f"{label}: config differs from experiments/{experiment}.yaml at {sha[:7]}")
    try:
        started = datetime.fromisoformat(record["started_utc"]).astimezone(UTC)
        name = f"{started:%Y%m%dT%H%M%SZ}-{sha[:7]}"
    except ValueError:
        name = None
    if run != name:
        return out + [f"{label}: run name {run!r}, expected {name!r} from start time and commit"]
    folder = run_dir(record, results)
    try:
        if not _same(yaml.safe_load((folder / "config.yaml").read_text()), record["config"]):
            out.append(f"{label}: {folder.name}/config.yaml differs from the record's config")
    except (OSError, yaml.YAMLError):
        out.append(f"{label}: no readable config.yaml in results/{experiment}/{run}")
    return out


_MESSAGE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} INFO (.*)$")
_STATIC = re.compile(r"^static (\S+) (\S+) x1 seed (\d+): LP r ([0-9.]+) \((\w+)\), ECMP r ([0-9.]+), "
                     r"split r .*, (\d+) pairs( \(checkpoint\))?$")
_JOB = re.compile(r"^\[\d+/(\d+) \d+ s\] (\S+) (\S+) (\S+) (\S+) seed (\d+)( \(checkpoint\))?: T/t_nic ([0-9.]+) "
                  r"\(lp ([0-9.]+) ecmp ([0-9.]+) split ([0-9.]+) fluid ([0-9.]+)\), LP link gap ([0-9.]+), "
                  r"slowest ([0-9.]+), illegal (\d+) multipath (\d+), (\d+) conns, ([0-9.]+) M events in (\d+) s$")
_DONE = re.compile(r"^done in ([0-9.]+) s$")


def _job_fields(r: dict) -> list[str]:
    c = r["completion"]
    return [r["variant"], r["fabric"], r["workload"], r["mode"], str(r["seed"]),
            " (checkpoint)" if r["from_checkpoint"] else "", f"{c['t_over_nic']:.3f}", f"{c['lp_over_nic']:.2f}",
            f"{c['ecmp_over_nic']:.2f}", f"{c['split_over_nic']:.2f}", f"{c['fluid_over_nic']:.2f}",
            f"{r['lp_gap']['l1']:.3f}", f"{r['slowest']['sim']:.3f}", str(r["forwarding"]["illegal"]),
            str(r["forwarding"]["multipath"]), str(r["connections"]), f"{r['sim']['events'] / 1e6:.1f}",
            f"{r['sim']['wall_s']:.0f}"]


def _static_fields(st: dict) -> list[str]:
    p = st["phases"][0]
    return [f"{p['lp_r']:.4f}", p["lp_status"], f"{p['ecmp_r']:.4f}", str(p["pairs"]),
            " (checkpoint)" if st.get("from_checkpoint") else ""]


def log_check(record: dict, label: str, results: Path = RESULTS) -> list[str]:
    """run.log against the record: header, commit, one line per stage-1 LP and per run, elapsed time."""
    path = run_dir(record, results) / "run.log"
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return [f"{label}: no run.log in results/{record['experiment']}/{record['run']}"]
    messages = [m[1] for m in map(_MESSAGE.match, lines) if m]
    config, out = record["config"], []
    header = [f"experiment {record['experiment']} kind {config['kind']} seeds {config['seeds']}",
              f"git commit {record['git']['commit']}"]
    if messages[:2] != header:
        out.append(f"{label}: run.log header {messages[:2]!r}")
    statics, jobs, done = {}, {}, []
    for msg in messages:
        if m := _STATIC.match(msg):
            statics.setdefault((m[1], m[2], int(m[3])), []).append([m[4], m[5], m[6], m[7], m[8] or ""])
        elif m := _JOB.match(msg):
            jobs.setdefault((m[3], m[4], m[5], int(m[6])), []).append((int(m[1]), [m[i] or "" for i in range(2, 20)]))
        elif m := _DONE.match(msg):
            done.append(m[1])
    want = {(st["fabric"], st["workload"], st["seed"]): _static_fields(st) for st in record["result"]["statics"]}
    if set(statics) != set(want) or any(len(v) != 1 or v[0] != want[k] for k, v in statics.items()):
        out.append(f"{label}: run.log stage-1 lines differ from the record "
                   f"({sorted(k for k in set(statics) | set(want) if statics.get(k, [None])[0] != want.get(k))[:3]})")
    runs = record["result"]["records"]
    want = {(r["fabric"], r["workload"], r["mode"], r["seed"]): _job_fields(r) for r in runs}
    if set(jobs) != set(want) or any(len(v) != 1 or v[0] != (len(runs), want[k]) for k, v in jobs.items()):
        bad = sorted(k for k in set(jobs) | set(want) if jobs.get(k, [(0, None)])[0] != (len(runs), want.get(k)))
        out.append(f"{label}: run.log run lines differ from the record ({bad[:3]})")
    if done != [f"{record['elapsed_s']:.1f}"]:
        out.append(f"{label}: run.log end {done!r}, record elapsed {record['elapsed_s']!r}")
    return out


def integrity(record: dict, gpus: int, control: dict, results: Path = RESULTS) -> list[str]:
    """Problems with either record on its own; empty when both hold together."""
    out = []
    if record_digest(control) != CONTROL_DIGESTS[gpus]:
        out.append(f"U11 record is not the pinned {CONTROLS[gpus].relative_to(REPO)} (digest differs)")
    expected = ARCHIVED_DIGESTS.get(record["run"])
    if expected is not None and record_digest(record) != expected:
        out.append(f"U17 archived run {record['run']} digest differs")
    for rec, label in ((record, "U17"), (control, "U11")):
        problems = provenance(rec, label, results)
        out += timing(rec, label) + problems
        if not problems:
            out += log_check(rec, label, results)
    return out


# --- validity and the rules ---------------------------------------------------------------------------------


def _empty(gpus: int) -> dict:
    """The validity record of a scale whose input could not be read: every check failed."""
    return {
        "config_diff": [], "foreign": [], "expected": len(expected_jobs(gpus)), "runs": 0, "duplicates": 0,
        "missing": [], "unexpected": [], "unfinished": 0, "untraced": 0, "illegal": 0, "multipath": 0,
        "clean": False, "commit": "", "statics": 0, "expected_statics": 6, "static_duplicates": 0,
        "static_missing": [], "static_unexpected": [], "mixed_digests": [], "unmatched": [], "lps": 0,
        "optimal": 0, "nonoptimal": [], "lp_max_s": float("nan"), "lp_over_budget": 0, "static_differs": [], "control_ok": False,
        "control_nonoptimal": [], "unpaired": [], "nic_differs": [], "transport_differs": [], "below_nic": [],
        "controls": 0, "expected_controls": len(CONTROL_RUNS[gpus]), "control_differs": {}, "malformed": [],
        "integrity": [], "run_ok": False, "static_ok": False, "pair_ok": False, "reproduced": False,
        "integrity_ok": False, "ok": False,
    }


def validity(record: dict, gpus: int, control: dict, results: Path = RESULTS) -> dict:
    """The plan's checks of one scale: both records well formed and holding together, settings, planned runs,
    integrity, the stage-1 LPs against U11's, the pairing with the U11 records and the control reruns."""
    out = _empty(gpus)
    try:
        out["malformed"] = structure(record, "U17") + structure(control, "U11")
        if out["malformed"]:
            return out
        out |= _checks(record, gpus, control)
        out["integrity"] = integrity(record, gpus, control, results)
    except MALFORMED as e:
        return _empty(gpus) | {"malformed": [f"{type(e).__name__}: {e}"]}
    out["integrity_ok"] = not out["integrity"]
    out["ok"] = out["run_ok"] and out["static_ok"] and out["pair_ok"] and out["reproduced"] and out["integrity_ok"]
    return out


def _checks(record: dict, gpus: int, control: dict) -> dict:
    result = record["result"]
    runs, statics = result["records"], result["statics"]
    keys = [(r["fabric"], r["workload"], r["mode"], r["seed"]) for r in runs]
    expected = expected_jobs(gpus)
    static_keys = [(st["fabric"], st["workload"], st["seed"]) for st in statics]
    expected_statics = {(f, w, s) for f, w, _, s in expected}
    by_static = {(st["fabric"], st["workload"], st["seed"]): st for st in statics}
    digests: dict = {}
    for st in statics:
        digests.setdefault((st["fabric"], st["workload"]), set()).add(st["static_key"])
    unmatched = [k for r, k in zip(runs, keys) if r["phases"] != by_static.get(k[:2] + k[3:], {}).get("phases")]
    lps = {k: {p["lp_status"] for p in st["phases"]} for k, st in by_static.items()}
    for r in runs:
        lps.setdefault((r["fabric"], r["workload"], r["seed"]), set()).update(p["lp_status"] for p in r["phases"])
    nonoptimal = sorted({w for (_, w, _), status in lps.items() if status != {"Optimal"}})
    lp_s = [p["lp_s"] for st in statics for p in st["phases"]]
    lp_bad = [t for t in lp_s + [p["lp_s"] for r in runs for p in r["phases"]] if not 0 <= t <= LP_BUDGET_S]

    # The U11 controls: their own checks, their Clos LPs, and the pairing fields.
    control_check = u11().validity(control, gpus)
    stored = _by_job(control["result"]["records"])
    stored_statics = {(st["fabric"], st["workload"], st["seed"]): st for st in control["result"]["statics"]}
    static_differs = sorted(k for k, st in by_static.items()
                            if k not in stored_statics or differing(_static_view(st), _static_view(stored_statics[k])))
    unpaired, nic, transport, below_nic = [], [], [], []
    for r in runs:
        w, s = r["workload"], r["seed"]
        partners = {m: stored.get((f, w, m, s)) for f, m in ((CLOS, "oblivious"), ("rng", "oblivious"), ("rng", "oracle"))}
        if any(v is None for v in partners.values()):
            unpaired.append((r["workload"], r["mode"], s))
            continue
        clos = stored[CLOS, w, "oblivious", s]
        if any(p["completion"]["t_nic_s"] != r["completion"]["t_nic_s"] for p in partners.values()):
            nic.append((w, r["mode"], s))
        if any(clos.get(k) != r.get(k) for k in ("connections", "hosts", "switches")) or any(
                clos["sim"][k] != r["sim"][k] for k in TRANSPORT):
            transport.append((w, r["mode"], s))
        if not r["completion"]["t_s"] > r["completion"]["t_nic_s"]:
            below_nic.append((w, r["mode"], s))
    reproduced = {}
    for (f, w, m, s), r in _by_job(runs).items():
        if m == "oblivious" and (f, w, m, s) in stored:
            reproduced[w, s] = differing(r, stored[f, w, m, s])
    out = {
        "config_diff": config_diff(record, gpus), "foreign": foreign_runs(runs, gpus),
        "expected": len(expected), "runs": len(runs), "duplicates": len(keys) - len(set(keys)),
        "missing": sorted(expected - set(keys)), "unexpected": sorted(set(keys) - expected),
        "unfinished": sum(r["completion"]["unfinished"] for r in runs),
        "untraced": sum(r["forwarding"]["untraced"] for r in runs),
        "illegal": sum(r["forwarding"]["illegal"] for r in runs),
        "multipath": sum(r["forwarding"]["multipath"] for r in runs),
        "clean": record["git"]["dirty"] is False, "commit": record["git"]["commit"],
        "statics": len(static_keys), "expected_statics": len(expected_statics),
        "static_duplicates": len(static_keys) - len(set(static_keys)),
        "static_missing": sorted(expected_statics - set(static_keys)),
        "static_unexpected": sorted(set(static_keys) - expected_statics),
        "mixed_digests": sorted(k for k, v in digests.items() if len(v) != 1),
        "unmatched": unmatched, "lps": len(lps), "optimal": sum(v == {"Optimal"} for v in lps.values()),
        "nonoptimal": nonoptimal, "lp_max_s": max(lp_s, default=float("nan")), "lp_over_budget": len(lp_bad),
        "static_differs": static_differs, "control_ok": control_check["ok"],
        "control_nonoptimal": control_check["nonoptimal"], "unpaired": unpaired, "nic_differs": nic,
        "transport_differs": transport, "below_nic": below_nic,
        "controls": len(reproduced), "expected_controls": len(CONTROL_RUNS[gpus]),
        "control_differs": {f"{w} seed {s}": d[:5] for (w, s), d in sorted(reproduced.items()) if d},
    }
    out["run_ok"] = (not out["config_diff"] and not out["foreign"] and out["runs"] == out["expected"]
                     and not out["duplicates"] and not out["missing"] and not out["unexpected"]
                     and out["unfinished"] == 0 and out["untraced"] == 0 and out["illegal"] == 0
                     and out["multipath"] == 0 and out["clean"] and not out["below_nic"])
    out["static_ok"] = (out["statics"] == out["expected_statics"] and not out["static_duplicates"]
                        and not out["static_missing"] and not out["static_unexpected"] and not out["mixed_digests"]
                        and not out["unmatched"] and out["lp_over_budget"] == 0 and not out["static_differs"])
    out["pair_ok"] = (out["control_ok"] and not out["unpaired"] and not out["nic_differs"]
                      and not out["transport_differs"])
    out["reproduced"] = out["controls"] == out["expected_controls"] and not out["control_differs"]
    return out


def reps_effect(ratios: list[float]) -> str:
    """Rule 2 on the per-seed A = T(Clos REPS)/T(Clos even)."""
    mean = float(np.mean(ratios))
    if mean <= 1 - BAND and max(ratios) < 1:
        return "FASTER"
    if mean >= 1 + BAND and min(ratios) > 1:
        return "SLOWER"
    if 1 - BAND < mean < 1 + BAND:
        return "SIMILAR"
    return "MIXED"


def _stat(values: list[float]) -> dict:
    return {"mean": float(np.mean(values)), "min": min(values), "max": max(values)} if values else {}


def _invalid(v: dict) -> dict:
    """Both rules INVALID on a scale that failed its checks; no ratio is computed from its records."""
    out = {"validity": v, "u11": {}, "effect": {}, "cells": {}, "modes": {m: "INVALID" for m in RNG_MODES},
           "changes": {}}
    for w in WORKLOADS:
        out["effect"][w] = {"seeds": [], "a": {}, "recovered": {}, "t_over_nic": {}, "class": "INVALID"}
        for m in RNG_MODES:
            out["cells"][m, w] = {"pairs": [], "cell": "INVALID", "u11": None}
    return out


def judge(record: dict, gpus: int, control: dict, results: Path = RESULTS) -> dict:
    """Both rules on one scale, with U11's verdicts on the same controls beside them."""
    v = validity(record, gpus, control, results)
    if not v["ok"]:
        return _invalid(v)
    before = u11().judge(control, gpus)
    stored, mine = _by_job(control["result"]["records"]), _by_job(record["result"]["records"])
    undecided = set(v["nonoptimal"]) | set(v["control_nonoptimal"])
    out = {"validity": v, "u11": before["modes"], "effect": {}, "cells": {}, "modes": {}, "changes": {}}
    for w in WORKLOADS:
        rows = []
        for s in SEEDS:
            reps, clos = mine[CLOS, w, "reps", s], stored[CLOS, w, "oblivious", s]
            t, even, nic = reps["completion"]["t_s"], clos["completion"]["t_s"], clos["completion"]["t_nic_s"]
            rows.append({"seed": s, "a": t / even, "recovered": (even - t) / (even - nic),
                         "t_over_nic": reps["completion"]["t_over_nic"], "even_over_nic": even / nic})
        a = [r["a"] for r in rows]
        out["effect"][w] = {"seeds": rows, "a": _stat(a), "recovered": _stat([r["recovered"] for r in rows]),
                            "t_over_nic": _stat([r["t_over_nic"] for r in rows]), "class": reps_effect(a)}
    for m in RNG_MODES:
        for w in WORKLOADS:
            pairs = [(s, stored["rng", w, m, s]["completion"]["t_s"] / mine[CLOS, w, "reps", s]["completion"]["t_s"])
                     for s in SEEDS]
            cell = {"pairs": pairs, **_stat([x for _, x in pairs])}
            if w in undecided:
                cell["cell"] = "UNDECIDED"
            else:
                cell["cell"] = "WITHIN" if cell["mean"] <= THRESHOLD else "SLOWER"
                cell["rng_faster"] = cell["mean"] < 1.0
            cell["u11"] = before["cells"][m, w]["cell"]
            out["cells"][m, w] = cell
        words = [out["cells"][m, w]["cell"] for w in WORKLOADS]
        word = "FAILS" if "SLOWER" in words else "UNDECIDED" if "UNDECIDED" in words else "MEETS"
        out["modes"][m] = word
        out["changes"][m] = "UNCHANGED" if word == before["modes"][m] else "CHANGED"
    return out


def spread(values) -> str:
    return f"{np.mean(values):.3f} [{min(values):.3f}, {max(values):.3f}]" if len(values) else "none"


def _judge_latest(gpus, newest_result):
    name = EXPERIMENTS[gpus]
    try:
        control = json.loads(CONTROLS[gpus].read_text())
    except (OSError, ValueError) as error:
        return None, _invalid(_empty(gpus) | {"malformed": [f"U11 result.json: {error}"]})
    # A copied result must not borrow the log and config of an older directory.
    selected = max((RESULTS / name).glob("*/result.json"), default=None)
    if selected is None:
        return None, _invalid(_empty(gpus) | {"malformed": [f"no result.json for {name}"]})
    try:
        record = newest_result(name)
    except (OSError, ValueError) as error:
        return None, _invalid(_empty(gpus) | {"malformed": [f"U17 result.json: {error}"]})
    if not isinstance(record, dict) or record.get("run") != selected.parent.name:
        return None, _invalid(_empty(gpus) | {"integrity": ["U17 run does not match the selected directory"]})
    return record, judge(record, gpus, control, results=RESULTS)


def check(gate, newest_result, notes) -> None:
    for gpus in EXPERIMENTS:
        record, j = _judge_latest(gpus, newest_result)
        v = j["validity"]
        gate(UNIT, f"{gpus} GPUs: record integrity (times, provenance, logs, archived digests)",
             not v["malformed"] and v["integrity_ok"],
             f"malformed {v['malformed'][:3] or 'none'}; problems {v['integrity'][:3] or 'none'}",
             "every field present and finite; 0 < t_nic < T, T/t_nic = T / t_nic, LP times in [0, 3600] s; a clean run "
             "of a real commit with its committed config and run name; run.log matches; archived digests match")
        gate(UNIT, f"{gpus} GPUs: every planned run present, finished, traced and on the routing", v["run_ok"],
             f"settings differing from the plan: {v['config_diff'] or 'none'}; {v['runs']} of {v['expected']} runs "
             f"({v['duplicates']} duplicate, missing {v['missing'] or 'none'}, unplanned {v['unexpected'] or 'none'}, "
             f"other plane or mode {v['foreign'] or 'none'}), {v['unfinished']} unfinished, {v['untraced']} untraced, "
             f"{v['illegal']} illegal, below t_nic {v['below_nic'] or 'none'}; clean tree {v['clean']} at "
             f"{str(v['commit'])[:7]}",
             f"registered settings, {v['expected']} runs once each, 0 unfinished, 0 untraced, 0 illegal, clean code")
        gate(UNIT, f"{gpus} GPUs: Clos stage-1 LPs once each, Optimal, within 1 h and equal to U11's",
             v["static_ok"] and not v["nonoptimal"],
             f"{v['statics']} of {v['expected_statics']} LPs ({v['static_duplicates']} duplicate, missing "
             f"{v['static_missing'] or 'none'}, unplanned {v['static_unexpected'] or 'none'}, mixed input keys "
             f"{v['mixed_digests'] or 'none'}, runs not on their LP {v['unmatched'] or 'none'}); {v['optimal']} of "
             f"{v['lps']} Optimal, longest {v['lp_max_s']:.1f} s, {v['lp_over_budget']} outside [0, 3600] s; differing from U11 {v['static_differs'] or 'none'}",
             "6 LPs, all Optimal, each under 3600 s, equal to the U11 Clos LP records")
        gate(UNIT, f"{gpus} GPUs: runs pair with the stored U11 runs", v["pair_ok"],
             f"U11 run passes the P3-U11 checks {v['control_ok']}; unpaired {v['unpaired'] or 'none'}, NIC bound "
             f"differs {v['nic_differs'] or 'none'}, plane or transport differs {v['transport_differs'] or 'none'}",
             "same t_nic as the three U11 runs, same connections and Clos transport values")
        gate(UNIT, f"{gpus} GPUs: control reruns reproduce the U11 Clos even-spray records", v["reproduced"],
             f"{v['controls']} of {v['expected_controls']} reruns, differing fields {v['control_differs'] or 'none'}",
             "every field equal but key, timing and checkpoint flag")
        for w in WORKLOADS:
            e = j["effect"][w]
            gate(UNIT, f"{gpus} GPUs rule 2, Clos REPS / Clos even on {w}: {e['class']}", e["class"] != "INVALID",
                 f"A {spread([r['a'] for r in e['seeds']])}; T/t_nic REPS {spread([r['t_over_nic'] for r in e['seeds']])} "
                 f"vs even {spread([r['even_over_nic'] for r in e['seeds']])}; Clos loss recovered "
                 f"{spread([r['recovered'] for r in e['seeds']])}",
                 f"pre-registered: FASTER/SLOWER beyond {BAND:.0%} with every seed agreeing, else SIMILAR or MIXED")
        for m in RNG_MODES:
            cells = "; ".join(f"{w} {j['cells'][m, w]['cell']} {spread([x for _, x in j['cells'][m, w]['pairs']])}"
                              f" (U11 {j['cells'][m, w]['u11']})" for w in WORKLOADS)
            gate(UNIT, f"{gpus} GPUs rule 1, RNG {m} / Clos REPS: {j['modes'][m]} "
                       f"({j['changes'].get(m, 'not compared')} from U11 {j['u11'].get(m, 'not read')})",
                 j["modes"][m] != "INVALID",
                 f"paired T ratio mean [min, max]: {cells}", f"pre-registered: mean <= {THRESHOLD} on both workloads")
        if v["ok"]:
            _notes(gpus, record, j, notes)


def _notes(gpus: int, record: dict, j: dict, notes: list) -> None:
    runs = [r for r in record["result"]["records"] if r["mode"] == "reps"]
    for w in WORKLOADS:
        rs = [r for r in runs if r["workload"] == w]
        c = [r["completion"] for r in rs]
        notes.append(f"{UNIT} {gpus} Clos REPS {w}: T {spread([1e3 * x['t_s'] for x in c])} ms, t_nic "
                     f"{1e3 * c[0]['t_nic_s']:.3f} ms, T/t_nic {spread([x['t_over_nic'] for x in c])}; max-min on paths "
                     f"{spread([x['fluid_over_nic'] for x in c])}; LP link gap L1 {spread([r['lp_gap']['l1'] for r in rs])}; "
                     f"link imbalance {spread([r['imbalance']['sim'] for r in rs])}; slowest pair "
                     f"{spread([r['slowest']['sim'] for r in rs])}; {spread([r['sim']['events'] / 1e6 for r in rs])} M events")
        for m in RNG_MODES:
            cell = j["cells"][m, w]
            notes.append(f"{UNIT} {gpus} RNG {m} / Clos REPS {w}: {spread([x for _, x in cell['pairs']])}, "
                         f"per seed {[round(x, 4) for _, x in cell['pairs']]}")
