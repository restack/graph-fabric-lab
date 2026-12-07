"""U4: LP and ECMP oversubscription of random permutations (paper section 9.1, Figure 11 default point).

Per case and graph seed: build the graph (graphs.make, case key `graph`, default
random_regular) and Spraypoint tables with hash seed = graph seed, verify them, then draw
`matrices` derangements; matrix k uses traffic seed (graph seed, k). Each matrix gets
an LP (interpretation B) in a worker process and an ECMP report (interpretation C) in
this one. `workers` LPs run at once, each HiGHS with `lp.threads` threads, so the run
uses about workers * threads cores. A case reports its worst (largest) r over matrices
per seed, then mean, min and max of that worst over seeds.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from rnglab import graphs, oversub, traffic
from rnglab.experiments import spread
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

SATURATED = 1 - 1e-6


def run(config: dict, log) -> dict:
    lp_options = config.get("lp", {})
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    pool = ProcessPoolExecutor(config.get("workers", 1), mp_context=multiprocessing.get_context("spawn"))
    pending = []
    with pool:
        for case in config["cases"]:
            for seed in config["seeds"]:
                t0 = time.perf_counter()
                topo = graphs.make(case.get("graph", "random_regular"), case["n"], case["d"], seed)
                routing = build(topo, SpraypointConfig(p=case["p"], h=case["h"], seed=seed))
                report = verify(topo, routing)
                setup_s = time.perf_counter() - t0
                endpoints = np.flatnonzero(topo.endpoint)
                matrices = [traffic.permutation(endpoints, (seed, k)) for k in range(config["matrices"])]
                lps = [pool.submit(_lp, topo, routing, tr, lp_options) for tr in matrices]
                ecmps = [oversub.ecmp_report(topo, routing, tr) for tr in matrices]
                log.info("%s seed %d: graph, tables and verify %.1f s, verify ok=%s, degree %.2f [%d, %d], "
                         "ECMP r %s", case["name"], seed, setup_s, report.ok, topo.degree.mean(),
                         topo.degree.min(), topo.degree.max(), [round(e["r"], 3) for e in ecmps])
                pending.append((case, seed, topo, report, setup_s, lps, ecmps))

        cases = {}
        for case, seed, topo, report, setup_s, lps, ecmps in pending:
            per_matrix = []
            for k, (future, ecmp) in enumerate(zip(lps, ecmps)):
                lp = future.result()
                per_matrix.append({"matrix": k, "traffic_seed": [seed, k], "lp": lp, "ecmp": ecmp,
                                   "ecmp_over_lp": ecmp["r"] / lp["r"]})
                log.info("%s seed %d matrix %d: LP r %.4f (%s, dual %.4f) build %.1f s solve %.1f s peak %.0f MB, "
                         "%d cols %d rows; ECMP r %.3f", case["name"], seed, k, lp["r"], lp["status"],
                         1 / lp["dual_bound"], lp["timing"]["build_s"], lp["timing"]["solve_s"],
                         lp["timing"]["peak_rss_mb"], lp["size"]["columns"], lp["size"]["rows"], ecmp["r"])
            entry = cases.setdefault(case["name"], {**case, "per_seed": []})
            entry["per_seed"].append({
                "seed": seed,
                "verify_ok": report.ok,
                "degree": {"mean": float(topo.degree.mean()), "min": int(topo.degree.min()),
                           "max": int(topo.degree.max())},
                "setup_s": setup_s,
                "lp_worst": max(m["lp"]["r"] for m in per_matrix),
                "ecmp_worst": max(m["ecmp"]["r"] for m in per_matrix),
                "matrices": per_matrix,
            })
    return {"matrices": config["matrices"], "lp_options": lp_options,
            "cases": {name: _summarize(entry) for name, entry in cases.items()}}


def _lp(topo, routing, tr, options: dict) -> dict:
    t0 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **options)
    wall = time.perf_counter() - t0
    load = result.arc_load
    return {
        "r": result.r,
        # r of the returned flow scaled down until no arc exceeds capacity: an achievable r
        # even when the solver stopped at a loose feasibility tolerance.
        "r_feasible": result.r * max(1.0, float(load.max())),
        "lam": result.lam,
        "dual_bound": result.dual_bound,
        "status": result.status,
        "max_arc_load_at_lam": float(load.max()),
        "saturated_arc_fraction": float((load >= SATURATED).mean()),
        "size": result.size,
        "timing": {**result.timing, "wall_s": wall},
    }


def _summarize(entry: dict) -> dict:
    seeds = entry.pop("per_seed")
    every = [m for s in seeds for m in s["matrices"]]
    adjacent_back = [m["ecmp"]["adjacent"].get("return_to_source", {}) for m in every]
    return {
        **entry,
        "verify_ok_all": all(s["verify_ok"] for s in seeds),
        "lp_worst": spread([s["lp_worst"] for s in seeds]),
        "lp_all": spread([m["lp"]["r"] for m in every]),
        "ecmp_worst": spread([s["ecmp_worst"] for s in seeds]),
        "ecmp_all": spread([m["ecmp"]["r"] for m in every]),
        "ecmp_over_lp": spread([m["ecmp_over_lp"] for m in every]),
        "ecmp_adjacent_r_alone": spread([m["ecmp"]["adjacent"]["r_alone"] for m in every]),
        "ecmp_non_adjacent_r_alone": spread([m["ecmp"]["non_adjacent"]["r_alone"] for m in every]),
        "ecmp_hottest_last_hop_share": spread([m["ecmp"]["hottest"]["last_hop"] / m["ecmp"]["hottest"]["load"]
                                               for m in every]),
        "ecmp_hottest_adjacent_share": spread([m["ecmp"]["adjacent"]["on_hottest"] / m["ecmp"]["hottest"]["load"]
                                               for m in every]),
        "ecmp_return_to_source_mean": spread([b["mean"] for b in adjacent_back if b.get("count")]),
        "ecmp_return_to_source_max": spread([b["max"] for b in adjacent_back if b.get("count")]),
        "lp_status": sorted({m["lp"]["status"] for m in every}),
        "lp_max_arc_load_at_lam": max(m["lp"]["max_arc_load_at_lam"] for m in every),
        "lp_worst_feasible": spread([max(m["lp"]["r_feasible"] for m in s["matrices"]) for s in seeds]),
        "lp_dual_gap_rel": max(abs(m["lp"]["dual_bound"] - m["lp"]["lam"]) / m["lp"]["lam"] for m in every),
        "lp_wall_s": spread([m["lp"]["timing"]["wall_s"] for m in every]),
        "lp_peak_rss_mb": spread([m["lp"]["timing"]["peak_rss_mb"] for m in every]),
        "lp_size": every[0]["lp"]["size"],
        "per_seed": seeds,
    }
