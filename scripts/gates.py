"""Print every Phase 1 gate from phase1/PLAN.md section 4 as PASS or FAIL.

Usage: uv run python scripts/gates.py

U0 runs pytest and the empty experiment itself. U1 and U2 read the newest
result.json under results/<experiment>/, so run their configs first:

    uv run rnglab run experiments/u1-topology.yaml
    uv run rnglab run experiments/u2-path-length.yaml

Exit status is 1 when any gate fails.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

from rnglab import cli

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
rows: list[tuple[str, str, bool, str, str]] = []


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


def main() -> int:
    u0()
    u1()
    width = max(len(r[1]) for r in rows)
    for unit, name, ok, measured, target in rows:
        print(f"{unit}  {name:<{width}}  {'PASS' if ok else 'FAIL'}  measured {measured}  |  target {target}")
    failed = sum(not r[2] for r in rows)
    print(f"\n{len(rows) - failed}/{len(rows)} gates pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
