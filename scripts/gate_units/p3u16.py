"""P3-U16 gates and the registered weight-precision verdict (phase3/notes/u16.md, plan sections 4-7).

Run first (needs third_party/uet-htsim/build.sh), each inside a 14 GiB memory scope:
    uv run --frozen rnglab run experiments/p3u16-pilot.yaml               # one all-to-all control
    uv run --frozen rnglab run experiments/p3u16-weight-precision.yaml    # hours

`problems` checks a result against the registered settings and plan (run set and order,
conditions, files equal to their rule, the slot trigger); `audit` checks that the record is a
clean, committed run whose numbers agree with each other, with inputs rebuilt from the config, with
its run.log and, where present, with the checkpoint copies; `run_issues` applies the invalid-run
rules of plan section 7; `verdict` and `u5_clause` apply section 6 as written to the valid runs, and
only when `problems` and `audit` are both empty. C0 and C1 compare the LPs and the 16-bit control
with the stored P3-U5 run. The verdict rows pass once the rule could be applied; the outcome is in
the measured column.
"""

import hashlib
import json
import math
import re
import subprocess
import tempfile
from datetime import datetime
from functools import cache
from pathlib import Path

import numpy as np
import yaml

UNIT = "P3-U16"
REPO = Path(__file__).resolve().parents[2]
U5_STORED = REPO / "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"
WORKLOADS = ("ring", "all_to_all")
SEEDS = (1, 2, 3)
BITS = (7, 6)
PRESERVED, DEGRADED, NOISE = 1.03, 1.05, 0.03
REACHES, MISSES, TREE_OK = 1.15, 1.30, 1.10  # P3-U5's rule (scripts/gate_units/p3u5.py)
SLOT_TRIGGER = 0.02
Q_GAP = 0.03  # P3-U5's C1 L1 tolerance, reported beside the runs (not an exclusion rule)
MEMORY_MAX = 14 * 2**30
LINK_BPS, MTU = 100e9, 4096  # htsim_graph defaults the configs keep (no -linkspeed or -mtu flag)
REL = 1e-12  # agreement between numbers the run derived from one another
CODE = ["src/rnglab/weight_precision.py", "src/rnglab/experiments/weight_precision.py",
        "src/rnglab/experiments/htsim_weighted.py", "src/rnglab/experiments/htsim_transport.py",
        "src/rnglab/htsim_export.py", "src/rnglab/htsim_collectives.py", "src/rnglab/oversub.py",
        "src/rnglab/attachment.py", "src/rnglab/aifabric.py", "src/rnglab/spraypoint.py",
        "third_party/uet-htsim/overlay", "third_party/uet-htsim/COMMIT"]  # named when a rebuilt input differs
CONDITIONS = {
    "q16": {"interpretation": "exporter", "bits": 16, "packets": True},
    "scale16": {"interpretation": "scale", "bits": 16, "packets": False},
    "scale17": {"interpretation": "scale", "bits": 17, "packets": True},
    "scale7": {"interpretation": "scale", "bits": 7, "packets": True},
    "scale6": {"interpretation": "scale", "bits": 6, "packets": True},
    "slots7": {"interpretation": "slots", "bits": 7, "packets": "conditional"},
    "slots6": {"interpretation": "slots", "bits": 6, "packets": "conditional"},
}
COMMON = {
    "kind": "weight_precision",
    "sim": {"end_us": 100000},
    "lp": {"solver": "pdlp", "tolerance": 1.0e-5, "threads": 1, "time_limit": 3600},
    "design": {"gpus": 4096, "ports": 64, "placement": "rail", "tors": 232, "p": 46, "h": 4},
    "workloads": {"ring": {"kind": "ring", "size": 100.0e6},
                  "all_to_all": {"kind": "all_to_all", "servers_per_group": 8, "size": 16.0e6}},
    "transport": {"lb": "oblivious", "paths": 32768},
}
REGISTERED = COMMON | {"experiment": "p3u16-weight-precision", "seeds": list(SEEDS), "conditions": CONDITIONS}
PILOT = COMMON | {"experiment": "p3u16-pilot", "seeds": [1], "conditions": {"q16": CONDITIONS["q16"]},
                  "jobs": [{"workload": "all_to_all", "seed": 1}]}
FREE_KEYS = ("checkpoint", "tmpdir")  # where files go; no number depends on them
AUDITS = {"provenance": "A1 clean committed run, its identity and config",
          "lp": "A2 LP limits and LP inputs rebuilt from the config",
          "inputs": "A3 packet inputs rebuilt; paired runs share graph, demand and NIC bound",
          "times": "A4 finite positive times; T/t_nic and references agree with their parts",
          "log": "A5 run.log agrees with the record",
          "checkpoint": "A6 checkpoint copies agree where present"}


def check(gate, newest_result, notes) -> None:
    u5 = json.loads(U5_STORED.read_text())["result"]
    pilot = newest_result("p3u16-pilot")
    pilot_ok = False
    if pilot is None:
        gate(UNIT, "P pilot run", False, "no result.json", "run experiments/p3u16-pilot.yaml")
    else:
        bad = problems(pilot, PILOT) + [f"{k}: {x}" for k, v in audit(pilot, PILOT, u5).items() for x in v]
        peak = pilot["result"]["resources"]["cgroup_memory_peak_bytes"]
        runs = pilot["result"]["records"]
        issues = [i for r in runs for i in run_issues(r, _static_of(pilot, r))]
        pilot_ok = not bad and not issues and type(peak) is int and 0 < peak <= MEMORY_MAX and len(runs) == 1
        t = runs[0]["completion"]["t_over_nic"] if runs else float("nan")
        gate(UNIT, "P pilot fits the memory scope and passes the audit", pilot_ok,
             (f"peak {peak / 2**30:.2f} GiB, run {runs[0]['sim']['wall_s'] if runs else 0:.0f} s, T/t_nic {t:.4f} "
              f"(P3-U5 {_u5_t(u5, 'all_to_all', 1):.4f}); " if isinstance(peak, int) else "no peak; ")
             + f"{len(bad) + len(issues)} problems" + (f", e.g. {(bad + issues)[0]}" if bad or issues else ""),
             f"<= {MEMORY_MAX / 2**30:.0f} GiB, registered pilot, clean audited run")

    record = newest_result("p3u16-weight-precision")
    if record is None:
        gate(UNIT, "p3u16-weight-precision run", False, "no result.json", "run experiments/p3u16-weight-precision.yaml")
        return
    result = record["result"]
    bad = problems(record, REGISTERED)
    gate(UNIT, "G0 registered settings, run set and order", not bad,
         f"{len(bad)} problems" + (f", e.g. {bad[0]}" if bad else ""), "config, 6 statics, planned runs in order")
    info: dict = {}
    found = audit(record, REGISTERED, u5, info)
    for key, name in AUDITS.items():
        gate(UNIT, name, not found[key], f"{len(found[key])} problems" + (f", e.g. {found[key][0]}" if found[key] else
                                                                           info.get(key, "")), "0")
    statics = result["statics"]
    limit = REGISTERED["lp"]["time_limit"]
    optimal = sum(st["lp_status"] == "Optimal" and _positive(st["lp_s"]) and st["lp_s"] <= limit for st in statics)
    gate(UNIT, "G1 every LP optimal within its limit", optimal == len(statics) == 6,
         f"{optimal}/{len(statics)} Optimal within {limit} s, longest {max(st['lp_s'] for st in statics):.0f} s",
         f"6/6, 0 < lp_s <= {limit} s")
    c0 = provenance_lp(statics, u5)
    gate(UNIT, "C0 LP r and full split r equal P3-U5's", all(c["match"] for c in c0),
         f"{sum(c['match'] for c in c0)}/{len(c0)} bit for bit; largest |diff| "
         f"{max(max(abs(c['lp_diff']), abs(c['full_diff'])) for c in c0):.1e}", "6/6 equal (else: recomputed)")
    c1 = provenance_control(result["records"], u5)
    gate(UNIT, "C1 16-bit control replays P3-U5's oracle runs", bool(c1) and all(c["match"] for c in c1),
         f"{sum(c['match'] for c in c1)}/{len(c1)} equal T and events; largest |T diff| "
         f"{max((abs(c['t_diff']) for c in c1), default=float('nan')):.2e}", "6/6 equal (else: recomputed)")
    files = [(st["workload"], st["seed"], n) for st in statics for n, c in st["conditions"].items() if not c["matches_rule"]]
    same = all(st["conditions"]["q16"]["table_sha256"] == st["conditions"]["scale16"]["table_sha256"] for st in statics)
    gate(UNIT, "G2 every weights file equals its rule; q16 = scale16", not files and same,
         f"{len(files)} files off their rule, q16 = scale16 {same}", "0, True")
    issues = {(r["workload"], r["seed"], r["condition"]): run_issues(r, _static_of(record, r)) for r in result["records"]}
    invalid = {k: v for k, v in issues.items() if v}
    gate(UNIT, "G3 every run valid (illegal, off-support, untraced, unfinished, weights)", not invalid,
         f"{len(issues)} runs, {len(invalid)} invalid" + (f", e.g. {next(iter(invalid.items()))}" if invalid else ""),
         "0 invalid")
    gaps = [r["q_gap"]["l1"] for r in result["records"]]
    gate(UNIT, "G4 realized loads follow the replayed split", bool(gaps) and max(gaps) <= Q_GAP,
         f"q_gap L1 {min(gaps, default=0):.4f}-{max(gaps, default=0):.4f}", f"<= {Q_GAP} (reported, not an exclusion)")
    blocking = bad + [x for v in found.values() for x in v] + [f"LP {st['workload']} {st['seed']} not optimal within "
                                                              f"{limit} s" for st in statics
                                                              if not (st["lp_status"] == "Optimal" and _positive(st["lp_s"])
                                                                      and st["lp_s"] <= limit)]
    blocking += [f"files off their rule: {files}"] * bool(files) + ["q16 table != scale16 table"] * (not same)
    if not pilot_ok:
        blocking.append("pilot missing" if pilot is None else "pilot failed the P gate")
    if blocking:
        for name in [f"scale-{b} verdict applied (pre-registered)" for b in BITS] + \
                    [f"U5 W clause at {b} bits (pre-registered)" for b in (16,) + BITS]:
            gate(UNIT, name, False, f"not applied: {len(blocking)} integrity problems, e.g. {blocking[0]}",
                 "a valid pilot (P) and a full record that passes G0, G1, G2 and A1-A6")
        notes.append(f"P3-U16 verdict withheld: {len(blocking)} integrity problems")
        return
    t = valid_times(record)
    cells, overall = verdict(t)
    for b in BITS:
        gate(UNIT, f"scale-{b} verdict applied (pre-registered)", overall[b] != "INCOMPLETE",
             f"{overall[b]}: " + "; ".join(f"{w} {cells[b, w]['label']}{cells[b, w]['flags']} D {_mmm(cells[b, w]['d'])}"
                                           for w in WORKLOADS), "rule in phase3/notes/u16.md section 6")
    clause = u5_clause(t, u5)
    for b in (16,) + BITS:
        row = clause[b]
        gate(UNIT, f"U5 W clause at {b} bits (pre-registered)", all(row[w]["applied"] for w in WORKLOADS),
             ("holds" if row["holds"] else "does not hold") + ": " + "; ".join(
                 f"{w} T/T_tree {row[w]['ratio']:.3f} (T {row[w]['t']:.3f}, tree {row[w]['tree']:.3f}, REPS/tree "
                 f"{row[w]['reps']:.2f})" for w in WORKLOADS if row[w]["applied"]), "T_b / T_tree <= 1.15 on both")
    _notes(record, t, cells, c0, c1, notes)


def problems(record: dict, registered: dict) -> list[str]:
    """Departures from the registered settings and plan; empty when the result is what was planned."""
    out = []
    config, result = record["config"], record["result"]
    for key in sorted(set(config) | set(registered)):
        if key in FREE_KEYS:
            continue
        if json.loads(json.dumps(config.get(key))) != json.loads(json.dumps(registered.get(key))):
            out.append(f"config {key}: {config.get(key)!r} != registered {registered.get(key)!r}")
    cells = [(w, s) for s in registered["seeds"] for w in registered["workloads"]
             if "jobs" not in registered or {"workload": w, "seed": s} in registered["jobs"]]
    statics = result["statics"]
    seen = [(st["workload"], st["seed"]) for st in statics]
    if seen != cells:
        out.append(f"statics {seen} != planned {cells}")
    names = list(registered["conditions"])
    for st in statics:
        if list(st["conditions"]) != names:
            out.append(f"static {st['workload']} {st['seed']}: conditions {list(st['conditions'])}")
            continue
        for name, c in st["conditions"].items():
            spec = registered["conditions"][name]
            if (c["interpretation"], c["bits"]) != (spec["interpretation"], spec["bits"]):
                out.append(f"static {st['workload']} {st['seed']} {name}: {c['interpretation']}-{c['bits']}")
            if not c["matches_rule"]:
                out.append(f"static {st['workload']} {st['seed']} {name}: file differs from its rule")
        if "scale16" in st["conditions"] and \
                st["conditions"]["q16"]["table_sha256"] != st["conditions"]["scale16"]["table_sha256"]:
            out.append(f"static {st['workload']} {st['seed']}: q16 table != scale16 table")
    want = trigger(registered["conditions"], statics)
    got = {k: v["fires"] for k, v in result.get("slot_trigger", {}).items()}
    if got != {k: v["fires"] for k, v in want.items()}:
        out.append(f"slot trigger {got} != recomputed {want}")
    planned = [(w, s, n) for w, s in cells for n, c in registered["conditions"].items()
               if c["packets"] is True or (c["packets"] == "conditional" and want[n]["fires"])]
    runs = [(r["workload"], r["seed"], r["condition"]) for r in result["records"]]
    if runs != planned:
        out.append(f"runs differ from the plan: missing {sorted(set(planned) - set(runs))}, extra "
                   f"{sorted(set(runs) - set(planned))}, {len(runs)} vs {len(planned)} in order")
    transport = registered["transport"]
    for r in result["records"]:
        spec = registered["conditions"].get(r["condition"], {})
        if (r["interpretation"], r["bits"]) != (spec.get("interpretation"), spec.get("bits")):
            out.append(f"run {r['workload']} {r['seed']} {r['condition']}: {r['interpretation']}-{r['bits']}")
        if (r["lb"], r["paths"]) != (transport["lb"], transport["paths"]):
            out.append(f"run {r['workload']} {r['seed']} {r['condition']}: lb {r['lb']} paths {r['paths']}")
        if (r["switches"], r["hosts"]) != (registered["design"]["tors"], registered["design"]["gpus"]):
            out.append(f"run {r['workload']} {r['seed']} {r['condition']}: {r['switches']} switches {r['hosts']} hosts")
    return out


def trigger(conditions: dict, statics: list[dict]) -> dict:
    """The registered slot rule from the statics' r_hat, per conditional condition."""
    out = {}
    for name, c in conditions.items():
        if c["packets"] != "conditional":
            continue
        scale = next(n for n, d in conditions.items() if d["interpretation"] == "scale" and d["bits"] == c["bits"])
        gaps = [st["conditions"][name]["r_hat"] - st["conditions"][scale]["r_hat"] for st in statics]
        highs = [st["conditions"][name]["r_hat"] for st in statics]
        out[name] = {"fires": bool(gaps) and (max(gaps) > SLOT_TRIGGER or max(highs) > 1.0)}
    return out


def run_issues(r: dict, static: dict | None) -> list[str]:
    """Why a packet run is invalid under plan section 7 (empty when valid)."""
    out = []
    if static is None:
        return ["no static for this run"]
    if static["lp_status"] != "Optimal":
        out.append(f"LP {static['lp_status']}")
    f = r["forwarding"]
    for key in ("illegal", "off_support", "untraced"):
        if f.get(key, 1) != 0:
            out.append(f"{key} {f.get(key)}")
    if r["completion"].get("unfinished", 1) != 0:
        out.append(f"unfinished {r['completion'].get('unfinished')}")
    cond = static["conditions"].get(r["condition"])
    if cond is None or r["inputs"]["weights_sha256"] != cond["sha256"] or \
            r["inputs"]["table_sha256"] != cond["table_sha256"] or not cond["matches_rule"]:
        out.append("weights file differs from stage 1 or from its rule")
    return out


def valid_times(record: dict) -> dict:
    """{(workload, seed, condition): T / t_nic} over the valid runs."""
    return {(r["workload"], r["seed"], r["condition"]): r["completion"]["t_over_nic"]
            for r in record["result"]["records"] if not run_issues(r, _static_of(record, r))}


def verdict(t: dict) -> tuple[dict, dict]:
    """Plan section 6 on paired T: cells[(b, workload)] and the overall word per b."""
    cells, overall = {}, {}
    for b in BITS:
        for w in WORKLOADS:
            seeds = [s for s in SEEDS if (w, s, "q16") in t and (w, s, f"scale{b}") in t]
            d = [t[w, s, f"scale{b}"] / t[w, s, "q16"] for s in seeds]
            noise = [t[w, s, "scale17"] / t[w, s, "q16"] - 1 for s in SEEDS if (w, s, "q16") in t and (w, s, "scale17") in t]
            if len(seeds) < 2:
                cells[b, w] = {"label": "INCOMPLETE", "flags": "", "d": d, "noise": noise, "seeds": seeds}
                continue
            mean = float(np.mean(d))
            label = "PRESERVED" if mean <= PRESERVED else "MARGINAL" if mean <= DEGRADED else "DEGRADED"
            crossing = {"PRESERVED": min(d) <= PRESERVED < max(d),
                        "MARGINAL": min(d) <= PRESERVED < max(d) or min(d) <= DEGRADED < max(d),
                        "DEGRADED": min(d) <= DEGRADED < max(d)}[label]
            flags = (" (seed range crosses)" if crossing else "") + (
                " (noise >= 3%)" if not noise or max(abs(x) for x in noise) >= NOISE else "")
            cells[b, w] = {"label": label, "flags": flags, "d": d, "mean": mean, "noise": noise, "seeds": seeds}
        labels = [cells[b, w]["label"] for w in WORKLOADS]
        overall[b] = ("INCOMPLETE" if "INCOMPLETE" in labels else "DEGRADED" if "DEGRADED" in labels
                      else "PRESERVED" if set(labels) == {"PRESERVED"} else "MARGINAL")
    return cells, overall


def u5_clause(t: dict, u5: dict) -> dict:
    """P3-U5's W clause with the b-bit oracle: seed-mean T_b over the better tree spray mode of the
    stored P3-U5 run (the rule's tree correction, since both trees exceeded 1.10), REPS from P3-U5."""
    def stored(fabric, w, mode):
        return [r["completion"]["t_over_nic"] for r in u5["records"]
                if r["fabric"] == fabric and r["workload"] == w and r["mode"] == mode]
    out = {}
    for b in (16,) + BITS:
        name = "q16" if b == 16 else f"scale{b}"
        row = {}
        for w in WORKLOADS:
            tree = min(np.mean(stored("fat_tree", w, m)) for m in ("oblivious", "reps"))
            scale = tree if tree > TREE_OK else 1.0
            mine = [t[w, s, name] for s in SEEDS if (w, s, name) in t]
            reps = float(np.mean(stored("rng", w, "reps"))) / scale
            if len(mine) < 2:
                row[w] = {"applied": False}
                continue
            ratio = float(np.mean(mine)) / scale
            row[w] = {"applied": True, "t": float(np.mean(mine)), "tree": float(tree), "ratio": ratio, "reps": reps,
                      "w": ratio <= REACHES and reps >= MISSES, "absolute": float(np.mean(mine)) <= REACHES}
        row["holds"] = all(row[w].get("w", False) for w in WORKLOADS)
        out[b] = row
    return out


def provenance_lp(statics: list[dict], u5: dict) -> list[dict]:
    stored = {(s["workload"], s["seed"]): s["phases"][0] for s in u5["statics"] if s["fabric"] == "rng"}
    out = []
    for st in statics:
        p = stored[st["workload"], st["seed"]]
        out.append({"workload": st["workload"], "seed": st["seed"], "lp_diff": st["lp_r"] - p["lp_r"],
                    "full_diff": st["full_r"] - p["split_r"]["oracle"],
                    "match": st["lp_r"] == p["lp_r"] and st["full_r"] == p["split_r"]["oracle"]})
    return out


def provenance_control(records: list[dict], u5: dict) -> list[dict]:
    stored = {(r["workload"], r["seed"]): r for r in u5["records"] if r["fabric"] == "rng" and r["mode"] == "oracle"}
    out = []
    for r in records:
        if r["condition"] != "q16":
            continue
        old = stored[r["workload"], r["seed"]]
        out.append({"workload": r["workload"], "seed": r["seed"],
                    "t_diff": r["completion"]["t_over_nic"] - old["completion"]["t_over_nic"],
                    "events_diff": r["sim"]["events"] - old["sim"]["events"],
                    "match": r["completion"]["t_over_nic"] == old["completion"]["t_over_nic"]
                    and r["sim"]["events"] == old["sim"]["events"]})
    return out


def _static_of(record: dict, r: dict) -> dict | None:
    return next((st for st in record["result"]["statics"] if (st["workload"], st["seed"]) == (r["workload"], r["seed"])),
                None)


def _u5_t(u5: dict, workload: str, seed: int) -> float:
    return next(r["completion"]["t_over_nic"] for r in u5["records"]
                if (r["fabric"], r["workload"], r["mode"], r["seed"]) == ("rng", workload, "oracle", seed))


def _mmm(values) -> str:
    return f"{np.mean(values):.4f} [{min(values):.4f}, {max(values):.4f}]" if values else "none"


def _notes(record, t, cells, c0, c1, notes) -> None:
    for st in record["result"]["statics"]:
        for name, c in st["conditions"].items():
            sp, pt = c["support"]["spray"], c["support"]["point"]
            notes.append(f"P3-U16 static {st['workload']} seed {st['seed']} {name}: r_hat {c['r_hat']:.5f} "
                         f"(x{c['rho']:.4f} of full {st['full_r']:.5f}, LP {st['lp_r']:.5f}); dropped entries spray "
                         f"{sp['entries_dropped']}/{sp['entries_positive']} point {pt['entries_dropped']}/"
                         f"{pt['entries_positive']}, dropped flow {sp['dropped_flow_fraction']:.2e}/"
                         f"{pt['dropped_flow_fraction']:.2e}, moved {sp['moved_flow_fraction']:.2e}/"
                         f"{pt['moved_flow_fraction']:.2e}, max weight {c['support']['weights']['max']}")
    for (b, w), c in cells.items():
        notes.append(f"P3-U16 scale-{b} {w}: {c['label']}{c['flags']}, D {_mmm(c['d'])}, rehash N-1 "
                     f"{', '.join(f'{x:+.4f}' for x in c['noise'])}")
    for name in dict.fromkeys(k[2] for k in t):
        for w in WORKLOADS:
            xs = [t[w, s, name] for s in SEEDS if (w, s, name) in t]
            if xs:
                notes.append(f"P3-U16 {w} {name}: T/t_nic {_mmm(xs)}")
    for c in c0 + c1:
        if not c["match"]:
            notes.append(f"P3-U16 provenance differs: {c}")


def audit(record: dict, registered: dict, u5: dict, info: dict | None = None) -> dict[str, list[str]]:
    """Problems that make a stored record untrustworthy, by AUDITS key; all lists empty for a clean,
    committed, self-consistent run. `info` collects what the checks compared (for the gate rows)."""
    info = {} if info is None else info
    checks = {"provenance": lambda: _provenance(record, registered, info),
              "lp": lambda: _lp_audit(record, registered),
              "inputs": lambda: _inputs_audit(record, registered, u5, info),
              "times": lambda: _times_audit(record, registered),
              "log": lambda: _log_audit(record, registered, info),
              "checkpoint": lambda: _checkpoint_audit(record, registered, info)}
    found = {}
    for key, run in checks.items():
        try:
            found[key] = run()
        except Exception as error:  # a malformed record must fail its row, not crash the gates
            found[key] = [f"cannot check: {type(error).__name__}: {error}"]
    return found


def _git(*args: str) -> str | None:
    done = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else None


def _plain(value):
    return json.loads(json.dumps(value))


def _positive(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _close(a, b, rel: float = REL) -> bool:
    return _positive(a) and _positive(b) and abs(a - b) <= rel * max(abs(a), abs(b))


def _run_dir(record: dict, registered: dict) -> Path:
    return REPO / "results" / registered["experiment"] / record["run"]


def _provenance(record: dict, registered: dict, info: dict) -> list[str]:
    out = []
    git = record.get("git", {})
    commit = str(git.get("commit", ""))
    if git.get("dirty") is not False:
        out.append(f"git.dirty is {git.get('dirty')!r}: the run did not start from a clean committed tree")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        return out + [f"git.commit {commit!r} is not a full commit id"]
    if _git("cat-file", "-e", f"{commit}^{{commit}}") is None:
        return out + [f"commit {commit[:7]} is not in this repository"]
    if _git("merge-base", "--is-ancestor", commit, "HEAD") is None:
        out.append(f"commit {commit[:7]} is not an ancestor of HEAD")
    for key in ("experiment", "kind"):
        if record.get(key) != registered[key]:
            out.append(f"{key} {record.get(key)!r} != {registered[key]!r}")
    if record.get("seeds") != record["config"].get("seeds"):
        out.append("seeds differ from the config's")
    started = datetime.fromisoformat(record["started_utc"])
    if record.get("run") != f"{started:%Y%m%dT%H%M%SZ}-{commit[:7]}":
        out.append(f"run name {record.get('run')!r} does not match its start time and commit")
    run_dir = _run_dir(record, registered)
    rel = run_dir.relative_to(REPO)
    if not run_dir.is_dir():
        return out + [f"{rel} does not exist"]
    if json.loads((run_dir / "result.json").read_text()) != _plain(record):
        out.append(f"record differs from {rel}/result.json")
    if _plain(yaml.safe_load((run_dir / "config.yaml").read_text())) != _plain(record["config"]):
        out.append(f"{rel}/config.yaml differs from the record's config")
    at_commit = _git("show", f"{commit}:experiments/{registered['experiment']}.yaml")
    if at_commit is None or _plain(yaml.safe_load(at_commit)) != _plain(record["config"]):
        out.append(f"experiments/{registered['experiment']}.yaml at {commit[:7]} differs from the record's config")
    for name in ("config.yaml", "run.log", "result.json"):
        if _git("ls-files", "--error-unmatch", str(rel / name)) is None:
            out.append(f"{rel / name} is not committed")
    if _git("diff", "--quiet", "HEAD", "--", str(rel)) is None:
        out.append(f"{rel} has uncommitted changes")
    result = record["result"]
    if result.get("htsim_commit") != (REPO / "third_party/uet-htsim/COMMIT").read_text().strip():
        out.append(f"htsim commit {result.get('htsim_commit')!r} is not the pinned one")
    elapsed = record.get("elapsed_s")
    walls = sum(r["sim"]["wall_s"] for r in result["records"])
    if not _positive(elapsed) or walls > elapsed or result["resources"]["elapsed_s"] > elapsed + 1:
        out.append(f"elapsed {elapsed!r} s is not positive or below the runs' {walls:.0f} s")
    info["provenance"] = f"; {commit[:7]} clean, run {record['run']} committed"
    return out


@cache
def _rebuilt(design_json: str, workload: str, spec_json: str, seed: int) -> dict:
    """The LP and packet inputs a (workload, seed) of this design gives with the committed code."""
    from rnglab import attachment, oversub
    from rnglab import htsim_collectives as hc
    from rnglab import htsim_export as hx
    from rnglab.experiments import htsim_transport as ht
    from rnglab.experiments import htsim_weighted as hw

    topo, att, routing = hw._fabric(design_json, "rng", seed)
    spec = hw._spec({"design": json.loads(design_json), "workloads": {workload: json.loads(spec_json)}}, workload, 1.0)
    phases, schedule = hw._workload(att, topo.n, spec, 1, seed)
    demands = [attachment.switch_traffic(att, flows) for flows in phases]
    demand = demands[0]
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    with tempfile.TemporaryDirectory(prefix="p3u16-gate-") as tmp:
        hx.write_graph(Path(tmp) / "graph.txt", topo, routing, hosts)
        hc.write(Path(tmp) / "matrix.cm", att.gpus, schedule)
        graph = hashlib.sha256((Path(tmp) / "graph.txt").read_bytes()).hexdigest()
        matrix = hashlib.sha256((Path(tmp) / "matrix.cm").read_bytes()).hexdigest()
    wire = hc.wire_bytes(schedule.size, MTU)
    t_nic = float(np.array([ht._nic_time(schedule, wire, p, att.gpus, LINK_BPS) for p in range(len(phases))]).sum())
    return {"graph_sha256": graph, "matrix_sha256": matrix, "t_nic_s": t_nic, "connections": int(schedule.src.size),
            "switches": int(topo.n), "hosts": int(att.gpus), "phases": len(phases), "pairs": int(demand.src.size),
            "peak_nic_bytes": demand.meta["peak_nic_bytes"], "ecmp_r": oversub.ecmp(topo, routing, demand).r,
            "lp_size": oversub._lp_matrix(topo, oversub._Commodities(topo, routing, demand))[3],
            "same_phases": all(hw._same_matrix(demand, d) for d in demands[1:])}


def _rebuild(record: dict, workload: str, seed: int) -> dict:
    config = record["config"]
    return _rebuilt(json.dumps(config["design"], sort_keys=True), workload,
                    json.dumps(config["workloads"][workload], sort_keys=True), seed)


def _lp_audit(record: dict, registered: dict) -> list[str]:
    out = []
    limit = registered["lp"]["time_limit"]
    for st in record["result"]["statics"]:
        cell = f"static {st['workload']} {st['seed']}"
        rb = _rebuild(record, st["workload"], st["seed"])
        if st["lp_status"] != "Optimal":
            out.append(f"{cell}: LP status {st['lp_status']!r}")
        if not (_positive(st["lp_s"]) and st["lp_s"] <= limit):
            out.append(f"{cell}: lp_s {st['lp_s']!r} is outside (0, {limit}]")
        solve = st.get("lp_timing", {}).get("solve_s")
        if not (_positive(solve) and _positive(st["lp_s"]) and solve <= st["lp_s"]):
            out.append(f"{cell}: solver time {solve!r} is not within lp_s {st['lp_s']!r}")
        for key in ("pairs", "peak_nic_bytes", "ecmp_r", "phases"):
            if st[key] != rb[key]:
                out.append(f"{cell}: {key} {st[key]!r} != rebuilt {rb[key]!r}")
        if st["lp_size"] != rb["lp_size"] or st["lp_columns"] != rb["lp_size"]["columns"]:
            out.append(f"{cell}: LP size differs from the rebuilt LP")
        if not rb["same_phases"]:
            out.append(f"{cell}: rebuilt phases differ at switch level")
        if not (_positive(st["lp_r"]) and _positive(st["full_r"]) and abs(st["full_r"] - st["lp_r"]) <= 1e-3):
            out.append(f"{cell}: LP r {st['lp_r']!r} and full split r {st['full_r']!r} disagree")
        if st["split_r"] != {n: c["r_hat"] for n, c in st["conditions"].items()}:
            out.append(f"{cell}: split_r differs from the conditions' r_hat")
        for name, c in st["conditions"].items():
            if not (_positive(c["r_hat"]) and _close(c["rho"], c["r_hat"] / st["full_r"])
                    and c["bound"] == max(1.0, c["r_hat"])):
                out.append(f"{cell} {name}: r_hat {c['r_hat']!r}, rho or bound disagree")
    return out


def _inputs_audit(record: dict, registered: dict, u5: dict, info: dict) -> list[str]:
    out, cells = [], {}
    stored_nic = {(r["workload"], r["seed"]): r["completion"]["t_nic_s"] for r in u5["records"]
                  if r["fabric"] == "rng" and r["mode"] == "oracle" and "t_nic_s" in r["completion"]}
    for r in record["result"]["records"]:
        run = f"run {r['workload']} {r['seed']} {r['condition']}"
        rb = _rebuild(record, r["workload"], r["seed"])
        for key in ("graph_sha256", "matrix_sha256"):
            if r["inputs"][key] != rb[key]:
                out.append(f"{run}: inputs.{key} != the rebuilt {key.split('_')[0]} file")
        for key in ("connections", "switches", "hosts"):
            if r[key] != rb[key]:
                out.append(f"{run}: {key} {r[key]!r} != rebuilt {rb[key]!r}")
        if not _close(r["completion"]["t_nic_s"], rb["t_nic_s"]):
            out.append(f"{run}: t_nic_s {r['completion']['t_nic_s']!r} != rebuilt NIC bound {rb['t_nic_s']!r}")
        u5_nic = stored_nic.get((r["workload"], r["seed"]))
        if u5_nic is not None and not _close(r["completion"]["t_nic_s"], u5_nic):
            out.append(f"{run}: t_nic_s differs from P3-U5's {u5_nic!r} for the same schedule")
        key = (r["workload"], r["seed"])
        cells.setdefault(key, set()).add((r["inputs"]["graph_sha256"], r["inputs"]["matrix_sha256"],
                                          r["completion"]["t_nic_s"], r["connections"], r["hosts"], r["switches"]))
    out += [f"runs {w} {s} do not share one graph, demand and NIC bound" for (w, s), v in cells.items() if len(v) != 1]
    info["inputs"] = f"; {len(record['result']['records'])} runs match rebuilt graph, matrix and NIC bound"
    if out:  # say whether the code that rebuilds the inputs moved since the run
        changed = (_git("diff", "--name-only", record["git"]["commit"], "--", *CODE) or "").split()
        out[0] += f" (rebuilt with code changed since the run: {changed})" if changed else " (code unchanged since the run)"
    return out


def _times_audit(record: dict, registered: dict) -> list[str]:
    out = []
    end_s = registered["sim"]["end_us"] * 1e-6
    for r in record["result"]["records"]:
        run = f"run {r['workload']} {r['seed']} {r['condition']}"
        st = _static_of(record, r)
        c, sim = r["completion"], r["sim"]
        keys = ("t_s", "t_nic_s", "t_over_nic", "lp_over_nic", "ecmp_over_nic", "split_over_nic", "fluid_over_nic",
                "paths_over_nic")
        bad = [k for k in keys if not _positive(c.get(k))]
        if bad:
            out.append(f"{run}: {bad} not finite and positive")
            continue
        if not _close(c["t_over_nic"], c["t_s"] / c["t_nic_s"]):
            out.append(f"{run}: t_over_nic {c['t_over_nic']!r} != t_s / t_nic_s {c['t_s'] / c['t_nic_s']!r}")
        if c["t_over_nic"] < 1 or c["t_s"] > sim["simulated_s"] * (1 + REL):
            out.append(f"{run}: T/t_nic {c['t_over_nic']!r} below the NIC bound or t_s past the simulated time")
        if not (_close(sim["simulated_s"], end_s, 1e-9) and _close(sim["window_s"], end_s, 1e-9)):
            out.append(f"{run}: simulated {sim['simulated_s']!r} s != the configured {end_s} s")
        if not (_positive(sim["wall_s"]) and isinstance(sim["events"], int) and sim["events"] > 0):
            out.append(f"{run}: wall time or event count not positive")
        if st is None:
            out.append(f"{run}: no static")
            continue
        phase = {"lp_r": st["lp_r"], "lp_status": st["lp_status"], "ecmp_r": st["ecmp_r"], "split_r": st["split_r"],
                 "peak_nic_bytes": st["peak_nic_bytes"], "pairs": st["pairs"]}
        if r["phases"] != [phase] * st["phases"]:
            out.append(f"{run}: phases differ from static {r['workload']} {r['seed']}")
        refs = {"lp_over_nic": st["lp_r"], "ecmp_over_nic": st["ecmp_r"],
                "split_over_nic": st["conditions"][r["condition"]]["r_hat"]}
        for key, value in refs.items():
            if not _close(c[key], max(1.0, value)):
                out.append(f"{run}: {key} {c[key]!r} != max(1, {value!r})")
    return out


_LOG = {
    "static": re.compile(r"static (\S+) seed (\d+): LP r (\S+) \((.+), (\d+) columns, (\d+) s(, checkpoint)?\), "
                         r"full split r (\S+), ECMP r (\S+)$"),
    "condition": re.compile(r"  (\S+): r_hat (\S+) \(x(\S+) of full\), (\d+) dropped entries, dropped flow (\S+), "
                            r"moved flow (\S+), file = rule (True|False), sha256 ([0-9a-f]+)$"),
    "trigger": re.compile(r"slot trigger (\S+): (fires, packets run|does not fire, static only) \(largest r_hat gap "
                          r"to (\S+) (\S+), largest r_hat (\S+)\)$"),
    "runs": re.compile(r"(\d+) htsim runs, one at a time, htsim (\S+), checkpoint (.+)$"),
    "run": re.compile(r"\[(\d+)/(\d+) \d+ s\] (\S+) seed (\d+) (\S+?)( \(checkpoint\))?: T/t_nic (\S+) \(split (\S+), "
                      r"paths max-min (\S+)\), LP link gap (\S+), q gap (\S+), slowest (\S+), illegal (\d+) off-support "
                      r"(\d+) untraced (\d+) unfinished (\d+), (\S+) M events in (\d+) s, htsim peak RSS so far (\S+) GB$"),
    "git": re.compile(r"git commit ([0-9a-f]+)( \(dirty code tree\))?$"),
    "done": re.compile(r"done in (\S+) s$"),
}


def _log_audit(record: dict, registered: dict, info: dict) -> list[str]:
    """Every number run.log printed, as printed, against the record."""
    text = (_run_dir(record, registered) / "run.log").read_text().splitlines()
    lines = {k: [] for k in _LOG}
    for line in text:
        message = line.split(" INFO ", 1)[1] if " INFO " in line else ""
        for key, pattern in _LOG.items():
            m = pattern.match(message)
            if m:
                lines[key].append(m.groups())
                break
    out, result = [], record["result"]
    statics = result["statics"]
    want_static = [(st["workload"], str(st["seed"]), f"{st['lp_r']:.6f}", st["lp_status"], str(st["lp_columns"]),
                    f"{st['lp_s']:.0f}", ", checkpoint" if st["lp_from_checkpoint"] else None, f"{st['full_r']:.6f}",
                    f"{st['ecmp_r']:.4f}") for st in statics]
    if lines["static"] != want_static:
        out.append(f"static lines differ from the record ({len(lines['static'])} lines)")
    want_cond = []
    for st in statics:
        for name, c in st["conditions"].items():
            sp, pt = c["support"]["spray"], c["support"]["point"]
            want_cond.append((name, f"{c['r_hat']:.6f}", f"{c['rho']:.4f}",
                              str(sp["entries_dropped"] + pt["entries_dropped"]),
                              f"{sp['dropped_flow_fraction'] + pt['dropped_flow_fraction']:.2e}",
                              f"{sp['moved_flow_fraction']:.2e}", str(c["matches_rule"]), c["sha256"][:12]))
    if lines["condition"] != want_cond:
        out.append(f"condition lines differ from the record ({len(lines['condition'])} lines)")
    want_trigger = [(n, "fires, packets run" if t["fires"] else "does not fire, static only", t["scale"],
                     f"{t['max_gap']:.4f}", f"{t['max_r_hat']:.4f}") for n, t in result["slot_trigger"].items()]
    if lines["trigger"] != want_trigger:
        out.append("slot trigger lines differ from the record")
    runs = result["records"]
    if [(g[0], g[1]) for g in lines["runs"]] != [(str(len(runs)), result["htsim_commit"])]:
        out.append("the run count line differs from the record")
    want_run = [(str(i + 1), str(len(runs)), r["workload"], str(r["seed"]), r["condition"],
                 " (checkpoint)" if r["from_checkpoint"] else None, f"{r['completion']['t_over_nic']:.4f}",
                 f"{r['completion']['split_over_nic']:.4f}", f"{r['completion']['fluid_over_nic']:.4f}",
                 f"{r['lp_gap']['l1']:.4f}", f"{r['q_gap']['l1']:.4f}", f"{r['slowest']['sim']:.3f}",
                 str(r["forwarding"]["illegal"]), str(r["forwarding"]["off_support"]), str(r["forwarding"]["untraced"]),
                 str(r["completion"]["unfinished"]), f"{r['sim']['events'] / 1e6:.1f}", f"{r['sim']['wall_s']:.0f}",
                 f"{r['resources']['children_maxrss_kb'] / 2**20:.2f}") for i, r in enumerate(runs)]
    got_run = lines["run"]
    for i, (got, want) in enumerate(zip(got_run, want_run)):
        if got != want:
            fields = [k for k, a, b in zip(("index", "count", "workload", "seed", "condition", "checkpoint", "T/t_nic",
                                            "split", "max-min", "LP gap", "q gap", "slowest", "illegal", "off-support",
                                            "untraced", "unfinished", "events", "wall", "RSS"), got, want) if a != b]
            out.append(f"run.log line {i + 1} ({want[2]} {want[3]} {want[4]}) differs in {fields}")
    if len(got_run) != len(want_run):
        out.append(f"run.log has {len(got_run)} run lines for {len(want_run)} runs")
    git = record["git"]
    if lines["git"] != [(git["commit"], " (dirty code tree)" if git["dirty"] else None)]:
        out.append("run.log's git line differs from the record")
    if len(lines["done"]) != 1 or abs(float(lines["done"][0][0]) - record["elapsed_s"]) > 0.051:
        out.append("run.log's elapsed time differs from the record")
    info["log"] = f"; {len(got_run)} run lines, {len(lines['static'])} static and {len(lines['condition'])} condition lines"
    return out


def _checkpoint_audit(record: dict, registered: dict, info: dict) -> list[str]:
    """Stage-1 weights files and LP records, and stage-2 run records, against the result where the
    (git-ignored) checkpoint folder is present."""
    from rnglab import weight_precision as wp

    folder = REPO / record["config"]["checkpoint"]
    if not folder.is_dir():
        info["checkpoint"] = f"; {record['config']['checkpoint']} absent here, not compared"
        return []
    out, files, lps, runs = [], 0, 0, 0
    n = record["config"]["design"]["tors"]
    for st in record["result"]["statics"]:
        cell = f"static {st['workload']} {st['seed']}"
        saved = folder / "static" / f"{st['workload']}-{st['seed']}-{st['static_key']}.json"
        if not saved.is_file():
            out.append(f"{cell}: LP record missing from the checkpoint")
        else:
            lp = json.loads(saved.read_text())
            lps += 1
            for key in ("static_key", "lp_r", "lp_status", "lp_s", "lp_columns", "ecmp_r", "pairs", "peak_nic_bytes"):
                if lp.get(key) != st[key]:
                    out.append(f"{cell}: {key} differs from the checkpoint's LP record")
        for name, c in st["conditions"].items():
            path = REPO / c["file"]
            if not path.is_file():
                out.append(f"{cell} {name}: weights file missing from the checkpoint")
                continue
            files += 1
            if wp.file_digest(path) != c["sha256"] or wp.table_digest(wp.parse_weights(path, n)) != c["table_sha256"]:
                out.append(f"{cell} {name}: weights file differs from its recorded sha256")
    for r in record["result"]["records"]:
        saved = folder / "runs" / f"{r['key']}.json"
        if not saved.is_file():
            out.append(f"run {r['workload']} {r['seed']} {r['condition']}: record missing from the checkpoint")
            continue
        runs += 1
        if json.loads(saved.read_text()) != _plain({k: v for k, v in r.items() if k != "from_checkpoint"}):
            out.append(f"run {r['workload']} {r['seed']} {r['condition']}: differs from the checkpoint's record")
    info["checkpoint"] = f"; compared {files} weights files, {lps} LP records, {runs} run records"
    return out
