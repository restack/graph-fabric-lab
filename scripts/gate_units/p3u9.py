"""P3-U9 gates: switch-local spray weights against P3-U5's modes, and the sensitivity of the main
results to link speed, message size and switch queue size.

Run first (needs third_party/uet-htsim/build.sh):
    uv run rnglab run experiments/p3u9-distributed.yaml    # about 1 hour
    uv run rnglab run experiments/p3u9-sensitivity.yaml    # about 2 hours

R is the regression gate: mode equal (all-equal weights on every row) must reproduce P3-U5's stored
oblivious runs field for field. G1-G3 are P3-U5's, on both runs. The Part A rule and the Part B rule
were fixed in .audit/p3u9.tsv before the runs; `part_a` and `part_b` apply them as written, so their
rows pass once the rule could be applied and the outcome is in the measured column.
"""

import importlib.util
import json
from pathlib import Path

import numpy as np

from rnglab import attachment, local_weights, oversub
from rnglab.experiments import htsim_weighted as hw

UNIT = "P3-U9"
REPO = Path(__file__).resolve().parents[2]
U5_RUN = REPO / "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"
SCHEMES = ("shortest", "hose")
COLLECTIVES = ("ring", "all_to_all")
CLOSES, BEATS_REPS = 1.15, 0.10
ORDER_GAP = 0.10  # Part B: base gaps above this must keep their sign
WORDS = ("NO", "PARTLY", "CLOSES")
# Fields that differ by construction between the equal mode and P3-U5's oblivious runs.
LABELS = {"wall_s", "process_s", "lp_s", "key", "from_checkpoint", "mode", "weights", "variant", "split_r",
          "split_over_nic"}


def _p3u5():
    spec = importlib.util.spec_from_file_location("p3u5_gate", Path(__file__).with_name("p3u5.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(gate, newest_result, notes) -> None:
    p3u5 = _p3u5()
    u5 = json.loads(U5_RUN.read_text())["result"]["records"]
    record = newest_result("p3u9-distributed")
    if record is None:
        gate(UNIT, "p3u9-distributed run", False, "no result.json", "run experiments/p3u9-distributed.yaml")
        return
    runs = record["result"]["records"]
    old = {(r["fabric"], r["workload"], r["seed"]): r for r in u5 if r["mode"] == "oblivious"}
    equal = [r for r in runs if r["mode"] == "equal"]
    diffs = [((r["workload"], r["seed"]), d) for r in equal
             for d in p3u5._diff(_drop(r), _drop(old.get((r["fabric"], r["workload"], r["seed"]))))]
    gate(UNIT, "R all-equal weights reproduce P3-U5's oblivious runs", len(equal) == 2 and not diffs,
         f"{len(equal)} runs, {len(diffs)} differing fields" + (f", e.g. {diffs[0]}" if diffs else "")
         + (f"; events {[r['sim']['events'] for r in equal]}" if equal else ""), "2 runs, every field equal")
    _forwarding(gate, "Part A", record, runs)

    cells, word, best = part_a(runs, u5)
    gate(UNIT, "Part A rule applied (pre-registered)", bool(cells), word, "rule in .audit/p3u9.tsv")
    for (scheme, w), c in cells.items():
        notes.append(f"P3-U9 A {scheme} {w}: T {p3u5._mmm(c['t'])}, REPS {p3u5._mmm(c['reps'])} ({c['read']}); "
                     f"closes {c['closes']}, beats REPS by 0.10 {c['beats']}")
    _table(notes, "A", runs + [r for r in u5 if r["mode"] != "single-16"], p3u5)

    sens = newest_result("p3u9-sensitivity")
    if sens is None:
        gate(UNIT, "p3u9-sensitivity run", False, "no result.json", "run experiments/p3u9-sensitivity.yaml")
        return
    sruns = sens["result"]["records"]
    _replay_local(gate, [record, sens])
    _forwarding(gate, "Part B", sens, sruns)
    scheme = next(m for m in sens["config"]["modes"] if m in SCHEMES)
    gate(UNIT, "Part B runs Part A's best scheme", scheme == best, f"Part B runs {scheme}, Part A's best {best}", best)
    rows = part_b(sruns, u5, runs, scheme)
    held = [v for v, r in rows.items() if v != "base" and r["holds"]]
    gate(UNIT, "Part B rule applied (pre-registered)", len(rows) > 1,
         f"holds under {len(held)} of {len(rows) - 1} variants: " + "; ".join(
             f"{v} H1 {r['h1']} H2 {r['h2']} H3 {r['h3']}" for v, r in rows.items() if v != "base"),
         "rule in .audit/p3u9.tsv")
    for v, r in rows.items():
        notes.append(f"P3-U9 B {v}: verdict {r['verdict']}; {scheme} {r['part_a']}; T " + ", ".join(
            f"{w} " + " ".join(f"{m} {t:.3f}" for m, t in r["t"][w].items()) for w in r["t"])
            + (f"; order flips {r['flips']}" if r["flips"] else ""))


def part_a(runs: list[dict], u5: list[dict]) -> tuple[dict, str, str]:
    """The Part A rule of .audit/p3u9.tsv: per scheme a word from ring and all-to-all, tree-corrected
    as in P3-U5; the verdict is the best word, ties broken by the lower mean T."""
    p3u5, scale = _p3u5(), _tree_scale(u5)
    cells, words = {}, {}
    for scheme in SCHEMES:
        for w in COLLECTIVES:
            t = [x / scale[w] for x in _t(runs, "rng", w, scheme)]
            reps = [x / scale[w] for x in _t(u5, "rng", w, "reps")]
            if not t or not reps:
                continue
            c = {"t": t, "reps": reps, "read": f"T_RNG / T_tree {scale[w]:.3f}" if scale[w] != 1.0 else "T / t_nic"}
            c |= {"closes": p3u5._label(np.mean(t) <= CLOSES, t, CLOSES),
                  "beats": p3u5._label(np.mean(t) <= np.mean(reps) - BEATS_REPS, t, np.mean(reps) - BEATS_REPS),
                  "c": np.mean(t) <= CLOSES, "b": np.mean(t) <= np.mean(reps) - BEATS_REPS}
            cells[scheme, w] = c
        mine = [cells[scheme, w] for w in COLLECTIVES if (scheme, w) in cells]
        if len(mine) == len(COLLECTIVES):
            words[scheme] = ("CLOSES" if all(c["c"] for c in mine) else "PARTLY" if all(c["b"] for c in mine)
                             else "NO", float(np.mean([np.mean(c["t"]) for c in mine])))
    if len(words) < len(SCHEMES):
        return cells, f"incomplete: {len(words)} of {len(SCHEMES)} schemes", ""
    best = max(words, key=lambda s: (WORDS.index(words[s][0]), -words[s][1]))
    detail = ", ".join(f"{s} {w} (mean T {t:.3f})" for s, (w, t) in words.items())
    return cells, f"{words[best][0]} with {best}; {detail}", best


def part_b(sruns: list[dict], u5: list[dict], a_runs: list[dict], scheme: str) -> dict:
    """The Part B rule of .audit/p3u9.tsv at seed 1: H1 verdict word, H2 the scheme's Part A word,
    H3 the order of the four RNG modes where the base gap exceeds ORDER_GAP."""
    p3u5 = _p3u5()
    modes = ("oblivious", "reps", "oracle", scheme)
    base = [r for r in u5 if r["seed"] == 1 and ((r["fabric"] == "rng" and r["mode"] in modes[:3])
                                                 or (r["fabric"] == "fat_tree" and r["mode"] == "reps"))]
    base += [r for r in a_runs if r["seed"] == 1 and r["mode"] == scheme]
    by_variant = {"base": base}
    for r in sruns:
        if r["seed"] == 1:
            by_variant.setdefault(r["variant"], []).append(r)
    rows = {}
    for v, rs in by_variant.items():
        have = {r["workload"] for r in rs}
        carried = [r for r in base if r["workload"] not in have]  # size variants: the base permutation
        _, verdict = p3u5.verdict(rs + carried)
        tree = {w: _t(rs, "fat_tree", w, "reps")[0] for w in COLLECTIVES}
        scale = {w: t if t > p3u5.TREE_OK else 1.0 for w, t in tree.items()}
        t_s = {w: _t(rs, "rng", w, scheme)[0] / scale[w] for w in COLLECTIVES}
        t_r = {w: _t(rs, "rng", w, "reps")[0] / scale[w] for w in COLLECTIVES}
        word = ("CLOSES" if all(t_s[w] <= CLOSES for w in COLLECTIVES)
                else "PARTLY" if all(t_s[w] <= t_r[w] - BEATS_REPS for w in COLLECTIVES) else "NO")
        t = {w: {m: _t(rs, "rng", w, m)[0] for m in modes if _t(rs, "rng", w, m)} | (
            {"tree reps": _t(rs, "fat_tree", w, "reps")[0]} if _t(rs, "fat_tree", w, "reps") else {})
            for w in p3u5.WORKLOADS if w in have}
        rows[v] = {"verdict": verdict.split(" (")[0], "part_a": word, "t": t}
    ref = rows["base"]
    for v, row in rows.items():
        flips = [f"{w} {a}<{b}" for w in row["t"] for a in modes for b in modes
                 if a in ref["t"][w] and b in ref["t"][w] and a in row["t"][w] and b in row["t"][w]
                 and ref["t"][w][b] - ref["t"][w][a] > ORDER_GAP and row["t"][w][a] >= row["t"][w][b]]
        row |= {"h1": row["verdict"] == ref["verdict"], "h2": row["part_a"] == ref["part_a"], "h3": not flips,
                "flips": flips}
        row["holds"] = row["h1"] and row["h2"] and row["h3"]
    return rows


def _tree_scale(u5: list[dict]) -> dict:
    p3u5 = _p3u5()
    out = {}
    for w in p3u5.WORKLOADS:
        tree = min(np.mean(_t(u5, "fat_tree", w, m)) for m in ("oblivious", "reps"))
        out[w] = tree if tree > p3u5.TREE_OK else 1.0
    return out


def _t(runs, fabric, workload, mode) -> list[float]:
    return [r["completion"]["t_over_nic"] for r in sorted(runs, key=lambda r: r["seed"])
            if r["fabric"] == fabric and r["workload"] == workload and r["mode"] == mode]


def _drop(value):
    if isinstance(value, dict):
        return {k: _drop(v) for k, v in value.items() if k not in LABELS}
    if isinstance(value, list):
        return [_drop(v) for v in value]
    return value


def _forwarding(gate, part, record, runs) -> None:
    config = record["config"]
    illegal = sum(r["forwarding"]["illegal"] for r in runs)
    multi = sum(r["forwarding"]["multipath"] for r in runs)
    gate(UNIT, f"G1 {part} forwarding follows the routing, weights included", illegal == 0,
         f"{illegal} illegal (connection, link) entries over {len(runs)} runs", "0")
    gate(UNIT, f"G2 {part} one entropy is one path", multi == 0, f"{multi} multi-path single-entropy connections", "0")
    variants = config.get("variants", {"base": {}})
    expected = sum(1 for var in variants.values() for f in ("rng", "fat_tree") for w in config["workloads"]
                   for spec in config["modes"].values() for s in config["seeds"]
                   if f in spec.get("fabrics", ["rng", "fat_tree"]) and w in spec.get("workloads", [w])
                   and s in spec.get("seeds", [s]) and w in var.get("workloads", [w]))
    unfinished = sum(r["completion"]["unfinished"] for r in runs)
    gate(UNIT, f"G3 {part} every run present and every collective finished",
         len(runs) == expected and unfinished == 0,
         f"{len(runs)} of {expected} runs, {unfinished} unfinished connections", f"{expected}, 0")


def _table(notes, part, runs, p3u5) -> None:
    for w in p3u5.WORKLOADS:
        for mode in dict.fromkeys(r["mode"] for r in runs):
            rs = [r for r in runs if r["fabric"] == "rng" and r["workload"] == w and r["mode"] == mode]
            if rs:
                c = [r["completion"] for r in rs]
                notes.append(f"P3-U9 {part} rng {w} {mode}: T/t_nic {p3u5._mmm([x['t_over_nic'] for x in c])}; split "
                             f"{p3u5._mmm([x['split_over_nic'] for x in c])}, max-min on paths "
                             f"{p3u5._mmm([x['fluid_over_nic'] for x in c])}; LP {p3u5._mmm([x['lp_over_nic'] for x in c])}, "
                             f"ECMP {p3u5._mmm([x['ecmp_over_nic'] for x in c])}; fabric hops "
                             f"{p3u5._mmm([r['forwarding']['fabric_hops'] for r in rs])}; slowest pair "
                             f"{p3u5._mmm([r['slowest']['sim'] for r in rs])}")


def _replay_local(gate, records):
    """Recompute each requested P3-U9 split directly, bypassing the shared checkpoint."""
    gaps = []
    for run in records:
        config = run["config"]
        design = json.dumps(config["design"], sort_keys=True)
        for seed in run["seeds"]:
            topo, att, routing = hw._fabric(design, "rng", seed)
            splits = {k: local_weights.split(topo, routing, spec) for k, spec in config["weightings"].items()}
            for row in run["result"]["statics"]:
                if row["fabric"] != "rng" or row["seed"] != seed:
                    continue
                spec = hw._spec(config, row["workload"], row["size_scale"])
                phases, _ = hw._workload(att, topo.n, spec, 1, seed)
                demand = attachment.switch_traffic(att, phases[0])
                for name, split in splits.items():
                    actual = oversub.split_load(topo, routing, demand, split).r
                    stored = row["phases"][0]["split_r"].get(name, float("inf"))
                    gaps.append(abs(actual - stored))
    gate(UNIT, "local split loads without checkpoints", len(gaps) == 34 and max(gaps) < 1e-9,
         f"{len(gaps)} comparisons, max gap {max(gaps, default=float('inf')):.2g}",
         "27 distributed and 7 sensitivity static loads, absolute error < 1e-9")
