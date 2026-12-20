"""Count rows, positive members and exact equal slots in the U22 packet tables.

    uv run --frozen python scripts/p3u22_members.py [--check]

The six U21 tables are read from the local cache, or rebuilt by solving the
pinned LPs if missing. Every file must match its recorded entropy replay.
"""

import argparse
import csv
import io
import math
import tempfile
from pathlib import Path
from statistics import fmean

import yaml
from p3u22_ports import local_counts
from p3u22d_entropy import JOINT, NAME, SPARSE, cases

from rnglab import weight_precision as wp
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import slot_packets as sp

NOTES = bi.ROOT / "phase3/notes"
OUT = NOTES / "u22-packet-members.tsv"


def equal_slots(weights, widths):
    """Smallest equal slot count for the same ratios over distinct next hops."""
    effective = [int(widths[v]) * int(w) for v, w in weights.items() if w > 0]
    if not effective or min(effective) <= 0 or min(weights.values()) < 0:
        raise ValueError("invalid next-hop weights")
    return sum(effective) // math.gcd(*effective)


def measure(graph, table):
    """Charge overrides only, one group per written row, as in the U21 hardware note."""
    counts = local_counts(graph, table)
    links = [dict(zip(graph.neighbors(u).tolist(), graph.arc_capacity[lo:hi].tolist(), strict=True))
             for u, (lo, hi) in enumerate(zip(graph.indptr[:-1], graph.indptr[1:], strict=True))]
    slots = {"spray": [], "point": []}
    for (kind, _, u), weights in table.items():
        slots[kind].append(equal_slots(weights, links[u]))
    if len(slots["spray"]) != graph.n or len({u for k, _, u in table if k == "spray"}) != graph.n:
        raise ValueError("expected one explicit spray row per source")
    result = {}
    for key in ("groups", "neighbors", "lanes"):
        result[key] = int(counts[key].sum())
        result["switch_max_" + key] = int(counts[key].max())
    for kind, widths in slots.items():
        result["max_" + kind + "_slots"] = max(widths, default=0)
        result[kind + "_gt128"] = sum(w > 128 for w in widths)
    return result


def rows(unit, name):
    cfg = yaml.safe_load((bi.ROOT / "experiments" / (name + ".yaml")).read_bytes())
    with (NOTES / f"{unit}-entropy.tsv").open() as stream:
        expected = list(csv.DictReader(stream, delimiter="\t"))
    known = {(int(r["gpus"]), int(r["seed"]), r["variant"]): r["weight_sha256"] for r in expected}
    if len(expected) != len(known):
        raise ValueError("duplicate entropy replay")
    for trial in cases(cfg):
        label = "u21" if trial.variant == "repeat" else trial.variant
        with tempfile.TemporaryDirectory() as folder:
            scene, st = sp.prepare(trial, Path(folder), cache=Path(folder))
            path = bs.check_weight(Path(folder), st)
            if st["weight_sha256"] != known.pop((trial.size, trial.seed, label)):
                raise ValueError("different weight file")
            table = wp.parse_weights(path, scene.topo.n)
            wp.validate(table, scene.topo, scene.route)
            stats = measure(scene.topo, table)
            if stats["groups"] != st["spray"] + st["point"]:
                raise ValueError("wrong row count")
            yield {"unit": unit, "gpus": trial.size, "seed": trial.seed, "variant": label,
                   "spray": st["spray"], "point": st["point"], **stats, "weight_sha256": st["weight_sha256"]}
    if known:
        raise ValueError("missing table")


def report():
    all_rows = [r for unit, name in (("u22d", NAME), ("u22f", SPARSE), ("u22g", JOINT)) for r in rows(unit, name)]
    if len(all_rows) != 42:
        raise ValueError("unexpected number of forwarding tables")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=all_rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(all_rows)
    return stream.getvalue()


def reductions(text):
    """Compare each seed to the original U21 table and the joint design to U22b."""
    records = csv.DictReader(io.StringIO(text), delimiter="\t")
    tab = {(r["unit"], r["gpus"], r["seed"], r["variant"]): r for r in records}
    keys = {(unit, size, variant, "u21") for unit, size, _, variant in tab if variant != "u21"}
    keys.add(("u22g", "81920", "sparse_max", "neighbors"))
    fields = ("point", "neighbors", "lanes", "switch_max_lanes")
    yield "unit gpus variant control " + " ".join(fields)
    for unit, size, variant, baseline in sorted(keys):
        pairs = [(tab[unit, size, seed, variant], tab["u22d", size, seed, baseline]) for seed in ("1", "2", "3")]
        savings = (fmean(1 - int(r[k]) / int(b[k]) for r, b in pairs) for k in fields)
        yield " ".join((unit, size, variant, baseline, *(f"{v:.2%}" for v in savings)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--summary", action="store_true", help="show mean per-seed reductions")
    args = parser.parse_args()
    result = report()
    if args.check:
        if OUT.read_text() != result:
            raise SystemExit("changed packet member counts")
    else:
        OUT.write_text(result)
    if args.summary:
        print(*reductions(result), sep="\n")
    else:
        print(result, end="")
