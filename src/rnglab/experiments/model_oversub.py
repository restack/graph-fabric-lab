"""U5: Model 7.3 along Figure 11's four one-at-a-time sweeps, and the plot against the paper's
model-curve readings. Closed form, no randomness."""

from pathlib import Path

import matplotlib
from matplotlib.figure import Figure

from rnglab.model import oversubscription, oversubscription_h2_approx

# Figure 11 model curves (p.11) read at +-0.03, phase0/paper-unknowns.md section 10.
# The n panel's curve is footnote 7's approximation, not Model 7.3 (crosscheck E8).
FIGURE11_MODEL_READINGS = {
    "n": {500: 3.16, 750: 3.26, 1000: 3.32, 1500: 3.43, 2000: 3.50, 3000: 3.60, 4000: 3.66},
    "d": {20: 4.03, 24: 3.78, 32: 3.53, 48: 3.37, 64: 3.27, 80: 3.19, 96: 3.12},
    "p": {1: 3.50, 2: 3.36, 4: 3.27, 8: 3.18, 16: 2.93, 32: 2.93},
    "h": {1: 3.92, 2: 3.27, 4: 3.21, 8: 3.20, 16: 3.20},
}


def run(config: dict, log) -> dict:
    default = config["default"]
    point = oversubscription(**default)
    log.info("default %s: ratio %.4f, mu %s", default, point.ratio,
             [round(m, 4) for m in (point.mu2, point.mu3, point.mu4, point.mu5)])
    panels = {}
    for name, xs in config["panels"].items():
        rows = []
        for x in xs:
            args = {**default, name: x}
            terms = oversubscription(**args)
            approx = oversubscription_h2_approx(args["n"], args["d"], args["p"]) if args["h"] == 2 else None
            rows.append({"x": x, "ratio": terms.ratio, "mu2": terms.mu2, "mu3": terms.mu3,
                         "mu4": terms.mu4, "mu5": terms.mu5, "footnote7": approx})
        panels[name] = rows
        log.info("panel %s: %s", name, [(r["x"], round(r["ratio"], 3)) for r in rows])
    figure = Path(config["figure"])
    _plot(panels, figure)
    log.info("figure written to %s", figure.resolve())
    return {"default": {**default, "ratio": point.ratio, "mu2": point.mu2, "mu3": point.mu3,
                        "mu4": point.mu4, "mu5": point.mu5},
            "panels": panels, "figure": str(figure)}


def _plot(panels: dict, path: Path) -> None:
    fig = Figure(figsize=(10, 2.9), layout="constrained")
    axes = fig.subplots(1, 4, sharey=True)
    for ax, (name, rows) in zip(axes, panels.items()):
        ax.plot([r["x"] for r in rows], [r["ratio"] for r in rows], color="#257de0", lw=2,
                marker="o", ms=3, label="Model 7.3 (this code)")
        if name == "n":
            ax.plot([r["x"] for r in rows], [r["footnote7"] for r in rows], color="#666666", lw=1.2,
                    ls="--", label="footnote 7: log_d(n/p) + 2")
        readings = FIGURE11_MODEL_READINGS[name]
        ax.plot(list(readings), list(readings.values()), ls="none", marker="o", ms=8, mfc="none",
                mec="#191919", mew=1.2, label="paper model curve, read")
        if name in ("p", "h"):
            ax.set_xscale("log", base=2)
            ax.set_xticks([r["x"] for r in rows], [str(r["x"]) for r in rows])
        ax.set_xlabel(name)
        ax.grid(color="#e6e6e6", lw=0.8)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("mesh oversubscription")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "u5"}):
        fig.savefig(path, metadata={"Date": None})
