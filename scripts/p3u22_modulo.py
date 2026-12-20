"""Isolate the 32-bit remainder operation on the 36 new U22 packet tables.

A switch reuses its word on a revisit, as GraphSwitch does. For comparison,
also give each lookup a fresh word. Both use uniform words. Unlike UEC or
p3u22d_entropy.py this counterfactual has no flow IDs or finite entropy cycle.
Run uv run --frozen python scripts/p3u22_modulo.py [--check].
"""

import argparse
import csv
import io
import tempfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

import yaml
from p3u22d_entropy import JOINT, NAME, SPARSE, ports
from p3u22e_verify import Network, require

from rnglab import weight_precision as wp
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import slot_packets as sp

NOTES = bi.ROOT / "phase3/notes"
OUT = NOTES / "u22-modulo.tsv"
WORDS = 1 << 32
HOPS = 3


def outcomes(weights, words=WORDS):
    """Count words hitting each interval of GraphSwitch's cumulative table."""
    total = sum(weights)
    if not weights or min(weights) < 0 or not 0 < total < words:
        raise ValueError("invalid cumulative table")
    full, extra = divmod(words, total)
    # Residues [0, extra) occur one more time in [0, words).
    counts = []
    for weight in weights:
        spill = min(weight, extra)
        counts.append(full * weight + spill)
        extra -= spill
    return counts


def revisit_counts(first, back, m, words):
    """Count (source word, intermediate word) pairs by the last parallel lane.

    The final lookup at the source picks word % m. Its input is the first
    lookup's word, so preserve that choice within each first-hop interval.
    """
    if m < 1 or not first:
        raise ValueError("empty return path")
    counts = [0] * m

    def add(start, width, copies):
        whole, rest = divmod(width, m)
        for i in range(m):
            counts[(start + i) % m] += copies * (whole + (i < rest))

    total = sum(weight for _, weight in first)
    if not 0 < total < words or any(w < 0 for _, w in first):
        raise ValueError("invalid first hop")
    full, extra = divmod(words, total)
    start = 0
    for neighbor, weight in first:
        returns = back.get(neighbor, 0)
        if returns and weight:
            # The starting residue repeats after at most m complete tables.
            for j in range(min(m, full)):
                copies = (full - 1 - j) // m + 1
                add(start + j * total, weight, returns * copies)
            add(start + full * total, min(weight, max(0, extra - start)), returns)
        start += weight
    return counts


def replay(net, outgoing, toward, heads, table, words=WORDS):
    """Count all triples of words exactly, charging each directed lane separately.

    A short path ignores its unused words. Accumulate the traffic in units of
    1/words**3. A second visit to the source uses its pointing row.
    """
    unit = words**HOPS
    loads = [0] * len(heads)
    correction = Counter()
    max_sum = revisits = 0
    for s, t in net.destination.items():
        require(s != t, "permutation must change racks")
        demand = int(net.demand[s])
        pending = {s: demand}
        back = Counter()
        delivered = 0
        for depth in range(HOPS):
            scale = words ** (HOPS - depth - 1)
            following = Counter()
            for u, mass in pending.items():
                if depth == 0:
                    lanes = outgoing[u]
                    row = table.get(("spray", t, u))
                else:
                    lanes = [i for v in net.paths[u, t] for i in toward[u, v]]
                    row = table.get(("point", t, u))
                weights = [1 if row is None else row.get(heads[i], 0) for i in lanes]
                max_sum = max(max_sum, sum(weights))
                hits = outcomes(weights, words)
                if depth == 0:
                    first = [(heads[i], w) for i, w in zip(lanes, weights, strict=True)]
                elif u == s:
                    require(
                        depth == 2
                        and all(heads[i] == t for i in lanes)
                        and set(weights) == {1},
                        "a source revisit must point directly over unit-weight lanes",
                    )
                    revisits += 1
                    pairs = revisit_counts(first, back, len(lanes), words)
                    require(sum(pairs) * demand == mass, "inconsistent return mass")
                    for i, count, n in zip(lanes, pairs, hits, strict=True):
                        correction[i] += demand * count * words - mass * n
                for i, n in zip(lanes, hits, strict=True):
                    if not n:
                        continue
                    amount = mass * n
                    loads[i] += amount * scale
                    if depth == 1 and heads[i] == s:
                        back[u] += n
                    if heads[i] == t:
                        delivered += amount * scale
                    else:
                        following[heads[i]] += amount
            pending = following
        require(
            not pending and delivered == unit * demand,
            "did not deliver the permutation",
        )
    shared = loads.copy()
    for i, change in correction.items():
        shared[i] += change
    require(min(shared) >= 0 and sum(correction.values()) == 0, "invalid adjusted load")
    return loads, shared, max_sum, revisits


def measure(trial, directory, ref):
    scene, st = sp.prepare(trial, directory)
    require(scene.route.first_hop == "all_neighbors", "expected a Spraypoint first hop")
    require(
        st["weight_sha256"] == ref["weight_sha256"],
        "weight file differs from packet run",
    )
    net = Network(scene.topo, scene.route, scene.demand)
    table = wp.parse_weights(directory / "variant.weights", scene.topo.n)
    wp.validate(table, scene.topo, scene.route)
    heads = scene.links.head[: scene.links.fabric].tolist()
    loads, shared, largest, revisits = replay(net, *ports(scene), heads, table)
    unit = WORDS**HOPS
    peak = Fraction(max(loads), unit)
    other = Fraction(max(shared), unit)
    file_r = st["quantized_r"]
    require(f"{file_r:.9f}" == ref["fluid_r"], "file replay differs")
    changes = [abs(a - b) for a, b in zip(loads, shared, strict=True)]
    return [
        largest,
        f"{file_r:.9f}",
        str(peak),
        f"{float(peak):.9f}",
        loads.index(max(loads)),
        sum(x > unit for x in loads),
        int(peak <= 1),
        revisits,
        str(other),
        f"{float(other):.9f}",
        shared.index(max(shared)),
        sum(x > unit for x in shared),
        int(other <= 1),
        sum(x != 0 for x in changes),
        str(Fraction(max(changes), unit)),
        st["weight_sha256"],
    ]


def report():
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(
        [
            "unit",
            "gpus",
            "seed",
            "variant",
            "max_sum",
            "file_r",
            "word_peak",
            "word_r",
            "peak_lane",
            "lanes_over_one",
            "fits",
            "return_sources",
            "switch_peak",
            "switch_r",
            "switch_peak_lane",
            "switch_over_one",
            "switch_fits",
            "changed_lanes",
            "max_lane_change",
            "weight_sha256",
        ]
    )
    for unit, name, count in (
        ("u22d", NAME, 21),
        ("u22f", SPARSE, 12),
        ("u22g", JOINT, 3),
    ):
        cfg = yaml.safe_load((bi.ROOT / "experiments" / (name + ".yaml")).read_bytes())
        with (NOTES / f"{unit}-times.tsv").open() as f:
            rows = [
                r for r in csv.DictReader(f, delimiter="\t") if r["variant"] != "u21"
            ]
        known = {(int(r["gpus"]), int(r["seed"]), r["variant"]): r for r in rows}
        require(len(known) == len(rows) == count, "incomplete packet rows")
        for trial in sp.trials(cfg):
            if trial.variant == "repeat":
                continue
            key = trial.size, trial.seed, trial.variant
            with tempfile.TemporaryDirectory() as folder:
                writer.writerow(
                    [unit, *key, *measure(trial, Path(folder), known.pop(key))]
                )
        require(not known, "missing packet trial")
    return stream.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = report()
    if args.check:
        require(OUT.read_text() == text, "changed modulo results")
    else:
        OUT.write_text(text)
    print(text, end="")
