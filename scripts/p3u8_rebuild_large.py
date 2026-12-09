"""Rebuild results/p3u8-large/<run>/result.json from its run.log.

The run was killed by the session's 2-hour background limit before it wrote result.json. Every screen,
confirm and verdict line is in run.log, so this rebuilds the checks from them: a check with an
"LP-verified" line is found (its confirm line gives the worst r over the LPs it names), and a check
without one gets an `error` saying the run stopped before it ended, so it decides nothing. The table
and curve are the closed forms, recomputed. The record says `rebuilt_from: run.log`; its elapsed time
spans the first and last log lines, and package versions were not logged.

    uv run python scripts/p3u8_rebuild_large.py results/p3u8-large/20261209T031946Z-81058d9
"""

import json
import re
from datetime import datetime
import sys
from pathlib import Path

import yaml

from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import tier_crossover as tc

SCREEN = re.compile(r"INFO (\S+): screen n=(\d+) d=(\d+) .*-> (pass|fail)")
CONFIRM = re.compile(r"INFO (\S+): confirm n=(\d+) p=(\d+) h=(\d+) over (\d+) LPs: r ([\d.]+) \[([\d.]+), ([\d.]+)\] "
                     r"-> (pass|fail)")
FOUND = re.compile(r"INFO (\S+): LP-verified 1:1 at n=(\d+) d=(\d+)")
LIMIT = re.compile(r"n=(\d+) d=(\d+) c=\S+ p=(\d+) h=(\d+) seed (\d+) matrix (\d+): LP r ([\d.]+) \((?!Optimal)([^,]+), "
                   r"\d+ cols, (\d+) s\)")
STAMP = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+) ", re.M)
COMMIT = re.compile(r"git commit ([0-9a-f]{40})( \(dirty code tree\))?")


def rebuild(run_dir: Path) -> dict:
    config = yaml.safe_load((run_dir / "config.yaml").read_text())
    log = (run_dir / "run.log").read_text()
    commit, dirty = COMMIT.search(log).groups()
    hs = config["routing"]["spraypoint"]["h"]
    checks = []
    for spec in config["lp_checks"]:
        e, p, rng, h = spec["endpoints"], spec["ports"], spec["rng"], tuple(spec["h"])
        case = tc.case(e, p, rng, h)
        name = case.name
        confirms = {int(m[1]): m for m in CONFIRM.finditer(log) if m[0] == name}
        tried = []
        for m in SCREEN.finditer(log):
            if m[1] != name:
                continue
            n = int(m[2])
            c = confirms.get(n)
            confirmed = None
            if c and c[9] == "pass":
                confirmed = {"p": int(c[3]), "h": int(c[4]), "lps": int(c[5]),
                             "r_feasible": {"mean": float(c[6]), "min": float(c[7]), "max": float(c[8])}}
            tried.append({"n": n, "d": int(m[3]), "screen_pass": m[4] == "pass", "confirmed": confirmed})
        found_line = next((m for m in FOUND.finditer(log) if m[1] == name), None)
        out = {**spec, "clos": tc.clos(e, p), "model": tc.model(e, p, rng, h), "tried": tried, "trail": [],
               "found": None}
        if found_line:
            cand = ns.candidate(case, int(found_line[2]))
            routing = next(t["confirmed"] for t in tried if t["n"] == cand.n)
            out["found"] = {"n": cand.n, "d": cand.d, "c_lo": cand.c_lo, "c_hi": cand.c_hi,
                            "count_hi": cand.count_hi, **tc.rng_counts(e, cand), "routing": routing}
        else:
            limits = [m for m in LIMIT.finditer(log) if _is(ns.candidate(case, int(m[1])), int(m[2]))]
            out["error"] = "run stopped before the check ended (rebuilt from run.log)" + "".join(
                f"; LP {m[8]} after {m[9]} s at n={m[1]} p={m[3]} h={m[4]} seed {m[5]} matrix {m[6]}" for m in limits)
        checks.append(out)
    table = [tc.fabrics(g, p, hs) for p in config["ports"] for g in config["gpus"]]
    curve = [tc.fabrics(g, p, hs) for p in config["ports"] for g in tc.curve_gpus(config["curve"], p)]
    stamps = [datetime.strptime(m, "%Y-%m-%d %H:%M:%S,%f") for m in STAMP.findall(log)]
    started = datetime.strptime(run_dir.name.split("-")[0], "%Y%m%dT%H%M%SZ")
    return {"experiment": config["experiment"], "kind": config["kind"], "run": run_dir.name,
            "seeds": config["seeds"], "git": {"commit": commit, "dirty": bool(dirty)}, "rebuilt_from": "run.log",
            "started_utc": started.isoformat(timespec="seconds") + "+00:00",
            "elapsed_s": round((stamps[-1] - stamps[0]).total_seconds(), 3),
            "environment": {"versions": "not in run.log (rebuilt)"},
            "config": config, "result": {"table": table, "curve": curve, "checks": checks}}


def _is(cand, d: int) -> bool:
    """The log line's (n, d) is this check's candidate."""
    return isinstance(cand, ns.Candidate) and cand.d == d


if __name__ == "__main__":
    run_dir = Path(sys.argv[1])
    record = rebuild(run_dir)
    (run_dir / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    for c in record["result"]["checks"]:
        print(c["endpoints"], c["ports"], c["rng"], "found", c["found"] and c["found"]["n"], c.get("error", ""))
