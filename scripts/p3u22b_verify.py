"""Audit the U22b choices and replay 2^16-scale U21 tables using rational path shares.

    uv run --frozen python scripts/p3u22b_verify.py [--check]

The packet simulator is not invoked. The width limit applies to the active pairs
of each permutation and counts distinct neighbors, not replicated ECMP slots.
"""

import argparse
import hashlib
import json
import math
import tempfile
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml
from gate_units import p3u22 as gate
from p3u20_verify_flows import cables, replay, require, unpack

from rnglab import htsim_export, oversub
from rnglab import weight_precision as wp
from rnglab.experiments import neighbor_cap as cap
from rnglab.experiments import physical_crossover as pc

SCALE = 1 << 16


def exact_peak(m, hops, sigma, demand, allowed, tab):
    """Charge every leg of a path, even if a three-hop path revisits the source."""
    load = defaultdict(Fraction)
    peak_width = 0
    for s, t in enumerate(sigma.tolist()):
        spray = tab.get(("spray", t, s))
        if spray is None:
            spray = {int(u): 1 for u in np.flatnonzero(m[s])}
        first = [(u, w * int(m[s, u])) for u, w in spray.items() if w]
        total = sum(w for _, w in first)
        require(total > 0 and all(allowed[s, u] and w > 0 for u, w in first), "active spray outside mask")
        peak_width = max(peak_width, len(first))
        for u, w in first:
            amount = Fraction(int(demand[s]) * w, total)
            load[s, u] += amount
            if u == t:
                continue
            options = [v for v in hops[t, u].tolist() if v >= 0]
            point = tab.get(("point", t, u), dict.fromkeys(options, 1))
            onward = [(v, int(m[u, v]) * w2) for v, w2 in point.items() if w2]
            denom = sum(q for _, q in onward)
            require(denom > 0 and all(v in options and q > 0 for v, q in onward), "bad point weights")
            for v, q in onward:
                part = amount * Fraction(q, denom)
                load[u, v] += part
                if v != t:
                    require([x for x in hops[t, v] if x >= 0] == [t], "unexpected last hop")
                    load[v, t] += part
    return max(v / int(m[k]) for k, v in load.items()), peak_width


def dense_check(m, hops, sigma, demand, old, row, limit):
    """Check both integer witnesses against cable counts and price every retained path."""
    src, dst = np.nonzero(m)
    replay(m, hops, sigma, demand, old)
    require(row["verdict"] == "fits" and Fraction(row["peak"]) <= 1, "requires a feasible construction")
    # The LP columns and their ordering are unchanged when spray bounds are zero.
    replay(m, hops, sigma, demand, {"columns": old["columns"], "upper": row["upper"], "verdict": "pass"})
    volume = np.full_like(m, -1)
    volume[src, dst] = unpack(old["upper"]["flow"])[-len(src):]
    keep = np.argsort(-volume, axis=1, kind="stable")[:, :limit]
    allowed = np.zeros_like(m, dtype=bool)
    np.put_along_axis(allowed, keep, True, axis=1)
    require(np.all(m[allowed] > 0), "non-link selected")
    require(hashlib.sha256(allowed[src, dst].tobytes()).hexdigest() == row["mask_sha256"], "wrong support")
    spray = unpack(row["upper"]["flow"])[-len(src):]
    require(not spray[~allowed[src, dst]].any(), "inactive first hop")
    price = np.zeros_like(m)
    price[src, dst] = unpack(row["prices"])
    bill = 0
    for s, t in enumerate(sigma.tolist()):
        costs = []
        for u in keep[s]:
            rest = 0 if u == t else min(price[u, v] + price[v, t] for v in hops[t, u] if v >= 0)
            costs.append(int(price[s, u] + rest))
        bill += int(demand[s]) * min(costs)
    require(Fraction(bill, int((m * price).sum())) == Fraction(row["lower"]), "price mismatch")
    return allowed


def make_weights(g, route, tr, upper, path):
    """Convert the H-format flow to the share arrays expected by the U21 exporter."""
    split = oversub.even_split(g, route)
    cm = oversub._Commodities(g, route, tr)
    index = np.nonzero(cm.valid & cm.reachable()[:, :, None])
    data = unpack(upper["flow"])
    point = np.zeros_like(split.point)
    point[index] = data[:index[0].size]
    total = point.sum(axis=2, keepdims=True)
    np.divide(point, total, out=split.point, where=total > 0)
    src = g.arc_src[cm.spray_arc]
    slot = cm.spray_arc - g.indptr[src]
    split.spray[src, cm.entry_row, slot] = data[index[0].size:] / (g.capacity[src] * upper["scale"])
    split.meta.update(source="p3u22b")
    htsim_export.write_weights(path, g, route, split, scale=SCALE)
    tab = wp.parse_weights(path, g.n)
    wp.validate(tab, g, route)
    return tab


def verify_one(item, row, cfg, path):
    candidate, settings, perm, old = item
    g, route, _, _, plant = pc.fabric(candidate, old["seed"], settings)
    require(row["fabric_sha256"] == plant["sha256"] and np.array_equal(route.destinations, np.arange(g.n)),
            "wrong graph or row order")
    m = cables(g, settings["plant"]["max_connectors"])
    lo, rem = divmod(cfg["gpus"] // 8, g.n)
    demand = 4 * (lo + (np.arange(g.n) < rem).astype(np.int64))
    sigma = np.asarray(perm)
    tr = pc.full_permutation(g, sigma)
    allowed = dense_check(m, route.next_hop, sigma, demand, old, row, cfg["limit"])
    tab = make_weights(g, route, tr, row["upper"], path)
    peak, width = exact_peak(m, route.next_hop, sigma, demand, allowed, tab)
    split = wp.replay_split(tab, g, route)
    existing = oversub.split_load(g, route, tr, split).r
    require(math.isclose(float(peak), existing, abs_tol=1e-12, rel_tol=0), "fractional replay differs")
    require(width <= cfg["limit"], "too many active neighbors")
    return (row["seed"], row["old_width"], row["width"], int((m * allowed).sum(axis=1).min()),
            width, sum(k == "point" for k, _, _ in tab), max(max(w.values()) for w in tab.values()),
            row["peak"], str(peak), f"{float(peak):.9f}", "fits" if peak <= 1 else "overload", wp.file_digest(path))


def verify_table(tsv, path):
    require(tsv.encode() == path.read_bytes(), f"replayed table differs from {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare the full TSV and weight file digests")
    args = parser.parse_args()
    cfg = yaml.safe_load((gate.ROOT / "experiments" / f"{gate.CAP}.yaml").read_bytes())
    path = max((gate.ROOT / "results" / gate.CAP).glob("*/result.json"))
    rows = gate.validate_cap(json.loads(path.read_bytes()))
    lines = [("seed\told_width\twidth\tmin_lanes\tquantized_width\tpoint_rows\tmax_weight\tflow_upper"
             "\texact_table_peak\ttable_peak\tverdict\tweight_sha256")]
    with tempfile.TemporaryDirectory() as temp:
        for item, row in zip(cap.sample(cfg), rows, strict=True):
            values = verify_one(item, row, cfg, Path(temp) / "cap.weights")
            lines.append("\t".join(map(str, values)))
    tsv = "\n".join(lines) + "\n"
    if args.check:
        verify_table(tsv, gate.ROOT / "phase3/notes/u22b-weights.tsv")
        print(f"replayed {len(rows)} restricted integer flows and weight files, entire table matches")
    else:
        print(tsv, end="")


if __name__ == "__main__":
    main()
