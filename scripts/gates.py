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


def main() -> int:
    u0()
    width = max(len(r[1]) for r in rows)
    for unit, name, ok, measured, target in rows:
        print(f"{unit}  {name:<{width}}  {'PASS' if ok else 'FAIL'}  measured {measured}  |  target {target}")
    failed = sum(not r[2] for r in rows)
    print(f"\n{len(rows) - failed}/{len(rows)} gates pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
