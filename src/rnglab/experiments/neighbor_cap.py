"""P3-U22b. A constructive 128-neighbor test on all nine large H stress permutations."""

import hashlib
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction

import numpy as np

from rnglab import first_hop, oversub
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_breakout as pb
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness
from rnglab.experiments import reassigned_load as source


def sample(cfg):
    if cfg["selection"] != "largest_full_flow_then_neighbor_id":
        raise ValueError("unknown neighbor selection")
    h = source._read(cfg["source"])
    out = []
    for batch in h["result"]["batches"]:
        case = batch["case"]
        if case["gpus"] != cfg["gpus"]:
            continue
        _, candidate = pb.candidates(case, h["config"]["units"])
        for block in batch["blocks"]:
            saved, = (r for r in block["records"] if r["kind"] == "reassigned")
            out.append((candidate, h["config"], block["stress"]["sigma"], saved))
    if [r["seed"] for _, _, _, r in out] != cfg["seeds"]:
        raise ValueError("stress seed mismatch")
    return out


def spray(g, route, tr, proof):
    """Return exact first-hop quantities indexed by directed arc, including zero flows."""
    peak = witness.check_flow(g, route, tr, proof["flow"], proof["scale"])
    if peak != Fraction(proof["num"], proof["den"]):
        raise ValueError("incorrect flow bound")
    cm = oversub._Commodities(g, route, tr)
    volume = np.empty(g.nbr.size, dtype=np.int64)
    if not np.array_equal(np.sort(cm.spray_arc), np.arange(volume.size)):
        raise ValueError("expected a rack permutation")
    volume[cm.spray_arc] = aa.unpack(proof["flow"], "<u4")[-volume.size:]
    return volume


def choose(g, full, limit):
    if not 0 < limit <= g.degree.min():
        raise ValueError("neighbor limit outside the design")
    mask = np.zeros(g.nbr.size, dtype=bool)
    for lo, hi in zip(g.indptr[:-1], g.indptr[1:], strict=True):
        order = np.lexsort((g.nbr[lo:hi], -full[lo:hi]))
        mask[lo + order[:limit]] = True
    return mask


def width(g, volume):
    return int(np.add.reduceat((volume > 0).astype(np.int64), g.indptr[:-1]).max())


def prepare(item, limit):
    candidate, settings, sigma, reference = item
    seed = reference["seed"]
    g, route, _, _, plant = pc.fabric(candidate, seed, settings)
    tr = pc.full_permutation(g, sigma)
    if (plant["sha256"] != reference["fabric_sha256"] or aa.traffic_sha(tr, g.capacity) != reference["traffic_sha"]
            or reference["upper"]["num"] > reference["upper"]["den"]
            or (route.next_hop >= 0).sum(axis=2).max() > limit):
        raise ValueError("unmatched H input or unsupported pointing width")
    full = spray(g, route, tr, reference["upper"])
    mask = choose(g, full, limit)
    identity = {"seed": seed, "fabric_sha256": plant["sha256"], "traffic_sha": reference["traffic_sha"],
                "old_width": width(g, full), "mask_sha256": hashlib.sha256(mask.tobytes()).hexdigest()}
    return g, route, tr, mask, identity


def price_bound(g, route, tr, mask, prices):
    """Shortest priced paths. The mask applies only to the first arc."""
    if prices.shape != g.nbr.shape or prices.min() < 0 or not 0 < prices.max() < 2**32:
        raise ValueError("invalid price vector")
    dist = aa.distances(g, route, prices)
    targets = aa.sigma_of(tr)[g.arc_src]
    costs = prices + dist[route.dst_index[targets], g.nbr]
    shortest = np.minimum.reduceat(np.where(mask, costs, aa.INF), g.indptr[:-1])
    bound = aa.bound(aa.integer_demand(tr, g.capacity), shortest[tr.src], g, prices)
    return Fraction(bound["num"], bound["den"])


def digest(row):
    return hashlib.sha256((row["upper"]["flow"] + ":" + row["prices"]).encode("ascii")).hexdigest()


def logline(row):
    return (f"{row['seed']} {row['traffic_sha']} {row['mask_sha256']} {row['old_width']}->{row['width']} "
            f"{row['status']} {row['verdict']} r={row['lp_r']} [{row['lower']}, {row['peak']}] "
            f"{row['upper']['scale']} {row['digest']} {row['elapsed_s']:.6f}s")


def solve(item, cfg):
    start = time.monotonic()
    g, route, tr, mask, row = prepare(item, cfg["limit"])
    result, x, cm, index, duals, info = aa.solve(g, route, tr, allowed_spray=mask, **cfg["lp"])
    if result.status == aa.TIMEOUT:
        raise TimeoutError("restricted LP time budget exhausted")
    if (result.status != "Optimal" or not info["value_valid"] or not info["dual_valid"]
            or not np.isfinite(x).all() or not np.isfinite(duals).all() or result.lam <= 0):
        raise ValueError(f"unusable restricted solution at seed {row['seed']}: {result.status}")
    # Eliminate any roundoff from columns whose upper bound is zero.
    x[1 + index[0].size:] *= mask[cm.spray_arc]
    upper = witness.primal(g, route, tr, cm, x, index, Fraction(1))
    volume = spray(g, route, tr, upper)
    if volume[~mask].any():
        raise ValueError("flow outside selected neighbors")
    prices = aa.lengths_from_duals(np.abs(duals), 1, 32)
    if prices is None:
        raise ValueError("no positive prices")
    lo = price_bound(g, route, tr, mask, prices)
    hi = Fraction(upper["num"], upper["den"])
    row.update(status=result.status, lp_r=result.r, upper=upper, peak=str(hi), width=width(g, volume),
               prices=aa.pack(prices, "<u4"), lower=str(lo), verdict=first_hop.classify(lo, hi))
    row["digest"] = digest(row)
    row["elapsed_s"] = time.monotonic() - start
    if row["elapsed_s"] >= 3600:
        raise TimeoutError("restricted LP wall time budget exhausted")
    return row


def run(config, log):
    rows = []
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
        items = sample(config)
        n = config["workers"]
        for i in range(0, len(items), n):
            jobs = [pool.submit(solve, item, config) for item in items[i:i + n]]
            for future in jobs:
                row = future.result()
                log.info(logline(row))
                rows.append(row)
    return {"records": rows}
