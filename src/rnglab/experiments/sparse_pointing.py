"""P3-U22e and U22g. Three fixed surrogate LPs on the selected U21 stress demands."""

import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from itertools import product

from rnglab import sparse_pointing as sp
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import first_hop as exp
from rnglab.experiments import first_hop_rows as audit
from rnglab.experiments import neighbor_cap as cap
from rnglab.experiments import reassigned_load as source


def sample(cfg):
    """Recover the U21 cohort from H and join to U22 by both input hashes."""
    base = source._read(cfg["source"])
    plan = base["config"]
    h = source._read(plan["source"])
    proofs = {(r["fabric_sha256"], r["traffic_sha"]): r["upper"]
              for batch in h["result"]["batches"] for block in batch["blocks"]
              for r in block["records"] if r["kind"] == "reassigned"}
    primaries = [r for r in base["result"]["records"] if r["primary"]]
    controls = {(r["fabric_sha256"], r["traffic_sha"]): r for r in primaries}
    draws = [draw for group in exp.groups(plan) for draw in group if draw.identity["primary"]]
    limited = None
    if "neighbor_source" in cfg:
        restricted = source._read(cfg["neighbor_source"])
        other = restricted["config"]
        if (other["limit"] != cfg["limit"] or other["source"] != plan["source"]
                or [other["gpus"]] != cfg["gpus"] or other["selection"] != "largest_full_flow_then_neighbor_id"):
            raise ValueError("wrong neighbor study")
        limited = {(r["fabric_sha256"], r["traffic_sha"]): r["upper"] for r in restricted["result"]["records"]}
        primaries = [r for r in primaries if r["gpus"] == other["gpus"]]
        controls = {k: r for k, r in controls.items() if r["gpus"] == other["gpus"]}
        draws = [d for d in draws if d.identity["gpus"] == other["gpus"]]
    keys = [(d.identity["gpus"], d.identity["seed"]) for d in draws]
    if (keys != list(product(cfg["gpus"], cfg["seeds"])) or len(primaries) != len(controls)
            or len(keys) != len(controls)):
        raise ValueError("different U21 primary cohort")
    cases = []
    for draw in draws:
        info = draw.identity
        key = info["fabric_sha256"], info["traffic_sha"]
        reference = controls.pop(key)
        if any(reference[k] != v for k, v in info.items()) or reference["status"] != "Optimal":
            raise ValueError("mismatched U22 reference")
        case = (draw, reference["prices"], proofs[key])
        cases.append(case if limited is None else (*case, limited[key]))
    return cases


def prepare(item, cfg):
    draw, source_prices, proof = item[:3]
    fixed, route, traffic = exp.reconstruct(draw)
    cols = sp.columns(fixed, route, aa.sigma_of(traffic))
    g = fixed.graph
    info = {**draw.identity, "h_changed": list(audit.feasible(g, route, traffic, proof))}
    if "neighbor_source" in cfg:
        original = cap.spray(g, route, traffic, proof)
        mask = cap.choose(g, original, cfg["limit"])
        control = item[3]
        if cap.spray(g, route, traffic, control)[~mask].any():
            raise ValueError("U22b witness uses a forbidden first hop")
        cols = cols.restrict(mask)
        info["cap_changed"] = list(audit.feasible(g, route, traffic, control))
        info["first_hops_sha256"] = bi.digest(mask.tolist())
    lower = sp.necessity(cols, aa.unpack(source_prices, "<u4"), cfg["bound_scale"])
    return cols, {**info, "original_price_bound": list(lower)}


def summary(initial, rounds):
    """Maxima for necessary conditions, one single witness for the upper bounds."""
    lower = list(map(max, zip(initial["original_price_bound"], *(r["necessary"] for r in rounds), strict=True)))
    feasible = {i: r["changed"] for i, r in enumerate(rounds, start=1) if Fraction(r["peak"]) <= 1}
    # H may use first hops excluded in U22g. Compare against the U22b witness there.
    control = initial.get("cap_changed", initial["h_changed"])
    for upper in [control, *feasible.values()]:
        if any(lo > hi for lo, hi in zip(lower, upper, strict=True)):
            raise ValueError("price lower bound exceeds feasible changes")

    def rank(i):
        rows, switches, busiest = feasible[i]
        return rows, busiest, switches, i

    best = min(feasible, key=rank, default=None)
    return {"necessary": lower, "selected": best,
            "achieved": feasible.get(best)}


def solve(item, cfg):
    cols, initial = prepare(item, cfg)
    matrix = sp.matrix(cols)
    scale = cfg["flow_scale"]
    rounds = []
    ticks = None
    for _ in range(cfg["rounds"]):
        start = time.monotonic()
        cost = sp.costs(cols, cfg["offset_denominator"], scale, ticks)
        x, duals, objective = sp.solve(cols, matrix, cost, cfg["margin_denominator"], **cfg["lp"])
        ticks = sp.round_flows(cols, x, scale)
        prices = aa.lengths_from_duals(duals, -1, cfg["price_bits"])
        if prices is None:
            raise ValueError("no positive capacity prices")
        peak, changed = sp.check_flow(cols, ticks, scale)
        necessary = sp.necessity(cols, prices, cfg["bound_scale"])
        wall = time.monotonic() - start
        if wall >= 3600:
            raise TimeoutError("LP wall time budget exhausted")
        rounds.append({"status": "Optimal", "elapsed_s": wall, "objective": objective,
                       "flow": aa.pack(ticks, "<u4"), "prices": aa.pack(prices, "<u4"),
                       "peak": str(peak), "changed": list(changed), "necessary": list(necessary)})
    return {**initial, "rounds": rounds, **summary(initial, rounds)}


def logline(row):
    return (f"{row['gpus']} seed={row['seed']} lower={row['necessary']} "
            f"round={row['selected']} upper={row['achieved']} sha256={bi.digest(row)}")


def run(config, log):
    items = sample(config)
    rows = []
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
        for row in pool.map(solve, items, [config] * len(items)):
            log.info(logline(row))
            rows.append(row)
    return {"records": rows}
