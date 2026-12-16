"""P3-U16 gates and the registered weight-precision verdict (phase3/notes/u16.md, plan sections 4-7).

Run first (needs third_party/uet-htsim/build.sh), each inside a 14 GiB memory scope:
    uv run --frozen rnglab run experiments/p3u16-pilot.yaml               # one all-to-all control
    uv run --frozen rnglab run experiments/p3u16-weight-precision.yaml    # hours

`problems` checks a result against the registered settings and plan (run set and order,
conditions, files equal to their rule, the slot trigger); `run_issues` applies the invalid-run
rules of plan section 7; `verdict` and `u5_clause` apply section 6 as written to the valid runs.
C0 and C1 compare the LPs and the 16-bit control with the stored P3-U5 run. The verdict rows pass
once the rule could be applied; the outcome is in the measured column.
"""

import json
from pathlib import Path

import numpy as np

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


def check(gate, newest_result, notes) -> None:
    u5 = json.loads(U5_STORED.read_text())["result"]
    pilot = newest_result("p3u16-pilot")
    if pilot is None:
        gate(UNIT, "P pilot run", False, "no result.json", "run experiments/p3u16-pilot.yaml")
    else:
        bad = problems(pilot, PILOT)
        peak = pilot["result"]["resources"]["cgroup_memory_peak_bytes"]
        runs = pilot["result"]["records"]
        issues = [i for r in runs for i in run_issues(r, _static_of(pilot, r))]
        ok = not bad and not issues and peak is not None and peak <= MEMORY_MAX and len(runs) == 1
        t = runs[0]["completion"]["t_over_nic"] if runs else float("nan")
        gate(UNIT, "P pilot fits the memory scope", ok,
             f"peak {peak / 2**30:.2f} GiB, run {runs[0]['sim']['wall_s'] if runs else 0:.0f} s, T/t_nic {t:.4f} "
             f"(P3-U5 {_u5_t(u5, 'all_to_all', 1):.4f}); {len(bad) + len(issues)} problems" if peak else "no peak",
             f"<= {MEMORY_MAX / 2**30:.0f} GiB, registered pilot, clean run")

    record = newest_result("p3u16-weight-precision")
    if record is None:
        gate(UNIT, "p3u16-weight-precision run", False, "no result.json", "run experiments/p3u16-weight-precision.yaml")
        return
    result = record["result"]
    bad = problems(record, REGISTERED)
    gate(UNIT, "G0 registered settings, run set and order", not bad,
         f"{len(bad)} problems" + (f", e.g. {bad[0]}" if bad else ""), "config, 6 statics, planned runs in order")
    statics = result["statics"]
    optimal = sum(st["lp_status"] == "Optimal" for st in statics)
    gate(UNIT, "G1 every LP optimal within its limit", optimal == len(statics) == 6,
         f"{optimal}/{len(statics)} Optimal, longest {max(st['lp_s'] for st in statics):.0f} s", "6/6, < 3600 s")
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
