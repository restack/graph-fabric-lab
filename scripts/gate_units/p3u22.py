"""Check every first-hop certificate from the pinned U20 H and U21 inputs without an LP solve.

    uv run --frozen python scripts/gate_units/p3u22.py [--replay | --cap | --slots]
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
from rnglab.experiments import equal_slots as slots
from rnglab.experiments import first_hop as exp
from rnglab.experiments import neighbor_cap as cap
from rnglab.experiments import physical_archive as archive

ROOT = Path(__file__).resolve().parents[2]
NAME = "p3u22-first-hop"
CONFIG = "ba5ef135ccf9157b7aef6408cde428641942248f820610f961c0d68e8de06de4"
METRICS = {"status", "elapsed_s", "lp_r", "lower", "upper", "flow", "prices", "digest", "verdict"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def provenance(record, name=NAME, digest=CONFIG, *, pinned=None):
    settings = f"experiments/{name}.yaml"
    raw = (ROOT / settings).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "registered config")
    cfg = yaml.safe_load(raw)
    require(record["experiment"] == name and record["kind"] == cfg["kind"], "experiment")
    sha = record["git"]["commit"]
    require(record["git"]["dirty"] is False and re.fullmatch("[0-9a-f]{40}", sha), "git provenance")
    stamp = datetime.fromisoformat(record["started_utc"]).strftime("%Y%m%dT%H%M%SZ")
    require(record["run"] == f"{stamp}-{sha[:7]}", "run name")
    folder = ROOT / "results" / name / record["run"]
    if pinned is None:
        archive.check_path(ROOT / "results", name, record)
    else:
        # Publication tables must still refer to their original run after a local rerun.
        run, sha256 = pinned
        require(record["run"] == run, "wrong archived run")
        require(hashlib.sha256((folder / "result.json").read_bytes()).hexdigest() == sha256,
                "archived result digest")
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


def validate(record, independent=False, *, pinned=None):
    cfg, messages = provenance(record, pinned=pinned)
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


def check_first(gate, newest_result, notes):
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


CAP = "p3u22b-neighbor-cap"
CAP_CONFIG = "bc73a655fb38ce86f2c2c4bc3c59663063825a5501b6c3b03735acafad4d06cd"


def cap_row(row, item, cfg):
    g, route, tr, mask, identity = cap.prepare(item, cfg["limit"])
    require(row.keys() == identity.keys() | (METRICS - {"flow"}) | {"width", "peak"}, "neighbor row keys")
    require(archive.matches({k: row[k] for k in identity}, identity), "wrong neighbor input or selection")
    require(row["status"] == "Optimal", "neighbor solver")
    require(type(row["elapsed_s"]) is float and 0 < row["elapsed_s"] < 3600, "neighbor LP wall time")
    upper = row["upper"]
    require(upper.keys() == {"num", "den", "flow", "scale"}
            and all(type(upper[k]) is int for k in ("num", "den", "scale")), "invalid flow fields")
    require(type(upper["flow"]) is str and type(row["prices"]) is str, "missing neighbor evidence")
    require(row["digest"] == cap.digest(row), "changed neighbor certificate")
    cm = oversub._Commodities(g, route, tr)
    size = int((cm.valid & cm.reachable()[:, :, None]).sum()) + cm.spray_arc.size
    unpack(upper["flow"], size)
    volume = cap.spray(g, route, tr, upper)
    # Select again with Python sorting, including the deterministic switch-id tie break.
    old = cap.spray(g, route, tr, item[-1]["upper"])
    for lo, hi in zip(g.indptr[:-1], g.indptr[1:], strict=True):
        chosen = sorted(range(lo, hi), key=lambda a: (-int(old[a]), int(g.nbr[a])))[:cfg["limit"]]
        require(int(mask[lo:hi].sum()) == cfg["limit"] and mask[chosen].all(), "selection order")
    require(type(row["width"]) is int and row["width"] == cap.width(g, volume) <= cfg["limit"]
            and not volume[~mask].any(), "flow not limited to selected neighbors")
    prices = unpack(row["prices"], g.nbr.size)
    low = cap.price_bound(g, route, tr, mask, prices)
    high = Fraction(upper["num"], upper["den"])
    r = row["lp_r"]
    require(upper["num"] == high.numerator and upper["den"] == high.denominator, "unreduced peak")
    require((row["lower"], row["peak"]) == (str(low), str(high))
            and fh.classify(low, high) == row["verdict"], "wrong neighbor bounds or verdict")
    require(type(r) is float and math.isfinite(r) and 0 < r and low - 1e-4 <= r <= high + 1e-4,
            "neighbor LP outside certificate interval")


def validate_cap(record, *, pinned=None):
    cfg, messages = provenance(record, CAP, CAP_CONFIG, pinned=pinned)
    rows = record["result"]["records"]
    require(set(record["result"]) == {"records"} and type(rows) is list and len(rows) == 9, "neighbor sample")
    require(messages == [cap.logline(r) for r in rows], "neighbor log mismatch")
    for row, item in zip(rows, cap.sample(cfg), strict=True):
        cap_row(row, item, cfg)
        require(row["elapsed_s"] <= record["elapsed_s"] + .001, "neighbor LP longer than run")
    return rows


def cap_findings(rows):
    peaks = [float(Fraction(r["peak"])) for r in rows]
    return (f"81920 restricted to 128 selected neighbors {dict(Counter(r['verdict'] for r in rows))}, "
            f"peak mean {fmean(peaks):.6f} [{min(peaks):.6f}, {max(peaks):.6f}]")


SLOTS = "p3u22c-equal-slots"
SLOT_CONFIG = "f778b445d794112db5cdc70b0eb20e4221465c41cc8c913d08f8130def432e3a"


def slot_row(row, item, cfg):
    """Replay the deterministic algorithm, including missing units and tie order."""
    expected = slots.solve(item, cfg)
    counts = row.get("counts")
    require(isinstance(counts, str) and counts == expected["counts"], "different path packing")
    require(archive.matches(row, expected), "slot witness, cohort or repair mismatch")


def validate_slots(record):
    cfg, messages = provenance(record, SLOTS, SLOT_CONFIG)
    rows = record["result"]["records"]
    require(set(record["result"]) == {"records"} and type(rows) is list and len(rows) == 135, "slot sample")
    require(messages == [slots.logline(r) for r in rows], "slot log mismatch")
    for row, item in zip(rows, slots.sample(cfg), strict=True):
        slot_row(row, item, cfg)
    return rows


def slot_findings(rows):
    for size in (20480, 81920):
        cases = [r for r in rows if r["gpus"] == size]
        verdicts = dict(Counter(r["verdict"] for r in cases))
        yield f"{size} width {cases[0]['width']} to {cases[0]['demand']}, paired bounds {verdicts}"


def check_slots(gate, newest_result, notes):
    try:
        rows = validate_slots(newest_result(SLOTS))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22c", "equal-slot evidence", False, str(exc)[:150], "135 reproducible slot tests")
        return
    gate("P3-U22c", "equal-slot evidence", True, "135 complete replays",
         "slot enumeration, path counts, repair outcomes and provenance")
    notes.extend(f"P3-U22c {line}" for line in slot_findings(rows))



def check_cap(gate, newest_result, notes):
    try:
        rows = validate_cap(newest_result(CAP))
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, OSError, zlib.error,
            subprocess.CalledProcessError, yaml.YAMLError, AttributeError) as exc:
        gate("P3-U22b", "selected-neighbor evidence", False, str(exc)[:150], "nine checked stress cases")
        return
    gate("P3-U22b", "selected neighbors and flows", True, "9 mask, flow and price checks",
         "pinned H sample, at most 128 neighbors")
    notes.append(f"P3-U22b {cap_findings(rows)}")


def check(gate, newest_result, notes):
    check_first(gate, newest_result, notes)
    check_cap(gate, newest_result, notes)
    check_slots(gate, newest_result, notes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--replay", action="store_true", help="also traverse every hop through oversub.split_load")
    choice.add_argument("--cap", action="store_true", help="check U22b on the selected first-hop neighbors")
    choice.add_argument("--slots", action="store_true", help="rebuild all equal-slot certificates")
    args = parser.parse_args()
    if args.slots:
        path = max((ROOT / "results" / SLOTS).glob("*/result.json"))
        print(*slot_findings(validate_slots(json.loads(path.read_bytes()))), sep="\n")
        raise SystemExit
    if args.cap:
        path = max((ROOT / "results" / CAP).glob("*/result.json"))
        print(cap_findings(validate_cap(json.loads(path.read_bytes()))))
        raise SystemExit
    path = max((ROOT / "results" / NAME).glob("*/result.json"))
    checked = validate(json.loads(path.read_bytes()), args.replay)
    print(*findings(checked), sep="\n")
    for size in (20480, 81920):
        kinds = sorted({r["kind"] for r in checked if r["gpus"] == size})
        for kind in kinds:
            subset = [r for r in checked if r["gpus"] == size and r["kind"] == kind]
            print(size, kind, len(subset), describe(subset))
