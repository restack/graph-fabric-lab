"""U5: Figure 14, RNG switch saving against a 3-tier fat tree, from Model 7.3 and switch counts.

Every bar records the section 7.4 design behind it. For 1:1, the oversubscription Phase 3
RQ3 studies, it also records where the design sits against the model's validity regime and
against the range Figure 11 checked the model on. Closed form, no randomness.
"""

from pathlib import Path

import matplotlib
from matplotlib.figure import Figure

from rnglab.costs import fat_tree, reduction
from rnglab.model import design, oversubscription, regime

OVERSUB = [1, 2, 3, 7, 15]

# Figure 14 (p.12) read at +-0.5 point, phase0/paper-unknowns.md section 5.1: reduction in
# percent for each OVERSUB level, keyed by (ports, servers).
FIGURE14_READINGS = {
    (32, 2048): [20.0, 38.2, 45.4, 39.1, 36.1],
    (32, 4096): [20.0, 33.2, 45.4, 39.1, 36.1],
    (32, 8192): [8.5, 27.2, 41.7, 39.1, 36.1],
    (128, 131_072): [20.0, 37.1, 45.4, 39.1, 36.1],
    (128, 262_144): [20.0, 37.2, 45.4, 39.1, 36.1],
    (128, 524_288): [8.6, 30.4, 40.7, 39.1, 36.1],
}


def run(config: dict, log) -> dict:
    h = config["h"]
    bars = []
    for ports, servers in FIGURE14_READINGS:
        for oversub in OVERSUB:
            fabric = design(servers, ports, oversub, h=h)
            tree = fat_tree(servers, ports, oversub)
            bar = {
                "ports": ports, "servers": servers, "oversub": oversub,
                "n": fabric.n, "d": fabric.d, "h": h, "p_min": fabric.p_min, "p": fabric.p,
                "tor_ratio": fabric.tor_ratio,
                "fat_tree": {"tor": tree.tor, "aggregation": tree.aggregation, "spine": tree.spine,
                             "switches": tree.switches},
                "reduction_pct": 100 * reduction(servers, ports, oversub, h=h),
            }
            bars.append(bar)
            log.info("P=%d s=%d %d:1: d=%d n=%d p in [%d, %d], fat tree %.1f, reduction %.2f%%",
                     ports, servers, oversub, fabric.d, fabric.n, fabric.p_min, fabric.p,
                     tree.switches, bar["reduction_pct"])
    points = [_design_point(b, config) for b in bars if b["oversub"] == 1]
    figure = Path(config["figure"])
    _plot(bars, figure)
    log.info("figure written to %s", figure.resolve())
    return {"bars": bars, "design_points_1to1": points, "figure": str(figure)}


def _design_point(bar: dict, config: dict) -> dict:
    """The 1:1 design at the section 7.4 pick p and at the smallest p that meets the target."""
    n, d, h = bar["n"], bar["d"], bar["h"]
    checked = config["figure11_range"]
    at = {}
    for label in ("p", "p_min"):
        p = bar[label]
        conditions = regime(n, d, p, h, factor=config["regime_factor"])
        at[label] = {
            "p": p,
            "mesh_ratio": oversubscription(n, d, p, h).ratio,
            "regime": conditions,
            "in_regime": all(conditions.values()),
            "pd_over_n": p * d / n,
            "in_figure11_range": all(lo <= v <= hi for v, (lo, hi) in
                                     ((n, checked["n"]), (d, checked["d"]), (p, checked["p"]))),
        }
    return {"ports": bar["ports"], "servers": bar["servers"], "n": n, "d": d, "h": h,
            "mesh_target": 1 / bar["tor_ratio"], "rng_switches": n,
            "fat_tree_switches": bar["fat_tree"]["switches"], "reduction_pct": bar["reduction_pct"],
            "at": at}


# Categorical slots 1-5 of the dataviz reference palette, one per oversubscription level.
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]


def _plot(bars: list[dict], path: Path) -> None:
    fig = Figure(figsize=(10, 3.4), layout="constrained")
    axes = fig.subplots(1, 2, sharey=True)
    width = 0.16
    for ax, ports in zip(axes, (32, 128)):
        sizes = [s for p, s in FIGURE14_READINGS if p == ports]
        for j, oversub in enumerate(OVERSUB):
            xs = [i + (j - 2) * width for i in range(len(sizes))]
            ours = [next(b["reduction_pct"] for b in bars if (b["ports"], b["servers"], b["oversub"])
                         == (ports, s, oversub)) for s in sizes]
            read = [FIGURE14_READINGS[(ports, s)][j] for s in sizes]
            ax.bar(xs, ours, width * 0.88, color=COLORS[j], label=f"{oversub}:1")
            ax.plot(xs, read, ls="none", marker="_", ms=11, mew=1.6, color="#191919",
                    label="paper bar, read" if j == 0 else None)
        ax.set_xticks(range(len(sizes)), [f"{s:,}" for s in sizes])
        ax.set_xlabel(f"servers, {ports}-port switches")
        ax.grid(axis="y", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("switch reduction vs fat tree (%)")
    axes[1].legend(frameon=False, fontsize=8, ncols=3, loc="upper right", bbox_to_anchor=(1, 1.02))
    axes[0].set_ylim(0, 55)
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "u5"}):
        fig.savefig(path, metadata={"Date": None})
