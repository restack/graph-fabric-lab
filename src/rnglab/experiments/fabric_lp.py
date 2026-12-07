"""P2-U0: LP size, time and r on named fabrics, with the fat tree's pod cut bound beside it.

`fabrics` maps a name to {fat_tree: {ports, oversub, pods, tors_per_pod}} (routed by
`shortest.build`) or {rng: {n, d, p, h, graph}} (Spraypoint, one graph per seed). Each entry of
`runs` names a fabric, a pattern, its f values and a matrix count; matrix k at f for seed s uses
traffic seed (s, pattern code, round(1000 f), k), figure13's rule, so on the same endpoints the
same matrices meet every fabric and U6b's 960-ToR matchings. A fat tree builds once and takes the
first seed only. Every fabric is verified once per graph; LPs run in `workers` processes, largest
first, and each record keeps the LP size, status, wall time, peak RSS, ECMP r and, on a fat tree,
`fattree.pod_cut_bound`.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from rnglab import fattree, graphs, oversub, shortest, traffic
from rnglab.experiments.figure13 import PATTERN_CODE
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

_BUILT: dict = {}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    fabrics = config["fabrics"]
    checks = {}
    for name, spec in fabrics.items():
        for seed in _seeds(spec, config):
            t0 = time.perf_counter()
            topo, routing = _fabric(spec, seed)
            built = time.perf_counter() - t0
            report = verify(topo, routing)
            checks[f"{name}/{seed}"] = {"verify_ok": report.ok, "violations": report.violations, "stats": report.stats,
                                        "build_s": built, "verify_s": time.perf_counter() - t0 - built,
                                        "nodes": topo.n, "tors": int(topo.endpoint.sum()),
                                        "arcs": int(topo.nbr.size), "links": int(topo.arc_capacity.sum() // 2),
                                        "meta": {k: v for k, v in topo.meta.items() if np.isscalar(v) or isinstance(v, list)}}
            log.info("%s seed %d: %d nodes, %d ToRs, %d links, built %.1f s, verify ok=%s %s", name, seed, topo.n,
                     topo.endpoint.sum(), topo.arc_capacity.sum() // 2, built, report.ok, report.violations or "")

    jobs = [(spec["fabric"], seed, spec["pattern"], f, k) for spec in config["runs"]
            for seed in _seeds(fabrics[spec["fabric"]], config) for f in spec["f"] for k in range(spec["matrices"])]
    log.info("%d LPs in %d workers", len(jobs), config.get("workers", 1))
    records = []
    t0 = time.perf_counter()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        futures = {pool.submit(_one, fabrics[job[0]], job, config.get("lp", {})): job
                   for job in sorted(jobs, key=lambda j: -j[3])}
        for done, future in enumerate(as_completed(futures), start=1):
            record = future.result()
            records.append(record)
            bound = record.get("pod_cut_bound")
            log.info("[%d/%d %.0f s] %s seed %d %s f=%.3f k=%d: LP r %.5f (%s) %d cols %d rows, wall %.1f s, "
                     "peak %.0f MB; ECMP r %.4f%s", done, len(futures), time.perf_counter() - t0, record["fabric"],
                     record["seed"], record["pattern"], record["f"], record["matrix"], record["lp"]["r"],
                     record["lp"]["status"], record["lp"]["size"]["columns"], record["lp"]["size"]["rows"],
                     record["lp"]["wall_s"], record["lp"]["peak_rss_mb"], record["ecmp_r"],
                     "" if bound is None else f"; pod cut bound {bound:.5f}")
    records.sort(key=lambda r: (r["fabric"], r["seed"], r["pattern"], r["f"], r["matrix"]))
    return {"lp_options": config.get("lp", {}), "checks": checks, "records": records}


def _seeds(spec: dict, config: dict) -> list[int]:
    return config["seeds"][:1] if "fat_tree" in spec else config["seeds"]


def _fabric(spec: dict, seed: int):
    if "fat_tree" in spec:
        ft = spec["fat_tree"]
        topo = fattree.topology(ft["ports"], ft["oversub"], ft["pods"], tors_per_pod=ft.get("tors_per_pod"))
        return topo, shortest.build(topo)
    rng = spec["rng"]
    topo = graphs.make(rng.get("graph", "random_regular"), rng["n"], rng["d"], seed)
    return topo, build(topo, SpraypointConfig(p=rng["p"], h=rng["h"], seed=seed))


def _one(spec: dict, job: tuple, lp_options: dict) -> dict:
    name, seed, pattern, f, k = job
    if (name, seed) not in _BUILT:
        _BUILT.clear()
        _BUILT[(name, seed)] = _fabric(spec, seed)
    topo, routing = _BUILT[(name, seed)]
    tseed = (seed, PATTERN_CODE[pattern], round(1000 * f), k)
    tr = traffic.PATTERNS[pattern](np.flatnonzero(topo.endpoint), f, tseed)
    t0 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    wall = time.perf_counter() - t0
    record = {"fabric": name, "seed": seed, "pattern": pattern, "f": f, "matrix": k, "traffic_seed": list(tseed),
              "active": tr.meta["active"], "pairs": int(tr.src.size),
              "lp": {"r": result.r, "r_feasible": result.r_feasible, "status": result.status,
                     "dual_bound": result.dual_bound, "size": result.size, "wall_s": wall, **result.timing},
              "ecmp_r": oversub.ecmp(topo, routing, tr).r}
    if "fat_tree" in spec:
        ft = spec["fat_tree"]
        record["pod_cut_bound"] = fattree.pod_cut_bound(tr, topo.meta["tors_per_pod"], ft["oversub"])
    return record
