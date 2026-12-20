"""P3-U22g. Check the joint pointing certificates and the U22b first-hop membership.

    uv run --frozen python scripts/gate_units/p3u22g.py
"""

import json
import subprocess
import sys
import zlib

import yaml

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import first_hop as exp
from rnglab.experiments import sparse_pointing as study

sys.path.insert(0, str(bi.ROOT / "scripts"))
from gate_units import p3u22e

NAME = "p3u22g-joint-pointing"
CONFIG = "f76e6696d21caada4b139cdec6a9c78382d42c063fcd2d05b8480a1ef5488195"
require = p3u22e.require


def selected(g, tr, proof, limit):
    """Read the original H spray vector in commodity order and resolve ties by switch id."""
    vector = iter(aa.unpack(proof["flow"], "<u4")[-len(g.nbr):].tolist())
    choice = {}
    for s in tr.src.tolist():
        ordered = sorted((-next(vector), v) for v in g.neighbors(s).tolist())
        require(len(ordered) >= limit, "too few candidates")
        choice[s] = {v for _, v in ordered[:limit]}
    require(next(vector, None) is None and len(choice) == g.n, "incomplete first-hop input")
    return choice


def validate(record):
    rows = p3u22e.validate(record, NAME, CONFIG)
    cfg = record["config"]
    for row, item in zip(rows, study.sample(cfg), strict=True):
        fixed, _, tr = exp.reconstruct(item[0])
        g = fixed.graph
        allowed = selected(g, tr, item[2], cfg["limit"])
        mask = [u in allowed[s] for s, u in zip(g.arc_src.tolist(), g.nbr.tolist(), strict=True)]
        require(bi.digest(mask) == row["first_hops_sha256"], "different U22b first hops")
    return rows


def describe(rows):
    for row in rows:
        yield (f"81920 seed {row['seed']} fixed support [rows, switches, busiest] "
               f"necessary {row['necessary']}, achieved {row['achieved']}, U22b {row['cap_changed']}")


def check(gate, newest_result, notes):
    try:
        rows = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError, StopIteration) as exc:
        gate("P3-U22g", "joint pointing certificates", False, str(exc)[:150], "three verified cases")
        return
    gate("P3-U22g", "joint pointing certificates", True, "3 U22b controls and 9 flow and price pairs",
         "same 128 neighbors per source, exact load and row bounds")
    notes.extend(f"P3-U22g {line}" for line in describe(rows))


if __name__ == "__main__":
    path = max((bi.ROOT / "results" / NAME).glob("*/result.json"))
    print(*describe(validate(json.loads(path.read_bytes()))), sep="\n")
