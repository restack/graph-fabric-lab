"""P3-U5 gates and the weighted-split verdict (phase3/PLAN.md section 7).

Run first (needs third_party/uet-htsim/build.sh):
    uv run rnglab run experiments/p3u5-regression-u3.yaml    # about 1 minute
    uv run rnglab run experiments/p3u5-regression-u4.yaml    # about 25 minutes
    uv run rnglab run experiments/p3u5-lp-check.yaml         # seconds
    uv run rnglab run experiments/p3u5-weighted.yaml         # hours

R1 and R2 are the regression gate: with every weight 1 the weighted pick must reproduce the stored
P3-U3 and P3-U4 records number for number (wall time and checkpoint keys aside). C1 is the
small-graph LP check, tolerances fixed in .audit/p3u5.tsv before its first run. The decision rule
was fixed in .audit/p3u5.tsv before the full run; `verdict` applies it as written, so its row
passes once the rule could be applied and the outcome is in the measured column.
"""

import json
from pathlib import Path

import numpy as np

UNIT = "P3-U5"
REPO = Path(__file__).resolve().parents[2]
U3_STORED = REPO / "results/p3u3-htsim-validation/20261208T033637Z-305afb2/result.json"
U4_STORED = REPO / "results/p3u4-transport/20261208T052445Z-c4f3b90/result.json"
VOLATILE = {"wall_s", "process_s", "key", "from_checkpoint"}
CHECK_L1, CHECK_PEAK, CHECK_WRITTEN = 0.03, 0.05, 1e-3
REACHES, MISSES = 1.15, 1.30  # the rule's thresholds on T / t_nic
TREE_OK = 1.10  # above this the tree itself is transport-limited and the rule reads T_RNG / T_tree
WORKLOADS = ("ring", "all_to_all", "permutation")


def check(gate, newest_result, notes) -> None:
    for name, stored, key in (("u3", U3_STORED, ("fabric", "seed", "mode")),
                              ("u4", U4_STORED, ("design", "fabric", "workload", "mode", "seed"))):
        record = newest_result(f"p3u5-regression-{name}")
        if record is None:
            gate(UNIT, f"R {name} regression run", False, "no result.json", f"run experiments/p3u5-regression-{name}.yaml")
            continue
        old = {tuple(r[k] for k in key): r for r in json.loads(stored.read_text())["result"]["records"]}
        new = record["result"]["records"]
        diffs = [(tuple(r[k] for k in key), d) for r in new for d in _diff(r, old.get(tuple(r[k] for k in key)))]
        gate(UNIT, f"R{1 if name == 'u3' else 2} weight 1 reproduces P3-{name.upper()}",
             bool(new) and not diffs and all(tuple(r[k] for k in key) in old for r in new),
             f"{len(new)} records, {len(diffs)} differing fields" + (f", e.g. {diffs[0]}" if diffs else ""),
             "every field equal but wall time")

    lp = newest_result("p3u5-lp-check")
    if lp is None:
        gate(UNIT, "C1 small-graph LP check run", False, "no result.json", "run experiments/p3u5-lp-check.yaml")
    else:
        rs = lp["result"]["records"]
        ok = bool(rs) and all(r["realized"]["l1_gap"] <= CHECK_L1 and abs(r["realized"]["peak_gap"]) <= CHECK_PEAK
                              and r["written"]["l1_gap"] <= CHECK_WRITTEN and r["ones_equal_none"] and r["illegal"] == 0
                              for r in rs)
        gate(UNIT, "C1 LP weights put the LP's loads on the links", ok,
             f"{len(rs)} runs: L1 {_span([r['realized']['l1_gap'] for r in rs])}, peak "
             f"{_span([r['realized']['peak_gap'] for r in rs])}, written L1 {max(r['written']['l1_gap'] for r in rs):.1e}, "
             f"all-1 file = no file {all(r['ones_equal_none'] for r in rs)}",
             f"L1 <= {CHECK_L1}, |peak| <= {CHECK_PEAK}, written <= {CHECK_WRITTEN}, equal, 0 illegal")


    record = newest_result("p3u5-weighted")
    if record is None:
        gate(UNIT, "p3u5-weighted run", False, "no result.json", "run experiments/p3u5-weighted.yaml")
        return
    config, runs = record["config"], record["result"]["records"]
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
    cells, word = verdict(runs)
    gate(UNIT, "weighted-split rule applied (pre-registered)", bool(cells), word, "rule in .audit/p3u5.tsv")
    for w, c in cells.items():
        notes.append(f"P3-U5 {w}: T oracle {_mmm(c['oracle'])}, reps {_mmm(c['reps'])} (read {c['read']}); "
                     f"W {c['W']} R {c['R']} N {c['N']}; agnostic {_mmm(c['agnostic'])}, single-16 {_mmm(c['single-16'])}")
    _notes(runs, record["result"], notes)


def verdict(runs: list[dict]) -> tuple[dict, str]:
    """The rule of .audit/p3u5.tsv on seed means of T / t_nic per RNG workload and mode."""
    def t(fabric, workload, mode):
        return [r["completion"]["t_over_nic"] for r in runs
                if r["fabric"] == fabric and r["workload"] == workload and r["mode"] == mode]

    cells = {}
    for w in WORKLOADS:
        if not t("rng", w, "oracle") or not t("rng", w, "reps"):
            continue
        tree = min(np.mean(t("fat_tree", w, m)) for m in ("oblivious", "reps") if t("fat_tree", w, m))
        scale = tree if tree > TREE_OK else 1.0
        c = {m: [x / scale for x in t("rng", w, m)] for m in ("oracle", "reps", "agnostic", "single-16")}
        o, p = np.mean(c["oracle"]), np.mean(c["reps"])
        c |= {"read": f"T_RNG / T_tree {tree:.3f}" if scale != 1.0 else "T / t_nic",
              "W": _label(o <= REACHES and p >= MISSES, c["oracle"], REACHES, c["reps"], MISSES),
              "R": _label(p <= REACHES, c["reps"], REACHES), "N": _label(o > MISSES, c["oracle"], MISSES)}
        c |= {"w": o <= REACHES and p >= MISSES, "r": p <= REACHES, "n": o > MISSES}
        cells[w] = c
    count = {k: sum(c[k] for c in cells.values()) for k in ("w", "r", "n")}
    if len(cells) < len(WORKLOADS):
        return cells, f"incomplete: {len(cells)} of {len(WORKLOADS)} workloads"
    if count["r"] >= 2:
        word = "LOAD-AWARE ENOUGH"
    elif count["w"] >= 2:
        word = "WEIGHTS NEEDED"
    elif count["n"] >= 2:
        word = "NEITHER"
    else:
        word = "MIXED"
    return cells, f"{word} (W on {count['w']}, R on {count['r']}, N on {count['n']} of {len(cells)} workloads)"


def _label(holds: bool, xs, x_threshold, ys=None, y_threshold=None) -> str:
    """holds, plus 'within noise' when a seed range crosses its threshold."""
    crosses = min(xs) <= x_threshold < max(xs) or (ys is not None and min(ys) < y_threshold <= max(ys))
    return f"{holds}{' (within noise)' if crosses else ''}"


def _notes(runs: list[dict], result: dict, notes: list) -> None:
    for a in result["agnostic"].values():
        notes.append(f"P3-U5 agnostic LP seed {a['seed']}: uniform all-to-all r {a['r']:.4f}, {a['columns']} columns, "
                     f"{a['lp_s']:.0f} s")
    for fabric in ("rng", "fat_tree"):
        for w in WORKLOADS:
            for mode in dict.fromkeys(r["mode"] for r in runs):
                rs = [r for r in runs if r["fabric"] == fabric and r["workload"] == w and r["mode"] == mode]
                if not rs:
                    continue
                c = [r["completion"] for r in rs]
                notes.append(f"P3-U5 {fabric} {w} {mode}: T/t_nic {_mmm([x['t_over_nic'] for x in c])}; LP "
                             f"{_mmm([x['lp_over_nic'] for x in c])}, ECMP {_mmm([x['ecmp_over_nic'] for x in c])}, split "
                             f"{_mmm([x['split_over_nic'] for x in c])}, max-min on paths "
                             f"{_mmm([x['fluid_over_nic'] for x in c])}; LP link gap L1 "
                             f"{_mmm([r['lp_gap']['l1'] for r in rs])}; imbalance {_mmm([r['imbalance']['sim'] for r in rs])}")


def _mmm(values) -> str:
    return f"{np.mean(values):.3f} [{min(values):.3f}, {max(values):.3f}]" if values else "none"


def _diff(new: dict, old: dict | None, path: str = "") -> list[str]:
    if old is None:
        return [f"{path or 'record'} missing from the stored run"]
    out = []
    for k in set(new) | set(old):
        if k in VOLATILE:
            continue
        a, b = new.get(k), old.get(k)
        if isinstance(a, dict) and isinstance(b, dict):
            out += _diff(a, b, f"{path}.{k}")
        elif a != b and not (isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b)):
            out.append(f"{path}.{k}: {a!r} != {b!r}")
    return out


def _span(values) -> str:
    return f"[{min(values):+.4f}, {max(values):+.4f}]" if values else "none"
