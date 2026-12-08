"""P3-U4 figure: completion time over the NIC bound per transport mode, from the newest result of
`source` (an htsim_transport experiment). A separate kind so redrawing never touches the
simulation checkpoints, whose keys cover htsim_transport's code.

Rows are designs, columns the ring all-reduce, the all-to-all and the long-lived permutation (for
which the stretch is 1 / the slowest pair's rate). Bars are seed means with the min-max range; a
black tick on each bar is the max-min fluid on that run's own paths (an x on the ring: the same
with every edge of a channel at one rate), the dashed line per fabric the ECMP even split, and
the grey line at 1 the LP bound (LP r <= 1 everywhere here).
"""

import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab.experiments.figure13 import COLORS, LABELS

matplotlib.use("Agg")
FABRICS = ("rng", "fat_tree")
TITLES = {"ring": "ring all-reduce", "all_to_all": "MoE all-to-all", "permutation": "permutation (1 / slowest rate)"}


def run(config: dict, log) -> dict:
    runs = sorted(Path("results", config["source"]).glob("*/result.json"))
    if not runs:
        raise FileNotFoundError(f"no results/{config['source']}/*/result.json")
    record = json.loads(runs[-1].read_text())
    summary = record["result"]["summary"]
    src = record["config"]
    modes = [m for m in src["modes"] if not src["modes"][m].get("workloads")]  # the H3 modes, every workload
    path = Path(config["figure"])
    _plot(summary, list(src["designs"]), list(src["workloads"]), modes, path)
    log.info("drew %s from %s", path, runs[-1])
    return {"source_run": str(runs[-1].parent), "figure": str(path)}


def _plot(summary: list[dict], designs: list, workloads: list, modes: list, path: Path) -> None:
    row = {(s["design"], s["fabric"], s["workload"], s["mode"]): s for s in summary}
    fig = Figure(figsize=(12, 6.4), layout="constrained")
    axes = fig.subplots(len(designs), len(workloads), sharey=True, squeeze=False)
    x = np.arange(len(modes))
    width = 0.38
    for i, design in enumerate(designs):
        for j, workload in enumerate(workloads):
            ax = axes[i, j]
            for k, fabric in enumerate(FABRICS):
                cells = [row.get((design, fabric, workload, m)) for m in modes]
                t = [c["completion.t_over_nic"] for c in cells]
                mean = np.array([v["mean"] for v in t])
                err = np.array([[v["mean"] - v["min"] for v in t], [v["max"] - v["mean"] for v in t]])
                pos = x + (k - 0.5) * width
                ax.bar(pos, mean, width, color=COLORS[fabric], alpha=0.85, label=LABELS[fabric])
                ax.errorbar(pos, mean, yerr=err, fmt="none", ecolor="#333333", elinewidth=0.8, capsize=2)
                fluid = [c["completion.fluid_over_nic"]["mean"] for c in cells]
                ax.scatter(pos, fluid, marker="_", s=120, color="black", zorder=3,
                           label="max-min on its paths" if k == 0 else None)
                if "completion.fluid_coupled_over_nic" in cells[0]:
                    coupled = [c["completion.fluid_coupled_over_nic"]["mean"] for c in cells]
                    ax.scatter(pos, coupled, marker="x", s=18, color="black", lw=0.8, zorder=3,
                               label="step-coupled max-min (ring)" if k == 0 else None)
                ecmp = np.mean([c["completion.ecmp_over_nic"]["mean"] for c in cells])
                ax.axhline(ecmp, color=COLORS[fabric], ls="--", lw=1, label=f"{LABELS[fabric]} ECMP even split")
            ax.axhline(1.0, color="#888888", lw=1, label="LP bound (= NIC bound)")
            ax.set_yscale("log")
            ax.set_yticks([1, 2, 5, 10, 20, 50, 100], ["1", "2", "5", "10", "20", "50", "100"])
            ax.set_xticks(x, modes, rotation=30, fontsize=8)
            ax.set_title(f"{design}: {TITLES.get(workload, workload)}", fontsize=10)
            ax.tick_params(colors="#666666")
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
        axes[i, 0].set_ylabel("completion time / NIC bound")
    legend = {}  # label -> first handle, over every panel
    for ax in axes.ravel():
        for h, label in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(label, h)
    fig.legend(list(legend.values()), list(legend), frameon=False, fontsize=8, ncols=5, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u4"}):
        fig.savefig(path, metadata={"Date": None})
