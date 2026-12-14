"""Print every Phase 1 gate from phase1/PLAN.md section 4, then Phase 2's, as PASS or FAIL.

Usage: uv run python scripts/gates.py

U0 runs pytest and the empty experiment itself. U1 and U2 read the newest
result.json under results/<experiment>/, so run their configs first:

    uv run rnglab run experiments/u1-topology.yaml
    uv run rnglab run experiments/u2-path-length.yaml

Exit status is 1 when any gate fails.
"""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

from rnglab import cli

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
rows: list[tuple[str, str, bool, str, str]] = []
notes: list[str] = []


def gate(unit: str, name: str, ok: bool, measured: str, target: str) -> None:
    rows.append((unit, name, ok, measured, target))


def newest_result(experiment: str) -> dict | None:
    runs = sorted((RESULTS / experiment).glob("*/result.json"))
    return json.loads(runs[-1].read_text()) if runs else None


def u0() -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=REPO, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate("U0", "uv run pytest", tests.returncode == 0, summary, "exit 0")

    run_dir = cli.run(REPO / "experiments" / "u0-empty.yaml", RESULTS)
    record = json.loads((run_dir / "result.json").read_text())
    files = sorted(p.name for p in run_dir.iterdir())
    ok = (
        files == ["config.yaml", "result.json", "run.log"]
        and record["seeds"] == [1, 2, 3]
        and re.fullmatch(r"[0-9a-f]{40}", record["git"]["commit"]) is not None
        and "seeds [1, 2, 3]" in (run_dir / "run.log").read_text()
    )
    gate("U0", "empty run record", ok, f"{run_dir.relative_to(REPO)}: {', '.join(files)}",
         "config, seeds, commit, log")


def pct(stat: dict) -> str:
    return f"{100 * stat['mean']:.2f}% [{100 * stat['min']:.2f}, {100 * stat['max']:.2f}]"


def within(stat: dict, target: float, tol: float) -> bool:
    return abs(stat["min"] - target) <= tol and abs(stat["max"] - target) <= tol


def u1() -> None:
    record = newest_result("u1-topology")
    if record is None:
        gate("U1", "u1-topology run", False, "no result.json", "run experiments/u1-topology.yaml")
        return
    seeds = record["seeds"]
    scales = record["result"]["scales"]
    bad = [name for name, s in scales.items() if not s["all_simple_regular_connected"]]
    gate("U1", "simple, d-regular, connected", not bad,
         f"{len(scales)} scales x {len(seeds)} seeds, failing: {bad or 'none'}", "every scale and seed")
    hops = scales["L"]["hop_fraction"]
    for k, target in (("1", 0.064), ("2", 0.923), ("3", 0.012)):
        gate("U1", f"L graph distance {k} hop", within(hops[k], target, 0.01),
             f"{pct(hops[k])} mean [min, max], {len(seeds)} seeds", f"{100 * target:.1f}% +-1%p (external)")


# Figure 7 RNG curves read from the paper at reading precision 0.015
# (phase0/paper-unknowns.md section 10): CDF at path length 1..5.
FIGURE7 = {"L-p2": [0.00, 0.06, 0.19, 1.00, 1.00], "L-p16": [0.00, 0.06, 0.92, 1.00, 1.00]}


def u2() -> None:
    record = newest_result("u2-path-length")
    if record is None:
        gate("U2", "u2-path-length run", False, "no result.json", "run experiments/u2-path-length.yaml")
        return
    seeds = record["seeds"]
    cases = record["result"]["cases"]
    bad = [name for name, c in cases.items() if not c["variants"]["default"]["verify_ok_all"]]
    gate("U2", "verifier, default flags", not bad,
         f"{len(cases)} cases x {len(seeds)} seeds, failing: {bad or 'none'}", "no violation")

    base = cases["L-p4"]["variants"]["default"]
    levels = base["level_mean"]
    ok = (
        levels["WP0"]["min"] == levels["WP0"]["max"] == 64
        and levels["WP1"]["min"] == levels["WP1"]["max"] == 256
        and within(levels["IR"], 679, 1)
        and levels["OR"]["max"] <= 1
    )
    measured = ", ".join(f"{k} {v['mean']:.2f} [{v['min']:.2f}, {v['max']:.2f}]" for k, v in levels.items())
    gate("U2", "L-p4 level sizes", ok, f"{measured} (per-seed means)", "WP0 64, WP1 256, IR 679+-1, OR <=1")

    for k, target in (("1", 0.001), ("2", 0.063), ("3", 0.256), ("4", 0.680)):
        gate("U2", f"L-p4 path length {k} hops", within(base["pmf"][k], target, 0.01),
             f"{pct(base['pmf'][k])}, {len(seeds)} seeds", f"{100 * target:.1f}% +-1%p (external)")

    for case, targets in FIGURE7.items():
        cdf = cases[case]["variants"]["default"]["cdf"]
        for length, target in enumerate(targets, start=1):
            stat = cdf.get(str(length), {"mean": 1.0, "min": 1.0, "max": 1.0})
            gate("U2", f"Figure 7 {case} CDF({length})", within(stat, target, 0.015),
                 f"{stat['mean']:.3f} [{stat['min']:.3f}, {stat['max']:.3f}]", f"{target:.2f} +-0.015 (figure reading)")
        alt = cases.get(f"{case}-cm")
        if alt:
            cdf3 = alt["variants"]["default"]["cdf"]["3"]
            notes.append(f"{case} on a configuration-model graph (not a gate): CDF(3) {cdf3['mean']:.4f} "
                         f"[{cdf3['min']:.4f}, {cdf3['max']:.4f}]. Later pixel reading for p=16 was 0.925. "
                         "The CDF(3) gate retains the original target 0.920 ± 0.015.")


def unit_modules() -> None:
    """Run scripts/gate_units/u*.py (Phase 1), then p<phase>u*.py (Phase 2 on) in name order.
    Each defines check(gate, newest_result, notes), so units built in parallel add a file
    instead of editing this one."""
    units = REPO / "scripts" / "gate_units"
    for path in sorted(units.glob("u*.py")) + sorted(units.glob("p[2-9]u*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.check(gate, newest_result, notes)


def main() -> int:
    u0()
    u1()
    u2()
    unit_modules()
    width = max(len(r[1]) for r in rows)
    for unit, name, ok, measured, target in rows:
        print(f"{unit}  {name:<{width}}  {'PASS' if ok else 'FAIL'}  measured {measured}  |  target {target}")
    for note in notes:
        print(f"note  {note}")
    phase1 = [ok for unit, _, ok, *_ in rows if unit.startswith("U")]
    print(f"Phase 1 (U0–U8, including U6b): {sum(phase1)}/{len(phase1)} mixed checks pass "
          "(software, structural and numerical checks, including post-hoc tolerances)")
    failed = sum(not r[2] for r in rows)
    print(f"\n{len(rows) - failed}/{len(rows)} gates pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
