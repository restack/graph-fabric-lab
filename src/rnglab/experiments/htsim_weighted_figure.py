"""P3-U5 figure: completion time over the NIC bound per mode on the RNG and the rail fat tree, from the
newest result of `source` (an htsim_weighted experiment). A separate kind so redrawing never touches
the simulation checkpoints.

Columns are the ring all-reduce, the MoE all-to-all and the long-lived permutation (1 / the slowest
pair's rate). Bars are seed means with the min-max range, RNG modes first, then the tree's. On each
bar a black tick is the max-min fluid on that run's own paths and a hollow diamond the fluid r of
the split the mode applies (LP split for oracle, the all-to-all LP split for agnostic, the even
split otherwise); the dashed line is the RNG's ECMP even split and the grey line at 1 the LP bound.

With `baseline` (another htsim_weighted experiment on the same tree, P3-U6 against P3-U5), the tree
bars come from the baseline's newest result and a hollow circle on each RNG bar marks the
baseline's seed mean for that mode; both RNGs are labelled with their Spraypoint p.

With `include` ({experiment, modes}; P3-U9 Part A against P3-U5), that experiment's runs of those
modes and its tree runs become bars ahead of the source's own; `modes` limits the source's bars.

With `variants` (P3-U9 Part B), the figure is instead one panel per workload of T/t_nic per variant
for each (fabric, mode) of the source at seed `seed`, beside a base column: `variants.base` names
{experiment: mode list} whose newest results give the base runs at that seed.
"""

import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab.experiments.figure13 import COLORS, LABELS

matplotlib.use("Agg")
TITLES = {"ring": "ring all-reduce", "all_to_all": "MoE all-to-all", "permutation": "permutation (1 / slowest rate)"}
SHADE = {"oracle": 1.0, "agnostic": 0.55, "single-16": 0.35, "oblivious": 0.85, "reps": 0.7, "hose": 0.45,
         "shortest": 0.25}


def run(config: dict, log) -> dict:
    run_dir, record = _newest(config["source"])
    src = record["config"]
    path = Path(config["figure"])
    out = {"source_run": str(run_dir), "figure": str(path)}
    if "variants" in config:
        out["base_runs"] = _plot_variants(config, record, path)
        log.info("drew %s from %s", path, out)
        return out
    summary, modes, base = record["result"]["summary"], src["modes"], None
    if "modes" in config:
        modes = {m: modes[m] for m in config["modes"]}
        summary = [s for s in summary if s["mode"] in modes]
    if "include" in config:
        inc_dir, inc = _newest(config["include"]["experiment"])
        keep = config["include"]["modes"]
        summary = [s for s in inc["result"]["summary"] if s["mode"] in keep] + summary
        modes = {m: inc["config"]["modes"][m] for m in keep} | modes
        out["include_run"] = str(inc_dir)
    if "baseline" in config:
        base_dir, base_record = _newest(config["baseline"])
        base_rows = base_record["result"]["summary"]
        summary = summary + [s for s in base_rows if s["fabric"] == "fat_tree"]
        modes = {m: spec | {"fabrics": base_record["config"]["modes"][m].get("fabrics", ["rng", "fat_tree"])}
                 for m, spec in modes.items()}
        base = ({(s["workload"], s["mode"]): s for s in base_rows if s["fabric"] == "rng"},
                f"RNG p = {base_record['config']['design']['p']}", f"RNG p = {src['design']['p']}")
        out["baseline_run"] = str(base_dir)
    _plot(summary, list(src["workloads"]), modes, path, base)
    log.info("drew %s from %s", path, out)
    return out


def _newest(experiment: str) -> tuple[Path, dict]:
    runs = sorted(Path("results", experiment).glob("*/result.json"))
    if not runs:
        raise FileNotFoundError(f"no results/{experiment}/*/result.json")
    return runs[-1].parent, json.loads(runs[-1].read_text())


def _plot_variants(config: dict, record: dict, path: Path) -> dict:
    """T/t_nic at one seed per variant, base first, one line per (fabric, mode)."""
    seed, spec = config["seed"], config["variants"]
    runs, base_runs = {}, {}
    for experiment, modes in spec["base"].items():
        run_dir, rec = _newest(experiment)
        base_runs[experiment] = str(run_dir)
        for r in rec["result"]["records"]:
            if r["seed"] == seed and r["mode"] in modes and r.get("variant", "base") == "base":
                runs.setdefault(("base", r["fabric"], r["workload"], r["mode"]), r)
    for r in record["result"]["records"]:
        if r["seed"] == seed:
            runs[r["variant"], r["fabric"], r["workload"], r["mode"]] = r
    columns = ["base"] + list(record["config"]["variants"])
    lines = list(dict.fromkeys((f, m) for (v, f, w, m) in runs if v != "base"))
    workloads = list(record["config"]["workloads"])
    fig = Figure(figsize=(12, 4.2), layout="constrained")
    axes = fig.subplots(1, len(workloads), sharey=True, squeeze=False)[0]
    markers = dict(zip([m for f, m in lines if f == "rng"], "osD^v"))
    top = max(r["completion"]["t_over_nic"] for r in runs.values())
    ticks = [t for t in (1, 1.5, 2, 3, 5, 10, 20, 50) if t <= 1.2 * top]
    for ax, workload in zip(axes, workloads):
        x = np.arange(len(columns))
        for fabric, mode in lines:
            y = [runs[v, fabric, workload, mode]["completion"]["t_over_nic"] if (v, fabric, workload, mode) in runs
                 else np.nan for v in columns]
            ax.plot(x, y, color=COLORS[fabric], alpha=SHADE.get(mode, 0.8), lw=1.2,
                    marker=markers.get(mode, "s") if fabric == "rng" else "x", ms=5,
                    label=f"{LABELS[fabric]} {mode}")
        ax.axhline(1.0, color="#888888", lw=1, label="LP bound (= NIC bound)")
        ax.set_yscale("log")
        ax.set_yticks(ticks, [f"{t:g}" for t in ticks])
        ax.set_xticks(x, [spec.get("labels", {}).get(v, v) for v in columns], rotation=35, fontsize=8)
        ax.set_title(TITLES.get(workload, workload), fontsize=10)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel(f"completion time / NIC bound, seed {seed}")
    _save(fig, axes, path)
    return base_runs


def _save(fig, axes, path: Path) -> None:
    legend = {}
    for ax in axes:
        for h, label in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(label, h)
    fig.legend(list(legend.values()), list(legend), frameon=False, fontsize=8, ncols=6, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u5"}):
        fig.savefig(path, metadata={"Date": None})


def _plot(summary: list[dict], workloads: list, modes: dict, path: Path, base=None) -> None:
    row = {(s["fabric"], s["workload"], s["mode"]): s for s in summary}
    bars = [("rng", m) for m in modes] + [("fat_tree", m) for m in modes
                                           if "fat_tree" in modes[m].get("fabrics", ["rng", "fat_tree"])]
    fig = Figure(figsize=(12, 4.2), layout="constrained")
    axes = fig.subplots(1, len(workloads), sharey=True, squeeze=False)[0]
    x = np.arange(len(bars))
    for ax, workload in zip(axes, workloads):
        for i, (fabric, mode) in enumerate(bars):
            c = row[fabric, workload, mode]
            t = c["completion.t_over_nic"]
            ax.bar(x[i], t["mean"], 0.7, color=COLORS[fabric], alpha=SHADE.get(mode, 0.8),
                   label=(base[2] if base and fabric == "rng" else LABELS[fabric]) if mode == "oblivious" else None)
            ax.errorbar(x[i], t["mean"], yerr=[[t["mean"] - t["min"]], [t["max"] - t["mean"]]], fmt="none",
                        ecolor="#333333", elinewidth=0.8, capsize=2)
            ax.scatter(x[i], c["completion.fluid_over_nic"]["mean"], marker="_", s=160, color="black", zorder=3,
                       label="max-min on its paths" if i == 0 else None)
            ax.scatter(x[i], c["completion.split_over_nic"]["mean"], marker="D", s=22, facecolor="none",
                       edgecolor="black", lw=0.8, zorder=3, label="fluid r of its split" if i == 0 else None)
            if base and fabric == "rng" and (workload, mode) in base[0]:
                ax.scatter(x[i], base[0][workload, mode]["completion.t_over_nic"]["mean"], marker="o", s=30,
                           facecolor="none", edgecolor=COLORS["rng"], lw=1.2, zorder=4, label=base[1])
        ecmp = row["rng", workload, "oblivious"]["completion.ecmp_over_nic"]["mean"]
        ax.axhline(ecmp, color=COLORS["rng"], ls="--", lw=1, label=f"{LABELS['rng']} ECMP even split")
        ax.axhline(1.0, color="#888888", lw=1, label="LP bound (= NIC bound)")
        ax.set_yscale("log")
        ax.set_yticks([1, 1.5, 2, 3, 5, 10, 20, 50], ["1", "1.5", "2", "3", "5", "10", "20", "50"])
        ax.set_xticks(x, [f"{m}" if f == "rng" else f"tree {m}" for f, m in bars], rotation=35, fontsize=8)
        ax.set_title(TITLES.get(workload, workload), fontsize=10)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("completion time / NIC bound")
    _save(fig, axes, path)
