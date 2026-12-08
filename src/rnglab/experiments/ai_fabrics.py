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
Traffic seed for seed s is (s, pattern code): the RNG graph of seed s meets the matrices of seed s,
and the fat tree, which has no seed, meets every seed's. A job is one LP: it builds its fabric,
verifies the routing (a check per fabric), aggregates the demand and solves. Jobs run in
`workers` processes, the 16K-GPU GPU permutations first.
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
            for seed in config["seeds"]:
                for pattern in config["patterns"]:
                    base = {"design": key, "ports": ports, "gpus": gpus, "g": g, "seed": seed, "pattern": pattern}
                    jobs.append({**base, "fabric": "rail_fat_tree", "placement": "rail"})
                    placements = ["any"] if pattern == "switch_permutation" else list(aifabric.PLACEMENTS)
                    jobs += [{**base, "fabric": "rng", "nics": size.nics, "p": p, "h": h, "placement": placement}
                             for p in ps for placement in placements]

    jobs.sort(key=lambda j: (-j["gpus"], j["pattern"] != "gpu_permutation", j["fabric"]))
    log.info("%d LPs in %d workers", len(jobs), config.get("workers", 1))
    checks, records = {}, []
    t0 = time.perf_counter()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        futures = [pool.submit(_job, job, config.get("lp", {})) for job in jobs]
        for done, future in enumerate(as_completed(futures), start=1):
            check, r = future.result()
            checks[check["name"]] = check
            records.append(r)
            log.info("[%d/%d %.0f s] %s %s/%s seed %d: verify ok=%s %s; LP r %.5f (%s, %d cols, %.0f s, %.0f MB) "
                     "ECMP r %.4f", done, len(jobs), time.perf_counter() - t0, check["name"], r["pattern"],
                     r["placement"], r["traffic_seed"][0], check["verify_ok"], check["violations"] or "", r["lp"]["r"],
                     r["lp"]["status"], r["lp"]["size"]["columns"], r["lp"]["wall_s"], r["lp"]["peak_rss_mb"],
                     r["ecmp_r"])
    records.sort(key=lambda r: (r["design"], r["fabric"], r["seed"], r["p"] or 0, r["pattern"], r["placement"]))
    return {"lp_options": config.get("lp", {}), "designs": designs, "checks": dict(sorted(checks.items())),
            "records": records}


def _job(job: dict, lp_options: dict):
    t0 = time.perf_counter()
    if job["fabric"] == "rail_fat_tree":
        topo, att = aifabric.rail_fat_tree(job["gpus"], job["ports"], gpus_per_server=job["g"])
        routing = shortest.build(topo)
        name = f"{job['design']}/rail_fat_tree"
    else:
        args, kwargs = (job["gpus"], job["ports"], job["nics"]), {"seed": job["seed"], "gpus_per_server": job["g"]}
        placement = "per_rack" if job["placement"] == "any" else job["placement"]
        topo, att = aifabric.rng(*args, placement=placement, **kwargs)
        routing = build(topo, SpraypointConfig(p=job["p"], h=job["h"], seed=job["seed"]))
        name = f"{job['design']}/rng/seed{job['seed']}/p{job['p']}"
    built = time.perf_counter() - t0
    report = verify(topo, routing)
    check = {"name": name, "verify_ok": report.ok, "violations": report.violations, "build_s": built,
             "verify_s": time.perf_counter() - t0 - built, "nodes": topo.n, "endpoints": int(topo.endpoint.sum())}

    tseed = (job["seed"], PATTERN_CODE[job["pattern"]])
    if job["pattern"] == "switch_permutation":
        flows = collectives.switch_permutation(att, 1.0, tseed)
    else:
        flows = collectives.permutation(np.arange(att.gpus), 1.0, tseed)
    tr = attachment.switch_traffic(att, flows)
    t1 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    wall = time.perf_counter() - t1
    record = {"design": job["design"], "fabric": job["fabric"], "seed": job["seed"], "p": job.get("p"),
              "pattern": job["pattern"], "placement": job["placement"], "traffic_seed": list(tseed),
              "pairs": int(tr.src.size), "bytes": tr.meta["bytes"],
              "lp": {"r": result.r, "r_feasible": result.r_feasible, "status": result.status,
                     "dual_bound": result.dual_bound, "size": result.size, "wall_s": wall, **result.timing},
              "ecmp_r": oversub.ecmp(topo, routing, tr).r}
    return check, record


def _size_row(size: aifabric.RngSize) -> dict:
    row = {"nics": size.nics, "tors": size.tors, "d": size.d,
           "model_ratio_at_d": size.model_ratio(size.d)}
    if size.p_feasible:
        row |= {"p_min": size.p_feasible[0], "model_ratio_at_p_min": size.model_ratio(size.p_feasible[0])}
    return row


def _scalars(meta: dict) -> dict:
    return {k: v for k, v in meta.items() if np.isscalar(v) or isinstance(v, (list, dict))}
