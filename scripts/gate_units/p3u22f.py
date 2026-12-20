"""P3-U22f. Verify both representations of each U22e construction.

    uv run --frozen python scripts/gate_units/p3u22f.py [--local]
"""

import argparse
import json
import subprocess
import sys
import zlib

import yaml

from rnglab.experiments import breakout_inputs as bi

sys.path.insert(0, str(bi.ROOT / "scripts"))
from gate_units import p3u22d

NAME = "p3u22f-sparse-packets"
CONFIG = "e81dbf318e201033d0d97e7549692ea510caae61ba01f3aa87e319738fb49068"


def validate(record, *, local=False, pinned=None):
    return p3u22d.validate(record, local=local, name=NAME, digest=CONFIG, pinned=pinned)


def check(gate, newest_result, notes):
    try:
        findings = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22f", "sparse packet comparisons", False, str(exc)[:150], "14 checked packets")
        return
    gate("P3-U22f", "sparse packet comparisons", True, "12 trials and 2 U21 repeats",
         "paired U21 inputs, U22e flows, two weight files per demand, traces and completion")
    notes.extend(f"P3-U22f {line}" for line in p3u22d.describe(findings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="also verify the local binary and every checkpoint")
    args = parser.parse_args()
    path = max((bi.ROOT / "results" / NAME).glob("*/result.json"))
    print(*p3u22d.describe(validate(json.loads(path.read_bytes()), local=args.local)), sep="\n")
