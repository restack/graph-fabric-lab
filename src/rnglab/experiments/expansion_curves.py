"""P2-U3: Figures 15, 17 and 18 (appendix A), matched uplinks and links broken as the fabric grows.

Per variant (box wiring, c-port picker), curve (without phases, or a first phase of room 1) and
seed: deploy rooms of ToRs with rnglab.expansion and trace the plant after every event (a rack or
a panel lands). Each step records the matched-uplink fraction (2 * LINK paths / (n * d), parallel
links counted), mean distinct and link degree, Model 7.3 on the current graph, and the links the
event broke: links of the previous graph through the ports it touched (`shufflebox.lost_links`),
the c-ports a panel landing re-patched or the r-ports a rack took.

Model 7.3 on the current graph: n = installed ToRs, d = mean distinct neighbours, scaled by
d / (mean link degree), because every ToR keeps its demand d while only its matched uplinks
carry it. It is in regime while 4 d < n (the (4d/n)^h terms of Model 7.3 stay below 1).
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab.expansion import beta_star, deploy, model_a1, stages
from rnglab.experiments import spread
from rnglab.model import oversubscription
from rnglab.shufflebox import LINK, SELF_LOOP, TOO_LONG, lost_links, trace

TOTAL = 1000  # ToRs in the full datacenter, 10 rooms x 100: t = installed / TOTAL


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    tasks = [(v, curve, seed) for v in config["variants"] for curve in config["curves"] for seed in config["seeds"]]
    pool = ProcessPoolExecutor(config["workers"], mp_context=multiprocessing.get_context("spawn"))
    with pool:
        futures = [pool.submit(walk, config, v, config["curves"][curve], seed) for v, curve, seed in tasks]
        runs = {}
        for (v, curve, seed), future in zip(tasks, futures):
            runs[_name(v), curve, seed] = steps = future.result()
            log.info("%s %s seed %d: %d steps, matched at t=0.1 %.3f, room-2 min %.3f, %.1f s", _name(v), curve,
                     seed, len(steps["n"]), _at(steps, 100), _room_min(steps, 1), steps["seconds"])

    summaries = {}
    for v in config["variants"]:
        for curve, phase in config["curves"].items():
            summaries[f"{_name(v)}/{curve}"] = _summarize(config, v, curve, phase,
                                                          [runs[_name(v), curve, s] for s in config["seeds"]])
    result = {"variants": [_name(v) for v in config["variants"]], "primary": _name(config["variants"][0]),
              "curves": config["curves"], "d": config["d"], "p": config["p"], "h": config["h"],
              "summaries": summaries, "figure18": figure18(config["figure18"]["alphas"])}
    _plot15(result, Path(config["figures"]["figure15"]))
    _plot18(result["figure18"], Path(config["figures"]["figure18"]))
    log.info("figures written to %s", ", ".join(config["figures"].values()))
    return result


def stages_of(config: dict, phase):
    return stages(config["rooms"], config["tors_per_room"], config["d"], first_phase=phase)


def walk(config: dict, variant: dict, phase, seed: int) -> dict:
    """Trace the plant after every event once a ToR has landed; one entry per step."""
    t0 = time.perf_counter()
    d, p, h = config["d"], config["p"], config["h"]
    rows = {key: [] for key in ("event", "n", "matched", "distinct", "link", "min_link", "model", "in_regime",
                                "self_loops", "too_long", "drained", "broken", "made")}
    patches = []
    before = None
    for (kind, info), growth in deploy(stages_of(config, phase), d, seed, **variant):
        n = len(growth.router_stage)
        if n == 0:
            continue
        topo = trace(growth.plant(), keep_parallel=True)
        paths = topo.meta["paths"]
        links = paths.kind == LINK
        if before is None:
            drained = broken = 0
            made = int(links.sum())
        else:
            touched = info.changed_ports if kind == "panel" else info
            touched = touched[touched < before.meta["plant"].box_room.size * before.meta["plant"].ports_per_box]
            drained = int(lost_links(before, ports=touched).size)
            old, new = _link_set(before), _link_set(topo)
            broken, made = len(old - new), len(new - old)
        distinct, link = float(topo.degree.mean()), float(topo.link_degree.mean())
        model = oversubscription(n, distinct, p, h).ratio * d / link if distinct > 0 else None
        for key, value in (("event", kind), ("n", n), ("matched", 2 * int(links.sum()) / (n * d)),
                           ("distinct", distinct), ("link", link), ("min_link", int(topo.link_degree.min())),
                           ("model", model), ("in_regime", bool(4 * distinct < n)),
                           ("self_loops", int(np.sum(paths.kind == SELF_LOOP))),
                           ("too_long", int(np.sum(paths.kind == TOO_LONG))), ("drained", drained),
                           ("broken", broken), ("made", made)):
            rows[key].append(value)
        if kind == "panel":
            patches.append({"stage": info.stage, "room": growth.stages[info.stage].room, "n": n,
                            "changed_cports": int(info.changed_ports.size), "trunks_broken": info.trunks_broken,
                            "trunks_made": info.trunks_made, "shufflebacks_removed": info.shufflebacks_removed,
                            "drained_links": drained, "broken_links": broken, "new_links": made,
                            "links_before": int(np.sum(before.meta["paths"].kind == LINK)),
                            "matched_before": rows["matched"][-2], "matched_after": rows["matched"][-1]})
        before = topo
    rows["patches"] = patches
    rows["seconds"] = time.perf_counter() - t0
    return rows


def _link_set(topo) -> set:
    paths = topo.meta["paths"]
    return set(map(tuple, paths.fp[paths.kind == LINK].tolist()))


def figure18(alphas: list) -> dict:
    """Theorem A.1 against a grid search over the first phase size x on Model A.1 [x, 1]."""
    rows = []
    xs = np.linspace(1e-4, 1, 100001)
    for alpha in alphas:
        dip = 2 * np.sqrt(xs) - xs  # Model A.1's minimum over the second phase (appendix A.3 eq. 2)
        # Degree stays >= alpha from beta on: beta = alpha x if the dip clears alpha, else the
        # second phase recovers past alpha only at the larger root of x/t + t - x = alpha.
        late = ((xs + alpha) + np.sqrt(np.maximum((xs + alpha) ** 2 - 4 * xs, 0))) / 2
        beta = np.where(dip >= alpha, alpha * xs, late)
        best = int(np.argmin(beta))
        rows.append({"alpha": alpha, "beta_star": float(beta_star(alpha)), "first_phase": float(beta_star(alpha) / alpha),
                     "grid_beta": float(beta[best]), "grid_first_phase": float(xs[best])})
    return {"rows": rows}


def _summarize(config: dict, variant: dict, curve: str, phase, runs: list) -> dict:
    n = np.array(runs[0]["n"])
    for r in runs:
        if r["n"] != runs[0]["n"] or r["event"] != runs[0]["event"]:
            raise ValueError("seeds disagree on the event sequence")
    t = n / TOTAL
    matched = np.array([r["matched"] for r in runs])
    stage_list = stages_of(config, phase)
    bounds = list(np.cumsum([s.routers for s in stage_list]) / TOTAL)
    model = model_a1(t, bounds)
    rack = np.array([e == "rack" for e in runs[0]["event"]])
    tors = config["tors_per_room"]
    per_seed = []
    for seed, r, m in zip(config["seeds"], runs, matched):
        room1 = rack & (n >= 20) & (n <= tors)
        room2 = (n > tors) & (n <= 2 * tors)
        late = n > 2 * tors
        dip = int(np.flatnonzero(room2)[np.argmin(m[room2])])
        early = t >= 0.02
        per_seed.append({
            "seed": seed,
            "room1_max_dev_from_linear": float(np.max(np.abs(m[room1] - n[room1] / tors))),
            "room2_min": float(m[room2].min()), "room2_argmin_t": float(t[dip]),
            "rooms3_on_min": float(m[late].min()),
            "max_dev_from_model_a1": float(np.max(np.abs(m[early] - model[early]))),
            "max_dev_from_model_a1_racks": float(np.max(np.abs(m[early & rack] - model[early & rack]))),
            "room1_min_after_quarter": float(m[(t >= 0.025) & (n <= tors)].min()),
            "rack_drained": spread([x for x, e in zip(r["drained"], r["event"]) if e == "rack"]),
            "rack_drained_max": int(max(x for x, e in zip(r["drained"], r["event"]) if e == "rack")),
            "patches": r["patches"],
        })
    stat = lambda key: [r[key] for r in runs]  # noqa: E731
    return {
        "wiring": variant["wiring"], "picker": variant["picker"], "curve": curve, "first_phase": phase,
        "stage_bounds": bounds,
        "steps": {"event": runs[0]["event"], "n": n.tolist(), "t": t.tolist(),
                  "matched_mean": matched.mean(axis=0).tolist(), "matched_min": matched.min(axis=0).tolist(),
                  "matched_max": matched.max(axis=0).tolist(), "model_a1": model.tolist(),
                  "distinct_mean": np.mean(stat("distinct"), axis=0).tolist(),
                  "link_mean": np.mean(stat("link"), axis=0).tolist(),
                  "min_link_min": np.min(stat("min_link"), axis=0).tolist(),
                  "model73": [None if any(x is None for x in col) else float(np.mean(col))
                              for col in zip(*stat("model"))],
                  "model73_in_regime": [all(col) for col in zip(*stat("in_regime"))],
                  "self_loops_mean": np.mean(stat("self_loops"), axis=0).tolist(),
                  "too_long_mean": np.mean(stat("too_long"), axis=0).tolist()},
        "per_seed": per_seed,
        "room1_max_dev_from_linear": spread([s["room1_max_dev_from_linear"] for s in per_seed]),
        "room2_min": spread([s["room2_min"] for s in per_seed]),
        "room2_argmin_t": spread([s["room2_argmin_t"] for s in per_seed]),
        "rooms3_on_min": spread([s["rooms3_on_min"] for s in per_seed]),
        "max_dev_from_model_a1": spread([s["max_dev_from_model_a1"] for s in per_seed]),
        "max_dev_from_model_a1_racks": spread([s["max_dev_from_model_a1_racks"] for s in per_seed]),
        "room1_min_after_quarter": spread([s["room1_min_after_quarter"] for s in per_seed]),
    }


def _name(variant: dict) -> str:
    return f"{variant['wiring']}+{variant['picker']}"


def _at(steps: dict, n: int) -> float:
    return [m for m, k, e in zip(steps["matched"], steps["n"], steps["event"]) if k == n and e == "rack"][-1]


def _room_min(steps: dict, room: int) -> float:
    return min(m for m, k in zip(steps["matched"], steps["n"]) if 100 * room < k <= 100 * (room + 1))


def _style(ax):
    ax.grid(color="#e6e6e6", lw=0.8)
    ax.tick_params(colors="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def _plot15(result: dict, path: Path) -> None:
    fig = Figure(figsize=(10, 3.4), layout="constrained")
    left, right = fig.subplots(1, 2, sharey=True)
    colors = {"without": "#257de0", "with": "#2a9d6f"}
    primary = result["primary"]
    for curve, color in colors.items():
        s = result["summaries"][f"{primary}/{curve}"]["steps"]
        t = np.array(s["t"])
        left.fill_between(t, s["matched_min"], s["matched_max"], color=color, alpha=0.25, lw=0)
        left.plot(t, s["matched_mean"], color=color, lw=1.4, label=f"simulated, {curve} phases")
        left.plot(t, s["model_a1"], color=color, lw=1.0, ls="--", label=f"Model A.1, {curve} phases")
    left.set_title(f"{primary} (primary), mean and seed range", fontsize=9)
    for variant, style in zip(result["variants"], ("-", "--", ":", "-.")):
        s = result["summaries"][f"{variant}/without"]["steps"]
        right.plot(s["t"], s["matched_mean"], color="#191919", lw=1.0, ls=style, label=variant)
    right.set_title("without phases, every variant, seed mean", fontsize=9)
    for ax in (left, right):
        for x in (0.1, 0.2, 0.3, 0.4):
            ax.axvline(x, color="#bbbbbb", lw=0.8, ls="--")
        ax.axhline(0.9, color="#d1495b", lw=0.8, ls=":")
        ax.set_xlim(0, 0.5)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("fraction of ToRs deployed (10 rooms x 100)")
        ax.legend(frameon=False, fontsize=7, loc="lower right")
        _style(ax)
    left.set_ylabel("fraction of matched uplinks")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u3"}):
        fig.savefig(path, metadata={"Date": None})


def _plot18(fig18: dict, path: Path) -> None:
    fig = Figure(figsize=(4.6, 3.2), layout="constrained")
    ax = fig.subplots()
    alphas = np.linspace(0, 1, 401)
    ax.plot(alphas, beta_star(alphas), color="#257de0", lw=1.5, label="Theorem A.1: alpha (1 - sqrt(1 - alpha))^2")
    rows = fig18["rows"]
    ax.plot([r["alpha"] for r in rows], [r["grid_beta"] for r in rows], ls="none", marker="o", ms=4, mfc="none",
            mec="#191919", label="grid search over first phase, Model A.1")
    ax.plot([0.8], [beta_star(0.8)], ls="none", marker="s", ms=7, mfc="none", mec="#d1495b", mew=1.2,
            label="paper: alpha 0.8, beta ~ 25%")
    ax.set_xlabel("alpha (average degree floor / d)")
    ax.set_ylabel("minimum beta")
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    _style(ax)
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p2u3"}):
        fig.savefig(path, metadata={"Date": None})
