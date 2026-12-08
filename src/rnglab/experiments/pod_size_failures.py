"""P2-U1b: fat-tree pod-size sensitivity under random link failures (phase2/notes/u1.md section 9).

P2-U1 found that the fat tree's LP r after random link failures equals the failed graph's pod
cut: the largest (demand leaving or entering a pod) / (that pod's surviving aggregation-spine
links). So a fat tree's r / ideal (a) is set by how many uplinks a pod pools. This unit sweeps
the pod size on one fabric, 960 ToRs at 128 ports and 3:1, every `tors_per_pod` that
`fattree.topology` accepts in the configured range, at P2-U1's failure fractions:

- failures: `link_failures.failed_links` with P2-U1's seeds (fabric code fat_tree for every
  size), nested per trial. Every size has the same link count and order of tiers, so the trials
  share their random positions across sizes (common random numbers);
- r: a cut bound on the failed graph, no LP: the largest of the pod cut, the ToR cut and the
  intra-pod pair cut. Shortest-path routing sends a pair inside one pod only through aggregation
  switches both ToRs still reach, so that pair's demand over its shared ToR-aggregation links
  bounds r too. With single ToR-aggregation links (96 ToRs per pod) it can exceed the pod cut;
  the first run, which left it out, missed the LP by 5.5% on one state (.audit/p2u1b.tsv);
- normalization (a): r / (r0 / (1 - x)), r0 the same size's bound with no failure and x the
  realized failed fraction;
- check: the U1 pipeline (`link_failures._one`: shortest-path rebuild, verify, PDLP LP) on a few
  states per size, compared with the bound;
- model: the binomial pool model. m pods each pool n uplinks, each survives with 1 - x
  independently, r / ideal = (1 - x) / (fewest survivors / n). Its mean is exact from the
  binomial tail: P(fewest >= k) = P(Bin(n, 1 - x) >= k)^m.
"""

import json
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure
from scipy import optimize, stats

from rnglab import fattree, traffic
from rnglab.experiments import spread
from rnglab.experiments.figure13 import COLORS, PATTERN_CODE
from rnglab.experiments.link_failures import SLIDE, SLIDE_X, _one, failed_links
from rnglab.failures import fail, physical_links

SIZE_COLORS = ["#7b2cbf", "#257de0", "#1b9e77", "#8c8c8c", "#b5b5b5"]  # pool small to large


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    seed, xs = config["seeds"][0], config["fractions"]
    if xs[0] != 0:
        raise ValueError("the fractions must start at 0, the no-failure r0 (a) divides by")
    sizes = scan(config)
    built = [s["tors_per_pod"] for s in sizes if s["accepted"]]
    log.info("tors_per_pod accepted: %s; rejected: %s", built,
             {s["tors_per_pod"]: s["reason"] for s in sizes if not s["accepted"]})

    ctx = multiprocessing.get_context("spawn")
    t0 = time.perf_counter()
    jobs = [(config, t, k) for t in built for k in range(config["trials"])]
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=ctx) as pool:
        states = [s for sweep in pool.map(_sweep, *zip(*jobs)) for s in sweep]
    log.info("%d bound states in %.0f s", len(states), time.perf_counter() - t0)

    check = config["lp_check"]
    lp_jobs = [(t, x, k) for t in built for x, k in check["states"]]
    t1 = time.perf_counter()
    with ProcessPoolExecutor(check.get("workers", 1), mp_context=ctx) as pool:
        futures = [pool.submit(_one, _panel(config, t), {"fabric": "fat_tree", "x": x, "trial": k}, seed,
                               config.get("lp", {})) for t, x, k in lp_jobs]
        lp = []
        for (t, x, k), future in zip(lp_jobs, futures):
            rec = future.result()
            bound = next(s for s in states if (s["tors_per_pod"], s["x"], s["trial"]) == (t, x, k))["r"]
            lp.append({"tors_per_pod": t, "x": x, "trial": k, "lp_r": rec["lp"]["r"], "bound": bound,
                       "rel_gap": rec["lp"]["r"] / bound - 1, "status": rec["lp"]["status"],
                       "verify_ok": rec["verify"]["ok"], "lost_demand": rec["lost_demand"],
                       "wall_s": rec["lp"]["wall_s"], "peak_rss_mb": rec["lp"]["peak_rss_mb"]})
            log.info("[%.0f s] LP check t=%d x=%.2f k=%d: LP r %.6f, bound %.6f, gap %+.2e, %s, %.0f s, %.0f MB",
                     time.perf_counter() - t1, t, x, k, lp[-1]["lp_r"], bound, lp[-1]["rel_gap"],
                     lp[-1]["status"], lp[-1]["wall_s"], lp[-1]["peak_rss_mb"])

    _normalize(states)
    curves = {str(t): _curve(states, t, xs) for t in built}
    pods = {s["tors_per_pod"]: s["pods"] for s in sizes}
    model = {str(s["tors_per_pod"]): [pool_model(s["uplinks_per_pod"], pods[s["tors_per_pod"]], x) for x in xs]
             for s in sizes if s["accepted"] or s["tors_per_pod"] in config.get("model_only", [])}
    fit = fit_pool(config)
    slide = {str(t): slide_distance(curves[str(t)]) for t in built}
    closest = min(built, key=lambda t: slide[str(t)]["max_abs_gap"])
    log.info("closest to the slide: %d ToRs per pod, %s; model pool fit %s", closest, slide[str(closest)], fit)

    u1 = _u1_curves(config["u1_result"])
    figure = Path(config["figure"])
    _plot(curves, model, sizes, u1, config, figure)
    return {"fractions": xs, "trials": config["trials"], "sizes": sizes, "curves": curves, "model": model,
            "model_fit": fit, "slide_distance": slide, "closest": closest, "lp_check": lp,
            "lp_rel_gap_max": max(abs(c["rel_gap"]) for c in lp),
            "pair_binds": [[s["tors_per_pod"], s["x"], s["trial"]] for s in states if s["pair"] > s["pod"]],
            "u1": u1, "states": states,
            "figure": str(figure)}


def scan(config: dict) -> list[dict]:
    """Every tors_per_pod in the configured range: accepted by fattree.topology or why not."""
    tors, lo, hi = config["tors"], *config["tors_per_pod"]
    out = []
    for t in range(lo, hi + 1):
        row = {"tors_per_pod": t, "pods": tors // t, "uplinks_per_pod": t * config["ports"] // 2 // config["oversub"]}
        if tors % t:
            out.append(row | {"accepted": False, "reason": f"{t} does not divide {tors} ToRs"})
            continue
        try:
            m = _base(config, t).meta
        except ValueError as e:
            out.append(row | {"accepted": False, "reason": str(e)})
            continue
        out.append(row | {"accepted": True, "reason": "", "aggregation_per_pod": m["aggregation_per_pod"],
                          "tor_agg_links": m["tor_agg_links"], "spine": m["spine"],
                          "spine_pod_links": m["spine_pod_links"]})
    return out


def _base(config: dict, t: int):
    return fattree.topology(config["ports"], config["oversub"], config["tors"] // t, tors_per_pod=t)


def _panel(config: dict, t: int) -> dict:
    """The P2-U1 panel shape `link_failures._one` reads."""
    spec = {"ports": config["ports"], "oversub": config["oversub"], "pods": config["tors"] // t, "tors_per_pod": t}
    return {"pattern": config["pattern"], "f": config["f"], "fat_tree": {"fat_tree": spec}}


def _sweep(config: dict, t: int, trial: int) -> list[dict]:
    """Trial `trial` of size t at every fraction: the bound on the failed graph."""
    seed = config["seeds"][0]
    base = _base(config, t)
    tseed = (seed, PATTERN_CODE[config["pattern"]], round(1000 * config["f"]), 0)
    tr = traffic.PATTERNS[config["pattern"]](np.flatnonzero(base.endpoint), config["f"], tseed)
    links = physical_links(base).size
    out = []
    for x in config["fractions"]:
        if x == 0 and trial:
            continue
        lost = failed_links(base, seed, config["pattern"], "fat_tree", x, trial) if x else []
        cut = pod_cut(fail(base, links=lost) if x else base, tr)
        out.append({"tors_per_pod": t, "x": x, "trial": trial, "failed_fraction": len(lost) / links,
                    "r": max(cut["pod"], cut["tor"], cut["pair"]), **cut})
    return out


def pod_cut(topo, tr) -> dict:
    """`results/p2u1-limiter/limiter.py` pod_cut, plus the intra-pod pair cut (module docstring), the
    worst pod's surviving uplink share, and how many pods carry the largest cross-pod demand."""
    m = topo.meta["base"] if topo.meta["generator"] == "fail" else topo.meta
    tors, per_pod, aggs = m["tor"], m["tors_per_pod"], m["aggregation"]
    pods = tors // per_pod
    want = traffic.demand(tr, topo.capacity)
    pod_of = np.full(topo.n, -1)
    pod_of[:tors] = np.arange(tors) // per_pod
    pod_of[tors:tors + aggs] = np.arange(aggs) // m["aggregation_per_pod"]
    up = (topo.arc_src >= tors) & (topo.arc_src < tors + aggs) & (topo.nbr >= tors + aggs)
    pod_links = np.bincount(pod_of[topo.arc_src[up]], weights=topo.arc_capacity[up], minlength=pods)
    cross = pod_of[tr.src] != pod_of[tr.dst]
    demand = np.maximum(np.bincount(pod_of[tr.src[cross]], weights=want[cross], minlength=pods),
                        np.bincount(pod_of[tr.dst[cross]], weights=want[cross], minlength=pods))
    out = np.bincount(pod_of[tr.src[cross]], weights=want[cross], minlength=pods) / pod_links
    into = np.bincount(pod_of[tr.dst[cross]], weights=want[cross], minlength=pods) / pod_links
    links = topo.link_degree[:tors]
    tor = max((np.bincount(tr.src, weights=want, minlength=tors) / links).max(),
              (np.bincount(tr.dst, weights=want, minlength=tors) / links).max())
    same = ~cross
    down = (topo.arc_src < tors) & (topo.nbr >= tors) & (topo.nbr < tors + aggs)
    shared = np.zeros((tors, aggs))
    shared[topo.arc_src[down], topo.nbr[down] - tors] = topo.arc_capacity[down]
    paths = np.minimum(shared[tr.src[same]], shared[tr.dst[same]]).sum(axis=1)
    pool = m["aggregation_per_pod"] * (m["ports"] - m["ports"] * m["oversub"] // (m["oversub"] + 1))
    return {"pod": float(max(out.max(), into.max())), "tor": float(tor),
            "pair": float((want[same] / paths).max(initial=0)), "worst_pod_share": float(pod_links.min() / pool),
            "pods_at_max_demand": int((demand > demand.max() * (1 - 1e-12)).sum())}


def _normalize(states: list[dict]) -> None:
    r0 = {s["tors_per_pod"]: s["r"] for s in states if s["x"] == 0}
    for s in states:
        s["a"] = s["r"] / (r0[s["tors_per_pod"]] / (1 - s["failed_fraction"]))


def _curve(states: list[dict], t: int, xs: list[float]) -> list[dict]:
    points = []
    for x in xs:
        here = [s for s in states if s["tors_per_pod"] == t and s["x"] == x]
        points.append({"x": x, "trials": len(here), **{k: spread([s[k] for s in here])
                                                        for k in ("failed_fraction", "r", "a", "worst_pod_share",
                                                                  "pods_at_max_demand")}})
    return points


def pool_model(n: float, m: float, x: float) -> float:
    """Mean of (1 - x) n / (fewest survivors over m pools of n links), each link surviving with 1 - x.
    n and m may be fractional when the model is fitted; the binomial takes floor(n) links."""
    if x == 0:
        return 1.0
    n = int(n)
    k = np.arange(1, n + 1)
    at_least = stats.binom.sf(k - 1, n, 1 - x) ** m  # P(fewest >= k)
    p = at_least - np.append(at_least[1:], 0.0)
    return float((1 - x) * n * (p / k).sum() / p.sum())


def fit_pool(config: dict) -> dict:
    """The pool size n (m = total uplinks / n pods) whose model means come closest to the slide's
    fat-tree means: the smallest largest gap over the slide's fractions, and the n that hits the
    slide's mean at the largest fraction."""
    total = config["tors"] * config["ports"] // 2 // config["oversub"]
    slide = np.array(SLIDE[config["pattern"]]["fat_tree"])

    def gaps(n):
        return np.array([pool_model(n, total / n, x) for x in SLIDE_X]) - slide

    grid = np.arange(32, 1025)
    worst = np.array([np.abs(gaps(n)).max() for n in grid])
    best = int(grid[worst.argmin()])
    last = optimize.brentq(lambda n: pool_model(n, total / n, SLIDE_X[-1]) - slide[-1], 32, 1024)
    per_tor = config["ports"] / 2 / config["oversub"]  # 64 / 3 at 128 ports, 3:1
    return {"minimax_pool": best, "minimax_gap": float(worst.min()), "minimax_tors_per_pod": best / per_tor,
            "pool_at_last_x": float(last), "tors_per_pod_at_last_x": float(last) / per_tor,
            "uplinks_per_tor": per_tor}


def slide_distance(points: list[dict]) -> dict:
    """Our (a) curve against the slide's matchings fat-tree readings."""
    at = {p["x"]: p["a"] for p in points}
    ref = SLIDE["matchings"]
    gaps = [at[x]["mean"] - ref["fat_tree"][i] for i, x in enumerate(SLIDE_X)]
    return {"mean_minus_slide": gaps, "max_abs_gap": float(max(abs(g) for g in gaps)),
            "band_last": [at[SLIDE_X[-1]]["min"], at[SLIDE_X[-1]]["max"]],
            "slide_band_last": [ref["fat_tree_low"][-1], ref["fat_tree_high"][-1]]}


def _u1_curves(path: str) -> dict:
    res = json.loads(Path(path).read_text())["result"]["curves"]["matchings"]
    return {fabric: [{"x": p["x"], "trials": p["trials"], "a": p["lp"]["a"]} for p in pts]
            for fabric, pts in res.items()}


def _plot(curves: dict, model: dict, sizes: list[dict], u1: dict, config: dict, path: Path) -> None:
    fig = Figure(figsize=(7.2, 4.8), layout="constrained")
    ax = fig.subplots()
    pool = {str(s["tors_per_pod"]): s["uplinks_per_pod"] for s in sizes}
    order = sorted(model, key=lambda t: pool[t])
    for color, t in zip(SIZE_COLORS, order):
        if t in curves:
            pts = curves[t]
            x = [p["x"] for p in pts]
            ax.fill_between(x, [p["a"]["min"] for p in pts], [p["a"]["max"] for p in pts], color=color, alpha=0.15,
                            lw=0)
            ax.plot(x, [p["a"]["mean"] for p in pts], color=color, lw=2,
                    label=f"Fat tree, {t} ToRs/pod ({pool[t]} uplinks): cut bound, mean, min-max over "
                          f"{pts[-1]['trials']}")
        ax.plot(config["fractions"], model[t], color=color, lw=1.2, ls="--",
                label=f"Pool model, {pool[t]} uplinks" + ("" if t in curves else f" ({t} ToRs/pod, not buildable)"))
    rng = u1["rng"]
    ax.plot([p["x"] for p in rng], [p["a"]["mean"] for p in rng], color=COLORS["rng"], lw=2,
            label=f"RNG (P2-U1): LP, mean over {rng[-1]['trials']}")
    ref = SLIDE["matchings"]
    ax.plot(SLIDE_X, ref["fat_tree"], ls="none", marker="o", ms=5, mew=1.3, mfc="white", mec="#191919",
            label="Fat tree: talk slide mean (read)")
    for edge in ("fat_tree_low", "fat_tree_high"):
        ax.plot(SLIDE_X, ref[edge], ls="none", marker="_", ms=10, mew=1.5, color="#191919",
                label="Fat tree: slide band edges (read)" if edge == "fat_tree_low" else None)
    ax.plot(SLIDE_X, ref["rng"], ls="none", marker="o", ms=5, mew=1.3, mfc="white", mec=COLORS["rng"],
            label="RNG: talk slide mean (read)")
    ax.set_title("Matchings, f = 1, 960 ToRs, 128 ports, 3:1: random link failures by pod size", fontsize=10,
                 color="#191919")
    ax.set_xlabel("Fraction failed links")
    ax.set_ylabel("Oversub. ratio / ideal (a)")
    ax.set_xlim(0, max(config["fractions"]))
    ax.set_ylim(0.99, max(1.3, max(p["a"]["max"] for pts in curves.values() for p in pts) + 0.02))
    ax.grid(color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, fontsize=7.5, ncols=2, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u1b"}):
        fig.savefig(path, metadata={"Date": None})
