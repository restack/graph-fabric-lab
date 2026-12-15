"""P3-U11 gates: one isolated rail of the two resized crossover designs in packet simulation.

The rule was fixed in phase3/notes/u11.md ("실험 전 계획") and decisions.tsv (p3u11, commit ce21b6b)
before either full run. Run first (needs third_party/uet-htsim/build.sh):
    uv run --frozen rnglab run experiments/p3u11-packets-20480.yaml
    uv run --frozen rnglab run experiments/p3u11-packets-81920.yaml

Per scale the run counts only if its settings are the registered ones (PLAN, SCALES; not the run's own
config) and it has the 18 planned runs once each (the Clos with oblivious spray, the RNG with oblivious
and oracle-weighted spray, ring and MoE all-to-all, seeds 1-3) on that scale's plane, the 12 stage-1 LPs
once each with the runs on their own LP, a clean code tree, every collective finished, every connection
traced and no hop off the routing. A workload whose stage-1 LP is
not Optimal on either fabric leaves its comparisons undecided. Then per mode and workload, seed s
pairs T(RNG, s) with T(Clos oblivious, s): a mean ratio at most 1.15 is within 15% of the Clos, and a
mode meets the time criterion at a scale only when both workloads do. `judge` applies this as written,
so its rows pass once the rule could be applied and the outcome is in the measured column.
"""

import json

import numpy as np

UNIT = "P3-U11"
EXPERIMENTS = {20480: "p3u11-packets-20480", 81920: "p3u11-packets-81920"}
THRESHOLD = 1.15
WORKLOADS = ("ring", "all_to_all")
MODES = ("oblivious", "oracle")
FABRICS = ("rng", "fat_tree")
CLOS = ("fat_tree", "oblivious")
SEEDS = (1, 2, 3)

# The settings registered with the rule (experiments/p3u11-packets-*.yaml at ce21b6b). A run counts only
# with these; workers, lp_workers and checkpoint do not change any number. Per scale: the design, and the
# switches of one plane (the audited RNG of p3u8-crossover-audit, the balanced-wired Clos).
PLAN = {
    "kind": "htsim_weighted",
    "seeds": list(SEEDS),
    "sim": {"end_us": 100000},
    "lp": {"solver": "pdlp", "tolerance": 1.0e-5, "threads": 1, "time_limit": 3600},
    "workloads": {"ring": {"kind": "ring", "size": 100.0e6},
                  "all_to_all": {"kind": "all_to_all", "servers_per_group": 8, "size": 16.0e6}},
    "modes": {"oblivious": {"lb": "oblivious", "paths": 32768},
              "oracle": {"lb": "oblivious", "paths": 32768, "weights": "oracle", "fabrics": ["rng"]}},
}
SCALES = {
    20480: {"design": {"gpus": 20480, "ports": 64, "placement": "per_rail", "tors": 147, "p": 3, "h": 4},
            "switches": {"rng": 147, "fat_tree": 203}},
    81920: {"design": {"gpus": 81920, "ports": 128, "placement": "per_rail", "tors": 291, "p": 3, "h": 4},
            "switches": {"rng": 291, "fat_tree": 402}},
}
RUN_KEYS = {"experiment", "workers", "lp_workers", "checkpoint"}
# Connections per NIC of one plane: one ring successor; seven group peers in each of two MoE phases.
CONNECTIONS = {"ring": 1, "all_to_all": 14}


def expected_jobs() -> set:
    """(fabric, workload, mode, seed) of the 18 planned runs, from PLAN and not from the run's config."""
    modes = PLAN["modes"]
    return {(f, w, m, s) for f in FABRICS for w in WORKLOADS for m in MODES for s in SEEDS
            if f in modes[m].get("fabrics", FABRICS)}


def config_diff(record: dict, gpus: int) -> list[str]:
    """Settings of the run that differ from the registered ones, by key."""
    config = record["config"]
    plan = PLAN | {"design": SCALES[gpus]["design"], "experiment": EXPERIMENTS[gpus]}
    keys = sorted((set(config) | set(plan)) - (RUN_KEYS - {"experiment"}))
    out = [k for k in keys if json.dumps(config.get(k), sort_keys=True) != json.dumps(plan.get(k), sort_keys=True)]
    if record.get("experiment") != EXPERIMENTS[gpus]:
        out.append("record experiment")
    return out


def foreign_runs(runs: list[dict], gpus: int) -> list[tuple]:
    """Runs whose plane, routing inputs or connection count are not this scale's planned ones."""
    hosts = SCALES[gpus]["design"]["gpus"] // 8
    out = []
    for r in runs:
        mode = PLAN["modes"].get(r["mode"], {})
        want = {"variant": "base", "switches": SCALES[gpus]["switches"].get(r["fabric"]), "hosts": hosts,
                "lb": mode.get("lb"), "paths": mode.get("paths"), "weights": mode.get("weights", "even"),
                "connections_per_pair": 1, "connections": CONNECTIONS.get(r["workload"], 0) * hosts}
        if any(r.get(k) != v for k, v in want.items()):
            out.append((r["fabric"], r["workload"], r["mode"], r["seed"]))
    return out


def validity(record: dict, gpus: int) -> dict:
    """The run checks of the plan: the registered settings, every planned run present once, finished, traced
    and on the routing, one stage-1 LP per (fabric, workload, seed) that the runs used, and the LP status."""
    result = record["result"]
    runs = result["records"]
    keys = [(r["fabric"], r["workload"], r["mode"], r["seed"]) for r in runs]
    expected = expected_jobs()
    static_keys = [(st["fabric"], st["workload"], st["seed"]) for st in result["statics"]]
    expected_statics = {(f, w, s) for f, w, _, s in expected}
    by_static = {(st["fabric"], st["workload"], st["seed"]): st for st in result["statics"]}
    # A stage-1 input key is one digest per (fabric, workload); seeds share it.
    digests = {(st["fabric"], st["workload"]): set() for st in result["statics"]}
    for st in result["statics"]:
        digests[st["fabric"], st["workload"]].add(st["static_key"])
    unmatched = [k for r, k in zip(runs, keys) if r["phases"] != by_static.get(k[:2] + k[3:], {}).get("phases")]
    # One LP per (fabric, workload, seed); every phase and every run that used it carries its status.
    lps = {k: {p["lp_status"] for p in st["phases"]} for k, st in by_static.items()}
    for r in runs:
        lps.setdefault((r["fabric"], r["workload"], r["seed"]), set()).update(p["lp_status"] for p in r["phases"])
    nonoptimal = sorted({w for (_, w, _), status in lps.items() if status != {"Optimal"}})
    nic = {}
    for r in runs:
        nic.setdefault((r["workload"], r["seed"]), set()).add(r["completion"]["t_nic_s"])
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
        "static_scaled": sum(st.get("size_scale") != 1.0 for st in result["statics"]),
        "mixed_digests": sorted(k for k, v in digests.items() if len(v) != 1),
        "unmatched": unmatched,
        "lps": len(lps), "optimal": sum(status == {"Optimal"} for status in lps.values()), "nonoptimal": nonoptimal,
        "nic_spread": max((max(v) / min(v) - 1 for v in nic.values()), default=float("nan")),
    }
    out["ok"] = (not out["config_diff"] and not out["foreign"] and out["runs"] == out["expected"]
                 and not out["duplicates"] and not out["missing"] and not out["unexpected"]
                 and out["unfinished"] == 0 and out["untraced"] == 0 and out["illegal"] == 0
                 and out["multipath"] == 0 and out["clean"] and out["statics"] == out["expected_statics"]
                 and not out["static_duplicates"] and not out["static_missing"] and not out["static_unexpected"]
                 and not out["static_scaled"] and not out["mixed_digests"] and not out["unmatched"])
    return out


def paired(runs: list[dict], mode: str, workload: str) -> list[tuple[int, float]]:
    """(seed, T(RNG, mode) / T(Clos oblivious)) for every seed both runs have."""
    t = {(r["fabric"], r["mode"], r["seed"]): r["completion"]["t_s"] for r in runs if r["workload"] == workload}
    return [(s, t["rng", mode, s] / t[(*CLOS, s)]) for (f, m, s) in sorted(t, key=lambda k: k[2])
            if (f, m) == ("rng", mode) and (*CLOS, s) in t]


def judge(record: dict, gpus: int) -> dict:
    """The plan's rule on one scale: per mode and workload the paired ratios and their cell, per mode the verdict."""
    v = validity(record, gpus)
    runs, seeds = record["result"]["records"], SEEDS
    out = {"validity": v, "cells": {}, "modes": {}}
    for mode in MODES:
        for w in WORKLOADS:
            pairs = paired(runs, mode, w)
            ratios = [x for _, x in pairs]
            cell = {"pairs": pairs}
            if ratios:
                cell |= {"mean": float(np.mean(ratios)), "min": min(ratios), "max": max(ratios)}
            if not v["ok"] or len(pairs) != len(seeds):
                cell["cell"] = "INVALID"
            elif w in v["nonoptimal"]:
                cell["cell"] = "UNDECIDED"
            else:
                cell["cell"] = "WITHIN" if cell["mean"] <= THRESHOLD else "SLOWER"
            out["cells"][mode, w] = cell
        cells = [out["cells"][mode, w]["cell"] for w in WORKLOADS]
        if "INVALID" in cells:
            word = "INVALID"
        elif "SLOWER" in cells:
            word = "FAILS"
        elif "UNDECIDED" in cells:
            word = "UNDECIDED"
        else:
            word = "MEETS"
        out["modes"][mode] = word
    return out


def spread(values) -> str:
    return f"{np.mean(values):.3f} [{min(values):.3f}, {max(values):.3f}]" if values else "none"


def check(gate, newest_result, notes) -> None:
    for gpus, name in EXPERIMENTS.items():
        record = newest_result(name)
        if record is None:
            gate(UNIT, f"{gpus} GPUs: packet run", False, "no result.json", f"run experiments/{name}.yaml")
            continue
        j = judge(record, gpus)
        v = j["validity"]
        gate(UNIT, f"{gpus} GPUs: every planned run present, finished, traced and on the routing", v["ok"],
             f"settings differing from the plan: {v['config_diff'] or 'none'}; {v['runs']} of {v['expected']} runs "
             f"({v['duplicates']} duplicate, missing {v['missing'] or 'none'}, unplanned {v['unexpected'] or 'none'}, "
             f"other plane or routing {v['foreign'] or 'none'}), {v['unfinished']} unfinished, {v['untraced']} "
             f"untraced, {v['illegal']} illegal, {v['multipath']} multipath; {v['statics']} of "
             f"{v['expected_statics']} stage-1 LPs ({v['static_duplicates']} duplicate, missing "
             f"{v['static_missing'] or 'none'}, unplanned {v['static_unexpected'] or 'none'}, scaled "
             f"{v['static_scaled']}, mixed input keys {v['mixed_digests'] or 'none'}, runs not on their LP "
             f"{v['unmatched'] or 'none'}); clean tree {v['clean']} at {v['commit'][:7]}",
             f"registered settings, {v['expected']} runs and {v['expected_statics']} LPs once each, 0 unfinished, "
             "0 untraced, 0 illegal, clean code")
        gate(UNIT, f"{gpus} GPUs: stage-1 LPs Optimal (else the workload is undecided)", not v["nonoptimal"],
             f"{v['optimal']} of {v['lps']} LPs Optimal, workloads with one not Optimal: {v['nonoptimal'] or 'none'}",
             "all Optimal")
        gate(UNIT, f"{gpus} GPUs: paired runs share the NIC bound t_nic", v["nic_spread"] <= 1e-12,
             f"max relative spread {v['nic_spread']:.1e}", "<= 1e-12")
        for mode in MODES:
            cells = "; ".join(
                f"{w} {j['cells'][mode, w]['cell']} {spread([x for _, x in j['cells'][mode, w]['pairs']])}"
                for w in WORKLOADS)
            gate(UNIT, f"{gpus} GPUs rule, RNG {mode} / Clos oblivious: {j['modes'][mode]}", True,
                 f"paired T ratio mean [min, max]: {cells}",
                 f"pre-registered: mean <= {THRESHOLD} on both workloads")
        _notes(gpus, record, notes)


def _notes(gpus: int, record: dict, notes: list) -> None:
    runs = record["result"]["records"]
    for f, m in (CLOS, ("rng", "oblivious"), ("rng", "oracle")):
        for w in WORKLOADS:
            rs = [r for r in runs if (r["fabric"], r["workload"], r["mode"]) == (f, w, m)]
            if not rs:
                continue
            c = [r["completion"] for r in rs]
            notes.append(f"{UNIT} {gpus} {f} {w} {m}: T {spread([1e3 * x['t_s'] for x in c])} ms, t_nic "
                         f"{1e3 * c[0]['t_nic_s']:.3f} ms, T/t_nic {spread([x['t_over_nic'] for x in c])}; LP "
                         f"{spread([x['lp_over_nic'] for x in c])}, ECMP {spread([x['ecmp_over_nic'] for x in c])}, "
                         f"split {spread([x['split_over_nic'] for x in c])}, max-min on paths "
                         f"{spread([x['fluid_over_nic'] for x in c])}; LP link gap L1 "
                         f"{spread([r['lp_gap']['l1'] for r in rs])}; slowest pair {spread([r['slowest']['sim'] for r in rs])}")
