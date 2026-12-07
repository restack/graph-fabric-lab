"""U6 gates (phase1/PLAN.md section 4): fat tree, up-down routing and the Figure 13 direction.

Run the config first:

    uv run rnglab run experiments/u6-figure13.yaml

Targets fixed before the full run (.audit/u6.tsv):
- f = 1 matchings within 0.2 of 3 for both fabrics. The RNG permutation LP at this scale
  probed at 3.14 for every p >= 10, so 0.2 was chosen after that probe.
- f = 1 clique and hubs on the fat tree equal 3 (T - a) / (T - 1), T ToRs in pods of a: the
  share of all-to-all traffic that stays inside a pod crosses no aggregation-spine link.
  8 pods of 24 give 2.639; the paper's 2.92 fits about 27-ToR pods out of 960.
- Direction (brief section 7 stops on a reversal), on the mean LP curves: clique and hubs,
  fat tree <= RNG at every f < 0.1 and RNG below at every f >= 0.5; matchings, fat tree below
  at every f <= 0.2 and RNG below at every f >= 0.6. Each pattern crosses once. The crossover
  f and the RNG advantage are reported against the paper's readings, not gated.
LP r carries PDLP's 1e-5 tolerance, so "<=" allows 0.005.
"""

import subprocess
import sys
from pathlib import Path

from rnglab.costs import fat_tree as fat_tree_counts
from rnglab.model import design

REPO = Path(__file__).resolve().parents[2]
SLACK = 0.005
LP_HOUR = 3600.0


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_u6_fattree.py"],
                           cwd=REPO, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate("U6", "hand-counted fat trees and up-down routing", tests.returncode == 0, summary,
         "tests/test_u6_fattree.py exit 0")

    record = newest_result("u6-figure13")
    if record is None:
        gate("U6", "u6-figure13 run", False, "no result.json", "run experiments/u6-figure13.yaml")
        return
    res, cfg = record["result"], record["config"]
    ft, rng, checks = res["fat_tree"], res["rng"], res["checks"]

    counts = fat_tree_counts(res["servers"], ft["ports"], ft["oversub"])
    built = (ft["tor"], ft["aggregation"], ft["spine"])
    gate("U6", "fat tree verify and switch counts", checks["fat_tree/0"]["verify_ok"]
         and built == (counts.tor, counts.aggregation, counts.spine),
         f"verify ok={checks['fat_tree/0']['verify_ok']}, built {built[0]}+{built[1]}+{built[2]}={ft['switches']}",
         f"verify ok, costs.fat_tree {counts.tor:g}+{counts.aggregation:g}+{counts.spine:g}")

    plan = design(res["servers"], ft["ports"], ft["oversub"], h=rng["h"])
    rng_checks = [v for k, v in checks.items() if k.startswith("rng/")]
    same_tors = {(c["tors"], tuple(c["capacity"])) for c in checks.values()}
    gate("U6", "RNG verify, section 7.4 design, same ToRs",
         all(c["verify_ok"] for c in rng_checks) and (rng["n"], rng["d"], rng["p"]) == (plan.n, plan.d, plan.p_min)
         and len(same_tors) == 1,
         f"{len(rng_checks)} graphs verify ok={all(c['verify_ok'] for c in rng_checks)}, n={rng['n']} d={rng['d']} "
         f"p={rng['p']} h={rng['h']}; ToRs and capacity {sorted(same_tors)}",
         f"n={plan.n} d={plan.d} p_min={plan.p_min}; one ToR count and capacity")

    lp = res["lp"]
    statuses = sorted({s for v in lp.values() for s in v["status"]})
    slowest = max(v["wall_s"]["max"] for v in lp.values())
    gate("U6", "LP status and time", statuses == ["Optimal"] and slowest < LP_HOUR,
         f"status {statuses}, distinct LPs {sum(v['distinct'] for v in lp.values())}, wall max {slowest:.0f} s, "
         f"peak RSS max {max(v['peak_rss_mb_max'] for v in lp.values()):.0f} MB, r_feasible/r max "
         f"{max(v['feasible_over_r_max'] for v in lp.values()):.6f}", "all Optimal, every LP under 1 h")

    curves = res["curves"]
    for fabric in ("fat_tree", "rng"):
        m1 = _at(curves["matchings"][fabric], 1.0)
        gate("U6", f"f=1 matchings, {fabric}", abs(m1["lp"]["mean"] - 3) <= 0.2, _stat(m1["lp"]),
             "3 +-0.2 (worst-case 3:1 design)")
    pod_bound = 3 * (ft["tor"] - ft["tors_per_pod"]) / (ft["tor"] - 1)
    for pattern in ("clique", "hubs"):
        p1 = _at(curves[pattern]["fat_tree"], 1.0)
        gate("U6", f"f=1 {pattern}, fat tree", abs(p1["lp"]["mean"] - pod_bound) <= 0.01, _stat(p1["lp"]),
             f"3(T-a)/(T-1) = {pod_bound:.3f} +-0.01 (paper 2.92 at 960 ToRs)")

    worst_gap = max(abs(p["ecmp_over_lp"][k] - 1) for pts in (c["fat_tree"] for c in curves.values())
                    for p in pts for k in ("min", "max"))
    gate("U6", "fat tree LP equals ECMP", worst_gap <= 1e-3, f"max |ECMP/LP - 1| {worst_gap:.2e} over every matrix",
         "<= 1e-3 (even up-down split meets the pod cut bound)")

    rules = {"clique": (lambda f: f < 0.1, lambda f: f >= 0.5), "hubs": (lambda f: f < 0.1, lambda f: f >= 0.5),
             "matchings": (lambda f: f <= 0.2, lambda f: f >= 0.6)}
    targets = {"clique": "FT <= RNG at f < 0.1, RNG < FT at f >= 0.5, one crossing",
               "hubs": "FT <= RNG at f < 0.1, RNG < FT at f >= 0.5, one crossing",
               "matchings": "FT < RNG at f <= 0.2, RNG < FT at f >= 0.6, one crossing"}
    summary = res["summary"]
    for pattern, (low, high) in rules.items():
        ft_pts, rng_pts = curves[pattern]["fat_tree"], curves[pattern]["rng"]
        pairs = list(zip(ft_pts, rng_pts))
        strict = pattern == "matchings"
        low_ok = all((a["lp"]["mean"] < b["lp"]["mean"]) if strict else (a["lp"]["mean"] <= b["lp"]["mean"] + SLACK)
                     for a, b in pairs if low(a["f"]))
        high_ok = all(b["lp"]["mean"] < a["lp"]["mean"] for a, b in pairs if high(a["f"]))
        ours, paper = summary[pattern]["ours"], summary[pattern]["paper"]
        once = len(ours["crossover_f"]) == 1 and not ours["back_below_f"]
        gate("U6", f"direction, {pattern}", low_ok and high_ok and once,
             f"low f ok={low_ok}, high f ok={high_ok}, crossover f {_fs(ours['crossover_f'])} "
             f"(paper {_fs(paper['crossover_f'])})", targets[pattern])

    for pattern in ("clique", "hubs", "matchings"):
        ours, paper = summary[pattern]["ours"], summary[pattern]["paper"]
        notes.append(
            f"U6 {pattern}: RNG r below fat tree by at most {100 * ours['rng_lower_max']['value']:.1f}% "
            f"(f={ours['rng_lower_max']['f']:g}; paper reading {100 * paper['rng_lower_max']['value']:.1f}% at "
            f"f={paper['rng_lower_max']['f']:g}), at f=1 {100 * ours['at_f1']['rng_lower']:.1f}% "
            f"(paper {100 * paper['at_f1']['rng_lower']:.1f}%, text 'as much as 30%'); fat tree below RNG by at "
            f"most {100 * ours['fat_tree_lower_max']['value']:.1f}% (f={ours['fat_tree_lower_max']['f']:g}; paper "
            f"{100 * paper['fat_tree_lower_max']['value']:.1f}%)")
    for fabric in ("fat_tree", "rng"):
        ratios = [p["ecmp_over_lp"]["mean"] for c in curves.values() for p in c[fabric]]
        notes.append(f"U6 {fabric}: ECMP/LP per (pattern, f) mean from {min(ratios):.2f} to {max(ratios):.2f}; "
                     f"LP wall {_stat(lp[fabric]['wall_s'], 1)} s over {lp[fabric]['distinct']} distinct LPs, "
                     f"largest {lp[fabric]['columns_max']} columns")
    notes.append(f"U6 switch saving {100 * res['switch_saving']:.2f}% at {res['servers']} servers "
                 f"({ft['switches']} vs {rng['switches']} switches; paper 45% at 61,440); run {record['run']}, "
                 f"{record['elapsed_s'] / 60:.1f} min, {len(cfg['seeds'])} seeds x {cfg['matrices']} matrices per f")


def _at(points, f):
    return next(p for p in points if abs(p["f"] - f) < 1e-9)


def _stat(stat, digits=3) -> str:
    return f"{stat['mean']:.{digits}f} [{stat['min']:.{digits}f}, {stat['max']:.{digits}f}]"


def _fs(values) -> str:
    return "[" + ", ".join(f"{v:.3f}" for v in values) + "]"
