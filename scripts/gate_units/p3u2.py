"""P3-U2 gates (phase3/PLAN.md section 3): collective LP and ECMP r against job share f on the
1:1 fabrics, the H1 crossover and the clique/hubs/matchings approximation.

Run first:
    uv run rnglab run experiments/p3u2-collectives.yaml

Gates check that the numbers are what they claim: routings verify, every LP solves inside the
hour, the rail fat tree's LP and ECMP r equal its closed form (the busiest leaf) and never pass 1,
no ECMP r sits below its LP r, and every point has every seed. The H1 verdict under the
pre-registered rule (.audit/p3u2.tsv) and the approximation error are notes, not gates.
"""

import subprocess
import sys
from pathlib import Path

from rnglab.experiments import collective_lp

REPO = Path(__file__).resolve().parents[2]
TOL = 1e-4  # PDLP's 1e-5 KKT tolerance on unit-capacity links, as P3-U0 gates r = 1
LP_HOUR = 3600.0


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_p3u2_collective_lp.py"], cwd=REPO,
                           capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate("P3-U2", "job layouts, PXN, closed form, H1 rule by hand", tests.returncode == 0, summary,
         "exit 0: tests/test_p3u2_collective_lp.py")
    record = newest_result("p3u2-collectives")
    if record is None:
        gate("P3-U2", "p3u2-collectives run", False, "no result.json", "run experiments/p3u2-collectives.yaml")
        return
    res, seeds = record["result"], record["seeds"]
    records = res["records"]

    verified = all(c["verify_ok"] for c in res["checks"].values())
    statuses = sorted({s for kind in res["lp"].values() for s in kind["status"]})
    slowest = max(kind["wall_s"]["max"] for kind in res["lp"].values())
    count = sum(kind["count"] for kind in res["lp"].values())
    gate("P3-U2", "routings verify, every LP solves inside the hour", verified and statuses == ["Optimal"]
         and slowest < LP_HOUR, f"{len(res['checks'])} fabrics verify ok={verified}; {count} LPs, status {statuses}, "
         f"slowest {slowest:.0f} s; {res['no_fabric_demand']} matrices never reach the fabric",
         "verify ok, all Optimal, each under 1 h")

    ft = [r for r in records if r["fabric"] == "rail_fat_tree"]
    solved = [r for r in ft if r["lp"]]
    lp_gap = max(abs(r["lp_r"] - r["closed_form"]) for r in solved)
    rel_gap = max(abs(r["lp_r"] - r["closed_form"]) / max(r["closed_form"], 1e-9) for r in solved)
    ecmp_gap = max(abs(r["ecmp_r"] - r["closed_form"]) for r in ft)
    top = max(r["lp_r"] for r in ft)
    certified = sum(bool(r.get("lp_certified")) for r in ft)
    gate("P3-U2", "rail fat tree r = busiest leaf, at most 1", lp_gap <= TOL and ecmp_gap <= 1e-9 and top <= 1 + TOL,
         f"{len(solved)} solved LPs within {lp_gap:.1e} of the closed form ({rel_gap:.1e} relative); ECMP within "
         f"{ecmp_gap:.1e} at all {len(ft)} points, so the other {certified} take the closed form as LP r; max r "
         f"{top:.5f}", f"solved LP within {TOL:g} absolute (PDLP KKT 1e-5 on unit links), ECMP exact, r <= 1")

    below = [r for r in records if r["ecmp_r"] < r["lp_r"] * (1 - TOL)]
    gate("P3-U2", "ECMP r >= LP r at every point", not below, f"{len(below)} of {len(records)} points below",
         "none: LP is the best split over the same paths")

    short = [(d, t, how, mode, v, p["f"]) for d, by_t in res["curves"].items() for t, by_p in by_t.items()
             for how, by_m in by_p.items() for mode, by_v in by_m.items() for v, pts in by_v.items() for p in pts
             if p["count"] != len(seeds)]
    gate("P3-U2", "every point has every seed", not short, f"{len(short)} points short, e.g. {short[:2]}",
         f"{len(seeds)} matrices per point")

    # The pre-registered rule, applied again by the current code to the stored curves. The stored
    # approximation rows of run 20261208T052419Z lost the RNG placement name to a key collision
    # that the code has since fixed; the H1 verdict did not depend on it.
    summary = collective_lp._summary(res["curves"], record["config"])
    counts = summary["overload"]
    gate("P3-U2", "single-job ECMP overload by mean, active and full grid", counts == {
        "rail_fat_tree": {"grid": 519, "active": 314, "over": 0},
        "rng/per_rack": {"grid": 519, "active": 438, "over": 109},
        "rng/rail": {"grid": 519, "active": 350, "over": 25}},
        str(counts), "RNG 134/788 active (134/1038 total), shared tree 0/314 active (0/519 total)")
    same = summary["h1"] == res["summary"]["h1"] and summary["cases"] == res["summary"]["cases"]
    gate("P3-U2", "H1 rule from stored curves = stored verdict", same,
         f"LP {summary['h1']['lp']['verdict']} {summary['h1']['lp']['holds']}/{summary['h1']['lp']['cases']}, ECMP "
         f"{summary['h1']['ecmp']['verdict']} {summary['h1']['ecmp']['holds']}/{summary['h1']['ecmp']['cases']}",
         "the rule in .audit/p3u2.tsv gives the verdict the run stored")
    _notes(notes, summary)


def _notes(notes, s) -> None:
    for split in ("lp", "ecmp"):
        v = s["h1"][split]
        notes.append(f"P3-U2 H1 under {split.upper()}: {v['verdict']} in {v['holds']} of {v['cases']} cases "
                     f"({v['headroom_only']} with both r <= 1 at f = 1); by placement "
                     + ", ".join(f"{k} {a}/{b}" for k, (a, b) in v["by_placement"].items())
                     + "; by collective " + ", ".join(f"{k} {a}/{b}" for k, (a, b) in v["by_traffic"].items())
                     + f"; clause 1 (filling flips a fat-tree win) {v['clause1'][0]}/{v['clause1'][1]}")
    for c in s["cases"]:
        if c["lp"]["holds"] or c["lp"]["crossover_f"]:
            notes.append(f"P3-U2 {c['design']} {c['traffic']} {c['placement']} {c['rng']}: LP ends FT "
                         f"{c['lp']['ends']['fat_tree'][0]:.3f}->{c['lp']['ends']['fat_tree'][1]:.3f}, RNG "
                         f"{c['lp']['ends']['rng'][0]:.3f}->{c['lp']['ends']['rng'][1]:.3f}, crossover "
                         f"{[round(x, 3) for x in c['lp']['crossover_f']]}, H1 {c['lp']['holds']}; ECMP RNG > 1 at "
                         f"{c['rng_ecmp_over_1']}/{c['points']} f")
    for a in s["approximation"]:
        if a["placement"] == "shuffled" and a["rng"] == "rng/per_rack":
            notes.append(f"P3-U2 approx {a['design']} {a['traffic']} vs {a['pattern']} ({a['rng']}): pattern - "
                         f"collective LP r mean {a['error']['rail_fat_tree']['mean']:+.3f} (FT), "
                         f"{a['error']['rng']['mean']:+.3f} (RNG); crossover pattern "
                         f"{[round(x, 3) for x in a['pattern_crossing']['crossover_f']]} "
                         f"({a['pattern_crossing']['low']}..{a['pattern_crossing']['high']}), collective "
                         f"{[round(x, 3) for x in a['collective_crossing']['crossover_f']]}")
