"""U6b: Figure 13's matchings panel at the paper's scale, 61,440 servers on 960 ToRs (section 9.3, p.11-12).

RNG is the section 7.4 design (`model.design`: n=960, d=64, h=2) at each p in `rng.p`, solved by
LP and by ECMP on Spraypoint routing over `random_regular` graphs, one per seed. The fat tree is
not built here: the paper's 24-ToR pods need four parallel links per ToR-aggregation pair at 128
ports, which `Topology` held only from Phase 2 on (experiments/p2u0-fattree-paper.yaml solves that
tree's LP). Its r is `fattree.pod_cut_bound` for each pod size in
`fat_tree.tors_per_pod` (the first is the main line), equal to its LP and ECMP r (phase1/notes/u6.md
section 2, tests/test_u6b_pod_cut_bound.py).

Matrices are figure13's: per graph seed s, f and k the traffic seed is (s, 2, round(1000 f), k) on
endpoints 0..959, so the same matrices meet both fabrics and every p, and the U6 diagnostic's
matrices are the k < 3 of seed 1. LPs run in `workers` processes, largest first.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import fattree, graphs, traffic
from rnglab.experiments import spread
from rnglab.experiments.figure13 import (COLORS, FIGURE13_F, FIGURE13_READINGS, PATTERN_CODE, _compare, _init_worker,
                                         _one)
from rnglab.model import design
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

PAPER = FIGURE13_READINGS["matchings"]


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    rng_cfg, ft_cfg = config["rng"], config["fat_tree"]
    plan = design(config["servers"], config["ports"], ft_cfg["oversub"], h=rng_cfg["h"])
    if (plan.n, plan.d) != (rng_cfg["n"], rng_cfg["d"]) or not set(rng_cfg["p"]) <= set(plan.p_feasible):
        raise ValueError(f"config RNG n={rng_cfg['n']} d={rng_cfg['d']} p={rng_cfg['p']} is not the section 7.4 "
                         f"design n={plan.n} d={plan.d} p in {plan.p_feasible}")
    for a in ft_cfg["tors_per_pod"]:
        if plan.n % a:
            raise ValueError(f"{plan.n} ToRs do not split into pods of {a}")
    f_of = {p: rng_cfg.get("f", {}).get(p, config["f"]) for p in rng_cfg["p"]}

    fabrics, checks = {}, {}
    for seed in config["seeds"]:
        topo = graphs.make(rng_cfg.get("graph", "random_regular"), plan.n, plan.d, seed)
        for p in rng_cfg["p"]:
            routing = build(topo, SpraypointConfig(p=p, h=rng_cfg["h"], seed=seed))
            report = verify(topo, routing)
            checks[f"rng/p{p}/{seed}"] = {"verify_ok": report.ok, "violations": report.violations}
            log.info("RNG p=%d seed %d: %d nodes, verify ok=%s %s", p, seed, topo.n, report.ok, report.violations or "")
            fabrics[(f"p{p}", seed)] = (topo, routing)

    jobs = [((f"p{p}", seed), "matchings", f, (seed, PATTERN_CODE["matchings"], round(1000 * f), k), plan.n)
            for p in rng_cfg["p"] for seed in config["seeds"] for f in f_of[p] for k in range(config["matrices"])]
    jobs.sort(key=lambda job: -job[2])  # LP size grows with f
    log.info("%d RNG LPs over %d fabrics, %d workers", len(jobs), len(fabrics), config.get("workers", 1))
    solved = _solve(jobs, fabrics, config, log)

    endpoints = np.arange(plan.n)
    rng_records = [{"p": int(key[0][1:]), "seed": key[1], "f": f, "matrix": tseed[3], "traffic_seed": list(tseed),
                    "active": traffic.matchings(endpoints, f, tseed).meta["active"], **solved[(key, f, tseed)]}
                   for key, _, f, tseed, _ in jobs]
    ft_records = []
    for seed in config["seeds"]:
        for f in config["f"]:
            for k in range(config["matrices"]):
                tseed = (seed, PATTERN_CODE["matchings"], round(1000 * f), k)
                tr = traffic.matchings(endpoints, f, tseed)
                ft_records.append({"seed": seed, "f": f, "matrix": k, "traffic_seed": list(tseed),
                                   "r": {a: fattree.pod_cut_bound(tr, a, ft_cfg["oversub"])
                                         for a in ft_cfg["tors_per_pod"]}})

    curves = _curves(rng_records, ft_records, config, f_of)
    summary = _summary(curves, config)
    figure = Path(config["figure"])
    _plot(curves, config, figure)
    log.info("figure written to %s", figure.resolve())
    walls = [r["lp"]["wall_s"] for r in rng_records]
    return {
        "servers": config["servers"],
        "rng": {"n": plan.n, "d": plan.d, "p": rng_cfg["p"], "h": rng_cfg["h"], "p_min": plan.p_min,
                "p_max": max(plan.p_feasible), "f": {f"p{p}": f_of[p] for p in rng_cfg["p"]}},
        "fat_tree": {"oversub": ft_cfg["oversub"], "tors_per_pod": ft_cfg["tors_per_pod"],
                     "pods": [plan.n // a for a in ft_cfg["tors_per_pod"]], "method": "fattree.pod_cut_bound"},
        "checks": checks,
        "curves": curves,
        "summary": summary,
        "lp": {"count": len(rng_records), "status": sorted({r["lp"]["status"] for r in rng_records}),
               "wall_s": spread(walls), "wall_s_total": float(sum(walls)),
               "peak_rss_mb_max": max(r["lp"]["peak_rss_mb"] for r in rng_records),
               "columns_max": max(r["lp"]["columns"] for r in rng_records),
               "feasible_over_r_max": max(r["lp"]["r_feasible"] / r["lp"]["r"] for r in rng_records)},
        "rng_matrices": rng_records,
        "fat_tree_matrices": ft_records,
        "figure": str(figure),
    }


def _solve(jobs, fabrics, config, log) -> dict:
    """figure13's worker (`_one`) over the RNG jobs; returns {(fabric key, f, traffic seed): result}."""
    lp_options = config.get("lp", {})
    solved = {}
    t0 = time.perf_counter()
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=multiprocessing.get_context("spawn"),
                             initializer=_init_worker, initargs=(fabrics,)) as pool:
        futures = {pool.submit(_one, job, lp_options): job for job in jobs}
        for done, future in enumerate(as_completed(futures), start=1):
            key, _, f, tseed, _ = futures[future]
            out = future.result()
            solved[(key, f, tseed)] = out
            log.info("[%d/%d %.0f s] RNG %s seed %d f=%.3f k=%d: LP r %.4f (%s) ECMP r %.4f, %d cols, wall %.1f s, "
                     "%.0f MB", done, len(futures), time.perf_counter() - t0, key[0], key[1], f, tseed[3],
                     out["lp"]["r"], out["lp"]["status"], out["ecmp_r"], out["lp"]["columns"], out["lp"]["wall_s"],
                     out["lp"]["peak_rss_mb"])
    return solved


def _curves(rng_records, ft_records, config, f_of) -> dict:
    """Per f: mean, min and max over seeds x matrices, for RNG (LP, ECMP, LP wall) and each fat tree."""
    rng = {}
    for p, fs in f_of.items():
        points = []
        for f in fs:
            here = [r for r in rng_records if r["p"] == p and r["f"] == f]
            points.append({"f": f, "count": len(here), "active": here[0]["active"],
                           "lp": spread([r["lp"]["r"] for r in here]), "ecmp": spread([r["ecmp_r"] for r in here]),
                           "ecmp_over_lp": spread([r["ecmp_r"] / r["lp"]["r"] for r in here]),
                           "wall_s": spread([r["lp"]["wall_s"] for r in here])})
        rng[f"p{p}"] = points
    fat_tree = {f"pods_of_{a}": [{"f": f, "r": spread([r["r"][a] for r in ft_records if r["f"] == f])}
                                 for f in config["f"]]
                for a in config["fat_tree"]["tors_per_pod"]}
    return {"rng": rng, "fat_tree": fat_tree}


def _summary(curves, config) -> dict:
    """Direction and crossover on the main pair (fat tree with the first pod size, RNG at the first
    p, LP), the same comparison on the paper's readings, and each line's deviation from them."""
    main_ft = f"pods_of_{config['fat_tree']['tors_per_pod'][0]}"
    main_p = f"p{config['rng']['p'][0]}"
    ft = {p["f"]: p["r"]["mean"] for p in curves["fat_tree"][main_ft]}
    rng = {p["f"]: p["lp"]["mean"] for p in curves["rng"][main_p]}
    f = sorted(set(ft) & set(rng))
    out = {"main": {"fat_tree": main_ft, "rng": main_p},
           "ours": _compare(f, [ft[x] for x in f], [rng[x] for x in f]),
           "paper": _compare(FIGURE13_F, PAPER["fat_tree"], PAPER["rng"]),
           "deviation": {}}
    lines = {f"fat_tree/{k}": ({p["f"]: p["r"]["mean"] for p in v}, "fat_tree")
             for k, v in curves["fat_tree"].items()}
    lines |= {f"rng/{k}": ({p["f"]: p["lp"]["mean"] for p in v}, "rng") for k, v in curves["rng"].items()}
    for name, (means, fabric) in lines.items():
        at = [(x, means[x] - y) for x, y in zip(FIGURE13_F, PAPER[fabric]) if x in means]
        worst = max(at, key=lambda item: abs(item[1]))
        out["deviation"][name] = {"f": [x for x, _ in at], "ours_minus_paper": [d for _, d in at],
                                  "max_abs": abs(worst[1]), "at_f": worst[0]}
    return out


def _plot(curves, config, path: Path) -> None:
    """One panel in the U6 figure's style: LP means with min-max bands, ECMP dashed, paper readings as rings."""
    fig = Figure(figsize=(6.4, 4.6), layout="constrained")
    ax = fig.subplots()
    ft_keys, p_keys = list(curves["fat_tree"]), list(curves["rng"])
    blue, orange = COLORS["fat_tree"], COLORS["rng"]

    main = curves["fat_tree"][ft_keys[0]]
    f = [p["f"] for p in main]
    ax.fill_between(f, [p["r"]["min"] for p in main], [p["r"]["max"] for p in main], color=blue, alpha=0.2, lw=0)
    ax.plot(f, [p["r"]["mean"] for p in main], color=blue, lw=2,
            label=f"Fat tree, {ft_keys[0].removeprefix('pods_of_')}-ToR pods (LP = ECMP)")
    for key in ft_keys[1:]:
        pts = curves["fat_tree"][key]
        ax.plot([p["f"] for p in pts], [p["r"]["mean"] for p in pts], color=blue, lw=1.2, ls=(0, (1, 1.5)),
                label=f"Fat tree, {key.removeprefix('pods_of_')}-ToR pods")

    pts = curves["rng"][p_keys[0]]
    f = [p["f"] for p in pts]
    ax.fill_between(f, [p["lp"]["min"] for p in pts], [p["lp"]["max"] for p in pts], color=orange, alpha=0.2, lw=0)
    ax.plot(f, [p["lp"]["mean"] for p in pts], color=orange, lw=2, label=f"RNG {p_keys[0].replace('p', 'p=')}, LP")
    ax.plot(f, [p["ecmp"]["mean"] for p in pts], color=orange, lw=1.5, ls=(0, (4, 2)),
            label=f"RNG {p_keys[0].replace('p', 'p=')}, ECMP")
    for key in p_keys[1:]:
        pts = curves["rng"][key]
        ax.plot([p["f"] for p in pts], [p["lp"]["mean"] for p in pts], color=orange, lw=1.2, ls=(0, (1, 1.5)),
                marker="s", ms=3.5, label=f"RNG {key.replace('p', 'p=')}, LP")

    for fabric, color in (("fat_tree", blue), ("rng", orange)):
        name = "Fat tree" if fabric == "fat_tree" else "RNG"
        ax.plot(FIGURE13_F, PAPER[fabric], ls="none", marker="o", ms=4.5, mew=1.2, mfc="white", mec=color,
                label=f"{name}, paper (read)")

    top = max(4.0, 1.1 * max(p["ecmp"]["max"] for pts in curves["rng"].values() for p in pts))
    ticks = [t for t in (1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32) if t <= top]
    ax.set_title(f"Traffic pattern: matchings, {config['servers']:,} servers, 960 ToRs", fontsize=10,
                 color="#191919")
    ax.set_xlabel("Active fraction (f)")
    ax.set_ylabel("Oversubscription ratio r (log scale)")
    ax.set_xlim(0, 1)
    ax.set_yscale("log", base=2)
    ax.set_ylim(0.9, top)
    ax.set_yticks(ticks, [f"{t:g}" for t in ticks])
    ax.minorticks_off()
    ax.grid(color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.legend(frameon=False, fontsize=7.5, ncols=2, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "u6b"}):
        fig.savefig(path, metadata={"Date": None})
