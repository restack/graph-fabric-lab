"""U6b gates: Figure 13's matchings panel at the paper's scale, 960 ToRs.

Run the config first:

    uv run rnglab run experiments/u6b-matchings-paper.yaml

Targets fixed before the full run (.audit/u6b.tsv gates row), on the mean curves of the main
pair (fat tree in 24-ToR pods by the cut bound, RNG p=13 by LP):
- the cut bound equals the LP and ECMP r on small fat trees (tests/test_u6b_pod_cut_bound.py);
- direction: fat tree below RNG at every f <= 0.2, RNG below at every f >= 0.6, one crossing;
- crossover f within 0.05 of the paper's 0.39, half the spacing of the paper's readings;
- each main line within 0.15 of the paper's readings (three times the reading precision) at
  every f read; the largest deviation and its f are reported.
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PAPER_CROSSOVER = 0.39
CROSSOVER_TOL = 0.05
CURVE_TOL = 0.15


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_u6b_pod_cut_bound.py"],
                           cwd=REPO, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate("U6b", "fat-tree cut bound equals LP and ECMP", tests.returncode == 0, summary,
         "tests/test_u6b_pod_cut_bound.py exit 0")

    record = newest_result("u6b-matchings-paper")
    if record is None:
        gate("U6b", "u6b-matchings-paper run", False, "no result.json", "run experiments/u6b-matchings-paper.yaml")
        return
    res = record["result"]
    s, curves = res["summary"], res["curves"]
    ft = {p["f"]: p["r"]["mean"] for p in curves["fat_tree"][s["main"]["fat_tree"]]}
    rng = {p["f"]: p["lp"]["mean"] for p in curves["rng"][s["main"]["rng"]]}
    f = sorted(set(ft) & set(rng))
    low, high = [x for x in f if x <= 0.2], [x for x in f if x >= 0.6]
    low_ok = bool(low) and all(ft[x] < rng[x] for x in low)
    high_ok = bool(high) and all(rng[x] < ft[x] for x in high)
    ours, paper = s["ours"], s["paper"]
    once = len(ours["crossover_f"]) == 1 and not ours["back_below_f"]
    gate("U6b", "direction, matchings at 960 ToRs", low_ok and high_ok and once,
         f"FT < RNG at f <= 0.2: {low_ok}; RNG < FT at f >= 0.6: {high_ok}; crossings {_fs(ours['crossover_f'])}, "
         f"back below {_fs(ours['back_below_f'])}", "FT < RNG at f <= 0.2, RNG < FT at f >= 0.6, one crossing")

    cross = ours["crossover_f"]
    gate("U6b", "crossover f", len(cross) == 1 and abs(cross[0] - PAPER_CROSSOVER) <= CROSSOVER_TOL,
         f"{_fs(cross)} (paper readings give {_fs(paper['crossover_f'])})",
         f"{PAPER_CROSSOVER} +-{CROSSOVER_TOL}")

    for line in (f"fat_tree/{s['main']['fat_tree']}", f"rng/{s['main']['rng']}"):
        dev = s["deviation"][line]
        gate("U6b", f"mean curve vs paper, {line}", dev["max_abs"] <= CURVE_TOL,
             f"max |ours - paper| {dev['max_abs']:.3f} at f={dev['at_f']:g}; "
             + ", ".join(f"{x:g}:{d:+.2f}" for x, d in zip(dev["f"], dev["ours_minus_paper"])),
             f"<= {CURVE_TOL} at every f read")

    for line, dev in s["deviation"].items():
        notes.append(f"U6b {line}: max |ours - paper| {dev['max_abs']:.3f} at f={dev['at_f']:g}")
    p_keys = list(curves["rng"])
    if len(p_keys) > 1:
        base = {p["f"]: p for p in curves["rng"][p_keys[0]]}
        for key in p_keys[1:]:
            notes.append(f"U6b RNG {key} vs {p_keys[0]} LP: " + ", ".join(
                f"f={p['f']:g} {p['lp']['mean']:.3f} vs {base[p['f']]['lp']['mean']:.3f}"
                for p in curves["rng"][key] if p["f"] in base))
    main = curves["rng"][p_keys[0]]
    ratios = [p["ecmp_over_lp"]["mean"] for p in main]
    notes.append(f"U6b RNG {p_keys[0]} ECMP/LP per f from {min(ratios):.2f} to {max(ratios):.2f}; ECMP at "
                 f"f={main[-1]['f']:g} {main[-1]['ecmp']['mean']:.2f} vs fat tree {ft[main[-1]['f']]:.2f}")
    lp = res["lp"]
    notes.append(f"U6b LPs: {lp['count']}, status {lp['status']}, wall {lp['wall_s']['mean']:.1f} s mean "
                 f"[{lp['wall_s']['min']:.1f}, {lp['wall_s']['max']:.1f}], peak RSS {lp['peak_rss_mb_max']:.0f} MB, "
                 f"r_feasible/r max {lp['feasible_over_r_max']:.6f}; run {record['run']}, "
                 f"{record['elapsed_s'] / 60:.1f} min")


def _fs(values) -> str:
    return "[" + ", ".join(f"{v:.3f}" for v in values) + "]"
