"""P3-U22g. Verify the row-wise U22g tables on the three 81,920-GPU inputs.

    uv run --frozen python scripts/gate_units/p3u22g_packets.py [--local]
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

NAME = "p3u22g-joint-packets"
CONFIG = "d045cd0a7b7f4c10a1ffb8d21d197a55487b12b03b7f1b5bd19202abac9453cd"


def validate(record, *, local=False, pinned=None):
    return p3u22d.validate(record, local=local, name=NAME, digest=CONFIG, pinned=pinned)


def check(gate, newest_result, notes):
    try:
        findings = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22g", "joint packet comparisons", False, str(exc)[:150], "4 checked packets")
        return
    gate("P3-U22g", "joint packet comparisons", True, "3 trials and 1 U21 repeat",
         "paired U21 inputs, U22g flows, 128-neighbor support, traces and completion")
    notes.extend(f"P3-U22g {line}" for line in p3u22d.describe(findings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="also verify the local binary and every checkpoint")
    args = parser.parse_args()
    path = max((bi.ROOT / "results" / NAME).glob("*/result.json"))
    print(*p3u22d.describe(validate(json.loads(path.read_bytes()), local=args.local)), sep="\n")
