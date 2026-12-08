"""P3-U4 gates and the H3 verdict (phase3/PLAN.md section 3, brief section 3 H3).

Run first (needs third_party/uet-htsim/build.sh; the size check, then about 1.5 h on 8 workers):
    uv run rnglab run experiments/p3u4-steady-state.yaml
    uv run rnglab run experiments/p3u4-transport.yaml

G1 and G2 repeat the P3-U3 V1 and V2 checks on every run; a failure would contradict the U3
validation. The H3 rule, its thresholds and the seeds were fixed in .audit/p3u4.tsv before the
full run; `verdict` applies them as written. The verdict is a finding, so its row passes once the
rule could be applied, and the clauses are in the measured column and the notes.
"""

import numpy as np

UNIT = "P3-U4"
LOSES, RESTORES, QP_SHARE = 1.25, 1.10, 0.5  # clauses (a), (b), (c)
STEADY_TOL = 0.10
MULTIPATH = ("flowlet", "oblivious", "reps")
COLLECTIVES = ("ring", "all_to_all")


def check(gate, newest_result, notes) -> None:
    steady = newest_result("p3u4-steady-state")
    if steady is None:
        gate(UNIT, "p3u4-steady-state run", False, "no result.json", "run experiments/p3u4-steady-state.yaml")
    else:
        t = {(r["fabric"], r["workload"], r["mode"]): r["completion"]["t_over_nic"] for r in steady["result"]["records"]}
        change = {(f, w, m): v / t[f, f"{w}-half", m] - 1 for (f, w, m), v in t.items() if (f, f"{w}-half", m) in t}
        ok = bool(change) and all(abs(c) <= STEADY_TOL for c in change.values())
        gate(UNIT, "size check: T/t_nic at full vs half size", ok,
             ", ".join(f"{f} {w} {m} {c:+.1%}" for (f, w, m), c in sorted(change.items())), f"|.| <= {STEADY_TOL:.0%}")

    record = newest_result("p3u4-transport")
    if record is None:
        gate(UNIT, "p3u4-transport run", False, "no result.json", "run experiments/p3u4-transport.yaml")
        return
    config, runs = record["config"], record["result"]["records"]
    illegal = sum(r["forwarding"]["illegal"] for r in runs)
    multi = sum(r["forwarding"]["multipath"] for r in runs)
    gate(UNIT, "G1 forwarding follows the routing (U3 V1)", illegal == 0,
         f"{illegal} illegal (connection, link) entries over {len(runs)} runs", "0")
    gate(UNIT, "G2 one entropy is one path (U3 V2)", multi == 0, f"{multi} multi-path single-entropy connections", "0")
    expected = sum(1 for d in config["designs"] for _ in ("rng", "fat_tree") for w in config["workloads"]
                   for m, spec in config["modes"].items() for _ in config["seeds"]
                   if w in spec.get("workloads", [w]) and d in spec.get("designs", [d]))
    unfinished = sum(r["completion"]["unfinished"] for r in runs)
    gate(UNIT, "G3 every run present and every collective finished", len(runs) == expected and unfinished == 0,
         f"{len(runs)} of {expected} runs, {unfinished} unfinished connections", f"{expected}, 0")

    cells, word = verdict(runs, config["designs"])
    gate(UNIT, "H3 rule applied (pre-registered)", bool(cells), word, "rule in .audit/p3u4.tsv")
    for (design, workload), c in cells.items():
        notes.append(f"P3-U4 H3 {design} {workload}: (a) T(RNG,1)/T(FT,1) {_mmm(c['a'])} vs {LOSES} -> {c['a_ok']}; "
                     f"(b) B(RNG)/B(FT) {_mmm(c['b'])} vs {RESTORES} -> {c['b_ok']}; (c) 16-QP share of the RNG gap "
                     f"{c['c']:.2f} vs {QP_SHARE} -> {c['c_ok']}; template gaps P_RNG {c['p_rng']:+.0%} P_FT {c['p_ft']:+.0%}")
    _notes(runs, notes)


def verdict(runs: list[dict], designs) -> tuple[dict, str]:
    """Per (design, collective): the three clauses on seed means, per-seed paired ratios for the
    noise call, and the overall word the registered rule gives."""
    t = {}
    for r in runs:
        t.setdefault((r["design"], r["workload"], r["fabric"], r["mode"]), {})[r["seed"]] = r["completion"]["t_over_nic"]
    cells = {}
    for design in designs:
        for workload in COLLECTIVES:
            get = lambda f, m: t.get((design, workload, f, m))  # noqa: E731
            if any(get(f, m) is None for f in ("rng", "fat_tree") for m in ("single-1", "single-16", *MULTIPATH)):
                continue
            seeds = sorted(get("rng", "single-1"))
            mean = lambda f, m: float(np.mean([get(f, m)[s] for s in seeds]))  # noqa: E731
            best = {f: min(MULTIPATH, key=lambda m: mean(f, m)) for f in ("rng", "fat_tree")}
            a = [get("rng", "single-1")[s] / get("fat_tree", "single-1")[s] for s in seeds]
            b = [get("rng", best["rng"])[s] / get("fat_tree", best["fat_tree"])[s] for s in seeds]
            b_rng, b_ft = mean("rng", best["rng"]), mean("fat_tree", best["fat_tree"])
            one, sixteen = mean("rng", "single-1"), mean("rng", "single-16")
            gap = one - b_rng
            c = (one - sixteen) / gap if gap > 0 else float("inf")
            a_mean, b_mean = mean("rng", "single-1") / mean("fat_tree", "single-1"), b_rng / b_ft
            cells[design, workload] = {
                "a": a, "b": b, "c": c, "best": best,
                "a_ok": _call(a_mean >= LOSES, a, LOSES), "b_ok": _call(b_mean <= RESTORES, b, RESTORES),
                "c_ok": "holds" if c >= QP_SHARE else "fails",
                "p_rng": one / b_rng - 1, "p_ft": mean("fat_tree", "single-1") / b_ft - 1,
                "holds": a_mean >= LOSES and b_mean <= RESTORES and c >= QP_SHARE,
            }
    if not cells:
        return cells, "no complete cell"
    sparse = [cells.get(("sparse", w)) for w in COLLECTIVES]
    if len(cells) == 4 and all(c["holds"] for c in cells.values()):
        word = "HOLDS"
    elif all(sparse) and all(c["holds"] for c in sparse):
        word = "HOLDS ON SPARSE"
    elif all(sparse) and all(c["a_ok"].startswith("holds") and c["c_ok"] == "holds" for c in sparse):
        word = "PARTIAL: single path loses parity and QPs recover, but multipath stops short of the tree (b)"
    elif all(sparse) and all(c["a_ok"].startswith("fails") for c in sparse):
        word = "REJECTED: single path keeps parity on the sparse design (a)"
    else:
        failing = [f"{d} {w} " + "".join(k for k in "abc" if not c[f"{k}_ok"].startswith("holds"))
                   for (d, w), c in cells.items() if not c["holds"]]
        word = "MIXED: failing " + "; ".join(failing)
    return cells, word


def _call(ok: bool, per_seed: list, threshold: float) -> str:
    straddles = min(per_seed) < threshold < max(per_seed)
    return ("holds" if ok else "fails") + (" (within noise)" if straddles else "")


def _notes(runs: list[dict], notes: list) -> None:
    groups: dict = {}
    for r in runs:
        groups.setdefault((r["design"], r["fabric"], r["workload"], r["mode"]), []).append(r)
    for (design, fabric, workload, mode), rs in groups.items():
        c = lambda k: _mmm([r["completion"][k] for r in rs])  # noqa: E731
        s = lambda k: _mmm([r["slowest"][k] for r in rs])  # noqa: E731
        i = lambda k: _mmm([r["imbalance"][k] for r in rs])  # noqa: E731
        coupled = f", step-coupled {c('fluid_coupled_over_nic')}" if "fluid_coupled_over_nic" in rs[0]["completion"] else ""
        stalled = f", stalled pairs {s('stalled')}" if "stalled" in rs[0]["slowest"] else ""
        notes.append(f"P3-U4 {design} {fabric} {workload} {mode}: T/t_nic {c('t_over_nic')} (LP {c('lp_over_nic')}, "
                     f"ECMP {c('ecmp_over_nic')}, its paths' busiest link {c('paths_over_nic')}, max-min on its paths "
                     f"{c('fluid_over_nic')}{coupled}); slowest pair {s('sim')} (LP {s('lp')}, ECMP {s('ecmp')}, "
                     f"max-min {s('fluid')}{stalled}); link max/mean {i('sim')} (LP {i('lp')}, ECMP {i('ecmp')})")


def _mmm(values) -> str:
    v = np.asarray(values, dtype=float)
    return f"{v.mean():.2f} [{v.min():.2f}, {v.max():.2f}]"
