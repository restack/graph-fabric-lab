"""P3-U6: Spraypoint p on one P3-U1 design, under P3-U1's 1:1 test (phase3/notes/u1.md section 2).

`design` is {gpus, ports, placement, tors, h}, a P3-U1 candidate as in htsim_weighted. Every p in
`p` is LP'd on every graph seed and `matrices` switch permutations with nonblocking_search._job,
the very job P3-U1 ran, so a p that P3-U1 also solved gives its record back. A p is 1:1 when its
worst r_feasible is at most 1 + pass_tolerance; the result names the smallest such p.
"""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

from rnglab.experiments import nonblocking_search as ns


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    design = config["design"]
    case = ns.Case("p_scan", design["placement"], design["gpus"], design["ports"], (design["h"],), {})
    cand = ns.candidate(case, design["tors"])
    if isinstance(cand, str):
        raise ValueError(f"no RNG with {design['tors']} ToRs: {cand}")
    specs = [ns._cand_fields(cand) | {"p": p, "h": design["h"], "seed": s, "matrix": m}
             for p in config["p"] for s in config["seeds"] for m in range(config.get("matrices", 1))]
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        records = list(pool.map(ns._job, specs, [config["lp"]] * len(specs)))
    bad = [r for r in records if r["status"] != "Optimal" or not r["verify_ok"]]
    if bad:
        raise RuntimeError(f"LP {bad[0]['status']}, verify {bad[0]['verify_ok']}: p={bad[0]['p']} seed {bad[0]['seed']}")
    limit = 1 + config.get("pass_tolerance", 0.0)
    by_p = []
    for p in config["p"]:
        rs = [r for r in records if r["p"] == p]
        row = {"p": p, "worst": max(r["r_feasible"] for r in rs), "mean": sum(r["r_feasible"] for r in rs) / len(rs),
               "ecmp_worst": max(r["ecmp_r"] for r in rs), "routing_sha": sorted({r["routing_sha"] for r in rs})}
        row["one_to_one"] = row["worst"] <= limit
        by_p.append(row)
        log.info("p=%d h=%d: LP r worst %.5f mean %.5f (%s), ECMP r worst %.3f", p, design["h"], row["worst"],
                 row["mean"], "1:1" if row["one_to_one"] else "not 1:1", row["ecmp_worst"])
    smallest = next((row["p"] for row in by_p if row["one_to_one"]), None)
    log.info("smallest 1:1 p: %s", smallest)
    return {"candidate": ns._cand_fields(cand), "records": records, "by_p": by_p, "smallest_one_to_one": smallest}
