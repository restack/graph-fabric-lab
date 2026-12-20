"""Reconstruct both sparse weight tables with rational arithmetic from U22e or U22g.

Run uv run --frozen python scripts/p3u22f_verify.py [--joint] [--check].
Uses the archived flows and the ordinary exporter. No simulator or LP.
"""

import argparse
import csv
import io
import tempfile
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import yaml
from p3u22e_verify import Network, require

from rnglab import weight_precision as wp
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import slot_packets as sp

NAME = "p3u22f-sparse-packets"
TABLE = bi.ROOT / "phase3/notes/u22f-weights.tsv"


def encode(mass, lanes, maximum):
    """Override only a nonzero, nonuniform row. Work in exact units per lane."""
    total = sum(mass.values())
    single = {v: Fraction(x, lanes[v]) for v, x in mass.items()}
    if total == 0 or len(set(single.values())) == 1:
        return {}
    positive = {v: rate for v, rate in single.items() if rate}
    if len(set(positive.values())) == 1:
        return dict.fromkeys(positive, 1)
    factor = 65535 / max(positive.values()) if maximum else Fraction(65536, total)
    return {v: q for v, rate in positive.items() if (q := round(rate * factor))}


def reconstruct(net, ticks, maximum):
    """Expand each uniform column at its original frequency and add explicit traffic."""
    remaining = iter(ticks)
    base = [next(remaining) for _ in net.arcs]
    totals = {}
    lanes = net.lanes
    for (s, u), x in zip(net.arcs, base, strict=True):
        t = net.destination[s]
        total = x
        if u != t:
            choices = net.paths[u, t]
            width = sum(lanes[u, v] for v in choices)
            for v in choices:
                extra = next(remaining) if v != t else 0
                key = ("point", t, u)
                totals.setdefault(key, {})[v] = Fraction(x * lanes[u, v], width) + extra
                total += extra
        totals.setdefault(("spray", t, s), {})[u] = total
    require(next(remaining, None) is None, "too many amounts")
    out = {}
    for k, mass in totals.items():
        row = encode(mass, {v: lanes[k[2], v] for v in mass}, maximum)
        if row:
            out[k] = row
    return out


def traverse(net, table):
    """Walk each destination's pointing graph with the file's actual integer ratios."""
    load = Counter()
    widths = []
    active = 0
    for s, t in net.destination.items():
        queue = [(s, Fraction(net.demand[s]), 0)]
        received = 0
        while queue:
            u, mass, depth = queue.pop()
            if u == t:
                received += mass
                continue
            require(depth < 3, "path too long")
            hops = net.neighbors[u] if depth == 0 else net.paths[u, t]
            key = ("spray" if depth == 0 else "point", t, u)
            weights = table.get(key, dict.fromkeys(hops, 1))
            counts = {v: weights.get(v, 0) * net.lanes[u, v] for v in hops}
            if depth == 0:
                widths.append(sum(c > 0 for c in counts.values()))
            elif len({weights.get(v, 0) for v in hops}) > 1:
                active += 1
            total = sum(counts.values())
            for v, c in counts.items():
                if c:
                    amount = mass * c / total
                    load[u, v] += amount
                    queue.append((v, amount, depth + 1))
        require(received == net.demand[s], "lost traffic")
    r = max(load[e] / net.lanes[e] for e in net.arcs)
    return r, active, max(widths), sum(w > 128 for w in widths)


def verify(trial, directory):
    scene, st = sp.prepare(trial, directory)
    table = wp.parse_weights(directory / "variant.weights", scene.topo.n)
    net = Network(scene.topo, scene.route, scene.demand)
    parent = trial.proof
    solution = parent["rounds"][parent["selected"] - 1]
    amounts = aa.unpack(solution["flow"], "<u4").tolist()
    raw = reconstruct(net, amounts, trial.variant == "sparse_max")
    require(raw == table, "exported integers differ from exact rounding")
    peak, active, width, wide = traverse(net, table)
    require(peak == Fraction(st["peak"]) and active == st["active_point"], "sparse replay")
    stats = []
    if trial.first_hops is not None:
        allowed = {a for a, ok in zip(net.arcs, trial.first_hops, strict=True) if ok}
        require(wide == 0 and width <= 128, "neighbor count")
        lanes = []
        for s, t in net.destination.items():
            used = table.get(("spray", t, s), net.neighbors[s])
            require(all((s, u) in allowed for u in used), "wrong neighbors after rounding")
            lanes.append(sum(net.lanes[s, u] for u in used))
        stats = [parent["cap_changed"][0], min(lanes), max(lanes)]
    return [trial.size, trial.seed, trial.variant, parent["h_changed"][0], trial.reference["rows"]["point"],
            st["point"], active, width, wide, st["max_weight"], st["max_sum"], str(peak),
            f"{float(peak):.10f}", int(peak <= 1), st["weight_sha256"], *stats]


def report(joint=False):
    name = "p3u22g-joint-packets" if joint else NAME
    stats = ["U22b_changed", "min_lanes", "max_lanes"] if joint else []
    cfg = yaml.safe_load((bi.ROOT / "experiments" / (name + ".yaml")).read_bytes())
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(["gpus", "seed", "variant", "H_changed", "U21_point", "written_point", "active_changed",
                     "max_neighbors", "over_128", "max_weight", "max_active_sum", "peak", "r", "fits", "weight_sha256", *stats])
    rows = []
    for trial in sp.trials(cfg):
        if trial.variant != "repeat":
            with tempfile.TemporaryDirectory() as directory:
                if joint:
                    require(trial.variant == "sparse_max" and trial.first_hops is not None, "expected U22g")
                    rows.append(verify(replace(trial, variant="sparse_scale"), Path(directory)))
                rows.append(verify(trial, Path(directory)))
    require(len(rows) == (6 if joint else 12) == len({tuple(row[:3]) for row in rows}), "missing weight tables")
    writer.writerows(rows)
    return stream.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--joint", action="store_true", help="use both U22g weight conversions")
    args = parser.parse_args()
    result = report(args.joint)
    table = TABLE.with_name("u22g-weights.tsv") if args.joint else TABLE
    if args.check:
        require(table.read_text() == result, "changed table")
    else:
        table.write_text(result)
    print(result, end="")
