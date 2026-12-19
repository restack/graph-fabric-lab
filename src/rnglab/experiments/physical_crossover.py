"""P3-U20 C. What size of a four-fiber-pair ShuffleBox fabric survives U8's test?

Scan every integer in order. At each size, fix the maximum fully bundled
degree and the search plants. Never infer a verdict from a neighbouring size.
The holdout seeds enter only after size selection has finished.
"""

import hashlib
import math
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from fractions import Fraction
from functools import lru_cache

import numpy as np

from rnglab import aifabric, oversub, shufflebox, spraypoint
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import permutation_audit as pa
from rnglab.experiments import physical_witness as witness
from rnglab.experiments import spread
from rnglab.experiments.tier_crossover import RAILS, clos
from rnglab.verify import verify

HOUR = 3600


def baseline(case):
    endpoints, remainder = divmod(case["gpus"], RAILS)
    if remainder:
        raise ValueError("incomplete rails")
    ports = case["ports"]
    tree, att = aifabric.rail_fat_tree(endpoints, ports, gpus_per_server=1)
    return {"endpoints": endpoints, "start": math.ceil(2 * endpoints / ports),
            "ideal": clos(endpoints, ports)["switches"], "wired": tree.n,
            "fabric_links": aifabric.counts(tree, att)["fabric_links"]}


def candidate(case, n):
    endpoints = case["gpus"] // RAILS
    ports = case["ports"]
    d = ports - math.ceil(endpoints / n)
    d -= d % shufflebox.F_R
    return ns.candidate(ns.Case("single plane", "figure14", endpoints, ports, (), {}), n, d)


def structure(topo):
    """Total direct and two-hop capacities, counting each parallel link.

    Each intermediate v offers min(A_sv, A_vt). It contributes one for
    each k where both multiplicities are at least k. The matrix products
    count such intermediates for every pair, exactly at these sizes.
    """
    a = np.zeros((topo.n, topo.n), dtype=np.int64)
    a[topo.arc_src, topo.nbr] = topo.arc_capacity
    via = np.zeros_like(a)
    for k in range(1, int(a.max()) + 1):
        connected = (a >= k).astype(np.float64)
        via += (connected @ connected.T).astype(np.int64)
    return a, via


def capacity_test(tr, topo, a, via, limit):
    """f(c/limit) summed in integers, in units of 1 / limit.numerator."""
    c = aa.integer_demand(tr, topo.capacity)
    scale = limit.numerator
    demand = c * limit.denominator
    one = np.minimum(demand, a[tr.src, tr.dst] * scale)
    two = np.minimum(demand - one, via[tr.src, tr.dst] * scale)
    needed = int((3*demand - 2*one - two).sum())
    budget = int(topo.arc_capacity.sum()) * scale
    return {"needed": needed, "budget": budget, "scale": scale}


def plant(cand, seed, settings):
    topo = shufflebox.generate(cand.n, cand.d, seed, **settings)
    topo = replace(topo, capacity=cand.capacity())
    if any(shufflebox.audit(topo)["violations"].values()):
        raise ValueError("invalid ShuffleBox trace")
    return topo


def matrix(topo, a, via, seed, kind, index):
    tr = pa._matrix({"seed": seed, "kind": kind, "index": index}, topo, a, via)
    aa.check_permutation(tr.src, tr.dst, topo.capacity)
    return tr


def screen(cand, config):
    """Record the first routing-independent exclusion, if any."""
    for seed in config["search_seeds"]:
        topo = plant(cand, seed, config["plant"])
        a, via = structure(topo)
        tr = matrix(topo, a, via, seed, "counting", 0)
        bound = capacity_test(tr, topo, a, via, 1 + Fraction(str(config["pass_tolerance"])))
        if bound["needed"] > bound["budget"]:
            return dict(seed=seed, traffic_sha=aa.traffic_sha(tr, topo.capacity), **bound)
    return None


def facts(topo, route):
    m = topo.meta
    paths = m["paths"]
    wiring = m["plant"]
    h = hashlib.sha256()
    for array in (wiring.rport_router, wiring.cport_peer, wiring.slot_rport, topo.indptr,
                  topo.nbr, topo.arc_capacity, topo.capacity, route.next_hop):
        h.update(np.asarray(array, dtype="<i8").tobytes())
    return {"seed": m["seed"], "sha256": h.hexdigest(), "active_links": int(topo.arc_capacity.sum()//2),
            "distinct_pairs": int(topo.nbr.size//2), "min_active": int(topo.link_degree.min()),
            "self_loops": int((paths.kind == shufflebox.SELF_LOOP).sum()),
            "too_long": int((paths.kind == shufflebox.TOO_LONG).sum()),
            "boxes": int(wiring.box_room.size), "trunks": int((wiring.cport_peer >= 0).sum()//2)}


@lru_cache(maxsize=3)
def _fabric(cand, seed, settings, route_settings):
    topo = plant(cand, seed, dict(settings))
    route = spraypoint.build(topo, spraypoint.SpraypointConfig(seed=seed, **dict(route_settings)))
    report = verify(topo, route)
    if not report.ok or report.stats["unreachable_endpoint_pairs"]:
        raise ValueError("invalid or disconnected routing")
    return topo, route, *structure(topo), facts(topo, route)


def fabric(cand, seed, config):
    return _fabric(cand, seed, tuple(sorted(config["plant"].items())),
                   tuple(sorted(config["spraypoint"].items())))


def full_permutation(topo, sigma):
    nodes = np.arange(topo.n)
    targets = np.asarray(sigma)
    if targets.dtype.kind not in "iu" or targets.shape != nodes.shape:
        raise ValueError("expected integral destination ids")
    aa.check_permutation(nodes, targets, topo.capacity)
    return pa._traffic(nodes, targets, np.ones(topo.n), "reassigned")


def dual_lower(topo, route, tr, duals):
    """Exact price bound from the capacity duals (any signs), or None without usable duals."""
    if not duals.size or (lengths := aa.lengths_from_duals(np.abs(duals), 1, 32)) is None:
        return None
    prices = aa.pack(lengths, "<u4")
    return dict(prices=prices, **witness.check_prices(topo, route, tr, prices))


def solve(cand, config, seed, kind, index, *, sigma=None):
    start = time.monotonic()
    topo, route, a, via, plant_info = fabric(cand, seed, config)
    if sigma is None:
        tr = matrix(topo, a, via, seed, kind, index)
    else:
        if kind not in ("reassigned", "u8_counting", "a_plant", "a_template"):
            raise ValueError("an explicit permutation is reserved for a follow-up or control")
        tr = full_permutation(topo, sigma)
    result, x, c, columns, duals, info = aa.solve(topo, route, tr, **config["lp"])
    if result.status == aa.TIMEOUT or time.monotonic() - start >= HOUR:
        raise TimeoutError(f"LP time budget exhausted: {cand.n}, {seed}, {kind}, {index}")
    row = {"seed": seed, "kind": kind, "index": index, "traffic_sha": aa.traffic_sha(tr, topo.capacity),
           "fabric_sha256": plant_info["sha256"], "status": result.status, "verify_ok": True,
           "columns": result.size["columns"], "lp_s": result.timing["solve_s"],
           "rss_mb": result.timing["peak_rss_mb"], "r_feasible": None, "r_split": None,
           "ecmp_r": oversub.ecmp(topo, route, tr).r}
    if info["value_valid"] and result.lam > 0:
        row["r_feasible"] = result.r_feasible
        load = aa.realized_load(topo, route, c, x, columns)
        row["r_split"] = float((load / topo.arc_capacity).max())
    # Save an independently checkable proof in the direction that matters.
    tol = config["pass_tolerance"]
    if aa.classify(row, None, tol) == "pass":
        # F2 and G seek exact flows at one, retaining the original pass tolerance.
        strict = "refine" in config or config.get("strict_witness", False)
        goal = Fraction(1) if strict else 1 + Fraction(str(tol))
        row["upper"] = witness.primal(topo, route, tr, c, x, columns, goal)
        # G and H onward: a pass whose exact flow stays above one also keeps the duals' exact bound, which
        # tells a load certified above one from one undecided at one. The 1.0001 verdict does not change.
        if config.get("strict_witness", False) and row["upper"]["num"] > row["upper"]["den"]:
            if (lower := dual_lower(topo, route, tr, duals)) is not None:
                row["lower"] = lower
    elif (lower := dual_lower(topo, route, tr, duals)) is not None:
        row["lower"] = lower
    row["verdict"] = aa.classify(row, row.get("lower"), tol)
    row["elapsed_s"] = time.monotonic() - start
    if row["elapsed_s"] >= HOUR:
        raise TimeoutError(f"wall time budget exhausted at {cand.n}, {seed}, {kind}, {index}")
    return plant_info, row


def waves(seeds, draws):
    # Wait between waves. If a plant is definitely overloaded the remaining
    # tie breaks and easy random draws cannot change the selection decision.
    for kind, indices in (("counting", draws["counting"][:1]),
                           ("counting", draws["counting"][1:]), ("search", draws["search"])):
        if indices:
            yield [(s, kind, i) for i in indices for s in seeds]


def describe(plants, rows):
    summary = {"active_links": spread([p["active_links"] for p in plants]),
               "distinct_pairs": spread([p["distinct_pairs"] for p in plants])}
    for kind in ("counting", "search"):
        selected = [r for r in rows if r["kind"] == kind]
        if selected:
            summary[kind] = {key: spread([r[key] for r in selected]) for key in ("r_feasible", "r_split", "ecmp_r")
                             if all(r[key] is not None for r in selected)}
    return summary


def evaluate(pool, cand, config, stage, log):
    plants, rows = {}, []
    jobs = waves(config[stage + "_seeds"], config["draws"])
    for wave in jobs:
        futures = [pool.submit(solve, cand, config, *key) for key in wave]
        for job in futures:
            physical, row = job.result()
            if physical != plants.setdefault(row["seed"], physical):
                raise ValueError("different wiring within one graph seed")
            rows.append(row)
            log.info("%s n=%d d=%d seed=%d %s[%d] %s %s feasible=%s split=%s %.3fs",
                     stage, cand.n, cand.d, row["seed"], row["kind"], row["index"], row["traffic_sha"],
                     row["verdict"], row["r_feasible"], row["r_split"], row["elapsed_s"])
        verdict = aa.verdict([r["verdict"] for r in rows])
        if verdict == "inconsistent":
            raise ValueError("contradictory certificates")
        if stage == "search" and verdict == "proven_fail":
            break
    plants = list(plants.values())
    return {"n": cand.n, "d": cand.d, "stage": stage, "verdict": verdict,
            "plants": plants, "records": rows, "summary": describe(plants, rows)}


def cost(case, base, cand):
    return {"switches": cand.n * RAILS, "nic_links": case["gpus"],
            "allocated_fabric_ports": cand.n * cand.d * RAILS,
            "clos_fabric_links": base["fabric_links"] * RAILS,
            "extra_switches_over_u8": RAILS*(cand.n - case["u8_tors"]),
            "saving": {k: 1 - cand.n / base[k] for k in ("ideal", "wired")}}


def search(pool, case, config, log):
    base = baseline(case)
    attempts = []
    result = dict(case=case, baseline=base, attempts=attempts, selected=None, holdout=None, cost=None)
    log.info("%d GPUs, per-plane reference %s", case["gpus"], base)
    # The extension starts above sizes already ruled out on a subset
    # of its search seeds. It never changes the earlier run's verdict.
    first = case.get("first_n", base["start"])
    if not base["start"] <= first < base["wired"]:
        raise ValueError("first size outside the cheaper-than-Clos interval")
    for n in range(first, base["wired"]):
        cand = candidate(case, n)
        if isinstance(cand, str):
            attempts.append(dict(n=n, verdict="ineligible", reason=cand))
            continue
        try:
            blocked = screen(cand, config)
        except ValueError as exc:
            # Trunk counts are rounded per room pair, before any random
            # slot choices. An overfull panel is a geometry exclusion.
            if not str(exc).startswith("trunk counts "):
                raise
            attempts.append(dict(n=n, d=cand.d, verdict="unbuildable", reason=str(exc)))
            continue
        if blocked is not None:
            attempts.append(dict(n=n, d=cand.d, verdict="capacity", bound=blocked))
            continue
        log.info("checking n=%d d=%d on search plants", n, cand.d)
        sample = evaluate(pool, cand, config, "search", log)
        attempts.append(sample)
        log.info("search n=%d %s", n, sample["verdict"])
        if sample["verdict"] == "pass_sample":
            result["selected"] = n
            result["cost"] = cost(case, base, cand)
            log.info("frozen n=%d, checking all new seeds", n)
            result["holdout"] = evaluate(pool, cand, config, "holdout", log)
            break
    return result


def run(config, log):
    if (config["seeds"] != config["search_seeds"] + config["holdout_seeds"] or
            len(set(config["seeds"])) != len(config["seeds"])):
        raise ValueError("search and holdout must partition the seeds")
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=ctx) as pool:
        return {"cases": [search(pool, case, config, log) for case in config["cases"]]}
