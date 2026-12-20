"""Check all 18 U22e integer flows and price bounds, including unselected rounds.

    uv run --frozen python scripts/gate_units/p3u22e.py
"""

import json
import math
import subprocess
import sys
import zlib
from fractions import Fraction

import yaml

from rnglab import sparse_pointing as sp
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import physical_archive as archive
from rnglab.experiments import sparse_pointing as study

sys.path.insert(0, str(bi.ROOT / "scripts"))
from gate_units import p3u22

require = p3u22.require
NAME = "p3u22e-pointing-rows"
CONFIG = "604b7b2616e8caa4e8ae47ca3009b0a7be2efd0ad3b8d95b4bf3ed5690f31a35"
FIELDS = {"status", "elapsed_s", "objective", "peak", "changed", "necessary", "flow", "prices"}


def check_row(row, item, cfg, elapsed):
    cols, initial = study.prepare(item, cfg)
    rounds = row["rounds"]
    require(type(rounds) is list and len(rounds) == cfg["rounds"], "round count")
    previous = None
    scale = cfg["flow_scale"]
    total = 0.
    for r in rounds:
        require(r.keys() == FIELDS and r["status"] == "Optimal", "LP fields or status")
        require(type(r["elapsed_s"]) is float and 0 < r["elapsed_s"] < 3600, "LP wall time")
        total += r["elapsed_s"]
        ticks = p3u22.unpack(r["flow"], cols.owner.size)
        prices = p3u22.unpack(r["prices"], cols.split)
        require(prices.max() == (1 << cfg["price_bits"]) - 1, "price normalization")
        peak, changed = sp.check_flow(cols, ticks, scale)
        require(r["peak"] == str(peak) and archive.matches(r["changed"], list(changed)), "flow and changes")
        lower = sp.necessity(cols, prices, cfg["bound_scale"])
        require(archive.matches(r["necessary"], list(lower)), "price lower bounds")

        # The real-valued LP objective is diagnostic. Only the integer evidence decides the bounds.
        cost = sp.costs(cols, cfg["offset_denominator"], scale, previous)
        value = r["objective"]
        require(type(value) is float and math.isfinite(value) and value >= 0
                and abs(cost @ ticks / scale - value) <= cost.sum() / scale + 1e-4 * max(1, value),
                "LP objective inconsistent with rounded amounts")
        previous = ticks
    require(total <= elapsed + .001, "longer than run")
    expected = {**initial, "rounds": rounds, **study.summary(initial, rounds)}
    require(archive.matches(row, expected), "identity, controls or selection")


def validate(record, name=NAME, digest=CONFIG):
    cfg, messages = p3u22.provenance(record, name, digest)
    result = record["result"]
    rows = result["records"]
    expected = len(cfg["seeds"]) * len(cfg["gpus"])
    require(set(result) == {"records"} and type(rows) is list and len(rows) == expected, "sample coverage")
    require(messages == [study.logline(r) for r in rows], "row digest or log mismatch")
    for row, item in zip(rows, study.sample(cfg), strict=True):
        check_row(row, item, cfg, record["elapsed_s"])
    return rows


def describe(rows):
    for row in rows:
        pick = row["selected"]
        peak = Fraction(row["rounds"][pick - 1]["peak"]) if pick else None
        yield (f"{row['gpus']} seed {row['seed']} changes [rows, switches, busiest]: "
               f"necessary {row['necessary']}, achieved {row['achieved']}, H {row['h_changed']}, "
               f"round {pick}, peak {peak}")


def check(gate, newest_result, notes):
    try:
        rows = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22e", "sparse pointing certificates", False, str(exc)[:150], "six verified cases")
        return
    gate("P3-U22e", "sparse pointing certificates", True, "6 H controls and 18 flow and price pairs",
         "all U21 stress demands, 3 rounds each, exact bounds and selection")
    notes.extend(f"P3-U22e {line}" for line in describe(rows))


if __name__ == "__main__":
    path = max((bi.ROOT / "results" / NAME).glob("*/result.json"))
    print(*describe(validate(json.loads(path.read_bytes()))), sep="\n")
