"""Replay every P3-U20 B point with the C implementation, including untested sizes.

This is a deliberately separate, slower cross-check. Run from the repository root
with OPENBLAS_NUM_THREADS=1 uv run python scripts/p3u20_compare.py.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_breakout as breakout
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_screen as ps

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


def compare_units(screen, cfg):
    """Repeat B at the two U8 sizes with the same physical port rates as H.

    R1 and U are in 400G units for B and 100G for H. Compare their signs
    within each row. Never compare the absolute differences across units.
    """
    stored = screen["result"]
    table = csv.DictReader(stored["points"], fieldnames=stored["columns"], delimiter="\t")
    rows = {(int(r["gpus"]), int(r["n"]), int(r["seed"])): r for r in table}
    plan = screen["config"]
    if plan["wiring"] != cfg["plant"] or plan["seeds"] != cfg["historical_seeds"]:
        raise ValueError("wiring or seed mismatch")
    for case in cfg["cases"]:
        ports, cand = breakout.candidates(case, cfg["units"])
        c = 4 * ps.loads(case["gpus"] // 8, case["n"])
        if not np.array_equal(cand.capacity(), c) or cand.d != 4 * (case["ports"] - max(c) // 4):
            raise ValueError("lane budget")
        for seed in plan["seeds"]:
            base = rows[case["gpus"], ports.n, seed]
            if check_point(case, ports.n, seed, cfg, base) != base["status"]:
                raise ValueError("B exclusion changed")
            g = pc.plant(cand, seed, cfg["plant"])
            mat = ps.capacity_matrix(g)
            b = ps.counting(mat, c, seed, plan["counting_stream"], plan["overload"])
            tr = pc.matrix(g, *pc.structure(g), seed, "counting", 0)
            if digest(aa.sigma_of(tr)) != b["sigma_sha"]:
                raise ValueError("H counting permutation differs from B")
            yield dict(gpus=case["gpus"], seed=seed, n=ports.n, ports=int(base["d"]),
                       original=int(base["R1"])-int(base["U"]), lanes=cand.d,
                       scaled=b["R1"]-b["U"], lane_bound=b["r_star"], traffic=aa.traffic_sha(tr, c))


def pair_shortfall(a, c, sigma):
    """What cannot fit on one or two hops at unit capacity, even in isolation?

    The pairwise paths are simultaneous only within one source/destination
    pair. Zero shortfall says nothing about sharing across pairs.
    """
    n = len(c)
    nodes = np.arange(n)
    if (a.shape != (n, n) or np.any(a < 0) or not np.array_equal(a, a.T) or a.diagonal().any()
            or not np.array_equal(np.sort(sigma), nodes) or (sigma == nodes).any()
            or not np.array_equal(c, c[sigma])):
        raise ValueError("unexpected graph or permutation")
    enabled = (c[:, None] == c[None, :]) & ~np.eye(n, dtype=bool)
    margin = a + ps.two_hop(a) - c[:, None]
    via_three = int(np.maximum(-margin[nodes, sigma], 0).sum())
    one = int(np.minimum(a[nodes, sigma], c).sum())
    total = int(c.sum())
    return dict(neighbors=Fraction(int(np.count_nonzero(a)), n), pairs=int(enabled.sum()),
                short=int((margin[enabled] < 0).sum()), min_margin=int(margin[enabled].min()),
                long_units=via_three, demand=total,
                needed=2 * total - one + via_three, capacity=int(a.sum()))


def paired_witnesses(cfg):
    """Reuse A's exact plant-specific permutations on both port models. Historical seeds only."""
    source = breakout.follow._read(cfg["source"])
    for case in cfg["cases"]:
        _, lanes = breakout.candidates(case, cfg["units"])
        bundled = pc.candidate(case, lanes.n)
        original = breakout.history(cfg, source, case)
        for seed, inputs in original.items():
            sigma, sha = inputs["a_plant", 0]
            matched, = [w for w in source["result"]["witnesses"] if w["traffic_sha"] == sha]
            for mode, cand in (("A", bundled), ("H", lanes)):
                graph = pc.plant(cand, seed, cfg["plant"])
                stats = pair_shortfall(ps.capacity_matrix(graph), cand.capacity().astype(np.int64), sigma)
                if mode == "A" and stats["needed"] - stats["capacity"] != matched["excess"]:
                    raise ValueError("changed A excess")
                yield dict(model=mode, n=cand.n, seed=seed, input_400g=sha, **stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ports", action="store_true",
                      help="compare the B and H port units at the two U8 sizes only")
    mode.add_argument("--pairs", action="store_true",
                      help="compare short paths for the same historical A permutation in A and H")
    args = parser.parse_args()
    if args.ports or args.pairs:
        settings = yaml.safe_load((ROOT / "experiments/p3u20-breakout.yaml").read_text())
    if args.pairs:
        for i, row in enumerate(paired_witnesses(settings)):
            if i == 0:
                print(*row.keys())
            print(*row.values())
    elif args.ports:
        print("GPUs seed n B_ports B_excess_400G H_lanes H_excess_100G H_bound H_demand")
        for row in compare_units(latest("screen"), settings):
            print(*row.values())
    else:
        counts = compare(latest("screen"), latest("physical-crossover"))
        print(f"{counts.total()} points agree:", dict(counts))
