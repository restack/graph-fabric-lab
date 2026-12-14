"""P3-U8 gates (phase3/PLAN.md section 8): past the per-rail tier boundary, is the 1:1 RNG cheaper than a
per-rail Clos?

Run first:
    uv run rnglab run experiments/p3u8-crossover.yaml   # LP checks, about an hour
    uv run rnglab run experiments/p3u8-large.yaml       # larger all-rail checks and full samples
    uv run rnglab run experiments/p3u8-figure.yaml      # seconds
    uv run rnglab run experiments/p3u8-crossover-audit.yaml  # post-hoc, separate from the registered calls

The criterion was fixed in .audit/p3u8.tsv before the LP run: at G GPUs the RNG wins by LP when a design
that passes P3-U1's 1:1 test (worst switch-permutation LP r_feasible <= 1 + 1e-4 over the check's
sample) has fewer switches than the per-rail Clos, and loses when P3-U1's smallest 1:1 design does not
(LP loss) or when every candidate under the Clos count fails the capacity prune (proved loss). The
crossover gate holds when, for each port count, the per-rail RNG's first LP win is the first grid size
past the tier boundary (G > 4 P^2) and the boundary size itself is a loss: the model's prediction.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from rnglab.experiments import tier_crossover as tc  # noqa: E402

UNIT = "P3-U8"
LP_HOUR = 3600.0
RUNS = ("p3u8-crossover", "p3u8-large", "p3u8-finish")
P3U1_RUN = REPO / "results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json"


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_p3u8_crossover.py"], cwd=REPO,
                           capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate(UNIT, "closed forms and verdicts by hand", tests.returncode == 0, summary,
         "exit 0: Clos counts by hand and = rail_fat_tree, rail = per-rail candidates, prune proofs, verdicts")
    records = {run: newest_result(run) for run in RUNS}
    for run, record in records.items():
        if record is None:
            gate(UNIT, f"{run} run", False, "no result.json", f"run experiments/{run}.yaml")
            continue
        lps = _lp_lines(record)
        other = sum(status != "Optimal" for status, _, _ in lps)
        stopped = sum(bool(c.get("error")) for c in record["result"]["checks"])
        slowest = max((t for _, t, _ in lps), default=0.0)
        gate(UNIT, f"{run}: LPs Optimal but those that stopped a check, routings verify, under 1 h, clean",
             bool(lps) and other <= stopped and all(v for *_, v in lps) and slowest < LP_HOUR
             and not record["git"]["dirty"],
             f"{len(lps)} LPs, {other} not Optimal, {stopped} checks stopped, verify {all(v for *_, v in lps)}, "
             f"slowest {slowest:.0f} s, commit {record['git']['commit'][:7]}{' dirty' if record['git']['dirty'] else ''}",
             "non-Optimal <= stopped checks, verify True, < 3600 s, clean")
    checks = [c for record in records.values() if record for c in record["result"]["checks"]]
    for run, record in records.items():
        if record:
            _check_rows(gate, run, record["result"]["checks"], checks)
    if records["p3u8-crossover"] is None:
        return
    res = records["p3u8-crossover"]["result"]
    _audit(gate, newest_result("p3u8-crossover-audit"))
    same = all(row["per_rail_clos"]["switches"] == tc.RAILS * tc.clos(row["gpus"] // tc.RAILS, row["ports"])["switches"]
               and row["all_rail_tree"]["switches"] == tc.clos(row["gpus"], row["ports"])["switches"]
               for row in res["table"] + res["curve"])
    boundary = all((row["per_rail_clos"]["tiers"] <= 2) == (row["gpus"] <= 4 * row["ports"] ** 2)
                   for row in res["table"] + res["curve"])
    gate(UNIT, "per-rail Clos is 8 clos(G/8) and turns 3-tier past 4 P^2 GPUs", same and boundary,
         f"counts recomputed equal {same}; tiers <= 2 exactly at G <= 4 P^2 {boundary}", "True, True")

    u1 = json.loads(P3U1_RUN.read_text())["result"]["cases"]
    calls = tc.verdicts(res["table"], checks, u1)
    cross = tc.crossovers(calls)
    for ports in sorted({row["ports"] for row in res["table"]}):
        x = cross[f"{ports}p per_rail"]
        boundary_g = 4 * ports**2
        first_above = min(row["gpus"] for row in res["table"] if row["ports"] == ports and row["gpus"] > boundary_g)
        ok = x["lp_first_win"] == first_above and x["last_loss_below"] == boundary_g
        gate(UNIT, f"{ports}p per-rail crossover at the tier boundary by LP", ok,
             f"last loss {x['last_loss_below']}, first LP win {x['lp_first_win']}, model first win "
             f"{x['model_first_win']}", f"loss at {boundary_g}, LP win at {first_above}")
    notes.append("P3-U8 calls against the per-rail Clos (G, ports, RNG: Clos switches/tiers, model, LP, call):")
    for c in calls:
        notes.append(f"  {c['gpus']:>7} {c['ports']:>3}p {c['rng']:<8} Clos {c['clos_switches']:>6}/{c['clos_tiers']} "
                     f"model {c['model_switches']:>8.0f} LP {c['lp_switches'] or '-':>6} ({c['lp_source'] or '-'}) "
                     f"{c['call']}")
    for key, x in cross.items():
        notes.append(f"P3-U8 crossover {key}: model first win {x['model_first_win']}, LP in "
                     f"({x['last_loss_below']}, {x['lp_first_win']}], LP wins {x['lp_wins']}, model-only wins "
                     f"{x['model_only_wins']}")


def _audit(gate, record) -> None:
    """Check the paper's follow-up from the individual LPs, preserving the original decision rule."""
    if not record:
        gate(UNIT, "post-hoc crossover audit", False, "missing", "run experiments/p3u8-crossover-audit.yaml")
        return
    res = record["result"]
    original = json.loads((REPO / record["config"]["source"]).read_text())
    found = {c["ports"]: c["found"] for c in original["result"]["checks"] if c["rng"] == "per_rail"}
    cases = {c["ports"]: c for c in res["cases"]}
    expected = {(seed, kind, i) for seed in (1, 2, 3) for kind, k in (("search", 2), ("counting", 3))
                for i in range(k)}
    for ports, gpus, wired, enlarged in [(64, 20480, 1624, 147), (128, 81920, 3216, 291)]:
        if ports not in cases:
            gate(UNIT, f"{ports}p post-hoc audit", False, "missing", f"{gpus} GPUs")
            continue
        case = cases[ports]
        ref = case["clos"]
        ok = (case["gpus"] == gpus and ref["ideal"] == 5 * gpus // ports and ref["max_ports"] <= ports
              and ref["wired"] == tc.RAILS * ref["plane"]["switches"] == wired and ref["full_shift_r"] > 1
              and len(ref["wired_random_r"]) == 3
              and all(abs(r - 1) < 1e-9 for r in [ref["wired_shift_r"], *ref["wired_random_r"]]))
        gate(UNIT, f"{ports}p post-hoc wired Clos", ok,
             f"{ref['ideal']} vs {ref['wired']}, shift r {ref['full_shift_r']:.4f} vs {ref['wired_shift_r']:.4f}",
             f"{wired} switches, within port budget, shift and three random permutations at r = 1")
        sizes = [found[ports]["n"], enlarged]
        ok = (res["source_run"] == original["run"] and [d["candidate"]["n"] for d in case["designs"]] == sizes)
        measured = []
        for d in case["designs"]:
            n, rows = d["candidate"]["n"], d["records"]
            ok &= len(rows) == len(expected) and {(r["seed"], r["kind"], r["index"]) for r in rows} == expected
            ok &= all(r["status"] == "Optimal" and r["verify_ok"] and (r["n"], r["p"], r["h"]) == (n, 3, 4)
                      for r in rows)
            ok &= d["switches"] == tc.RAILS * n < ref["ideal"]
            ok &= all(d["saving"][k] == 1 - d["switches"] / ref[k] for k in ("ideal", "wired"))
            ok &= len({r["traffic_sha"] for r in rows}) == len(expected)
            for kind in ("search", "counting"):
                for field in ("r_feasible", "r_split"):
                    worst = max((r[field] for r in rows if r["kind"] == kind), default=float("inf"))
                    ok &= worst == d["stats"][kind][field]["max"]
                    ok &= (worst <= 1.0001) == (kind == "search" or n == enlarged)
            ok &= d["pass"] == (n == enlarged)
            measured.append(f"{n} ToRs, worst adversarial r {d['stats']['counting']['r_feasible']['max']:.5f}")
        gate(UNIT, f"{ports}p post-hoc counting LP and split replay", ok, ", ".join(measured),
             f"15 LPs per design, both pass random, only n={enlarged} passes the extra sample")


def _check_rows(gate, run: str, checks: list[dict], every: list[dict]) -> None:
    """A check concludes with a design or with every step failed; one stopped by a non-Optimal LP passes
    only when another check of the same size, ports and RNG concluded."""
    key = lambda c: (c["endpoints"], c["ports"], c["rng"])  # noqa: E731
    concluded = {key(c) for c in every if c["tried"] and not c.get("error")}
    for c in checks:
        found, clos = c["found"], c["clos"]["switches"]
        tried = ", ".join(f"n={t['n']} {_step(t)}" for t in c["tried"])
        if found:
            r = found["routing"]
            measured = (f"n {found['n']} d {found['d']} (model n {c['model']['n']}), p {r['p']} h {r['h']}, worst r "
                        f"{r['r_feasible']['max']:.4f} over {r['lps']} LPs; Clos {clos}, saving "
                        f"{1 - found['n'] / clos:.1%}; tried {tried}")
        else:
            measured = f"no 1:1 design under Clos {clos} (model n {c['model']['n']}); tried {tried}"
        if c.get("error"):
            measured += f"; stopped: {c['error']}"
        gate(UNIT, f"{run} check E={c['endpoints']} {c['ports']}p {c['rng']}: concluded", key(c) in concluded,
             measured, "an LP-verified design under the Clos count, or every step failed (here or in another run)")


def _step(t: dict) -> str:
    if t["confirmed"]:
        return "pass"
    return "screen pass, not confirmed" if t.get("screen_pass") else "fail"


def _lp_lines(record: dict) -> list[tuple[str, float, bool]]:
    """(status, seconds, verify) per LP from run.log; the result keeps each check's r, not LP times."""
    log = REPO / "results" / record["experiment"] / record["run"] / "run.log"
    pattern = re.compile(r"LP r [\d.]+ \(([^,]+), \d+ cols, (\d+) s\) ECMP r [\d.]+ verify (\w+)")
    return [(m[0], float(m[1]), m[2] == "True") for m in pattern.findall(log.read_text())]
