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

Then per scale, seed s pairs A(s) = T(Clos REPS)/T(Clos even) and B_m(s) = T(RNG m)/T(Clos REPS) for the
RNG modes m of U11. Rule 1 is U11's rule on B: a mean of at most 1.15 is WITHIN, a mode MEETS when both
workloads are; the word is compared with U11's. Rule 2 classes A per workload: FASTER (mean <= 0.95,
every seed < 1), SLOWER (mean >= 1.05, every seed > 1), SIMILAR (mean strictly inside the 5% band),
else MIXED. `judge` applies them as written; its rule rows pass once the rule could be applied.
"""

import fnmatch
import importlib.util
import json
from functools import cache
from pathlib import Path

import numpy as np

UNIT = "P3-U17"
REPO = Path(__file__).resolve().parents[2]
EXPERIMENTS = {20480: "p3u17-clos-reps-20480", 81920: "p3u17-clos-reps-81920"}
# The stored U11 runs U17 pairs with, by directory: a later U11 rerun does not move the pairing.
CONTROLS = {20480: REPO / "results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json",
            81920: REPO / "results/p3u11-packets-81920/20261215T095631Z-62a2b3a/result.json"}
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


def validity(record: dict, gpus: int, control: dict) -> dict:
    """The plan's checks of one scale: settings, planned runs, integrity, the stage-1 LPs against U11's,
    the pairing with the U11 records and the control reruns."""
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
        "clean": not record["git"]["dirty"], "commit": record["git"]["commit"],
        "statics": len(static_keys), "expected_statics": len(expected_statics),
        "static_duplicates": len(static_keys) - len(set(static_keys)),
        "static_missing": sorted(expected_statics - set(static_keys)),
        "static_unexpected": sorted(set(static_keys) - expected_statics),
        "mixed_digests": sorted(k for k, v in digests.items() if len(v) != 1),
        "unmatched": unmatched, "lps": len(lps), "optimal": sum(v == {"Optimal"} for v in lps.values()),
        "nonoptimal": nonoptimal, "lp_max_s": max(lp_s, default=float("nan")),
        "lp_over_budget": sum(t > LP_BUDGET_S for t in lp_s),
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
    out["ok"] = out["run_ok"] and out["static_ok"] and out["pair_ok"] and out["reproduced"]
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


def judge(record: dict, gpus: int, control: dict) -> dict:
    """Both rules on one scale, with U11's verdicts on the same controls beside them."""
    v = validity(record, gpus, control)
    before = u11().judge(control, gpus)
    stored, mine = _by_job(control["result"]["records"]), _by_job(record["result"]["records"])
    undecided = set(v["nonoptimal"]) | set(v["control_nonoptimal"])
    out = {"validity": v, "u11": before["modes"], "effect": {}, "cells": {}, "modes": {}, "changes": {}}
    for w in WORKLOADS:
        rows = []
        for s in SEEDS:
            reps, clos = mine.get((CLOS, w, "reps", s)), stored.get((CLOS, w, "oblivious", s))
            if reps and clos:
                t, even, nic = reps["completion"]["t_s"], clos["completion"]["t_s"], clos["completion"]["t_nic_s"]
                rows.append({"seed": s, "a": t / even, "recovered": (even - t) / (even - nic),
                             "t_over_nic": reps["completion"]["t_over_nic"], "even_over_nic": even / nic})
        a = [r["a"] for r in rows]
        effect = {"seeds": rows, "a": _stat(a), "recovered": _stat([r["recovered"] for r in rows]),
                  "t_over_nic": _stat([r["t_over_nic"] for r in rows])}
        if not v["ok"] or len(rows) != len(SEEDS):
            effect["class"] = "INVALID"
        else:
            effect["class"] = reps_effect(a)
        out["effect"][w] = effect
    for m in RNG_MODES:
        for w in WORKLOADS:
            pairs = [(s, stored["rng", w, m, s]["completion"]["t_s"] / mine[CLOS, w, "reps", s]["completion"]["t_s"])
                     for s in SEEDS if ("rng", w, m, s) in stored and (CLOS, w, "reps", s) in mine]
            cell = {"pairs": pairs, **_stat([x for _, x in pairs])}
            if not v["ok"] or len(pairs) != len(SEEDS):
                cell["cell"] = "INVALID"
            elif w in undecided:
                cell["cell"] = "UNDECIDED"
            else:
                cell["cell"] = "WITHIN" if cell["mean"] <= THRESHOLD else "SLOWER"
                cell["rng_faster"] = cell["mean"] < 1.0
            cell["u11"] = before["cells"][m, w]["cell"]
            out["cells"][m, w] = cell
        words = [out["cells"][m, w]["cell"] for w in WORKLOADS]
        if "INVALID" in words:
            word = "INVALID"
        elif "SLOWER" in words:
            word = "FAILS"
        elif "UNDECIDED" in words:
            word = "UNDECIDED"
        else:
            word = "MEETS"
        out["modes"][m] = word
        if word != "INVALID":
            out["changes"][m] = "UNCHANGED" if word == before["modes"][m] else "CHANGED"
    return out


def spread(values) -> str:
    return f"{np.mean(values):.3f} [{min(values):.3f}, {max(values):.3f}]" if len(values) else "none"


def check(gate, newest_result, notes) -> None:
    for gpus, name in EXPERIMENTS.items():
        if not CONTROLS[gpus].exists():
            gate(UNIT, f"{gpus} GPUs: U11 control run", False, f"{CONTROLS[gpus].relative_to(REPO)} missing",
                 "the stored p3u11 result.json")
            continue
        record = newest_result(name)
        if record is None:
            gate(UNIT, f"{gpus} GPUs: Clos REPS run", False, "no result.json",
                 f"run experiments/{name}.yaml" + (" once the coordinator authorizes it" if gpus == 81920 else ""))
            continue
        control = json.loads(CONTROLS[gpus].read_text())
        j = judge(record, gpus, control)
        v = j["validity"]
        gate(UNIT, f"{gpus} GPUs: every planned run present, finished, traced and on the routing", v["run_ok"],
             f"settings differing from the plan: {v['config_diff'] or 'none'}; {v['runs']} of {v['expected']} runs "
             f"({v['duplicates']} duplicate, missing {v['missing'] or 'none'}, unplanned {v['unexpected'] or 'none'}, "
             f"other plane or mode {v['foreign'] or 'none'}), {v['unfinished']} unfinished, {v['untraced']} untraced, "
             f"{v['illegal']} illegal, below t_nic {v['below_nic'] or 'none'}; clean tree {v['clean']} at "
             f"{v['commit'][:7]}",
             f"registered settings, {v['expected']} runs once each, 0 unfinished, 0 untraced, 0 illegal, clean code")
        gate(UNIT, f"{gpus} GPUs: Clos stage-1 LPs once each, Optimal, within 1 h and equal to U11's",
             v["static_ok"] and not v["nonoptimal"],
             f"{v['statics']} of {v['expected_statics']} LPs ({v['static_duplicates']} duplicate, missing "
             f"{v['static_missing'] or 'none'}, unplanned {v['static_unexpected'] or 'none'}, mixed input keys "
             f"{v['mixed_digests'] or 'none'}, runs not on their LP {v['unmatched'] or 'none'}); {v['optimal']} of "
             f"{v['lps']} Optimal, longest {v['lp_max_s']:.1f} s; differing from U11 {v['static_differs'] or 'none'}",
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
                       f"({j['changes'].get(m, 'not compared')} from U11 {j['u11'][m]})", j["modes"][m] != "INVALID",
                 f"paired T ratio mean [min, max]: {cells}", f"pre-registered: mean <= {THRESHOLD} on both workloads")
        _notes(gpus, record, j, notes)


def _notes(gpus: int, record: dict, j: dict, notes: list) -> None:
    runs = [r for r in record["result"]["records"] if r["mode"] == "reps"]
    for w in WORKLOADS:
        rs = [r for r in runs if r["workload"] == w]
        if not rs:
            continue
        c = [r["completion"] for r in rs]
        notes.append(f"{UNIT} {gpus} Clos REPS {w}: T {spread([1e3 * x['t_s'] for x in c])} ms, t_nic "
                     f"{1e3 * c[0]['t_nic_s']:.3f} ms, T/t_nic {spread([x['t_over_nic'] for x in c])}; max-min on paths "
                     f"{spread([x['fluid_over_nic'] for x in c])}; LP link gap L1 {spread([r['lp_gap']['l1'] for r in rs])}; "
                     f"link imbalance {spread([r['imbalance']['sim'] for r in rs])}; slowest pair "
                     f"{spread([r['slowest']['sim'] for r in rs])}; {spread([r['sim']['events'] / 1e6 for r in rs])} M events")
        for m in RNG_MODES:
            cell = j["cells"][m, w]
            if cell["pairs"]:
                notes.append(f"{UNIT} {gpus} RNG {m} / Clos REPS {w}: {spread([x for _, x in cell['pairs']])}, "
                             f"per seed {[round(x, 4) for _, x in cell['pairs']]}")
