"""P2-U3: Figure 16 (appendix A.1, p.16), oversubscription as the fabric grows, and r while a panel
landing re-patches c-ports.

The growth is rnglab.expansion with the primary variant. A state is the plant
- ("rack", n): right after ToR n lands, at the steps `steps` lists (Figure 16's x grid);
- ("before", s), ("after", s): just before and just after stage s's panel lands and its c-ports
  are re-patched, before any ToR of stage s lands;
- ("during", s, B): the "before" graph with the links through one random B-th of the re-patched
  c-ports drained (`shufflebox.lost_links` then `failures.fail`). B = 1 drains every impacted link
  at once, the worst case of p.15's "we drain impacted links".
Each LP task rebuilds its state from the seed, traces it with parallel links kept, sets every
ToR's demand to d (servers do not shrink with unmatched uplinks), builds Spraypoint tables
(p, h, hash seed = growth seed), verifies them and solves the U4 LP (interpretation B) for
derangement (seed, k) among the installed ToRs. Pairs the routing cannot deliver (a ToR with no
link early in room 1) are dropped and reported as lost demand. A state reports the worst r over
matrices per seed, then mean, min and max over seeds.
"""

import json
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import oversub, traffic
from rnglab.expansion import deploy
from rnglab.experiments import spread
from rnglab.experiments.expansion_curves import TOTAL, stages_of, walk
from rnglab.experiments.oversub import _lp
from rnglab.failures import fail
from rnglab.shufflebox import lost_links, trace
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

# Figure 16 read from the PDF at 800 dpi, 8 px either side of each x to miss gridlines; the kinks
# of the With-phases curve at 0.0125-0.0375 read on the exact column (phase2/notes/u3.md). After
# t = 0.1 the W/o-phases line is hidden under the With-phases line, so both take its reading.
_LATER = {0.1: 3.02, 0.1125: 3.22, 0.125: 3.37, 0.1375: 3.46, 0.15: 3.47, 0.1625: 3.47, 0.175: 3.42,
          0.1875: 3.35, 0.2: 3.27, 0.2125: 3.31, 0.225: 3.37, 0.2375: 3.41, 0.25: 3.47, 0.2625: 3.45,
          0.275: 3.42, 0.2875: 3.40, 0.3: 3.38, 0.3125: 3.41, 0.325: 3.45, 0.3375: 3.48, 0.35: 3.51,
          0.3625: 3.49, 0.375: 3.49, 0.3875: 3.49, 0.4: 3.47, 0.4125: 3.49, 0.425: 3.51, 0.4375: 3.53,
          0.45: 3.56}
FIGURE16_READINGS = {
    "without": {0.025: 12.58, 0.0375: 8.16, 0.05: 6.05, 0.0625: 4.78, 0.075: 3.97, 0.0875: 3.55, **_LATER},
    "with": {0.0125: 5.66, 0.025: 2.61, 0.0375: 5.65, 0.05: 3.98, 0.0625: 3.70, 0.075: 3.46, 0.0875: 3.24,
             **_LATER},
}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    states = {curve: _states(config, phase) for curve, phase in config["curves"].items()}
    tasks = [(curve, state, seed, k) for curve in states for state in states[curve]
             for seed in config["seeds"] for k in range(config["matrices"])]
    tasks.sort(key=lambda task: -_size(config, task[0], task[1]))
    log.info("%d states, %d LPs, %d workers, lp %s", sum(map(len, states.values())), len(tasks), config["workers"],
             config["lp"])

    pool = ProcessPoolExecutor(config["workers"], mp_context=multiprocessing.get_context("spawn"))
    solved = {}
    with pool:
        walks = {(curve, seed): pool.submit(walk, config, config["variant"], phase, seed)
                 for curve, phase in config["curves"].items() for seed in config["seeds"]}
        futures = {pool.submit(solve, config, *task): task for task in tasks}
        for future in as_completed(futures):
            curve, state, seed, k = futures[future]
            solved[curve, state, seed, k] = record = future.result()
            # One JSON line per LP, so a run that dies later still leaves its numbers in run.log.
            log.info("LP %s", json.dumps({"curve": curve, "state": list(state), "seed": seed, "matrix": k,
                                          "n": record["n"], "r": record["lp"]["r"],
                                          "status": record["lp"]["status"], "lost": record["lost_demand"],
                                          "wall_s": round(record["lp"]["timing"]["wall_s"], 1),
                                          "peak_rss_mb": round(record["lp"]["timing"]["peak_rss_mb"]),
                                          "columns": record["lp"]["size"]["columns"],
                                          "verify_ok": record["verify_ok"]}))
        walked = {key: future.result() for key, future in walks.items()}

    curves = {}
    for curve, phase in config["curves"].items():
        rows = [_summarize(config, curve, state, solved) for state in states[curve]]
        curves[curve] = {"first_phase": phase, "states": rows, "model73": _model_line(config, curve, walked),
                         "patches": _patch_table(config, curve, rows, walked)}
    result = {"variant": config["variant"], "d": config["d"], "p": config["p"], "h": config["h"],
              "matrices": config["matrices"], "lp_options": config["lp"], "readings": FIGURE16_READINGS,
              "curves": curves}
    _plot16(result, Path(config["figure"]))
    log.info("figure written to %s", config["figure"])
    return result


def _states(config: dict, phase) -> list[tuple]:
    stage_list = stages_of(config, phase)
    ends = np.cumsum([s.routers for s in stage_list])
    racks = sorted({int(x * TOTAL + 0.5) for x in config["steps"]} | {int(e) for e in ends})
    out = [("rack", n) for n in racks]
    for s in range(1, len(stage_list)):
        out += [("after", s)] + [("during", s, b) for b in config["batches"]]
    return out


def _size(config: dict, curve: str, state: tuple) -> int:
    if state[0] == "rack":
        return state[1]
    return int(np.cumsum([s.routers for s in stages_of(config, config["curves"][curve])])[state[1] - 1])


def plant_at(config: dict, phase, seed: int, state: tuple):
    """(plant, re-patched c-port ids of the old boxes or None) for a state."""
    before = None
    for (kind, info), growth in deploy(stages_of(config, phase), config["d"], seed, **config["variant"]):
        n = len(growth.router_stage)
        if state[0] == "rack" and kind == "rack" and n == state[1]:
            return growth.plant(), None
        if state[0] != "rack" and kind == "panel" and info.stage == state[1]:
            if state[0] == "after":
                return growth.plant(), None
            old = before.box_room.size * before.ports_per_box
            return before, info.changed_ports[info.changed_ports < old]
        if kind == "rack":
            before = growth.plant() if _next_is_panel(growth) else None
    raise ValueError(f"state {state} never happens")


def _next_is_panel(growth) -> bool:
    return len(growth.router_stage) == np.cumsum([s.routers for s in growth.stages])[growth.landed[-1]]


def solve(config: dict, curve: str, state: tuple, seed: int, k: int) -> dict:
    t0 = time.perf_counter()
    d = config["d"]
    plant, changed = plant_at(config, config["curves"][curve], seed, state)
    topo = trace(plant, keep_parallel=True)
    drained = 0
    if state[0] == "during":
        batch = np.random.default_rng([seed, state[1], state[2]]).permutation(changed)
        batch = batch[: -(-batch.size // state[2])]
        links = lost_links(topo, ports=batch)
        drained = int(links.size)
        topo = fail(topo, links=links)
    topo = replace(topo, capacity=np.full(topo.n, float(d)))
    routing = build(topo, SpraypointConfig(p=config["p"], h=config["h"], seed=seed))
    report = verify(topo, routing)
    tr = traffic.permutation(np.arange(topo.n), (seed, k))
    ok = oversub.routable(topo, routing, tr)
    lost = float(1 - ok.mean())
    tr = traffic.Traffic(src=tr.src[ok], dst=tr.dst[ok], rate=tr.rate[ok], meta=tr.meta)
    setup_s = time.perf_counter() - t0
    small = topo.n <= config["lp"]["ipm_up_to_n"]
    options = config["lp"]["ipm" if small else "pdlp"]
    return {"n": topo.n, "drained_links": drained, "links": int(topo.arc_capacity.sum() // 2),
            "min_link": int(topo.link_degree.min()), "distinct": float(topo.degree.mean()),
            "verify_ok": report.ok, "lost_demand": lost, "setup_s": setup_s, "lp": _lp(topo, routing, tr, options)}


def _summarize(config: dict, curve: str, state: tuple, solved: dict) -> dict:
    per_seed = []
    for seed in config["seeds"]:
        runs = [solved[curve, state, seed, k] for k in range(config["matrices"])]
        rs = [m["lp"]["r"] for m in runs]
        per_seed.append({"seed": seed, "worst": max(rs), "min": min(rs), "r": rs,
                         "lost_demand": max(m["lost_demand"] for m in runs), "min_link": runs[0]["min_link"],
                         "drained_links": runs[0]["drained_links"], "links": runs[0]["links"],
                         "distinct": runs[0]["distinct"], "verify_ok": all(m["verify_ok"] for m in runs)})
    every = [solved[curve, state, seed, k]["lp"] for seed in config["seeds"] for k in range(config["matrices"])]
    n = solved[curve, state, config["seeds"][0], 0]["n"]
    return {"state": list(state), "n": n, "t": n / TOTAL,
            "lp_worst": spread([s["worst"] for s in per_seed]), "lp_min": spread([s["min"] for s in per_seed]),
            "lp_status": sorted({m["status"] for m in every}),
            "lp_wall_s": spread([m["timing"]["wall_s"] for m in every]),
            "lp_peak_rss_mb": spread([m["timing"]["peak_rss_mb"] for m in every]),
            "lp_columns": every[0]["size"]["columns"],
            "lost_demand_max": max(s["lost_demand"] for s in per_seed),
            "min_link": spread([s["min_link"] for s in per_seed]),
            "drained_links": spread([s["drained_links"] for s in per_seed]),
            "links": spread([s["links"] for s in per_seed]),
            "verify_ok_all": all(s["verify_ok"] for s in per_seed), "per_seed": per_seed}


def _model_line(config: dict, curve: str, walked: dict) -> dict:
    runs = [walked[curve, seed] for seed in config["seeds"]]
    model = [None if any(x is None for x in col) else float(np.mean(col)) for col in zip(*(r["model"] for r in runs))]
    return {"t": [n / TOTAL for n in runs[0]["n"]], "event": runs[0]["event"], "model73": model,
            "in_regime": [all(col) for col in zip(*(r["in_regime"] for r in runs))]}


def _patch_table(config: dict, curve: str, rows: list, walked: dict) -> list:
    by_state = {tuple(r["state"]): r for r in rows}
    ends = np.cumsum([s.routers for s in stages_of(config, config["curves"][curve])])
    table = []
    for s in range(1, len(ends)):
        patches = [p for seed in config["seeds"] for p in walked[curve, seed]["patches"] if p["stage"] == s]
        entry = {"stage": s, "room": patches[0]["room"], "n": int(ends[s - 1]),
                 "changed_cports": spread([p["changed_cports"] for p in patches]),
                 "trunks_broken": spread([p["trunks_broken"] for p in patches]),
                 "trunks_made": spread([p["trunks_made"] for p in patches]),
                 "shufflebacks_removed": spread([p["shufflebacks_removed"] for p in patches]),
                 "links_before": spread([p["links_before"] for p in patches]),
                 "drained_links": spread([p["drained_links"] for p in patches]),
                 "broken_links": spread([p["broken_links"] for p in patches]),
                 "new_links": spread([p["new_links"] for p in patches]),
                 "matched_before": spread([p["matched_before"] for p in patches]),
                 "matched_after": spread([p["matched_after"] for p in patches]),
                 "r_before": by_state[("rack", int(ends[s - 1]))]["lp_worst"],
                 "r_after": by_state[("after", s)]["lp_worst"]}
        for b in config["batches"]:
            during = by_state[("during", s, b)]
            entry[f"r_during_{b}"] = during["lp_worst"]
            entry[f"drained_in_batch_{b}"] = during["drained_links"]
            entry[f"lost_demand_during_{b}"] = during["lost_demand_max"]
        table.append(entry)
    return table


def replot(result_json: str) -> None:
    """Redraw the figure from a finished run's result.json."""
    record = json.loads(Path(result_json).read_text())
    _plot16(record["result"], Path(record["config"]["figure"]))


def _plot16(result: dict, path: Path) -> None:
    """Top row: the paper's axes. Bottom row: the same data from t = 0.08 on, r 2.8-4.2."""
    fig = Figure(figsize=(10, 6.2), layout="constrained")
    axes = fig.subplots(2, 2, sharey="row")
    colors = {"without": "#257de0", "with": "#2a9d6f"}
    for column, (curve, color) in enumerate(colors.items()):
        data = result["curves"][curve]
        rows = [r for r in data["states"] if r["state"][0] == "rack"]
        t = np.array([r["t"] for r in rows])
        model = data["model73"]
        model_r = [np.nan if r is None or not ok else r for r, ok in zip(model["model73"], model["in_regime"])]
        readings = result["readings"][curve]  # float keys in memory, strings once read back from JSON
        for row, (xlim, ylim) in enumerate((((0, 0.5), (0, 17.5)), ((0.08, 0.5), (2.8, 4.2)))):
            ax = axes[row, column]
            ax.fill_between(t, [r["lp_worst"]["min"] for r in rows], [r["lp_worst"]["max"] for r in rows],
                            color=color, alpha=0.25, lw=0)
            ax.plot(t, [r["lp_worst"]["mean"] for r in rows], color=color, lw=1.5, marker="o", ms=2.5,
                    label="LP, worst of 3 derangements, seed mean and range")
            ax.plot(model["t"], model_r, color="#191919", lw=1.0, ls="--",
                    label="Model 7.3 on current graph (4d < n only)")
            ax.plot([float(x) for x in readings], list(readings.values()), ls="none", marker="s", ms=5, mfc="none",
                    mec="#d1495b", mew=1.0, label="paper Figure 16, read")
            for x in (0.1, 0.2, 0.3, 0.4):
                ax.axvline(x, color="#bbbbbb", lw=0.8, ls="--")
            ax.set_xlim(*xlim)
            ax.set_ylim(*ylim)
            ax.grid(color="#e6e6e6", lw=0.8)
            ax.tick_params(colors="#666666")
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
        axes[0, column].set_title(f"{curve} phases", fontsize=9)
        axes[0, column].legend(frameon=False, fontsize=7, loc="upper right")
        axes[1, column].set_xlabel("fraction of ToRs deployed (10 rooms x 100)")
    for row in range(2):
        axes[row, 0].set_ylabel("oversubscription r (ToR demand d)")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u3"}):
        fig.savefig(path, metadata={"Date": None})
