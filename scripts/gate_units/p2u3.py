"""P2-U3 gates (phase2/PLAN.md section 2): expansion, Figures 15-18, and the re-patching cost.

Run first:
    uv run rnglab run experiments/p2u3-curves.yaml   (about 2 min)
    uv run rnglab run experiments/p2u3-lp.yaml       (about 3 h on 6 workers)

Tolerances were fixed in .audit/p2u3.tsv before the full run (phase2/notes/u3.md section 2).
Figure 15 uses the primary variant without phases, every seed. Figure 16's LP value is the seed
mean of the worst of 3 derangements.
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
UNIT = "P2-U3"
LINEAR_TOL = 0.05  # room 1: |matched - t / 0.1| for n >= 20
DIP_FLOOR = 0.9  # room 2's lowest point (p.15)
DIP_WINDOW = (0.11, 0.19)  # the lowest point sits inside room 2, a dip, not a step at its start
LATE_FLOOR = 0.95  # rooms 3-5: "the impact is negligible beyond room 2"
F16_GATED_FROM = 0.05  # earlier points are set by the weakest ToR's link count, reported only
F16_REL_TOL = 0.20  # t < 0.1, the steep part of the curve
F16_ABS_TOL = 0.30  # t >= 0.1, the band phase0/paper-unknowns.md 6.1 gives the plateau
BETA_TOL, PHASE_TOL, GRID_TOL = 0.005, 0.01, 0.002


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_p2u3_expansion.py"], cwd=REPO,
                           capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate(UNIT, "growth procedure tests", tests.returncode == 0, summary,
         "exit 0: valid plant every step, trunk split, freed c-ports reused, lane pairs, Model A.1")
    curves = newest_result("p2u3-curves")
    if curves is None:
        gate(UNIT, "p2u3-curves run", False, "no result.json", "run experiments/p2u3-curves.yaml")
    else:
        _figure15(gate, notes, curves["result"])
        _figure18(gate, curves["result"]["figure18"])
    lp = newest_result("p2u3-lp")
    if lp is None:
        gate(UNIT, "p2u3-lp run", False, "no result.json", "run experiments/p2u3-lp.yaml")
    else:
        _figure16(gate, notes, lp["result"])
        _repatch(gate, notes, lp)


def _figure15(gate, notes, result):
    primary = result["summaries"][f"{result['primary']}/without"]
    seeds = primary["per_seed"]
    worst = max(s["room1_max_dev_from_linear"] for s in seeds)
    gate(UNIT, "Fig 15 room 1 rises linearly", worst <= LINEAR_TOL,
         f"max |f - t/0.1| = {worst:.3f} over {len(seeds)} seeds (n >= 20)", f"<= {LINEAR_TOL}, every seed")
    low = min(s["room2_min"] for s in seeds)
    at = [s["room2_argmin_t"] for s in seeds]
    ok = low > DIP_FLOOR and all(DIP_WINDOW[0] <= x <= DIP_WINDOW[1] for x in at)
    gate(UNIT, "Fig 15 dip after room 2 opens", ok,
         f"min {low:.3f}, lowest at t = {min(at):.3f}-{max(at):.3f}",
         f"> {DIP_FLOOR} and lowest inside {DIP_WINDOW}, every seed")
    late = min(s["rooms3_on_min"] for s in seeds)
    gate(UNIT, "Fig 15 little effect from room 3 on", late >= LATE_FLOOR, f"min {late:.3f} over rooms 3-5",
         f">= {LATE_FLOOR}, every seed")
    for name in result["variants"]:
        for curve in ("without", "with"):
            s = result["summaries"][f"{name}/{curve}"]
            notes.append(f"P2-U3 {name} {curve} phases: room-1 dev from linear {s['room1_max_dev_from_linear']['max']:.3f}, "
                         f"room-2 min {s['room2_min']['min']:.3f}, rooms 3-5 min {s['rooms3_on_min']['min']:.3f}, "
                         f"max |sim - Model A.1| (t >= 0.02) {s['max_dev_from_model_a1']['max']:.3f}")


def _figure18(gate, fig18):
    row = next(r for r in fig18["rows"] if r["alpha"] == 0.8)
    ok = (abs(row["beta_star"] - 0.245) <= BETA_TOL and abs(row["first_phase"] - 0.31) <= PHASE_TOL
          and abs(row["grid_beta"] - row["beta_star"]) <= GRID_TOL
          and abs(row["grid_first_phase"] - row["first_phase"]) <= PHASE_TOL)
    gate(UNIT, "Fig 18 beta*(0.8) and first phase", ok,
         f"beta* {row['beta_star']:.4f}, first phase {row['first_phase']:.4f}; grid search on Model A.1 "
         f"{row['grid_beta']:.4f}, {row['grid_first_phase']:.4f}",
         f"0.245 +- {BETA_TOL}, 0.31 +- {PHASE_TOL}, grid within {GRID_TOL}")
    gap = max(abs(r["grid_beta"] - r["beta_star"]) for r in fig18["rows"])
    gate(UNIT, "Fig 18 curve = grid search", gap <= GRID_TOL, f"max |grid - closed form| {gap:.5f} over "
         f"{len(fig18['rows'])} alphas", f"<= {GRID_TOL}")


def _figure16(gate, notes, result):
    for curve, label in (("without", "W/o phases"), ("with", "With phases")):
        rows = {r["n"]: r for r in result["curves"][curve]["states"] if r["state"][0] == "rack"}
        readings = {float(t): v for t, v in result["readings"][curve].items()}
        for part, lo, hi in (("room 1", F16_GATED_FROM, 0.1), ("rooms 2-5", 0.1, 0.46)):
            devs = []
            for t, read in sorted(readings.items()):
                if lo <= t < hi and _n(t) in rows:
                    lp = rows[_n(t)]["lp_worst"]["mean"]
                    tol = F16_REL_TOL * read if t < 0.1 else F16_ABS_TOL
                    devs.append((abs(lp - read) - tol, t, lp, read))
            bad = [x for x in devs if x[0] > 0]
            worst = max(devs)
            target = f"|LP - read| <= {F16_REL_TOL:.0%} of reading" if lo < 0.1 else f"|LP - read| <= {F16_ABS_TOL}"
            gate(UNIT, f"Fig 16 {label}, {part}", not bad,
                 f"{len(devs) - len(bad)}/{len(devs)} in band; worst t={worst[1]:.4f} LP {worst[2]:.2f} vs {worst[3]:.2f}",
                 target)
        early = [(t, rows[_n(t)]["lp_worst"]["mean"], v) for t, v in sorted(readings.items())
                 if t < F16_GATED_FROM and _n(t) in rows]
        notes.append(f"P2-U3 Fig 16 {label} before t={F16_GATED_FROM} (not gated): "
                     + ", ".join(f"t={t:g} LP {lp:.2f} vs {v:.2f}" for t, lp, v in early))
        status = sorted({s for r in result["curves"][curve]["states"] for s in r["lp_status"]})
        notes.append(f"P2-U3 Fig 16 {label} LP status {status}")


def _n(t: float) -> int:
    """The ToR count the LP run uses for Figure 16's x value t (experiments/p2u3-lp.yaml steps)."""
    return int(t * 1000 + 0.5)


def _repatch(gate, notes, record):
    result = record["result"]
    batches = record["config"]["batches"]
    missing = []
    for curve, data in result["curves"].items():
        stages = len(data["patches"])
        for p in data["patches"]:
            needed = ["r_before", "r_after", *(f"r_during_{b}" for b in batches)]
            if p["drained_links"]["min"] <= 0 or any(p[k]["min"] <= 0 for k in needed):
                missing.append(f"{curve} stage {p['stage']}")
        states = [r for r in data["states"] if r["state"][0] in ("after", "during")]
        if any(r["lp_status"] != ["Optimal"] for r in states):
            missing.append(f"{curve} non-optimal LP")
        notes.append(f"P2-U3 re-patch {curve}: " + "; ".join(
            f"stage {p['stage']} (room {p['room'] + 1}) drains {p['drained_links']['mean']:.0f} of "
            f"{p['links_before']['mean']:.0f} links, r {p['r_before']['mean']:.2f} -> "
            + " / ".join(f"{p[f'r_during_{b}']['mean']:.2f} (1/{b})" for b in batches)
            + f" -> {p['r_after']['mean']:.2f}" for p in data["patches"]))
    gate(UNIT, "re-patching table", not missing,
         f"{sum(len(d['patches']) for d in result['curves'].values())} panel landings, {missing or 'all complete'}",
         f"links drained and LP r before / during (1/B, B in {batches}) / after, all Optimal")
