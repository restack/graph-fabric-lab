"""Replay every P3-U20 B point with the C implementation, including untested sizes.

This is a deliberately separate, slower cross-check. Run from the repository root
with OPENBLAS_NUM_THREADS=1 uv run python scripts/p3u20_compare.py.
"""

import csv
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc

ROOT = Path(__file__).resolve().parents[1]


def latest(name):
    path = sorted((ROOT / "results" / f"p3u20-{name}").glob("*/result.json"))[-1]
    return json.loads(path.read_text())


def digest(a):
    return hashlib.sha256(np.asarray(a, dtype="<i8").tobytes()).hexdigest()[:16]


def check_point(case, n, seed, cfg, row):
    """Check the allocation, then the physical capacities and exact floor."""
    cand = pc.candidate(case, n)
    if isinstance(cand, str):
        return "ineligible"
    if cand.d != int(row["d"]):
        raise ValueError("bundled degree")
    try:
        graph = pc.plant(cand, seed, cfg["plant"])
    except ValueError as exc:
        if str(exc).startswith("trunk counts "):
            return "wiring_failed"
        raise
    a, via = pc.structure(graph)
    tr = pc.matrix(graph, a, via, seed, "counting", 0)
    if digest(a) != row["a_sha"] or digest(aa.sigma_of(tr)) != row["sigma_sha"]:
        raise ValueError("multigraph or counting permutation")
    units = int(graph.link_degree.sum())
    if units != int(row["U"]) or units != 2 * int(row["links"]):
        raise ValueError("directed capacity")

    def cost(r):
        bound = pc.capacity_test(tr, graph, a, via, r)
        return Fraction(bound["needed"], bound["scale"])

    # The function is strictly decreasing in r. Checking equality at the
    # recorded root independently tests the piecewise-linear inversion in B.
    at_limit = cost(Fraction(10001, 10000))
    if (cost(Fraction(1)) != int(row["R1"]) or cost(Fraction(row["r_star"])) != units
            or at_limit != Fraction(row["g_lambda"])):
        raise ValueError("one-hop and two-hop capacity bound")
    return "overloaded" if at_limit > units else "not_excluded"


def compare(screen, sizing):
    data, cfg = screen["result"], sizing["config"]
    table = csv.DictReader(data["points"], fieldnames=data["columns"], delimiter="\t")
    rows = {(int(r["gpus"]), int(r["n"]), int(r["seed"])): r for r in table}
    if len(rows) != len(data["points"]):
        raise ValueError("duplicate plant")
    counts = Counter()
    for case in cfg["cases"]:
        base = pc.baseline(case)
        for n in range(base["start"], base["wired"]):
            for seed in cfg["search_seeds"]:
                key = case["gpus"], n, seed
                row = rows.pop(key)
                try:
                    outcome = check_point(case, n, seed, cfg, row)
                except ValueError as exc:
                    raise ValueError(f"{key}: {exc}") from exc
                if outcome != row["status"]:
                    raise ValueError(f"{key}: {outcome} vs {row['status']}")
                counts[outcome] += 1
    if rows:
        raise ValueError("extra plants")
    return counts


if __name__ == "__main__":
    counts = compare(latest("screen"), latest("physical-crossover"))
    print(f"{counts.total()} points agree:", dict(counts))
