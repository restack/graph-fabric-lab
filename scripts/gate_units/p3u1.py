"""P3-U1 gates (phase3/PLAN.md section 3): the smallest RNG that is 1:1 by LP against the P3-U0
rail-optimized fat tree, the Phase 1 section 7.4 1:1 points of Figure 14 by LP, and H2.

Run first:
    uv run rnglab run experiments/p3u1-ai-search.yaml
    uv run rnglab run experiments/p3u1-figure14-lp.yaml

1:1 is the worst LP r_feasible over every graph seed and switch permutation at most 1 + 1e-4 for one
routing. The H2 rule was fixed in .audit/p3u1.tsv before the runs: H2 holds when the switch saving of
the smallest 1:1 RNG (h in {2, 4}) is below 45% in every case; a case with no 1:1 RNG in its search
range counts as below.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
LP_TOL = 1e-4
LP_HOUR = 3600.0
H2_LIMIT = 0.45
FULL_H = [2, 4]
TESTS = [("search pieces by hand", ["tests/test_p3u1_search.py"],
          "candidate loads, class-wise permutation = U0's, attachment, capacity bound, search order, small search")]
RUNS = ("p3u1-ai-search", "p3u1-figure14-lp")


def check(gate, newest_result, notes) -> None:
    for name, args, target in TESTS:
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", *args], cwd=REPO, capture_output=True, text=True)
        summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
        gate("P3-U1", name, tests.returncode == 0, summary, f"exit 0: {target}")
    results = {}
    for run in RUNS:
        record = newest_result(run)
        if record is None:
            gate("P3-U1", f"{run} run", False, "no result.json", f"run experiments/{run}.yaml")
            continue
        results[run] = record["result"]
        _lps(gate, run, record)
        _searches(gate, run, record["result"], _pairs(record))
    if "p3u1-ai-search" in results:
        _against_u0(gate, results["p3u1-ai-search"], newest_result("p3u0-designs"))
        _ai_notes(notes, results["p3u1-ai-search"])
    if "p3u1-figure14-lp" in results:
        _figure14(gate, notes, results["p3u1-figure14-lp"], _pairs(newest_result("p3u1-figure14-lp")))
    if len(results) == len(RUNS):
        _h2(gate, results)


def _lps(gate, run: str, record: dict) -> None:
    res = record["result"]
    lps = res["lps"]
    ok = (lps["statuses"] == ["Optimal"] and lps["verify_ok"] and lps["slowest_s"] < LP_HOUR
          and not record["git"]["dirty"])
    gate("P3-U1", f"{run}: every LP Optimal, routings verify, under 1 h", ok,
         f"{lps['count']} LPs, status {lps['statuses']}, verify {lps['verify_ok']}, slowest {lps['slowest_s']:.0f} s, "
         f"commit {record['git']['commit'][:7]}{' dirty' if record['git']['dirty'] else ''}",
         "all Optimal, verify ok, each under 1 h, clean code tree")


def _pairs(record: dict) -> int:
    """LPs per routing that decide 1:1: graph seeds x switch permutations."""
    return len(record["config"]["seeds"]) * record["config"].get("matrices", 1)


def _searches(gate, run: str, res: dict, pairs: int) -> None:
    """Every answer confirmed on all graphs and matrices, and the next smaller candidate ruled out."""
    bad, rows = [], []
    for case in res["cases"]:
        name, found = case["case"]["name"], case["found"]
        if case["case"]["check_only"]:
            continue
        if found is None:
            rows.append(f"{name} none")
            continue
        routing, below = found["routing"], found["below"]
        worst = routing["r_feasible"]["max"]
        confirmed = routing["lps"] == pairs and worst <= 1 + LP_TOL
        if below["by"] == "screen":
            ruled_out = min(r["r_feasible"] for r in below["screen"]) > 1 + LP_TOL
        elif below["by"] == "confirm":
            ruled_out = all(c["r_feasible"]["max"] > 1 + LP_TOL for c in below["confirm"])
        elif below["by"] == "model":
            ruled_out = below["prune_holds"]
        else:  # capacity bound, no simple graph, no candidate below
            ruled_out = True
        if not (confirmed and ruled_out):
            bad.append(name)
        rows.append(f"{name} n={found['n']} r<={worst:.4f} below {below['n']} by {below['by']}")
    gate("P3-U1", f"{run}: smallest 1:1 RNG confirmed, next smaller ruled out", not bad,
         f"{len(rows)} cases; failing: {bad or 'none'}",
         "answer: worst r <= 1 + 1e-4 on every graph and matrix; below: LP r > 1, capacity bound or no graph")


def _against_u0(gate, res: dict, u0: dict | None) -> None:
    """Rail trees counted as in P3-U0, and U0's uniform RNG matrices give U0's LP r."""
    if u0 is None:
        gate("P3-U1", "baseline and LP r match P3-U0", False, "no p3u0-designs result", "run p3u0-designs")
        return
    designs = u0["result"]["designs"]
    keys = ("switches", "fabric_links", "nic_links", "links", "ports_used")
    base_bad = [c["case"]["name"] for c in res["cases"] if c["case"]["placement"] != "figure14"
                and {k: c["case"]["baseline"][k] for k in keys}
                != {k: designs[_u0_key(c)]["rail_fat_tree"]["counts"][k] for k in keys}]
    ours = {(r["n"], r["d"], r["p"], r["seed"]): r["r_feasible"] for r in res["lp_records"]
            if r["c_lo"] == r["c_hi"] and r["h"] == 2 and r["matrix"] == 0}
    matched = []
    for rec in u0["result"]["records"]:
        if rec["fabric"] != "rng" or rec["pattern"] != "switch_permutation":
            continue
        rng = designs[rec["design"]]["rng"]
        key = (rng["tors"], rng["d"], rec["p"], rec["seed"])
        if key in ours:
            matched.append((rec["design"], rec["p"], rec["seed"], ours[key], rec["lp"]["r_feasible"]))
    gap = max((abs(a - b) for *_, a, b in matched), default=float("inf"))
    gate("P3-U1", "baseline and LP r match P3-U0", not base_bad and bool(matched) and gap <= LP_TOL,
         f"tree counts differ in {base_bad or 'no case'}; {len(matched)} U0 RNG matrices rerun, max |r - r_U0| "
         f"{gap:.1e} ({', '.join(sorted({f'{d} p={p}' for d, p, *_ in matched}))})",
         f"same counts; |r - r_U0| <= {LP_TOL:g} on at least one rerun matrix")


def _u0_key(case: dict) -> str:
    c = case["case"]
    return f"{c['ports']}p-{c['endpoints']}"


def _figure14(gate, notes, res: dict, pairs: int) -> None:
    checks = [c for c in res["cases"] if c["check"] is not None and c["case"]["hs"] == FULL_H]
    full = all(r["lps"] == pairs for c in checks if not c["case"]["check_only"] for r in c["check"]["routings"])
    gate("P3-U1", "Figure 14 section 7.4 points LP'd at every routing", bool(checks) and full,
         ", ".join(f"{c['case']['name']} n={c['check']['n']}: {_verdict(c['check']['one_to_one'])}" for c in checks),
         "each point: every routing on every graph and permutation")
    for c in checks:
        chk, base = c["check"], c["case"]["baseline"]["switches"]
        parts = [f"p={r['p']} h={r['h']} r {_spread(r['r_feasible'])} (model {r['model']:.3f})" for r in chk["routings"]]
        line = (f"P3-U1 Figure 14 {c['case']['name']}: section 7.4 n={chk['n']} d={chk['d']} saving "
                f"{100 * (1 - chk['n'] / base):.1f}% vs {base:g} fat-tree switches, {_verdict(chk['one_to_one'])} by LP; "
                + "; ".join(parts))
        if c["found"]:
            final = c["trimmed"] or c["found"]
            line += (f". Smallest 1:1: n={final['n']} d={final['d']} at p={final['routing']['p']} "
                     f"h={final['routing']['h']}, worst r {final['routing']['r_feasible']['max']:.4f}, saving "
                     f"{100 * c['saving']['switches']:.1f}%")
        notes.append(line)


def _verdict(one_to_one) -> str:
    return {True: "1:1", False: "not 1:1", None: "inconclusive"}[one_to_one]


def _h2(gate, results: dict) -> None:
    savings = []
    for res in results.values():
        for c in res["cases"]:
            if c["case"]["hs"] != FULL_H or c["case"]["check_only"]:
                continue
            savings.append((c["saving"]["switches"] if c["found"] else -np.inf, c["case"]["name"]))
    best, where = max(savings)
    gate("P3-U1", "H2: 1:1 switch saving below 45% in every case (rule in .audit/p3u1.tsv)",
         best < H2_LIMIT, f"largest saving {100 * best:.1f}% ({where}) over {len(savings)} cases",
         "every case < 45%; H2 fails at >= 45%")


def _ai_notes(notes, res: dict) -> None:
    for c in (c for c in res["cases"] if c["case"]["placement"] != "figure14"):
        case, base = c["case"], c["case"]["baseline"]
        head = f"P3-U1 {case['name']}: rail fat tree {base['switches']} switches {base['tiers']}, {base['links']} links"
        if c["found"] is None:
            notes.append(f"{head}; no 1:1 RNG up to the search cap")
            continue
        final = c["trimmed"] or c["found"]
        r, k = final["routing"], final["counts"]
        notes.append(f"{head}; RNG n={final['n']} (NICs {final['c_lo']}-{final['c_hi']}, d={final['d']}), "
                     f"{k['links']} links, {k['ports_used']} ports used, p={r['p']} h={r['h']}, LP r "
                     f"{_spread(r['r_feasible'])}, ECMP r {_spread(r['ecmp_r'])}; saving switches "
                     f"{100 * c['saving']['switches']:.1f}%, links {100 * c['saving']['links']:.1f}%, ports "
                     f"{100 * c['saving']['ports_used']:.1f}%")


def _spread(stat: dict) -> str:
    return f"{stat['mean']:.4f} [{stat['min']:.4f}, {stat['max']:.4f}]"
