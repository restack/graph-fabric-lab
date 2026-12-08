"""P3-U0: the AI fabrics U1 compares, with switch and link counts and a no-failure permutation LP.

For every (ports, gpus) in the config: a rail-optimized fat tree (`aifabric.rail_fat_tree`, routed
by `shortest.build`) and the non-blocking RNG that `aifabric.rng_size` picks (Model 7.3, whole
servers per ToR), routed by Spraypoint at h and each p in routing.spraypoint.p ("p_min" is the
smallest Model-feasible p, "d" is p = d). One RNG graph per seed serves both NIC placements.

Patterns, each LP'd with HiGHS and paired with its ECMP r:
  switch_permutation: collectives.switch_permutation, every switch sends all its NIC capacity to
    one other. The switch-level demand is the same under any placement, so the RNG runs it once
    per graph (placement "any"). r <= 1 here is the PLAN's definition of 1:1.
  gpu_permutation: a uniform random GPU derangement, aggregated under each placement.
Traffic seed for graph seed s is (s, pattern code); the fat tree has no seed and takes every one.
A job builds one fabric (design, seed, p), verifies its routing and solves all its LPs; jobs run
in `workers` processes, largest first.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from rnglab import aifabric, attachment, collectives, oversub, shortest
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

PATTERN_CODE = {"switch_permutation": 1, "gpu_permutation": 2}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    g, h = config["gpus_per_server"], config["routing"]["spraypoint"]["h"]
    designs, jobs = {}, []
    for ports in config["ports"]:
        for gpus in config["gpus"]:
            key = f"{ports}p-{gpus}"
            topo, att = aifabric.rail_fat_tree(gpus, ports, gpus_per_server=g)
            size = aifabric.rng_size(gpus, ports, h=h, gpus_per_server=g)
            ps = sorted({size.p_feasible[0] if p == "p_min" else size.d if p == "d" else int(p)
                         for p in config["routing"]["spraypoint"]["p"]})
            rng_topo, rng_att = aifabric.rng(gpus, ports, size.nics, placement="per_rack", seed=config["seeds"][0],
                                             gpus_per_server=g)
            designs[key] = {
                "ports": ports, "gpus": gpus,
                "rail_fat_tree": {"counts": aifabric.counts(topo, att), "meta": _scalars(topo.meta)},
                "rng": {"counts": aifabric.counts(rng_topo, rng_att), "nics": size.nics, "tors": size.tors,
                        "d": size.d, "h": h, "p": ps, "p_feasible": [min(size.p_feasible), max(size.p_feasible)],
                        "model_ratio": {str(p): size.model_ratio(p) for p in ps},
                        "sizes": [_size_row(s) for s in aifabric.rng_sizes(gpus, ports, h=h, gpus_per_server=g)]},
            }
            log.info("%s: rail fat tree %s; RNG %d ToRs of %d NICs, d=%d, p %s, Model 7.3 end-to-end %s", key,
                     designs[key]["rail_fat_tree"]["counts"]["tiers"], size.tors, size.nics, size.d, ps,
                     {p: round(size.model_ratio(p), 3) for p in ps})
            jobs.append({"design": key, "fabric": "rail_fat_tree", "ports": ports, "gpus": gpus, "g": g,
                         "seeds": config["seeds"], "patterns": config["patterns"]})
            jobs += [{"design": key, "fabric": "rng", "ports": ports, "gpus": gpus, "g": g, "nics": size.nics,
                      "seed": seed, "p": p, "h": h, "patterns": config["patterns"]}
                     for seed in config["seeds"] for p in ps]

    jobs.sort(key=lambda j: (-j["gpus"], j["fabric"] != "rng", -j.get("p", 0)))
    log.info("%d fabrics in %d workers", len(jobs), config.get("workers", 1))
    checks, records = {}, []
    t0 = time.perf_counter()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        futures = [pool.submit(_job, job, config.get("lp", {})) for job in jobs]
        for done, future in enumerate(as_completed(futures), start=1):
            check, recs = future.result()
            checks[check["name"]] = check
            records += recs
            log.info("[%d/%d %.0f s] %s: verify ok=%s %s, build %.1f s; %s", done, len(jobs), time.perf_counter() - t0,
                     check["name"], check["verify_ok"], check["violations"] or "", check["build_s"],
                     "; ".join(f"{r['pattern']}/{r['placement']} seed {r['traffic_seed'][0]} LP r {r['lp']['r']:.5f} "
                               f"({r['lp']['status']}, {r['lp']['size']['columns']} cols, {r['lp']['wall_s']:.0f} s) "
                               f"ECMP r {r['ecmp_r']:.4f}" for r in recs))
    records.sort(key=lambda r: (r["design"], r["fabric"], r["seed"] or 0, r["p"] or 0, r["pattern"], r["placement"],
                                r["traffic_seed"]))
    return {"lp_options": config.get("lp", {}), "designs": designs, "checks": dict(sorted(checks.items())),
            "records": records}


def _job(job: dict, lp_options: dict):
    t0 = time.perf_counter()
    if job["fabric"] == "rail_fat_tree":
        topo, att = aifabric.rail_fat_tree(job["gpus"], job["ports"], gpus_per_server=job["g"])
        routing = shortest.build(topo)
        placements, seeds = {"rail": att}, job["seeds"]
        name = f"{job['design']}/rail_fat_tree"
    else:
        args = (job["gpus"], job["ports"], job["nics"])
        kwargs = {"seed": job["seed"], "gpus_per_server": job["g"]}
        topo, racks = aifabric.rng(*args, placement="per_rack", **kwargs)
        placements = {"per_rack": racks, "rail": aifabric.rng(*args, placement="rail", **kwargs)[1]}
        routing = build(topo, SpraypointConfig(p=job["p"], h=job["h"], seed=job["seed"]))
        seeds = [job["seed"]]
        name = f"{job['design']}/rng/seed{job['seed']}/p{job['p']}"
    built = time.perf_counter() - t0
    report = verify(topo, routing)
    check = {"name": name, "verify_ok": report.ok, "violations": report.violations, "build_s": built,
             "verify_s": time.perf_counter() - t0 - built, "nodes": topo.n, "endpoints": int(topo.endpoint.sum())}

    records = []
    for pattern, placement, att, flows, tseed in _cases(placements, job["patterns"], seeds):
        tr = attachment.switch_traffic(att, flows)
        t1 = time.perf_counter()
        result = oversub.lp(topo, routing, tr, **lp_options)
        wall = time.perf_counter() - t1
        records.append({
            "design": job["design"], "fabric": job["fabric"], "seed": job.get("seed"), "p": job.get("p"),
            "pattern": pattern, "placement": placement, "traffic_seed": list(tseed), "pairs": int(tr.src.size),
            "bytes": tr.meta["bytes"],
            "lp": {"r": result.r, "r_feasible": result.r_feasible, "status": result.status,
                   "dual_bound": result.dual_bound, "size": result.size, "wall_s": wall, **result.timing},
            "ecmp_r": oversub.ecmp(topo, routing, tr).r})
    return check, records


def _cases(placements: dict, patterns: list[str], seeds: list[int]):
    """(pattern, placement, attachment, flows, traffic seed) for every LP of one fabric. The switch
    permutation's switch-level demand is the same under every placement, so it runs once ("any")."""
    first = next(iter(placements.values()))
    out = []
    for seed in seeds:
        for pattern in patterns:
            tseed = (seed, PATTERN_CODE[pattern])
            if pattern == "switch_permutation":
                label = "any" if len(placements) > 1 else next(iter(placements))
                out.append((pattern, label, first, collectives.switch_permutation(first, 1.0, tseed), tseed))
            else:
                flows = collectives.permutation(np.arange(first.gpus), 1.0, tseed)
                out += [(pattern, placement, att, flows, tseed) for placement, att in placements.items()]
    return out


def _size_row(size: aifabric.RngSize) -> dict:
    row = {"nics": size.nics, "tors": size.tors, "d": size.d,
           "model_ratio_at_d": size.model_ratio(size.d)}
    if size.p_feasible:
        row |= {"p_min": size.p_feasible[0], "model_ratio_at_p_min": size.model_ratio(size.p_feasible[0])}
    return row


def _scalars(meta: dict) -> dict:
    return {k: v for k, v in meta.items() if np.isscalar(v) or isinstance(v, (list, dict))}
