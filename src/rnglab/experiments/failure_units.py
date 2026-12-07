"""P2-U2: correlated failures of physical units against random link failures at the same lost capacity
(brief section 3 H5, phase2/PLAN.md section 2).

Two fabrics at Figure 13's scale, 960 ToRs of 64 servers: RNG as the ShuffleBox graph (n=960, d=64,
10 rooms, keep_parallel so a cut fiber path costs exactly one link) under Spraypoint, and the
128-port 3:1 fat tree of 40 pods of 24 ToRs under ECMP shortest path. Every ToR sends its 64 server
links' worth whatever its uplinks, so a failure never lowers demand.

A scenario is (fabric, model, size, trial). Trial i fixes the RNG graph seed i, the f=1 matchings
matrix (i, 2, 1000, 0) on ToRs 0..959 (U6b's k = 0 matrix of graph seed i), the min cut pair sample
and the failure draws. Models and their units:

  rng       tor    a ToR (node)                   fat_tree  agg    an aggregation switch (node)
            box    a ShuffleBox (36 ports)                  spine  a spine switch (node)
            trunk  a trunk cable, 32 fiber pairs            pod    a pod: its 24 ToRs and 16 aggs
            panel  a room's shuffle panel
            room   the panel plus the room's routers

Each correlated scenario has a twin, "random", that fails the same number of links drawn uniformly
from every physical link of the same base fabric. Size 0 of model "none" is the trial's baseline.

Per scenario the worker rebuilds the fabric, applies the failure with `failures.fail`, rebuilds the
routing, verifies it, splits the matrix into routable pairs and lost demand (dead: an end ToR
failed; stranded: both ends alive, no route), and solves the LP and ECMP on the routable pairs. It
also recounts the lost links from the unit's definition (fiber paths through the failed ports or
ending at a failed router; links at a failed switch) and takes the min cut of a fixed pair sample.

Each finished scenario is appended to `checkpoint` (JSON lines under a header of the commit and
config). A run killed midway and restarted on the same clean commit and config solves only what is
missing; a finished run deletes the file, since result.json then holds every record.
"""

import dataclasses
import json
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import fattree, oversub, shortest, shufflebox, traffic
from rnglab.cli import _git_state, _to_json
from rnglab.experiments import spread
from rnglab.experiments.figure13 import PATTERN_CODE
from rnglab.failures import fail, physical_links
from rnglab.paths import min_cut
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import Topology
from rnglab.verify import verify

MODELS = {"rng": ("tor", "box", "trunk", "panel", "room"), "fat_tree": ("agg", "spine", "pod")}
MODEL_CODE = {"none": 0, "tor": 1, "box": 2, "trunk": 3, "panel": 4, "room": 5, "agg": 6, "spine": 7, "pod": 8}
_PAIRS, _RANDOM = 1, 2  # rng stream tags


@dataclasses.dataclass(frozen=True)
class Failure:
    units: np.ndarray  # int64[size], the failed units' ids within their kind
    links: np.ndarray  # int64, arc ids for fail(links=), one per lost link
    nodes: np.ndarray  # int64, node ids for fail(nodes=)
    expected_links: int  # links the units carry, recounted from their definition


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    if not config["rng"].get("keep_parallel"):
        raise ValueError("the fiber-path recount of lost links needs keep_parallel (one link per path)")
    jobs = [(fabric, trial, "none", 0, False) for fabric in MODELS for trial in config["seeds"]]
    for fabric, sizes in config["models"].items():
        for model, ks in sizes.items():
            jobs += [(fabric, trial, model, k, twin) for k in ks for trial in config["seeds"] for twin in (False, True)]
    jobs.sort(key=lambda job: job[0] != "rng")  # RNG LPs are the long ones; start them first
    checkpoint = Path(config["checkpoint"])
    kept = _resume(checkpoint, config)
    pending = [job for job in jobs if job not in kept]
    log.info("%d scenarios, %d from %s, %d to solve in %d workers", len(jobs), len(kept), checkpoint, len(pending),
             config.get("workers", 1))

    records = list(kept.values())
    t0 = time.perf_counter()
    with (ProcessPoolExecutor(config.get("workers", 1), mp_context=multiprocessing.get_context("spawn")) as pool,
          checkpoint.open("a") as saved):
        futures = {pool.submit(scenario, config, *job): job for job in pending}
        for done, future in enumerate(as_completed(futures), start=len(kept) + 1):
            rec = future.result()
            records.append(rec)
            saved.write(json.dumps(rec, default=_to_json) + "\n")
            saved.flush()
            log.info("[%d/%d %.0f s] %s %s%s k=%d trial %d: lost %d links (%.2f%%, expected %d), dead %.3f stranded "
                     "%.3f; LP r %.4f (%s, %.0f s, %d cols) ECMP r %.3f; verify %s; min cut median %s", done,
                     len(jobs), time.perf_counter() - t0, rec["fabric"], rec["model"],
                     " (random twin)" if rec["twin"] else "", rec["size"], rec["trial"], rec["lost_links"],
                     100 * rec["lost_fraction"], rec["expected_links"], rec["demand"]["dead"],
                     rec["demand"]["stranded"], rec["lp"]["r"], rec["lp"]["status"], rec["lp"]["wall_s"],
                     rec["lp"]["columns"], rec["ecmp_r"], rec["verify_ok"], rec["min_cut"]["median"])
    records.sort(key=lambda r: (r["fabric"], MODEL_CODE[r["model"]], r["size"], r["twin"], r["trial"]))
    _attach_baseline(records)
    table = summarize(records, config)
    figure = Path(config["figure"])
    plot(table, figure)
    log.info("figure written to %s", figure.resolve())
    checkpoint.unlink()
    walls = [r["lp"]["wall_s"] for r in records]
    return {
        "fabrics": {"rng": config["rng"], "fat_tree": config["fat_tree"]},
        "models": config["models"],
        "min_cut_pairs": config["min_cut_pairs"],
        "lp": {"count": len(records), "status": sorted({r["lp"]["status"] for r in records}),
               "wall_s": spread(walls), "wall_s_max": max(walls),
               "feasible_over_r_max": max(r["lp"]["r_feasible"] / r["lp"]["r"] for r in records),
               "peak_rss_mb_max": max(r["lp"]["peak_rss_mb"] for r in records)},
        "table": table,
        "records": records,
        "figure": str(figure),
    }


def _resume(path: Path, config: dict) -> dict:
    """{job: record} that an unfinished run of this clean commit and config left in `path`. Anything
    else starts the file over with a fresh header."""
    commit, dirty = _git_state(Path.cwd())
    header = json.dumps({"commit": commit, "config": {k: v for k, v in config.items() if k != "workers"}},
                        default=_to_json)
    kept = {}
    lines = path.read_text().splitlines() if path.exists() else []
    if not dirty and lines and lines[0] == header:
        for line in lines[1:]:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:  # the line a kill cut short
                break
            kept[(rec["fabric"], rec["trial"], rec["model"], rec["size"], rec["twin"])] = rec
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(line + "\n" for line in [header, *(json.dumps(r, default=_to_json) for r in kept.values())]))
    return kept


def scenario(config: dict, fabric: str, trial: int, model: str, size: int, twin: bool) -> dict:
    """One failure scenario, solved. Runs in a worker; everything is rebuilt from the seeds."""
    base = base_fabric(config, fabric, trial)
    total = int(base.arc_capacity.sum() // 2)
    failure = draw(base, fabric, model, size, np.random.default_rng([trial, MODEL_CODE[model], size]))
    correlated_lost = total - int(fail(base, links=failure.links, nodes=failure.nodes).arc_capacity.sum() // 2)
    if twin:
        rng = np.random.default_rng([trial, MODEL_CODE[model], size, _RANDOM])
        picked = rng.choice(physical_links(base), size=correlated_lost, replace=False)
        failure = Failure(units=np.empty(0, dtype=np.int64), links=picked, nodes=np.empty(0, dtype=np.int64),
                          expected_links=correlated_lost)
    degraded = fail(base, links=failure.links, nodes=failure.nodes)
    lost = total - int(degraded.arc_capacity.sum() // 2)

    t0 = time.perf_counter()
    routing = route(config, fabric, degraded, trial)
    report = verify(degraded, routing)
    built = time.perf_counter() - t0

    tr = traffic.matchings(np.arange(config["tors"]), config["f"], (trial, PATTERN_CODE["matchings"],
                                                                    round(1000 * config["f"]), 0))
    amount = traffic.demand(tr, base.capacity)
    ok = oversub.routable(degraded, routing, tr)
    dead = ~degraded.endpoint[tr.src] | ~degraded.endpoint[tr.dst]
    live = traffic.Traffic(src=tr.src[ok], dst=tr.dst[ok], rate=tr.rate[ok], meta=tr.meta)

    t1 = time.perf_counter()
    lp = oversub.lp(degraded, routing, live, **config.get("lp", {}))
    wall = time.perf_counter() - t1
    ecmp = oversub.ecmp(degraded, routing, live).r
    cuts = pair_min_cuts(degraded, routing, *sample_pairs(config, trial))

    return {
        "fabric": fabric, "model": model, "size": size, "trial": trial, "twin": twin,
        "units": failure.units.tolist(), "failed_nodes": int(np.unique(failure.nodes).size),
        "total_links": total, "lost_links": lost, "expected_links": failure.expected_links,
        "correlated_lost_links": correlated_lost, "lost_fraction": lost / total,
        "isolated_endpoints": int(np.sum(degraded.endpoint & (degraded.link_degree == 0))),
        "demand": {"total": float(amount.sum()), "dead": float(amount[dead].sum() / amount.sum()),
                   "stranded": float(amount[~ok & ~dead].sum() / amount.sum()),
                   "routable": float(amount[ok].sum() / amount.sum()), "routable_pairs": int(ok.sum())},
        "verify_ok": report.ok, "violations": report.violations,
        "unreachable_endpoint_pairs": int(report.stats.get("unreachable_endpoint_pairs", 0)),
        "route_and_verify_s": built,
        "lp": {"r": lp.r, "r_feasible": lp.r_feasible, "status": lp.status, "dual_bound": lp.dual_bound,
               "columns": lp.size["columns"], "wall_s": wall, "peak_rss_mb": lp.timing["peak_rss_mb"]},
        "ecmp_r": ecmp,
        "min_cut": cuts,
    }


_BASES: dict = {}


def base_fabric(config: dict, fabric: str, trial: int) -> Topology:
    """The unfailed fabric of a trial; the fat tree is the same in every trial."""
    key = (fabric, trial if fabric == "rng" else 0)
    if key not in _BASES:
        if fabric == "rng":
            spec = config["rng"]
            topo = shufflebox.generate(spec["n"], spec["d"], trial, rooms=spec["rooms"],
                                       keep_parallel=spec["keep_parallel"])
            topo = dataclasses.replace(topo, capacity=np.full(topo.n, float(spec["server_links"])))
        else:
            spec = config["fat_tree"]
            topo = fattree.topology(spec["ports"], spec["oversub"], spec["pods"], tors_per_pod=spec["tors_per_pod"])
        _BASES[key] = topo
    return _BASES[key]


def route(config: dict, fabric: str, topo: Topology, trial: int):
    if fabric == "rng":
        return build(topo, SpraypointConfig(p=config["rng"]["p"], h=config["rng"]["h"], seed=trial))
    return shortest.build(topo)


def draw(base: Topology, fabric: str, model: str, size: int, rng: np.random.Generator) -> Failure:
    """`size` distinct units of `model`, drawn uniformly, as links and nodes for fail()."""
    none = np.empty(0, dtype=np.int64)
    if model == "none":
        return Failure(units=none, links=none, nodes=none, expected_links=0)
    if fabric == "rng":
        plant = base.meta["plant"]
        ports, nodes = none, none
        if model == "tor":
            units = rng.choice(base.n, size=size, replace=False)
            nodes = units
        elif model == "box":
            units = rng.choice(plant.box_room.size, size=size, replace=False)
            ports = (units[:, None] * plant.ports_per_box + np.arange(plant.ports_per_box)).ravel()
        elif model == "trunk":
            cports = np.arange(plant.cport_peer.size)
            units = rng.choice(np.flatnonzero(plant.cport_peer > cports), size=size, replace=False)
            ports = plant.cport_id(units)  # cutting either end of the cable cuts all 32 fiber pairs
        elif model in ("panel", "room"):
            units = rng.choice(int(plant.box_room.max()) + 1, size=size, replace=False)
            boxes = np.flatnonzero(np.isin(plant.box_room, units))
            ports = (boxes[:, None] * plant.ports_per_box + np.arange(plant.ports_per_box)).ravel()
            if model == "room":
                nodes = np.flatnonzero(np.isin(plant.router_room, units))
        else:
            raise ValueError(f"unknown RNG failure model {model!r}")
        links = shufflebox.lost_links(base, ports=ports) if ports.size else none
        return Failure(units=units, links=links, nodes=nodes, expected_links=_fiber_recount(base, ports, nodes))

    meta = base.meta
    tors, aggs, per_pod, aggs_per_pod = meta["tor"], meta["aggregation"], meta["tors_per_pod"], meta["aggregation_per_pod"]
    if model == "agg":
        units = rng.choice(aggs, size=size, replace=False)
        nodes = tors + units
    elif model == "spine":
        units = rng.choice(meta["spine"], size=size, replace=False)
        nodes = tors + aggs + units
    elif model == "pod":
        units = rng.choice(meta["pods"], size=size, replace=False)
        nodes = np.concatenate([(units[:, None] * per_pod + np.arange(per_pod)).ravel(),
                                tors + (units[:, None] * aggs_per_pod + np.arange(aggs_per_pod)).ravel()])
    else:
        raise ValueError(f"unknown fat-tree failure model {model!r}")
    dead = np.zeros(base.n, dtype=bool)
    dead[nodes] = True
    lower = base.arc_src < base.nbr
    expected = int(base.arc_capacity[lower & (dead[base.arc_src] | dead[base.nbr])].sum())
    return Failure(units=units, links=none, nodes=nodes, expected_links=expected)


def _fiber_recount(base: Topology, ports: np.ndarray, nodes: np.ndarray) -> int:
    """Links lost by definition on a keep_parallel ShuffleBox graph, where every LINK fiber path is one
    link: the paths through a failed port or ending at a failed router."""
    plant, paths = base.meta["plant"], base.meta["paths"]
    failed_port = np.zeros(plant.box_room.size * plant.ports_per_box + 1, dtype=bool)  # last entry: padding
    failed_port[ports] = True
    cut = failed_port[np.where(paths.ports >= 0, paths.ports, -1)].any(axis=1)
    dead = np.zeros(base.n, dtype=bool)
    dead[nodes] = True
    ends = plant.rport_router[paths.fp // plant.lanes]
    return int(np.sum((paths.kind == shufflebox.LINK) & (cut | dead[ends].any(axis=1))))


def sample_pairs(config: dict, trial: int) -> tuple[np.ndarray, np.ndarray]:
    """The trial's min cut sample: ordered pairs of distinct ToRs, uniform, the same for every scenario."""
    rng = np.random.default_rng([trial, _PAIRS])
    n, m = config["tors"], config["min_cut_pairs"]
    t = rng.integers(0, n, size=m)
    s = rng.integers(0, n - 1, size=m)
    s += s >= t
    return s, t


def pair_min_cuts(topo: Topology, routing, s: np.ndarray, t: np.ndarray) -> dict:
    """Link-disjoint paths the routing offers each sampled pair. A pair with a failed end ToR is dead
    and has no value; a live pair that a failure stranded counts 0."""
    alive = topo.endpoint[s] & topo.endpoint[t]
    values = np.full(s.size, -1, dtype=np.int64)
    values[alive] = min_cut(topo, routing, s[alive], t[alive])
    cuts = values[alive]
    return {"pairs": int(s.size), "dead_pairs": int((~alive).sum()), "zero": int(np.sum(cuts == 0)),
            "mean": float(cuts.mean()), "min": int(cuts.min()), "q05": float(np.quantile(cuts, 0.05)),
            "q25": float(np.quantile(cuts, 0.25)), "median": float(np.median(cuts)),
            "histogram": np.bincount(cuts).tolist(), "values": values.tolist()}


def _attach_baseline(records: list[dict]) -> None:
    """Give every record its trial's no-failure r and the per-pair min cut change against it."""
    base = {(r["fabric"], r["trial"]): r for r in records if r["model"] == "none"}
    for rec in records:
        b = base[(rec["fabric"], rec["trial"])]
        rec["r0"] = b["lp"]["r"]
        rec["ecmp_r0"] = b["ecmp_r"]
        rec["delta"] = rec["lp"]["r"] / b["lp"]["r"] - 1
        before, after = np.array(b["min_cut"]["values"]), np.array(rec["min_cut"]["values"])
        live = after >= 0
        ratio = after[live] / before[live]
        rec["min_cut"]["change"] = {"live_pairs": int(live.sum()), "lost_any": float(np.mean(after[live] < before[live])),
                                    "lost_quarter": float(np.mean(ratio <= 0.75)), "mean_ratio": float(ratio.mean()),
                                    "q05_ratio": float(np.quantile(ratio, 0.05)), "min_ratio": float(ratio.min())}
    for rec in records:
        del rec["min_cut"]["values"]


def summarize(records: list[dict], config: dict) -> list[dict]:
    """One row per (fabric, model, size): spreads over trials for the correlated failure and its
    random twin, and the paired penalty (r_model - r_random) / r0."""
    rows = []
    for fabric in MODELS:
        base = [r for r in records if r["fabric"] == fabric and r["model"] == "none"]
        rows.append(_row(fabric, "none", 0, base, None))
        for model, ks in config["models"][fabric].items():
            for k in ks:
                unit = [r for r in records if (r["fabric"], r["model"], r["size"], r["twin"]) == (fabric, model, k, False)]
                twin = [r for r in records if (r["fabric"], r["model"], r["size"], r["twin"]) == (fabric, model, k, True)]
                rows.append(_row(fabric, model, k, unit, twin))
    return rows


def _row(fabric: str, model: str, size: int, unit: list[dict], twin: list[dict] | None) -> dict:
    unit = sorted(unit, key=lambda r: r["trial"])
    row = {"fabric": fabric, "model": model, "size": size, "trials": len(unit),
           "lost_fraction": spread([r["lost_fraction"] for r in unit]), **_side(unit)}
    if twin:
        twin = sorted(twin, key=lambda r: r["trial"])
        row["random"] = _side(twin)
        gaps = [(u["lp"]["r"] - w["lp"]["r"]) / u["r0"] for u, w in zip(unit, twin)]
        row["penalty"] = spread(gaps)
        row["penalty_positive_every_trial"] = bool(min(gaps) > 0)
    return row


def _side(records: list[dict]) -> dict:
    return {"r": spread([r["lp"]["r"] for r in records]), "delta": spread([r["delta"] for r in records]),
            "ecmp_r": spread([r["ecmp_r"] for r in records]),
            "dead": spread([r["demand"]["dead"] for r in records]),
            "stranded": spread([r["demand"]["stranded"] for r in records]),
            "min_cut": {key: spread([r["min_cut"][key] for r in records]) for key in ("mean", "min", "q05", "q25", "median")}
            | {"zero_share": spread([r["min_cut"]["zero"] / (r["min_cut"]["pairs"] - r["min_cut"]["dead_pairs"])
                                     for r in records])}
            | {key: spread([r["min_cut"]["change"][key] for r in records])
               for key in ("lost_any", "lost_quarter", "mean_ratio", "q05_ratio")}
            | {"histogram": _pooled([r["min_cut"]["histogram"] for r in records])}}


def _pooled(histograms) -> list[int]:
    width = max(len(h) for h in histograms)
    return np.sum([np.pad(h, (0, width - len(h))) for h in histograms], axis=0).tolist()


STYLE = {"tor": ("#f47230", "o"), "box": ("#b03a8c", "s"), "trunk": ("#7a5bb5", "^"), "panel": ("#2a8f84", "D"),
         "room": ("#1d4e5f", "X"), "agg": ("#257de0", "o"), "spine": ("#d08a1c", "s"), "pod": ("#2a8f84", "D")}
LABEL = {"tor": "ToR", "box": "ShuffleBox", "trunk": "Trunk (32 links)", "panel": "Panel (room's links)",
         "room": "Room (panel + routers)", "agg": "Aggregation switch", "spine": "Spine switch",
         "pod": "Pod (24 ToRs + 16 aggs)"}
TITLE = {"rng": "RNG: ShuffleBox graph, Spraypoint", "fat_tree": "Fat tree: 24-ToR pods, ECMP shortest path"}
SHORT = {"rng": "RNG", "fat_tree": "Fat tree"}
BAND_10 = (0.08, 0.12)


def plot(table: list[dict], path: Path) -> None:
    """Top: r / r0 against lost link fraction per fabric, each correlated model's mean with its min-max
    range, the random-link twins grey. Bottom: CDF of per-pair min cut over live pairs, pooled over
    trials, before failure and at every model's size in the 10% band with its random twins pooled."""
    fig = Figure(figsize=(9.6, 8.2), layout="constrained")
    axes = fig.subplots(2, 2)
    top = max([1 + r["delta"]["max"] for r in table] + [1 + r["random"]["delta"]["max"] for r in table if "random" in r])
    ticks = [t for t in (1, 1.1, 1.25, 1.5, 2, 3, 4, 6, 8, 12, 16) if t <= 1.05 * top]
    for ax, fabric in zip(axes[0], MODELS):
        rows = [r for r in table if r["fabric"] == fabric and "random" in r]
        twins = sorted(((r["lost_fraction"]["mean"], r["random"]["delta"]) for r in rows), key=lambda t: t[0])
        x = np.array([100 * t[0] for t in twins])
        ax.fill_between(x, [1 + t[1]["min"] for t in twins], [1 + t[1]["max"] for t in twins], color="#9a9a9a",
                        alpha=0.25, lw=0)
        ax.plot(x, [1 + t[1]["mean"] for t in twins], color="#6b6b6b", lw=1.4, marker=".", ms=4,
                label="Random links, same count")
        for model in MODELS[fabric]:
            pts = sorted(((r["lost_fraction"]["mean"], r["delta"]) for r in rows if r["model"] == model), key=lambda t: t[0])
            ys = np.array([1 + d["mean"] for _, d in pts])
            err = np.array([[y - 1 - d["min"] for y, (_, d) in zip(ys, pts)], [1 + d["max"] - y for y, (_, d) in zip(ys, pts)]])
            color, marker = STYLE[model]
            ax.errorbar([100 * f for f, _ in pts], ys, yerr=err, color=color, ls=(0, (3, 1.5)), lw=1, marker=marker,
                        ms=5, capsize=2, label=LABEL[model])
        ax.set_title(f"{TITLE[fabric]}, f=1 matchings", fontsize=10, color="#191919")
        ax.set_xlabel("Switch-to-switch links lost (%)")
        ax.set_xscale("log")
        ax.set_xlim(0.07, 45)
        ax.set_xticks([0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 40], ["0.1", "0.2", "0.5", "1", "2", "5", "10", "20", "40"])
        ax.set_yscale("log", base=2)
        ax.set_ylim(0.9, max(1.5, 1.05 * top))
        ax.set_yticks(ticks, [f"{t:g}" for t in ticks])
        ax.minorticks_off()
        ax.set_ylabel("LP r after / r before (routable pairs)")
        ax.legend(frameon=False, fontsize=7.5, loc="upper left")

    for ax, fabric in zip(axes[1], MODELS):
        rows = [r for r in table if r["fabric"] == fabric]
        none = next(r for r in rows if r["model"] == "none")
        _cdf(ax, none["min_cut"]["histogram"], color="#191919", lw=1.8, label="No failure")
        band = [r for r in rows if "random" in r and BAND_10[0] <= r["lost_fraction"]["mean"] <= BAND_10[1]]
        if band:
            _cdf(ax, _pooled([r["random"]["min_cut"]["histogram"] for r in band]), color="#6b6b6b", lw=1.4,
                 ls=(0, (1, 1)), label="Random links, same counts")
        for r in band:
            color, marker = STYLE[r["model"]]
            _cdf(ax, r["min_cut"]["histogram"], color=color, lw=1.2, ls=(0, (3, 1.5)),
                 label=f"{LABEL[r['model']]} x{r['size']} ({100 * r['lost_fraction']['mean']:.1f}%)")
        ax.set_title(f"{SHORT[fabric]}: per-pair min cut, about 10% of links lost", fontsize=10, color="#191919")
        ax.set_xlabel("Link-disjoint paths the routing offers a ToR pair")
        ax.set_ylabel("Fraction of live ToR pairs (CDF)")
        ax.set_ylim(0, 1.02)
        shown = [none["min_cut"]["histogram"]] + [r["min_cut"]["histogram"] for r in band]
        low = min(int(np.flatnonzero(h)[0]) for h in shown)
        ax.set_xlim(max(0, low - 3), max(len(h) for h in shown))
        ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    for ax in axes.ravel():
        ax.grid(color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u2"}):
        fig.savefig(path, metadata={"Date": None})


def _cdf(ax, histogram, **style) -> None:
    h = np.asarray(histogram, dtype=float)
    ax.step(np.arange(h.size), np.cumsum(h) / h.sum(), where="post", **style)
