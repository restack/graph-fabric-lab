"""Check the U22c proof directly on cable counts, without the packing code.

    uv run --frozen python scripts/p3u22c_verify.py [--check]

Independently enumerate the possible group sizes at the witness rack. Expand
the saved counts into unit paths, checking the load and slot limits after
trimming the paths at every integer width in the claimed interval.
"""

import argparse
import base64
import json
import zlib
from pathlib import Path

import numpy as np
from gate_units import p3u22 as gate
from p3u20_verify_flows import cables, require

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop as exp
from rnglab.experiments import physical_archive as archive
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as source

ROOT = Path(__file__).resolve().parents[1]


def lower_at_rack(m, hops, s, t, hist, start, maximum):
    """One scalar bottleneck per neighbor. Check all denominators, including ties."""
    capacities = []
    for u in np.flatnonzero(m[s]):
        via = [int(v) for v in hops[t, u] if v >= 0]
        available = int(m[s, u])
        if u != t:
            legs = sum(int(m[u, v]) if v == t else min(int(m[u, v]), int(m[v, t])) for v in via)
            available = min(available, legs)
        require(available > 0, "no continuation")
        capacities.append(available)
    require(archive.matches([capacities.count(f) for f in range(1, 10)], hist), "different capacities")
    # With m positive slots to a neighbor, its count must be less than k*F/K.
    # Counting the positive allowable integers gives the maximum such m.
    for width in range(start, maximum + 1):
        k = np.arange(1, width + 1)
        total = np.zeros_like(k)
        for f, number in enumerate(hist, 1):
            for copies in range(1, f):
                total += number * (copies * width < k * f)
        require(np.all(total < k), "slot lower bound not witnessed")


def unit_paths(m, hops, sigma, demand, data):
    """Dense (source, neighbor, forwarding choice) order, padded by the destination."""
    src, neighbor = np.nonzero(m)
    target = sigma[src]
    rows = hops[target, neighbor].copy()
    direct = neighbor == target
    require((rows[direct] == -1).all() and (rows[~direct, 0] >= 0).all(), "invalid continuation")
    rows[direct, 0] = target[direct]
    idx, col = np.nonzero(rows >= 0)
    via = rows[idx, col]
    first, last = neighbor[idx], target[idx]
    require(np.all((first == last) | (m[first, via] > 0)), "non-link second hop")
    onward = via != last
    require(np.all(m[via[onward], last[onward]] > 0), "non-link final hop")
    rest = hops[last[onward], via[onward]]
    require(np.all(rest[:, 0] == last[onward]) and np.all(rest[:, 1:] == -1), "non-terminal third hop")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(base64.b64decode(data, validate=True), idx.size + 1)
    require(len(raw) == idx.size and decoder.eof and not decoder.unused_data, "malformed path counts")
    counts = np.frombuffer(raw, dtype=np.uint8)
    require(counts.max() <= m.max(), "path over capacity")
    chosen = np.repeat(np.arange(idx.size), counts)
    sent = src[idx[chosen]]
    require(np.array_equal(sent, np.repeat(np.arange(len(m)), demand)), "source totals")
    return sent, first[chosen], via[chosen], last[chosen]


def all_widths(m, paths, demand, start):
    """Charge the chosen prefixes in units of 1/K of a lane. No floating point."""
    n = len(m)
    maximum = int(demand.max())
    rank = np.arange(demand.sum()) - np.repeat(np.cumsum(demand) - demand, demand)
    peak_point = 0
    for width in range(start, maximum + 1):
        s, u, v, t = (a[rank < width] for a in paths)
        require(np.array_equal(np.bincount(s, minlength=n), np.minimum(demand, width)), "spray width")
        # A path from s carries demand[s]/min(demand[s], width). A permutation
        # gives every path in any pointing row the same charge per slot.
        volume = np.maximum(demand[s], width)
        load = np.zeros_like(m)
        point = np.zeros_like(m)
        np.add.at(load, (s, u), volume)
        for tail, head in ((u, v), (v, t)):
            use = tail != t
            np.add.at(load, (tail[use], head[use]), volume[use])
            np.add.at(point, (tail[use], t[use]), 1)
        require(point.max() <= width, "point width")
        peak_point = max(peak_point, int(point.max()))
        require(np.all(load <= maximum * m), "link over capacity")
        require(np.any((m > 0) & (load == maximum * m)), "predicted bound not attained")
    return peak_point


def verify(draw, row, width):
    info = draw.identity
    require(archive.matches({k: row[k] for k in info}, info), "identity")
    require(row["verdict"] == "exact" and row["width"] == width and row["missing"] == 0, "incomplete evidence")
    g, route, adj, via, plant = pc.fabric(draw.design, info["seed"], draw.settings)
    require(plant["sha256"] == info["fabric_sha256"] and np.array_equal(route.destinations, np.arange(g.n)),
            "unexpected plant or destination order")
    tr = (pc.full_permutation(g, draw.sigma) if draw.sigma is not None
          else pc.matrix(g, adj, via, info["seed"], info["kind"], info["index"]))
    require(np.all(tr.rate == 1) and aa.traffic_sha(tr, g.capacity) == info["traffic_sha"], "traffic")
    sigma = np.empty(g.n, dtype=int)
    sigma[tr.src] = tr.dst
    lo, rem = divmod(info["gpus"] // 8, g.n)
    demand = 4 * (lo + (np.arange(g.n) < rem).astype(np.int64))
    aa.check_permutation(tr.src, tr.dst, demand)
    maximum = int(demand.max())
    s = row["source"]
    require(type(s) is int and 0 <= s < g.n and demand[s] == maximum == row["demand"], "witness source")
    m = cables(g, draw.settings["plant"]["max_connectors"])
    lower_at_rack(m, route.next_hop, s, sigma[s], row["histogram"], width, maximum)
    units = unit_paths(m, route.next_hop, sigma, demand, row["counts"])
    peak_point = all_widths(m, units, demand, width)
    return (info["gpus"], info["seed"], info["kind"], info["index"], info["traffic_sha"], s, sigma[s],
            width, maximum, maximum - width + 1, peak_point, row["steps"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the tracked TSV without modifying it")
    args = parser.parse_args()
    path = max((ROOT / "results" / gate.SLOTS).glob("*/result.json"))
    record = json.loads(path.read_bytes())
    cfg, messages = gate.provenance(record, gate.SLOTS, gate.SLOT_CONFIG)
    rows = record["result"]["records"]
    require(messages == [gate.slots.logline(row) for row in rows], "different log")
    parent = source._read(cfg["source"])
    draws = [d for group in exp.groups(parent["config"]) for d in group]
    widths = {case["gpus"]: case["slots"] for case in cfg["cases"]}
    report = [("gpus\tseed\tkind\tindex\ttraffic_sha\tsource\ttarget\twidth_min_tested\twidth_for_one"
              "\twidths_checked\tmax_point_slots\trepair_steps")]
    total = 0
    for draw, row in zip(draws, rows, strict=True):
        values = verify(draw, row, widths[draw.identity["gpus"]])
        report.append("\t".join(map(str, values)))
        total += values[9]
    output = ROOT / "phase3/notes/u22c-widths.tsv"
    data = ("\n".join(report) + "\n").encode()
    if args.check:
        require(output.read_bytes() == data, "different width table")
    else:
        output.write_bytes(data)
    print(f"{len(rows)} paired slot proofs, {total} widths checked, {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
