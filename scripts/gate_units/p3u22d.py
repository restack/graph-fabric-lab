"""Check U22d packet comparisons on the pinned U21 inputs.

    uv run --frozen python scripts/gate_units/p3u22d.py [--local]
"""

import argparse
import json
import subprocess
import sys
import tempfile
import zlib
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import fmean

import yaml

from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import physical_archive as archive
from rnglab.experiments import slot_packets as sp

sys.path.insert(0, str(bi.ROOT / "scripts"))
from gate_units import p3u21, p3u22

require = p3u22.require
NAME = "p3u22d-slot-packets"
CONFIG = "873d62ae531923c70ed52f0e385ec7d2eebd9c4e68ed310f7795e6f119cae8d2"


def paired(new, control, limit):
    """Times are in integer picoseconds. Test the threshold without rounding."""
    require(len(new) == len(control) == 3 and min(*new, *control) > 0, "missing paired time")
    ratios = [Fraction(y, x) for y, x in zip(new, control, strict=True)]
    passes = [r <= Fraction(str(limit)) for r in ratios]
    verdict = "within" if all(passes) else "slower" if not any(passes) else "mixed"
    return verdict, tuple(map(float, ratios))


def decisions(cfg, comparisons):
    findings = []
    for spec in cfg["cases"]:
        size = spec["gpus"]
        for variant in spec["variants"]:
            items = [comparisons[size, variant, seed] for seed in cfg["seeds"]]
            new, control, clos = zip(*items, strict=True)
            verdict, ratios = paired(new, control, cfg["overhead_limit"])
            vs_clos = [a / b for a, b in zip(new, clos, strict=True)]
            findings.append((size, variant, verdict, ratios, vs_clos))
    return findings


def describe(findings):
    for size, variant, verdict, ratios, clos in findings:
        yield (f"{size} {variant} {verdict} vs U21 H LP {fmean(ratios):.6f} "
               f"[{min(ratios):.6f}, {max(ratios):.6f}], vs even Clos {fmean(clos):.6f}")


def check_item(trial, item, scene, static, engine, commit, local=False, evidence=None, name=NAME):
    require(set(item) == {"static", "packet"} and archive.matches(item["static"], static), "table mismatch")
    packet = item["packet"]
    cfg = {**trial.cfg, "experiment": name}
    p3u21.check_packet(cfg, static, "oracle", packet, engine, commit, evidence)
    p3u21.check_schedule(scene, packet)
    require(packet["args"] == trial.oracle["args"], "changed simulator arguments")
    if trial.variant == "repeat":
        require(sp.same_repeat(packet, trial.oracle), "repeat changed the simulation")
    if local:
        cache = bi.ROOT / "results" / (name + "-checkpoint")
        bs.check_weight(cache, static)
        p3u21.compare_checkpoint(cache / (packet["key"] + ".sim"), packet)
    return tuple(int(p3u21.finishes(r, scene.inputs).max()) for r in (packet, trial.oracle, trial.clos))


def validate(record, *, local=False, name=NAME, digest=CONFIG, pinned=None):
    cfg, messages = p3u22.provenance(record, name, digest, pinned=pinned)
    count = len(cfg["seeds"]) * sum(len(spec["variants"]) for spec in cfg["cases"])
    jobs = count + len(cfg["cases"])
    engine = p3u21.envelope(record, name, cfg)
    require(engine["binary_sha256"] == cfg["binary_sha256"], "different binary")
    if local:
        require(engine["binary_sha256"] == bi.sha(bp.BINARY), "local binary mismatch")
    rows = record["result"]["records"]
    require(set(record["result"]) == {"records", "engine"} and type(rows) is list and len(rows) == jobs,
            "incomplete job list")
    require(messages[0] == f"engine {bi.digest(engine)} prepared {jobs} jobs"
            and Counter(messages[1:]) == Counter(map(sp.logline, rows)), "packet log")
    indexed = {(s["gpus"], s["variant"], s["case"]["seed"]): item for item in rows for s in [item["static"]]}
    require(len(indexed) == len(rows), "duplicate packets")
    findings = {}
    folder = bi.ROOT / "results" / name / record["run"] / "ack-replay"
    evidence = {p.stem: json.loads(p.read_bytes()) for p in folder.glob("*.json")}
    with tempfile.TemporaryDirectory() as directory:
        for trial in sp.trials(cfg):
            scene, st = sp.prepare(trial, Path(directory))
            key = trial.size, trial.variant, trial.seed
            item = indexed.pop(key)
            receipt = evidence.pop(item["packet"]["key"], None)
            times = check_item(trial, item, scene, st, engine, record["git"]["commit"], local, receipt, name)
            if trial.variant != "repeat":
                findings[key] = times
    require(not evidence and not indexed and len(findings) == count, "unexpected jobs or receipts")
    return decisions(cfg, findings)


def check(gate, newest_result, notes):
    try:
        findings = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22d", "slot packet comparisons", False, str(exc)[:150], "23 checked packets")
        return
    gate("P3-U22d", "slot packet comparisons", True, "21 trials and 2 U21 repeats",
         "paired simulator inputs, integer weights, trace accounting and completion")
    notes.extend(f"P3-U22d {line}" for line in describe(findings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="also verify the local binary and every checkpoint")
    args = parser.parse_args()
    path = max((bi.ROOT / "results" / NAME).glob("*/result.json"))
    print(*describe(validate(json.loads(path.read_bytes()), local=args.local)), sep="\n")
