"""U8: Figure 11's simulation ("RNG") curves, the oversubscription LP along its four
one-at-a-time sweeps, against Model 7.3, footnote 7 and the paper's readings.

A point is the default (n, d, p, h) with one variable changed; the default is shared by
all four panels and solved once. Each LP task builds its own graph (graphs.make,
random_regular, graph seed s), Spraypoint tables (hash seed s) and verifies them, draws
derangement (s, k) and solves the U4 LP (interpretation B). Graph and traffic seeds match
experiments/u4-oversub-l.yaml, so the default point repeats U4's LPs. Tasks are submitted
biggest first, by n * d * h, so the long LPs do not trail the run. A point reports the
worst (largest) and smallest r over its matrices per seed, then mean, min and max over seeds.
"""

import json
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import graphs, traffic
from rnglab.experiments import spread
from rnglab.experiments.model_oversub import FIGURE11_MODEL_READINGS
from rnglab.experiments.oversub import _lp
from rnglab.model import oversubscription, oversubscription_h2_approx
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

VARIABLES = ("n", "d", "p", "h")

# Figure 11 RNG (LP) curves read at +-0.03, phase0/paper-unknowns.md section 10 (p.11).
# The paper's line is the minimum r over 100 matchings per setting (p.10).
FIGURE11_RNG_READINGS = {
    "n": {500: 3.06, 750: 3.23, 1000: 3.32, 1500: 3.44, 2000: 3.53, 3000: 3.65, 4000: 3.73},
    "d": {20: 4.03, 24: 3.84, 32: 3.62, 48: 3.44, 64: 3.32, 80: 3.24, 96: 3.17},
    "p": {1: 3.57, 2: 3.44, 4: 3.31, 8: 3.14, 16: 2.96, 32: 2.95},
    "h": {1: 4.13, 2: 3.33, 4: 3.11, 8: 3.06, 16: 3.06},
}


def run(config: dict, log) -> dict:
    default = config["default"]
    points = _points(default, config["panels"])
    reduced = config.get("reduced", {})
    for point in points.values():
        cut = any(x in reduced.get("at", {}).get(var, ()) for var, x in point["panel_x"].items())
        point["matrices"] = reduced["matrices"] if cut else config["matrices"]
    tasks = [(key, seed, k) for key in sorted(points, key=lambda q: -q[0] * q[1] * q[3])
             for seed in config["seeds"] for k in range(points[key]["matrices"])]
    log.info("%d points, %d LPs, %d workers, lp %s", len(points), len(tasks), config["workers"], config["lp"])

    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    pool = ProcessPoolExecutor(config["workers"], mp_context=multiprocessing.get_context("spawn"))
    solved = {}
    with pool:
        futures = {pool.submit(_solve, key, seed, k, config["lp"]): (key, seed, k) for key, seed, k in tasks}
        for future in as_completed(futures):
            key, seed, k = futures[future]
            solved[key, seed, k] = record = future.result()
            # One JSON line per LP, so a run that dies later still leaves its numbers in run.log.
            log.info("LP %s", json.dumps({"n": key[0], "d": key[1], "p": key[2], "h": key[3], "seed": seed,
                                          "matrix": k, "r": record["lp"]["r"], "status": record["lp"]["status"],
                                          "wall_s": round(record["lp"]["timing"]["wall_s"], 1),
                                          "peak_rss_mb": round(record["lp"]["timing"]["peak_rss_mb"]),
                                          "columns": record["lp"]["size"]["columns"],
                                          "setup_s": round(record["setup_s"], 1), "verify_ok": record["verify_ok"]}))

    summaries = [_summarize(point, config["seeds"], solved) for point in points.values()]
    panels = {var: sorted(s[var] for s in summaries if var in s["panel_x"]) for var in VARIABLES}
    figure = Path(config["figure"])
    _plot(summaries, default, config["model_grid"], figure)
    log.info("figure written to %s", figure.resolve())
    return {"default": default, "matrices": config["matrices"], "reduced": reduced, "lp_options": config["lp"],
            "panels": panels, "points": summaries, "figure": str(figure)}


def _points(default: dict, panels: dict) -> dict:
    """(n, d, p, h) -> point; panel_x names every panel the point sits on and its x there."""
    points = {}
    for var, xs in panels.items():
        for x in xs:
            args = {**default, var: x}
            key = tuple(args[v] for v in VARIABLES)
            points.setdefault(key, {**args, "panel_x": {}})["panel_x"][var] = x
    return points


def _solve(key: tuple, seed: int, matrix: int, lp_options: dict) -> dict:
    n, d, p, h = key
    t0 = time.perf_counter()
    topo = graphs.make("random_regular", n, d, seed)
    routing = build(topo, SpraypointConfig(p=p, h=h, seed=seed))
    report = verify(topo, routing)
    setup_s = time.perf_counter() - t0
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), (seed, matrix))
    return {"seed": seed, "matrix": matrix, "verify_ok": report.ok, "setup_s": setup_s,
            "lp": _lp(topo, routing, tr, lp_options)}


def _summarize(point: dict, seeds: list, solved: dict) -> dict:
    key = tuple(point[v] for v in VARIABLES)
    per_seed = []
    for seed in seeds:
        runs = [solved[key, seed, k] for k in range(point["matrices"])]
        rs = [m["lp"]["r"] for m in runs]
        per_seed.append({"seed": seed, "worst": max(rs), "min": min(rs), "r": rs,
                         "r_feasible": [m["lp"]["r_feasible"] for m in runs],
                         "verify_ok": all(m["verify_ok"] for m in runs)})
    every = [solved[key, seed, k]["lp"] for seed in seeds for k in range(point["matrices"])]
    model = oversubscription(point["n"], point["d"], point["p"], point["h"]).ratio
    approx = oversubscription_h2_approx(point["n"], point["d"], point["p"]) if point["h"] == 2 else None
    worst = spread([s["worst"] for s in per_seed])
    return {
        **point,
        "lp_worst": worst,
        "lp_min": spread([s["min"] for s in per_seed]),
        "lp_all": spread([m["r"] for m in every]),
        "lp_status": sorted({m["status"] for m in every}),
        "lp_dual_gap_rel": max(abs(m["dual_bound"] - m["lam"]) / m["lam"] for m in every),
        "lp_wall_s": spread([m["timing"]["wall_s"] for m in every]),
        "lp_peak_rss_mb": spread([m["timing"]["peak_rss_mb"] for m in every]),
        "lp_size": every[0]["size"],
        "verify_ok_all": all(s["verify_ok"] for s in per_seed),
        "model": model,
        "footnote7": approx,
        "model_minus_lp": model - worst["mean"],
        "footnote7_minus_lp": None if approx is None else approx - worst["mean"],
        "per_seed": per_seed,
    }


def replot(result_json: str) -> None:
    """Redraw the figure from a finished run's result.json."""
    record = json.loads(Path(result_json).read_text())
    config, result = record["config"], record["result"]
    _plot(result["points"], config["default"], config["model_grid"], Path(config["figure"]))


def _plot(summaries: list, default: dict, grid: dict, path: Path) -> None:
    fig = Figure(figsize=(10, 3.1), layout="constrained")
    axes = fig.subplots(1, 4, sharey=True)
    for ax, var in zip(axes, VARIABLES):
        xs = grid[var]
        ax.plot(xs, [oversubscription(**{**default, var: x}).ratio for x in xs], color="#257de0", lw=1.5,
                label="Model 7.3")
        if var == "n":
            ax.plot(xs, [oversubscription_h2_approx(x, default["d"], default["p"]) for x in xs], color="#257de0",
                    lw=1.2, ls="--", label="footnote 7: log_d(n/p) + 2")
        rows = sorted((s for s in summaries if var in s["panel_x"]), key=lambda s: s[var])
        rows = [s for s in rows if s["lp_status"] == ["Optimal"]]  # an LP stopped at the time limit has no r
        mean = np.array([s["lp_worst"]["mean"] for s in rows])
        lo = mean - [s["lp_worst"]["min"] for s in rows]
        hi = [s["lp_worst"]["max"] for s in rows] - mean
        ax.errorbar([s[var] for s in rows], mean, yerr=[lo, hi], color="#191919", lw=1.5, marker="o", ms=4,
                    capsize=2, label="LP, worst of k (this run)")
        readings = FIGURE11_RNG_READINGS[var]
        ax.plot(list(readings), list(readings.values()), ls="none", marker="s", ms=7, mfc="none", mec="#d1495b",
                mew=1.2, label="paper RNG, read")
        model_read = FIGURE11_MODEL_READINGS[var]
        ax.plot(list(model_read), list(model_read.values()), ls="none", marker="o", ms=7, mfc="none",
                mec="#257de0", mew=1.0, label="paper model, read")
        if var in ("p", "h"):
            ax.set_xscale("log", base=2)
            ax.set_xticks(list(readings), [str(x) for x in readings])
        ax.set_xlabel(var)
        ax.grid(color="#e6e6e6", lw=0.8)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("mesh oversubscription r")
    axes[0].legend(frameon=False, fontsize=7, loc="upper left")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "u8"}):
        fig.savefig(path, metadata={"Date": None})
