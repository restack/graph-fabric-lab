"""P3-U22c. Equal-probability group width on the 135 U22 inputs. No LP solve."""

import hashlib
import json

from rnglab import equal_slots as slots
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop as exp
from rnglab.experiments import reassigned_load as source


def sample(cfg):
    """Use the same H and packet controls and match every U22 identity."""
    run = source._read(cfg["source"])
    plan = run["config"]
    if cfg["seeds"] != plan["seeds"]:
        raise ValueError("different wiring seeds")
    limits = {}
    for case, expected in zip(cfg["cases"], plan["cases"], strict=True):
        if any(case[k] != expected[k] for k in ("gpus", "tors", "samples")):
            raise ValueError("different U22 case")
        limits[case["gpus"]] = case["slots"]
    h = source._read(plan["source"])
    refs = {(r["fabric_sha256"], r["traffic_sha"]): r["upper"]
            for batch in h["result"]["batches"]
            for group in [*[b["records"] for b in batch["blocks"]], batch.get("controls", ())]
            for r in group}
    rows = run["result"]["records"]
    controls = {(r["fabric_sha256"], r["traffic_sha"]): r for r in rows}
    if len(rows) != len(controls) or set(controls) != set(refs):
        raise ValueError("incomplete or duplicate U22 inputs")
    result = []
    for group in exp.groups(plan):
        for draw in group:
            info = draw.identity
            key = info["fabric_sha256"], info["traffic_sha"]
            control = controls.pop(key)
            if any(control[k] != v for k, v in info.items()):
                raise ValueError("mismatched U22 record")
            result.append((draw, refs[key], limits[info["gpus"]]))
    if controls:
        raise ValueError("extra U22 records")
    return result


def verdict(lower, missing):
    if lower["source"] is None:
        return "upper_only" if not missing else "unresolved"
    return "lower_only" if missing else "exact"


def solve(item, cfg):
    draw, proof, width = item
    model, route, tr = exp.reconstruct(draw)
    g = model.graph
    table = slots.paths(g, route, aa.sigma_of(tr))
    lower = slots.screen(g, table, width)
    amount = slots.reference_amounts(g, route, tr, table, proof)
    packed, start, steps, left = slots.pack(g, table, amount, proof["scale"],
                                           seed=cfg["repair_seed"], limit=cfg["repair_limit"])
    return {**draw.identity, **lower, "initial_missing": start, "steps": steps, "missing": left,
            "counts": aa.pack(packed, "u1"), "verdict": verdict(lower, left)}


def logline(row):
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return (f"{row['gpus']} {row['seed']} {row['kind']}[{row['index']}] {row['traffic_sha']} "
            f"K={row['width']} B={row['demand']} s={row['source']} missing={row['missing']} "
            f"{row['verdict']} {digest}")


def run(config, log):
    rows = []
    for item in sample(config):
        row = solve(item, config)
        log.info(logline(row))
        rows.append(row)
    return {"records": rows}
