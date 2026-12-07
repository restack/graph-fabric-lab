"""U6: Figure 13, oversubscription per traffic pattern against active fraction f, RNG vs fat tree.

Both fabrics carry the same servers on the same ToRs (count and capacity) and are designed for
a worst-case 3:1: the fat tree by its aggregation-spine split (`fattree.topology`), RNG by the
section 7.4 design (`model.design`, p = p_min, h = 2). Per graph seed s, pattern, f and matrix k
the traffic seed is (s, pattern code, round(1000 f), k), and the same matrix runs on RNG (graph
and hash seed s) and on the fat tree, so the two curves are paired. Endpoints are numbered
0..T-1 on both, so a seed picks the same ToR indices on each.

Every matrix gets an LP r (interpretation B, free split over the routing's paths) and an ECMP r
(even split). Matrices that repeat on one fabric (clique and hubs at f = 1 activate every ToR)
are solved once. LPs run in `workers` processes, largest first.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import fattree, graphs, oversub, traffic
from rnglab.costs import fat_tree as fat_tree_counts
from rnglab.experiments import spread
from rnglab.model import design
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

PATTERN_CODE = {"clique": 0, "hubs": 1, "matchings": 2}
FABRICS = ("fat_tree", "rng")


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    ft_cfg, rng_cfg = config["fat_tree"], config["rng"]
    tree = fattree.topology(ft_cfg["ports"], ft_cfg["oversub"], ft_cfg["pods"])
    servers = tree.meta["servers"]
    plan = design(servers, ft_cfg["ports"], ft_cfg["oversub"], h=rng_cfg["h"])
    counts = fat_tree_counts(servers, ft_cfg["ports"], ft_cfg["oversub"])
    if (plan.n, plan.d) != (rng_cfg["n"], rng_cfg["d"]) or rng_cfg["p"] not in plan.p_feasible:
        raise ValueError(f"config RNG n={rng_cfg['n']} d={rng_cfg['d']} p={rng_cfg['p']} is not the section 7.4 "
                         f"design n={plan.n} d={plan.d} p in {plan.p_feasible}")

    fabrics = {("fat_tree", 0): (tree, fattree.up_down(tree))}
    for seed in config["seeds"]:
        topo = graphs.make(rng_cfg.get("graph", "random_regular"), rng_cfg["n"], rng_cfg["d"], seed)
        fabrics[("rng", seed)] = (topo, build(topo, SpraypointConfig(p=rng_cfg["p"], h=rng_cfg["h"], seed=seed)))
    checks = {}
    for key, (topo, routing) in fabrics.items():
        report = verify(topo, routing)
        checks[f"{key[0]}/{key[1]}"] = {"verify_ok": report.ok, "violations": report.violations,
                                       "tors": int(topo.endpoint.sum()),
                                       "capacity": sorted(set(topo.capacity[topo.endpoint].tolist()))}
        log.info("%s seed %s: %d nodes, %d ToRs, verify ok=%s %s", key[0], key[1], topo.n,
                 topo.endpoint.sum(), report.ok, report.violations or "")

    jobs, unique = _plan_jobs(config, fabrics)
    log.info("%d matrices per fabric, %d distinct LPs", len(jobs) // len(FABRICS), len(unique))
    solved = _solve(unique, fabrics, config, log)

    records = []
    for job in jobs:
        out = solved[job["key"]]
        records.append({k: v for k, v in job.items() if k != "key"} | out)
    curves = _curves(records, config)
    figure = Path(config["figure"])
    _plot(curves, config, figure)
    log.info("figure written to %s", figure.resolve())
    return {
        "servers": servers,
        "fat_tree": {**tree.meta, "switches": tree.n, "cost_model": {"tor": counts.tor, "aggregation": counts.aggregation,
                                                                     "spine": counts.spine, "switches": counts.switches}},
        "rng": {"n": plan.n, "d": plan.d, "p": rng_cfg["p"], "h": rng_cfg["h"], "p_feasible": list(plan.p_feasible),
                "switches": plan.n},
        "switch_saving": 1 - plan.n / tree.n,
        "checks": checks,
        "curves": curves,
        "summary": _summary(curves, config),
        "lp": {fabric: {"status": sorted({r["lp"]["status"] for r in records if r["fabric"] == fabric}),
                        "columns_max": max(r["lp"]["columns"] for r in records if r["fabric"] == fabric),
                        "wall_s": spread([s["lp"]["wall_s"] for k, s in solved.items() if k[0][0] == fabric]),
                        "peak_rss_mb_max": max(s["lp"]["peak_rss_mb"] for k, s in solved.items() if k[0][0] == fabric),
                        "feasible_over_r_max": max(r["lp"]["r_feasible"] / r["lp"]["r"] for r in records
                                                   if r["fabric"] == fabric),
                        "distinct": sum(k[0][0] == fabric for k in solved)}
               for fabric in FABRICS},
        "matrices": records,
        "figure": str(figure),
    }


def _plan_jobs(config, fabrics):
    """One job per (fabric, seed, pattern, f, k); unique maps a matrix key to what solves it."""
    jobs, unique = [], {}
    endpoints = {key: np.flatnonzero(topo.endpoint) for key, (topo, _) in fabrics.items()}
    for seed in config["seeds"]:
        for pattern in config["patterns"]:
            for f in config["f"]:
                for k in range(config["matrices"]):
                    tseed = (seed, PATTERN_CODE[pattern], round(1000 * f), k)
                    for fabric_key in (("fat_tree", 0), ("rng", seed)):
                        tr = traffic.PATTERNS[pattern](endpoints[fabric_key], f, tseed)
                        key = (fabric_key, tr.src.tobytes(), tr.dst.tobytes(), tr.rate.tobytes())
                        unique.setdefault(key, (fabric_key, pattern, f, tseed, tr.src.size))
                        jobs.append({"fabric": fabric_key[0], "seed": seed, "pattern": pattern, "f": f, "matrix": k,
                                     "traffic_seed": list(tseed), "active": tr.meta["active"],
                                     "pairs": int(tr.src.size), "key": key})
    return jobs, unique


_FABRICS = {}


def _init_worker(fabrics):
    _FABRICS.update(fabrics)


def _solve(unique, fabrics, config, log) -> dict:
    lp_options = config.get("lp", {})
    order = sorted(unique.items(), key=lambda item: -item[1][4])
    context = multiprocessing.get_context("spawn")
    solved = {}
    t0 = time.perf_counter()
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context, initializer=_init_worker,
                             initargs=(fabrics,)) as pool:
        futures = {pool.submit(_one, spec, lp_options): key for key, spec in order}
        for done, future in enumerate(as_completed(futures), start=1):
            key = futures[future]
            out = future.result()
            solved[key] = out
            fabric_key, pattern, f, tseed, pairs = unique[key]
            log.info("[%d/%d %.0f s] %s/%s %s f=%.3f seed %s: LP r %.4f (%s) ECMP r %.4f, %d cols, solve %.1f s",
                     done, len(futures), time.perf_counter() - t0, fabric_key[0], fabric_key[1], pattern, f, tseed,
                     out["lp"]["r"], out["lp"]["status"], out["ecmp_r"], out["lp"]["columns"], out["lp"]["solve_s"])
    return solved


def _one(spec, lp_options) -> dict:
    fabric_key, pattern, f, tseed, _ = spec
    topo, routing = _FABRICS[fabric_key]
    tr = traffic.PATTERNS[pattern](np.flatnonzero(topo.endpoint), f, tseed)
    t0 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    wall = time.perf_counter() - t0
    return {
        "lp": {"r": result.r,
               # r of the returned flow scaled down until no arc exceeds capacity: achievable at PDLP's tolerance.
               "r_feasible": result.r * max(1.0, float(result.arc_load.max())),
               "status": result.status, "dual_bound": result.dual_bound,
               "columns": result.size["columns"], "rows": result.size["rows"],
               "solve_s": result.timing["solve_s"], "wall_s": wall, "peak_rss_mb": result.timing["peak_rss_mb"]},
        "ecmp_r": oversub.ecmp(topo, routing, tr).r,
    }


def _curves(records, config) -> dict:
    """curves[pattern][fabric] = per f: LP and ECMP mean, min, max over every matrix at that f."""
    curves = {}
    for pattern in config["patterns"]:
        curves[pattern] = {}
        for fabric in FABRICS:
            points = []
            for f in config["f"]:
                here = [r for r in records if (r["pattern"], r["fabric"], r["f"]) == (pattern, fabric, f)]
                points.append({"f": f, "count": len(here), "active": here[0]["active"],
                               "lp": spread([r["lp"]["r"] for r in here]),
                               "ecmp": spread([r["ecmp_r"] for r in here]),
                               "ecmp_over_lp": spread([r["ecmp_r"] / r["lp"]["r"] for r in here])})
            curves[pattern][fabric] = points
    return curves


# Figure 13 (p.12) mean lines read at +-0.05, phase0/paper-unknowns.md section 10: f, then
# r per pattern for fat tree and RNG. The first point (f near 0) is left out; its f is not known.
FIGURE13_F = [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
FIGURE13_READINGS = {
    "clique": {"fat_tree": [1.00, 1.00, 1.16, 1.46, 1.77, 2.10, 2.35, 2.60, 2.78, 2.92, 2.92],
               "rng": [1.10, 1.10, 1.12, 1.16, 1.24, 1.33, 1.42, 1.52, 1.67, 1.82, 2.06]},
    "hubs": {"fat_tree": [1.00, 1.00, 1.50, 1.92, 2.25, 2.52, 2.71, 2.83, 2.90, 2.93, 2.93],
             "rng": [1.08, 1.11, 1.14, 1.19, 1.31, 1.50, 1.71, 1.88, 1.98, 2.04, 2.06]},
    "matchings": {"fat_tree": [1.00, 1.00, 1.18, 1.49, 1.80, 2.10, 2.37, 2.63, 2.83, 2.99, 3.00],
                  "rng": [1.42, 1.48, 1.51, 1.63, 1.79, 1.95, 2.13, 2.33, 2.53, 2.74, 2.94]},
}


def _summary(curves, config) -> dict:
    """Per pattern, ours and the paper's readings compared the same way."""
    out = {}
    for pattern, by_fabric in curves.items():
        ft = [p["lp"]["mean"] for p in by_fabric["fat_tree"]]
        rng = [p["lp"]["mean"] for p in by_fabric["rng"]]
        paper = FIGURE13_READINGS.get(pattern)
        out[pattern] = {"ours": _compare(config["f"], ft, rng),
                        "paper": _compare(FIGURE13_F, paper["fat_tree"], paper["rng"]) if paper else None}
    return out


# Mean LP curves closer than this count as tied: PDLP at 1e-5 moves r by about 1e-5.
TIE = 1e-3


def _compare(f, ft, rng) -> dict:
    """Where RNG's r drops below the fat tree's (fat tree minus RNG turns positive, linear
    between grid points), where it comes back, and the largest fraction by which each
    fabric's r is below the other's."""
    f, ft, rng = (np.asarray(x, dtype=float) for x in (f, ft, rng))
    gap = ft - rng
    above = gap > TIE
    crossings = [float(np.clip(f[i] + (f[i + 1] - f[i]) * -gap[i] / (gap[i + 1] - gap[i]), f[i], f[i + 1]))
                 for i in range(f.size - 1) if not above[i] and above[i + 1]]
    recrossings = [float(f[i + 1]) for i in range(f.size - 1) if above[i] and not above[i + 1]]
    rng_lower = 1 - rng / ft
    ft_lower = 1 - ft / rng
    return {
        "crossover_f": crossings,
        "back_below_f": recrossings,
        "rng_lower_max": {"value": float(rng_lower.max()), "f": float(f[rng_lower.argmax()])},
        "fat_tree_lower_max": {"value": float(ft_lower.max()), "f": float(f[ft_lower.argmax()])},
        "at_f1": {"fat_tree": float(ft[-1]), "rng": float(rng[-1]), "rng_lower": float(rng_lower[-1])},
    }


# Categorical slots 1 and 2 of the dataviz reference palette (validated: CVD dE 26.6).
COLORS = {"fat_tree": "#257de0", "rng": "#f47230"}
LABELS = {"fat_tree": "Fat tree", "rng": "RNG"}


def _plot(curves, config, path: Path) -> None:
    fig = Figure(figsize=(11, 3.8), layout="constrained")
    axes = fig.subplots(1, len(curves), sharey=True)
    top = max(4.0, 1.1 * max(p["ecmp"]["max"] for c in curves.values() for pts in c.values() for p in pts))
    ticks = [t for t in (1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24) if t <= top]
    for ax, (pattern, by_fabric) in zip(axes, curves.items()):
        for fabric in FABRICS:
            pts = by_fabric[fabric]
            f = [p["f"] for p in pts]
            color = COLORS[fabric]
            ax.fill_between(f, [p["lp"]["min"] for p in pts], [p["lp"]["max"] for p in pts], color=color,
                            alpha=0.2, lw=0)
            ax.plot(f, [p["lp"]["mean"] for p in pts], color=color, lw=2, label=f"{LABELS[fabric]}, LP")
            ax.plot(f, [p["ecmp"]["mean"] for p in pts], color=color, lw=1.5, ls=(0, (4, 2)),
                    label=f"{LABELS[fabric]}, ECMP")
            if pattern in FIGURE13_READINGS:
                ax.plot(FIGURE13_F, FIGURE13_READINGS[pattern][fabric], ls="none", marker="o", ms=4.5, mew=1.2,
                        mfc="white", mec=color, label=f"{LABELS[fabric]}, paper (read)")
        ax.set_title(f"Traffic pattern: {pattern}", fontsize=10, color="#191919")
        ax.set_xlabel("Active fraction (f)")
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
    axes[0].set_ylabel("Oversubscription ratio r (log scale)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8, ncols=len(labels), loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "u6"}):
        fig.savefig(path, metadata={"Date": None})
