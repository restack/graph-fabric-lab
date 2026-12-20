"""Check every first-hop certificate from the pinned U20 H and U21 inputs without an LP solve.

    uv run --frozen python scripts/gate_units/p3u22.py [--replay]
"""

import argparse
import base64
import hashlib
import json
import math
import re
import subprocess
import zlib
from collections import Counter
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from statistics import fmean

import numpy as np
import yaml

from rnglab import first_hop as fh
from rnglab import oversub
from rnglab.experiments import first_hop as exp
from rnglab.experiments import physical_archive as archive

ROOT = Path(__file__).resolve().parents[2]
NAME = "p3u22-first-hop"
CONFIG = "ba5ef135ccf9157b7aef6408cde428641942248f820610f961c0d68e8de06de4"
METRICS = {"status", "elapsed_s", "lp_r", "lower", "upper", "flow", "prices", "digest", "verdict"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def provenance(record):
    settings = f"experiments/{NAME}.yaml"
    raw = (ROOT / settings).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == CONFIG, "registered config")
    cfg = yaml.safe_load(raw)
    require(record["experiment"] == NAME and record["kind"] == cfg["kind"], "experiment")
    sha = record["git"]["commit"]
    require(record["git"]["dirty"] is False and re.fullmatch("[0-9a-f]{40}", sha), "git provenance")
    stamp = datetime.fromisoformat(record["started_utc"]).strftime("%Y%m%dT%H%M%SZ")
    require(record["run"] == f"{stamp}-{sha[:7]}", "run name")
    archive.check_path(ROOT / "results", NAME, record)
    folder = ROOT / "results" / NAME / record["run"]
    require(subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                           cwd=ROOT, capture_output=True, check=False).returncode == 0, "need full run history")
    require(subprocess.check_output(["git", "show", f"{sha}:{settings}"], cwd=ROOT)
            == raw == (folder / "config.yaml").read_bytes(), "run config")
    return cfg, archive.verify_log(folder, record, cfg)


def unpack(text, size):
    decoder = zlib.decompressobj()
    buf = decoder.decompress(base64.b64decode(text, validate=True), 4 * size + 1)
    require(decoder.eof and not decoder.unused_data and len(buf) == 4 * size, "certificate length")
    return np.frombuffer(buf, dtype="<u4").astype(np.int64)


def replay(model, route, tr, ticks, cfg):
    """Cross-check all directed arc loads with the original hop-by-hop traversal."""
    g = model.graph
    split = oversub.even_split(g, route)
    share = ticks / (cfg["flow_scale"] * g.capacity[g.arc_src])
    dst = np.empty(g.n, dtype=np.int64)
    dst[tr.src] = tr.dst
    slot = np.arange(g.nbr.size) - g.indptr[g.arc_src]
    split.spray[g.arc_src, route.dst_index[dst[g.arc_src]], slot] = share
    load = oversub.split_load(g, route, tr, split)
    require(np.allclose(load.arc_load, model.loads(ticks / cfg["flow_scale"]), atol=1e-11, rtol=0),
            "hop-by-hop loads disagree")
    return load.r


def check_row(row, draw, cfg, independent):
    require(row.keys() == draw.identity.keys() | METRICS, "row fields")
    require(archive.matches({k: row[k] for k in draw.identity}, draw.identity), "changed inputs or controls")
    require(type(row["elapsed_s"]) is float and 0 < row["elapsed_s"] < 3600, "LP wall time")
    require(row["digest"] == exp.proof_digest(row["flow"], row["prices"]), "corrupted certificate")
    model, route, tr = exp.reconstruct(draw)
    if row["status"] != "Optimal":
        require(row["status"] in ("Unknown", "Iteration limit reached") and row["verdict"] == "unresolved"
                and all(row[k] is None for k in ("flow", "prices", "lp_r", "lower", "upper")), "solver stop")
        return
    size = model.graph.nbr.size
    ticks = unpack(row["flow"], size)
    prices = unpack(row["prices"], size)
    low, high = fh.bounds(model, ticks, prices, flow_scale=cfg["flow_scale"], bound_scale=cfg["bound_scale"])
    require((row["lower"], row["upper"]) == (str(low), str(high)), "bounds")
    require(fh.classify(low, high) == row["verdict"], "capacity verdict")
    r = row["lp_r"]
    require(type(r) is float and math.isfinite(r) and 0 < r and low - 1e-4 <= r <= high + 1e-4,
            "LP estimate outside certificate interval")
    require(low <= row["even_r"] + 1e-12, "lower bound exceeds even-split load")
    if independent:
        load = replay(model, route, tr, ticks, cfg)
        require(low - 1e-11 <= load <= high + 1e-11, "realized load outside bounds")


def validate(record, independent=False):
    cfg, messages = provenance(record)
    rows = record["result"]["records"]
    require(set(record["result"]) == {"records"} and type(rows) is list, "record format")
    require(messages == [exp.logline(r) for r in rows], "per-LP log mismatch")
    draws = [d for group in exp.groups(cfg) for d in group]
    key = lambda d: (d["gpus"], d["seed"], d["kind"], d["index"])
    ordered = sorted(rows, key=key)
    for row, draw in zip(ordered, sorted(draws, key=lambda x: key(x.identity)), strict=True):
        check_row(row, draw, cfg, independent)
        require(row["elapsed_s"] <= record["elapsed_s"] + .001, "LP longer than run")
    require(len(rows) == 135 and sum(r["primary"] for r in rows) == 6, "sample coverage")
    return ordered


def describe(rows):
    counts = dict(Counter(r["verdict"] for r in rows))
    bounds = ""
    if all(r["status"] == "Optimal" for r in rows):
        for field in ("lower", "upper"):
            values = [float(Fraction(r[field])) for r in rows]
            bounds += f" {field} mean {fmean(values):.6f} [{min(values):.6f}, {max(values):.6f}]"
    return f"{counts}{bounds}"


def findings(rows):
    for size in (20480, 81920):
        scale = [r for r in rows if r["gpus"] == size]
        yield f"{size} U21 permutations {describe([r for r in scale if r['primary']])}"
        yield f"{size} all H samples {describe(scale)}"


def check(gate, newest_result, notes):
    try:
        rows = validate(newest_result(NAME))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22", "first-hop evidence", False, str(exc)[:150], "complete verified sample")
        return
    gate("P3-U22", "first-hop inputs and provenance", True, "135 inputs, 6 paired with U21",
         "registered config, clean history, H and U21 controls, logs")
    n = sum(r["status"] == "Optimal" for r in rows)
    gate("P3-U22", "first-hop certificate coverage", n == 135, f"{n} checked pairs",
         "135 flow and price witnesses, including overloads")
    notes.extend(f"P3-U22 {line}" for line in findings(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="also traverse every hop through oversub.split_load")
    args = parser.parse_args()
    path = max((ROOT / "results" / NAME).glob("*/result.json"))
    checked = validate(json.loads(path.read_bytes()), args.replay)
    print(*findings(checked), sep="\n")
    for size in (20480, 81920):
        kinds = sorted({r["kind"] for r in checked if r["gpus"] == size})
        for kind in kinds:
            subset = [r for r in checked if r["gpus"] == size and r["kind"] == kind]
            print(size, kind, len(subset), describe(subset))
