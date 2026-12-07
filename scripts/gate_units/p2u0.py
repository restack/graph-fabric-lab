"""P2-U0 gates (phase2/PLAN.md section 2): arc capacities, fail(), the parallel-link fat tree,
ECMP shortest-path routing, and Figure 12's ECMP comparator.

Run first:
    uv run rnglab run experiments/p2u0-fattree-paper.yaml
    uv run rnglab run experiments/p2u0-figure12-ecmp.yaml
    uv run rnglab run experiments/p2u0-reduced-design.yaml

Phase 1's rows above must keep their PASS/FAIL and measured values; the gates read stored
results, so tests/test_p2u0_regression.py rebuilds a few of them from code instead.
LP r carries PDLP's 1e-5 KKT tolerance, so "equal" allows a relative 1e-4.
"""

import subprocess
import sys
from pathlib import Path

from rnglab.costs import fat_tree as fat_tree_counts

REPO = Path(__file__).resolve().parents[2]
LP_TOL = 1e-4
LP_HOUR = 3600.0
TESTS = [
    ("stored Phase 1 numbers rebuilt from code", ["tests/test_p2u0_regression.py"],
     "U1 hop mix, U2 S2 pmf, U4 S2 LP and ECMP, U6 min cut and LPs, U7 audit equal result.json"),
    ("hand-counted multigraphs: LP, ECMP, min cut, path length", ["tests/test_p2u0_parallel_links.py"],
     "parallel links counted as capacity, split per link"),
    ("ECMP shortest-path routing on any graph", ["tests/test_p2u0_shortest.py"],
     "every closer neighbour, unreachable nodes counted, verify catches broken rows"),
    ("fail(): links, nodes, ShuffleBox units", ["tests/test_p2u0_failures.py", "tests/test_u7_shufflebox.py",
                                                "-k", "failures or lost_links or kept_parallel or merged_link"],
     "capacity removed per link, rebuilt routing verifies, stranded pairs not routable"),
    ("fat trees with parallel links", ["tests/test_p2u0_fattree.py"],
     "hand-counted 8-port tree, LP = ECMP = pod cut bound when evenly wired"),
]


def check(gate, newest_result, notes) -> None:
    for name, args, target in TESTS:
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", *args], cwd=REPO, capture_output=True, text=True)
        summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
        gate("P2-U0", name, tests.returncode == 0, summary, f"exit 0: {target}")
    _paper_tree(gate, notes, newest_result("p2u0-fattree-paper"))
    _figure12(gate, notes, newest_result("p2u0-figure12-ecmp"), newest_result("u3-min-cut"))
    _reduced(gate, notes, newest_result("p2u0-reduced-design"))


def _paper_tree(gate, notes, record):
    if record is None:
        gate("P2-U0", "p2u0-fattree-paper run", False, "no result.json", "run experiments/p2u0-fattree-paper.yaml")
        return
    res = record["result"]
    check = res["checks"]["ft-128-40x24/1"]
    meta = check["meta"]
    counts = fat_tree_counts(meta["servers"], meta["ports"], meta["oversub"])
    built = (meta["tor"], meta["aggregation"], meta["spine"])
    gate("P2-U0", "24-ToR-pod fat tree, 128 ports, 3:1", check["verify_ok"] and built == (960, 640, 160)
         and built == (counts.tor, counts.aggregation, counts.spine) and meta["tor_agg_links"] == 4,
         f"verify ok={check['verify_ok']}, {built[0]}+{built[1]}+{built[2]} switches, {meta['tors_per_pod']} ToRs x "
         f"{meta['pods']} pods, {meta['tor_agg_links']} links per ToR-aggregation pair, spine-pod links "
         f"{meta['spine_pod_links']}", "verify ok, 960+640+160 (costs.fat_tree), 4 parallel links")

    records = res["records"]
    gap = max(abs(r["lp"]["r"] / r["pod_cut_bound"] - 1) for r in records)
    statuses = sorted({r["lp"]["status"] for r in records})
    cols = [r["lp"]["size"]["columns"] for r in records]
    walls = [r["lp"]["wall_s"] for r in records]
    gate("P2-U0", "960-ToR fat tree matchings LP = pod_cut_bound", statuses == ["Optimal"] and gap <= LP_TOL,
         f"max |LP/bound - 1| {gap:.1e} over {len(records)} matrices (f {sorted({r['f'] for r in records})}), "
         f"status {statuses}; {min(cols)}-{max(cols)} columns, wall {min(walls):.0f}-{max(walls):.0f} s "
         f"({record['config']['workers']} concurrent), peak RSS {max(r['lp']['peak_rss_mb'] for r in records):.0f} MB",
         f"<= {LP_TOL:g} on every matrix, all Optimal")
    over = [r["ecmp_r"] / r["pod_cut_bound"] for r in records]
    notes.append(f"P2-U0 960-ToR fat tree ECMP r / pod cut bound {min(over):.3f}-{max(over):.3f}: spines meet a pod over "
                 f"3 or 4 links, so an even per-link split overloads the 3-link side; the LP routes around it")


def _figure12(gate, notes, record, u3):
    if record is None:
        gate("P2-U0", "p2u0-figure12-ecmp run", False, "no result.json", "run experiments/p2u0-figure12-ecmp.yaml")
        return
    case = record["result"]["cases"]["L-rr"]
    sp = case["shortest_path"]
    seeds = len(record["seeds"])
    pairs = sp["all"]["pairs"]
    ok = sp["verify_ok_all"] and pairs["min"] == pairs["max"] == case["n"] * (case["n"] - 1)
    quart = ", ".join(f"{q} {_paths(sp['all'][q])}" for q in ("q1", "median", "q3"))
    gate("P2-U0", "Fig 12 ECMP shortest-path quartiles L-rr", ok,
         f"{quart}; {pairs['mean']:.0f} pairs, {seeds} seeds, verify ok={sp['verify_ok_all']}",
         "no paper curve: report quartiles; verify ok, every ordered pair")
    split = ", ".join(f"{cls} median {_paths(sp[cls]['median'])}, max {_paths(sp[cls]['max'])}"
                      for cls in ("adjacent", "nonadjacent"))
    cdf = ", ".join(f"CDF({x}) {sp['all']['cdf'][str(x)]['mean']:.3f}" for x in (1, 2, 4, 8, 16) if str(x) in sp["all"]["cdf"])
    line = f"P2-U0 L-rr ECMP shortest path min cut: {split}; {cdf}"
    if u3 is not None:
        spray = u3["result"]["cases"]["L-rr"]["spraypoint"]["p4-h2"]["all"]["median"]
        line += f"; Spraypoint p=4 h=2 median on the same graphs {_paths(spray)}"
    notes.append(line)


def _reduced(gate, notes, record):
    if record is None:
        gate("P2-U0", "p2u0-reduced-design run", False, "no result.json", "run experiments/p2u0-reduced-design.yaml")
        return
    res = record["result"]
    records = res["records"]
    statuses = sorted({r["lp"]["status"] for r in records})
    slowest = max(r["lp"]["wall_s"] for r in records)
    verified = all(c["verify_ok"] for c in res["checks"].values())
    sizes = "; ".join(f"{r['fabric']} {r['lp']['size']['columns'] / 1e6:.2f}M cols {r['lp']['wall_s']:.0f} s "
                      f"r {r['lp']['r']:.3f}" for r in records)
    gate("P2-U0", "reduced designs: f=1 clique LP size and time", statuses == ["Optimal"] and slowest < LP_HOUR
         and verified, f"{sizes}; {record['config']['workers']} concurrent, verify ok={verified}",
         "all Optimal under 1 h; hubs(1) is the same matrix")
    for name, c in sorted(res["checks"].items()):
        m = c["meta"]
        if m.get("generator") == "fat_tree":
            notes.append(f"P2-U0 {name}: {m['tor']}+{m['aggregation']}+{m['spine']} switches, {m['pods']} pods of "
                         f"{m['tors_per_pod']}, {m['tor_agg_links']} links per ToR-aggregation pair, spine-pod links "
                         f"{m['spine_pod_links']}")


def _paths(stat):
    return f"{stat['mean']:.1f} [{stat['min']:.1f}, {stat['max']:.1f}]"
