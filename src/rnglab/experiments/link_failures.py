"""P2-U1: random link failures, the NANOG 98 slide "Failures degrade performance gracefully in RNG"
(phase0/talk-and-press.md section 2).

Each panel pairs a fat tree and an RNG on the same ToRs (count and capacity) under one traffic
matrix. A failure state fails a fraction x of the fabric's switch-to-switch links, drawn
uniformly from `failures.physical_links`; server links are not in the graph, so none fail.
Trial k draws one random order of all links and fails its first round(x L), so a trial's
failure sets nest as x grows. The routing is rebuilt on the failed graph with the fabric's own
builder (Spraypoint, `shortest.build`) and verified; pairs it cannot deliver are dropped and
counted as lost demand. Every state gets an LP r and an ECMP r on the same matrix.

The slide's y axis is "Oversub. ratio / ideal" and never defines "ideal", so each r is divided
by three candidates (talk-and-press 2.4), with x the realized failed fraction and r0 the same
fabric's no-failure r by the same method:
  a: r0 / (1 - x), capacity lost in proportion to links lost.
  b: the r of a no-failure fabric with proportionally fewer links. For the fat tree that is
     r0 / (1 - x) again, since r scales inversely with uniformly thinned link capacities. For
     RNG it is a random d'-regular graph for every d' from d - 1 down to floor(d (1 - max x)),
     built with the base graph's seed, carrying the same demand d per ToR (r x d / d'), and
     interpolated linearly in the lost link fraction 1 - d'/d.
  c: r0.
`choose` picks the candidate whose LP means at the largest x land closest to the slide.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import fattree, graphs, oversub, shortest, traffic
from rnglab.experiments import spread
from rnglab.experiments.figure13 import COLORS, LABELS, PATTERN_CODE
from rnglab.failures import fail, physical_links
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

FABRICS = ("fat_tree", "rng")
FABRIC_CODE = {"fat_tree": 0, "rng": 1}
FAILURE_STREAM = 7  # keeps failure draws apart from traffic seeds (s, pattern code, round(1000 f), k)
NORMALIZATIONS = ("a", "b", "c")
METHODS = ("lp", "ecmp")

# The slide read at +-0.005 (talk-and-press 2.2): fraction failed, fat tree mean with its band
# (None where the legend hides it), RNG mean. RNG's band is within the line width.
SLIDE_X = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
SLIDE = {
    "clique_hubs": {"fat_tree": [1.02, 1.03, 1.05, 1.07, 1.09, 1.11, 1.13, 1.16],
                    "fat_tree_low": [1.00, None, 1.02, 1.04, 1.045, 1.065, 1.065, 1.08],
                    "fat_tree_high": [1.04, None, 1.10, 1.12, 1.17, 1.19, 1.26, 1.28],
                    "rng": [1.00, 1.00, 1.005, 1.01, 1.02, 1.03, 1.05, 1.07]},
    "matchings": {"fat_tree": [1.02, 1.03, 1.05, 1.07, 1.08, 1.10, 1.12, 1.15],
                  "fat_tree_low": [1.00, 1.01, 1.02, 1.03, 1.045, 1.045, 1.065, 1.065],
                  "fat_tree_high": [1.04, 1.06, 1.11, 1.12, 1.17, 1.19, 1.26, 1.28],
                  "rng": [1.00, 1.00, 1.005, 1.01, 1.02, 1.03, 1.045, 1.06]},
}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    seed, xs = config["seeds"][0], config["fractions"]
    if xs[0] != 0:
        raise ValueError("the fractions must start at 0, the no-failure r0 every candidate divides by")
    jobs = []
    for panel, spec in config["panels"].items():
        for fabric in FABRICS:
            jobs += [{"panel": panel, "fabric": fabric, "x": x, "trial": k}
                     for x in xs for k in range(1 if x == 0 else config["trials"])]
        d = spec["rng"]["rng"]["d"]
        jobs += [{"panel": panel, "fabric": "rng_regular", "x": 0.0, "trial": 0, "degree": dd}
                 for dd in range(int(np.floor(d * (1 - max(xs)))), d)]
    log.info("%d failure states and %d regular graphs, %d workers", sum("degree" not in j for j in jobs),
             sum("degree" in j for j in jobs), config.get("workers", 1))

    records = []
    t0 = time.perf_counter()
    # Every fabric's LP takes about the same time here, but the 960-ToR fat tree peaks near 7 GB,
    # so each wave mixes all fabrics: highest x first, then trial, then panel and fabric.
    order = sorted(jobs, key=lambda j: (-j["x"], j["trial"], j.get("degree", 0)))
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = [pool.submit(_one, config["panels"][job["panel"]], job, seed, config.get("lp", {})) for job in order]
        for done, future in enumerate(as_completed(futures), start=1):
            rec = future.result()
            records.append(rec)
            log.info("[%d/%d %.0f s] %s %s%s x=%.2f k=%d: LP r %.5f (%s) ECMP r %.4f, verify %s, lost %.2g, "
                     "%d cols, wall %.0f s, %.0f MB", done, len(futures), time.perf_counter() - t0, rec["panel"],
                     rec["fabric"], f" d'={rec['degree']}" if "degree" in rec else "", rec["x"], rec["trial"],
                     rec["lp"]["r"], rec["lp"]["status"], rec["ecmp_r"], rec["verify"]["ok"], rec["lost_demand"],
                     rec["lp"]["columns"], rec["lp"]["wall_s"], rec["lp"]["peak_rss_mb"])
    records.sort(key=lambda r: (r["panel"], r["fabric"], r.get("degree", 0), r["x"], r["trial"]))

    states = [r for r in records if r["fabric"] in FABRICS]
    _normalize(states, [r for r in records if r["fabric"] == "rng_regular"], config)
    curves = _curves(states, config)
    choice = choose(curves, max(xs))
    figure = Path(config["figure"])
    _plot(curves, config, choice["normalization"], figure)
    log.info("normalization %s chosen, %s; figure written to %s", choice["normalization"], choice["distance"],
             figure.resolve())
    lp = [r["lp"] for r in records]
    return {
        "fractions": xs, "trials": config["trials"],
        "fabrics": {f"{panel}/{fabric}": _describe(spec[fabric], seed) for panel, spec in config["panels"].items()
                    for fabric in FABRICS},
        "curves": curves,
        "choice": choice,
        "regular_graphs": [r for r in records if r["fabric"] == "rng_regular"],
        "checks": {"verify_ok_all": all(r["verify"]["ok"] for r in records),
                   "lost_demand_max": max(r["lost_demand"] for r in records),
                   "unreachable_endpoint_pairs_max": max(r["verify"]["unreachable_endpoint_pairs"] for r in records)},
        "lp": {"count": len(lp), "status": sorted({x["status"] for x in lp}), "wall_s": spread([x["wall_s"] for x in lp]),
               "wall_s_total": float(sum(x["wall_s"] for x in lp)), "columns_max": max(x["columns"] for x in lp),
               "peak_rss_mb_max": max(x["peak_rss_mb"] for x in lp),
               "feasible_over_r_max": max(x["r_feasible"] / x["r"] for x in lp)},
        "states": states,
        "figure": str(figure),
    }


def _fabric(spec: dict, seed: int, degree: int | None = None):
    """(base topology, routing builder) for a panel's fat tree or RNG; `degree` swaps RNG's d."""
    if "fat_tree" in spec:
        ft = spec["fat_tree"]
        return fattree.topology(ft["ports"], ft["oversub"], ft["pods"], tors_per_pod=ft["tors_per_pod"]), shortest.build
    rng = spec["rng"]
    topo = graphs.make(rng.get("graph", "random_regular"), rng["n"], degree or rng["d"], seed)
    return topo, lambda t: build(t, SpraypointConfig(p=rng["p"], h=rng["h"], seed=seed))


def _describe(spec: dict, seed: int) -> dict:
    topo, _ = _fabric(spec, seed)
    meta = {k: v for k, v in topo.meta.items() if np.isscalar(v) or isinstance(v, list)}
    return {"spec": spec, "nodes": topo.n, "tors": int(topo.endpoint.sum()), "links": int(physical_links(topo).size),
            "meta": meta}


def failed_links(base, seed: int, pattern: str, fabric: str, x: float, trial: int) -> np.ndarray:
    """Trial `trial`'s first round(x L) links of one uniform random order of `physical_links(base)`."""
    links = physical_links(base)
    order = np.random.default_rng((seed, FAILURE_STREAM, PATTERN_CODE[pattern], FABRIC_CODE[fabric], trial))
    return links[order.permutation(links.size)[: round(x * links.size)]]


def _one(panel: dict, job: dict, seed: int, lp_options: dict) -> dict:
    t0 = time.perf_counter()
    fabric = job["fabric"]
    base, route = _fabric(panel["fat_tree" if fabric == "fat_tree" else "rng"], seed, job.get("degree"))
    lost = failed_links(base, seed, panel["pattern"], fabric, job["x"], job["trial"]) if job["x"] else []
    topo = fail(base, links=lost) if job["x"] else base
    routing = route(topo)
    built = time.perf_counter() - t0
    report = verify(topo, routing)
    tseed = (seed, PATTERN_CODE[panel["pattern"]], round(1000 * panel["f"]), 0)
    tr = traffic.PATTERNS[panel["pattern"]](np.flatnonzero(base.endpoint), panel["f"], tseed)
    ok = oversub.routable(topo, routing, tr)
    want = traffic.demand(tr, topo.capacity)
    tr = traffic.Traffic(src=tr.src[ok], dst=tr.dst[ok], rate=tr.rate[ok], meta=tr.meta)
    t1 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    wall = time.perf_counter() - t1
    record = {**job, "failed_links": int(len(lost)), "links": int(physical_links(base).size),
              "traffic_seed": list(tseed), "pairs": int(ok.size), "lost_demand": float(want[~ok].sum() / want.sum()),
              "verify": {"ok": report.ok, "violations": report.violations,
                         "unreachable_endpoint_pairs": int(report.stats.get("unreachable_endpoint_pairs", 0)),
                         "seconds": t1 - t0 - built},
              "build_s": built,
              "lp": {"r": result.r, "r_feasible": result.r_feasible, "status": result.status,
                     "columns": result.size["columns"], "wall_s": wall, **result.timing},
              "ecmp_r": oversub.ecmp(topo, routing, tr).r}
    if fabric == "fat_tree":
        # (destination, node) rows that may forward down into a ToR other than the destination:
        # the valley paths a shortest-path rebuild allows and a valley-free fat-tree policy would not.
        hops = routing.next_hop
        transit = (hops >= 0) & topo.endpoint[np.maximum(hops, 0)] & (hops != routing.destinations[:, None, None])
        record["tor_transit_rows"] = int(transit.any(axis=2).sum())
    return record


def _normalize(states: list[dict], regular: list[dict], config: dict) -> None:
    """Attach norm[method][candidate] = r / ideal to every failure state (module docstring)."""
    r0 = {(s["panel"], s["fabric"]): {"lp": s["lp"]["r"], "ecmp": s["ecmp_r"]} for s in states if s["x"] == 0}
    ideal_b = {}
    for panel, spec in config["panels"].items():
        d = spec["rng"]["rng"]["d"]
        rows = sorted((r for r in regular if r["panel"] == panel), key=lambda r: -r["degree"])
        lost = np.array([0.0] + [1 - r["degree"] / d for r in rows])
        for method in METHODS:
            same_demand = [r0[(panel, "rng")][method]] + [_r(r, method) * d / r["degree"] for r in rows]
            ideal_b[(panel, method)] = (lost, np.array(same_demand))
    for s in states:
        x = s["failed_links"] / s["links"]
        s["failed_fraction"] = x
        s["norm"] = {}
        for method in METHODS:
            base, r = r0[(s["panel"], s["fabric"])][method], _r(s, method)
            ideal = {"a": base / (1 - x), "c": base}
            ideal["b"] = float(np.interp(x, *ideal_b[(s["panel"], method)])) if s["fabric"] == "rng" else ideal["a"]
            s["norm"][method] = {c: r / ideal[c] for c in NORMALIZATIONS}


def _r(record: dict, method: str) -> float:
    return record["lp"]["r"] if method == "lp" else record["ecmp_r"]


def _curves(states: list[dict], config: dict) -> dict:
    """Per panel, fabric and x: mean, min and max over trials of r and of r / each ideal."""
    out = {}
    for panel in config["panels"]:
        out[panel] = {}
        for fabric in FABRICS:
            points = []
            for x in config["fractions"]:
                here = [s for s in states if s["panel"] == panel and s["fabric"] == fabric and s["x"] == x]
                points.append({"x": x, "trials": len(here),
                               "failed_fraction": spread([s["failed_fraction"] for s in here]),
                               "lost_demand_max": max(s["lost_demand"] for s in here),
                               **{m: {"r": spread([_r(s, m) for s in here]),
                                      **{c: spread([s["norm"][m][c] for s in here]) for c in NORMALIZATIONS}}
                                  for m in METHODS}})
            out[panel][fabric] = points
    return out


def choose(curves: dict, x: float) -> dict:
    """The candidate whose LP means at x lie closest to the slide: the smallest largest gap over
    both panels and both fabrics. Ties keep the order a, b, c."""
    at = SLIDE_X.index(x)
    gaps = {}
    for c in NORMALIZATIONS:
        gaps[c] = {f"{panel}/{fabric}": next(p for p in pts if p["x"] == x)["lp"][c]["mean"] - SLIDE[panel][fabric][at]
                   for panel, by_fabric in curves.items() for fabric, pts in by_fabric.items()}
    distance = {c: max(abs(g) for g in gaps[c].values()) for c in NORMALIZATIONS}
    # The fat tree's a and b are the same ideal, so a max set by a fat-tree gap ties exactly;
    # rounding keeps float noise in other inputs from breaking the a, b, c order.
    pick = min(NORMALIZATIONS, key=lambda c: round(distance[c], 9))
    return {"x": x, "normalization": pick, "distance": distance,
            "ours_minus_slide": gaps}


TITLES = {"clique_hubs": "clique/hubs", "matchings": "matchings"}


def _plot(curves: dict, config: dict, norm: str, path: Path) -> None:
    """The slide's layout: one panel per pattern, LP mean line and min-max band per fabric, the
    slide's readings as rings (means) and short ticks (fat-tree band)."""
    fig = Figure(figsize=(10, 3.9), layout="constrained")
    axes = fig.subplots(1, len(curves), sharey=True)
    values = [v for by_fabric in curves.values() for pts in by_fabric.values() for p in pts
              for v in (p["lp"][norm]["min"], p["lp"][norm]["max"])]
    top = max(1.3, max(values) + 0.02)
    for ax, (panel, by_fabric) in zip(axes, curves.items()):
        spec = config["panels"][panel]
        for fabric in FABRICS:
            pts, color = by_fabric[fabric], COLORS[fabric]
            x = [p["x"] for p in pts]
            ax.fill_between(x, [p["lp"][norm]["min"] for p in pts], [p["lp"][norm]["max"] for p in pts],
                            color=color, alpha=0.2, lw=0)
            ax.plot(x, [p["lp"][norm]["mean"] for p in pts], color=color, lw=2,
                    label=f"{LABELS[fabric]}: mean, min-max over {pts[-1]['trials']} draws")
            ax.plot(SLIDE_X, SLIDE[panel][fabric], ls="none", marker="o", ms=4.5, mew=1.2, mfc="white", mec=color,
                    label=f"{LABELS[fabric]}: talk slide (read)")
        for edge in ("fat_tree_low", "fat_tree_high"):
            sx = [x for x, v in zip(SLIDE_X, SLIDE[panel][edge]) if v is not None]
            sy = [v for v in SLIDE[panel][edge] if v is not None]
            ax.plot(sx, sy, ls="none", marker="_", ms=9, mew=1.4, color=COLORS["fat_tree"],
                    label="Fat tree: slide band edges (read)" if edge == "fat_tree_low" else None)
        tors = spec["rng"]["rng"]["n"]
        ax.set_title(f"Traffic pattern: {TITLES.get(panel, panel)} (f = {spec['f']:g}, {tors} ToRs)", fontsize=10,
                     color="#191919")
        ax.set_xlabel("Fraction failed links")
        ax.set_xlim(0, max(config["fractions"]))
        ax.set_ylim(0.99, top)
        ax.grid(color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel(f"Oversub. ratio / ideal ({norm})")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8, ncols=3, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u1"}):
        fig.savefig(path, metadata={"Date": None})
