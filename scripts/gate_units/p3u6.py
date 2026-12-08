"""P3-U6 gates: P3-U5's weighted-split verdict on the same design at the smallest 1:1 p.

Run first (needs third_party/uet-htsim/build.sh):
    uv run rnglab run experiments/p3u6-p-scan.yaml     # minutes
    uv run rnglab run experiments/p3u6-weighted.yaml   # hours

P0 and P1 check the design: the weighted run's p is the scan's smallest 1:1 p (P3-U1's test), and
the scan reproduces P3-U1's stored LPs at p = d. T0 checks that P3-U5's tree runs still apply. G1-G3
are P3-U5's. The verdict is P3-U5's rule (scripts/gate_units/p3u5.py verdict) on the RNG runs at
small p and P3-U5's tree runs. The comparison was fixed in .audit/p3u6.tsv before the run: per
workload, oblivious and REPS "move" when the seed-mean T/t_nic at small p differs from P3-U5's by
more than MOVES and the two seed ranges do not overlap. p = d explains P3-U5's spray numbers when a
mode drops on two or more workloads; the verdict does not depend on p when the verdict word is the
same and no mode drops on two or more.
"""

import importlib.util
import json
from pathlib import Path

import numpy as np
import yaml

UNIT = "P3-U6"
REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "experiments/p3u6-weighted.yaml"
U5_RUN = REPO / "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"
P3U1_RUN = REPO / "results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json"
MOVES = 0.10
SPRAY = ("oblivious", "reps")


def _p3u5():
    spec = importlib.util.spec_from_file_location("p3u5_gate", Path(__file__).with_name("p3u5.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(gate, newest_result, notes) -> None:
    config = yaml.safe_load(CONFIG.read_text())
    p = config["design"]["p"]
    u5 = json.loads(U5_RUN.read_text())
    scan = newest_result("p3u6-p-scan")
    if scan is None:
        gate(UNIT, "P0 p is the smallest 1:1 p", False, "no result.json", "run experiments/p3u6-p-scan.yaml")
    else:
        by_p = {row["p"]: row for row in scan["result"]["by_p"]}
        same = {k: v for k, v in config["design"].items() if k != "p"} == scan["config"]["design"]
        below = by_p.get(p - 1)
        gate(UNIT, "P0 p is the smallest 1:1 p", same and scan["result"]["smallest_one_to_one"] == p
             and (below is None or not below["one_to_one"]),
             f"p {p}: worst LP r {by_p[p]['worst']:.4f}; p {p - 1}: {_worst(below)}; P3-U5's p "
             f"{u5['config']['design']['p']}: {_worst(by_p.get(u5['config']['design']['p']))}; same design {same}",
             "p = smallest p with worst r <= 1 + 1e-4, p - 1 above")
        stored = {(r["seed"], r["matrix"]): r for r in json.loads(P3U1_RUN.read_text())["result"]["lp_records"]
                  if (r["n"], r["d"], r["p"], r["h"]) == (232, 46, 46, 4)}
        mine = [r for r in scan["result"]["records"] if r["p"] == 46]
        equal = [r["r_feasible"] == stored[r["seed"], r["matrix"]]["r_feasible"]
                 and r["routing_sha"] == stored[r["seed"], r["matrix"]]["routing_sha"] for r in mine]
        gate(UNIT, "P1 the scan reproduces P3-U1's LPs at p = d", len(stored) == 6 and len(mine) == 6 and all(equal),
             f"{sum(equal)} of {len(mine)} LPs equal (r and routing) to the stored {len(stored)}", "6 of 6")

    tree_inputs = ("seeds", "sim", "workloads")
    same_tree = (all(u5["config"][k] == config[k] for k in tree_inputs)
                 and all(u5["config"]["design"][k] == config["design"][k] for k in ("gpus", "ports"))
                 and all({k: v for k, v in u5["config"]["modes"][m].items() if k != "fabrics"}
                         == {k: v for k, v in config["modes"][m].items() if k != "fabrics"} for m in SPRAY))
    tree = [r for r in u5["result"]["records"] if r["fabric"] == "fat_tree"]

    record = newest_result("p3u6-weighted")
    if record is None:
        gate(UNIT, "p3u6-weighted run", False, "no result.json", "run experiments/p3u6-weighted.yaml")
        return
    runs = record["result"]["records"]
    same_htsim = record["result"]["htsim_commit"] == u5["result"]["htsim_commit"]
    gate(UNIT, "T0 P3-U5's tree runs apply", same_tree and same_htsim and len(tree) == 18,
         f"same seeds, sim, workloads, GPUs, ports and tree modes {same_tree}; same htsim {same_htsim}; "
         f"{len(tree)} tree runs", "True, True, 18")
    illegal = sum(r["forwarding"]["illegal"] for r in runs)
    multi = sum(r["forwarding"]["multipath"] for r in runs)
    gate(UNIT, "G1 forwarding follows the routing, weights included", illegal == 0,
         f"{illegal} illegal (connection, link) entries over {len(runs)} runs", "0")
    gate(UNIT, "G2 one entropy is one path", multi == 0, f"{multi} multi-path single-entropy connections", "0")
    expected = sum(1 for f in ("rng", "fat_tree") for w in config["workloads"] for spec in config["modes"].values()
                   for _ in config["seeds"] if f in spec.get("fabrics", ["rng", "fat_tree"]))
    unfinished = sum(r["completion"]["unfinished"] for r in runs)
    gate(UNIT, "G3 every run present and every collective finished", len(runs) == expected and unfinished == 0,
         f"{len(runs)} of {expected} runs, {unfinished} unfinished connections", f"{expected}, 0")

    p3u5 = _p3u5()
    cells, word = p3u5.verdict(runs + tree)
    _, word_u5 = p3u5.verdict(u5["result"]["records"])
    gate(UNIT, "weighted-split rule applied (P3-U5's, pre-registered)", bool(cells), word, "rule in .audit/p3u6.tsv")
    for w, c in cells.items():
        notes.append(f"P3-U6 {w}: T oracle {p3u5._mmm(c['oracle'])}, reps {p3u5._mmm(c['reps'])} (read {c['read']}); "
                     f"W {c['W']} R {c['R']} N {c['N']}; agnostic {p3u5._mmm(c['agnostic'])}, "
                     f"single-16 {p3u5._mmm(c['single-16'])}")

    moved = compare(runs, u5["result"]["records"])
    drops = {m: sum(c["drop"] for c in moved if c["mode"] == m) for m in SPRAY}
    if word.split(" (")[0] != word_u5.split(" (")[0]:
        answer = f"verdict changed from {word_u5.split(' (')[0]}"
    elif max(drops.values()) >= 2:
        answer = "same verdict, but p = d inflated P3-U5's spray numbers"
    else:
        answer = "verdict does not depend on p"
    gate(UNIT, "p comparison applied (pre-registered)", len(moved) == 2 * len(p3u5.WORKLOADS),
         f"{answer}; drops on oblivious {drops['oblivious']}, REPS {drops['reps']} of {len(p3u5.WORKLOADS)} workloads",
         "rule in .audit/p3u6.tsv")
    for c in moved:
        notes.append(f"P3-U6 {c['workload']} {c['mode']}: T/t_nic p={p} {p3u5._mmm(c['small'])} vs P3-U5 p=46 "
                     f"{p3u5._mmm(c['u5'])}, ratio {c['ratio']:.3f}, moves {c['moves']}")
    for r in record["result"]["statics"]:
        if r["fabric"] == "rng":
            ph = r["phases"][0]
            notes.append(f"P3-U6 static {r['workload']} seed {r['seed']}: LP r {ph['lp_r']:.4f}, ECMP r {ph['ecmp_r']:.4f}, "
                         f"agnostic split r {ph['split_r'].get('agnostic', float('nan')):.4f}")
    for mode in dict.fromkeys(r["mode"] for r in runs):
        for w in p3u5.WORKLOADS:
            rs = [r for r in runs if r["workload"] == w and r["mode"] == mode]
            if rs:
                c = [r["completion"] for r in rs]
                notes.append(f"P3-U6 rng {w} {mode}: T/t_nic {p3u5._mmm([x['t_over_nic'] for x in c])}; split "
                             f"{p3u5._mmm([x['split_over_nic'] for x in c])}, max-min on paths "
                             f"{p3u5._mmm([x['fluid_over_nic'] for x in c])}; LP link gap L1 "
                             f"{p3u5._mmm([r['lp_gap']['l1'] for r in rs])}; fabric hops "
                             f"{p3u5._mmm([r['forwarding']['fabric_hops'] for r in rs])}")


def compare(runs: list[dict], u5_runs: list[dict]) -> list[dict]:
    """Oblivious and REPS T/t_nic on the RNG at small p against P3-U5's p = d, per workload."""
    def t(rs, w, m):
        return [r["completion"]["t_over_nic"] for r in rs if r["fabric"] == "rng" and r["workload"] == w and r["mode"] == m]

    out = []
    for w in _p3u5().WORKLOADS:
        for m in SPRAY:
            small, big = t(runs, w, m), t(u5_runs, w, m)
            if not small or not big:
                continue
            ratio = float(np.mean(small) / np.mean(big))
            apart = max(small) < min(big) or min(small) > max(big)
            moves = abs(ratio - 1) > MOVES and apart
            out.append({"workload": w, "mode": m, "small": small, "u5": big, "ratio": ratio, "moves": moves,
                        "drop": moves and ratio < 1})
    return out


def _worst(row) -> str:
    return "not scanned" if row is None else f"worst LP r {row['worst']:.4f} ({'1:1' if row['one_to_one'] else 'not 1:1'})"
