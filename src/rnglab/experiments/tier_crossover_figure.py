"""P3-U8 figure: switches per P GPUs against GPU count, from the newest `source` (tier_crossover) result,
the checks of the newest result of each `more_checks` experiment, and P3-U1's LP-found designs (`p3u1`,
a nonblocking_search result). A separate kind so redrawing never
reruns the LPs.

One panel per port count, log x. Lines are closed forms and the model: the per-rail Clos and the
all-rail tree (steps at their tier boundaries, 3, 5, 7 x G/P), the RNG bound 3G/(P + 1), and the
Model 7.3 RNG all-rail and per-rail, dotted where the model's d << n fails. Markers are LP-verified
1:1 designs: P3-U1's rail-placement answers (circles) and this unit's checks (diamonds). A design
with E endpoints and n ToRs is an all-rail RNG at G = E (n switches) and, when n is a multiple of 8
or the check is per-rail, a per-rail RNG at G = 8E (8n switches). Vertical lines mark where a rail
passes P^2/2 NICs (per-rail Clos to 3 tiers) and where all G NICs pass P^2/2 and P^3/4.
"""

import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab.experiments.tier_crossover import RAILS

matplotlib.use("Agg")
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
COLORS = {"all_rail": "#257de0", "per_rail": "#f47230"}
LABELS = {"all_rail": "all-rail RNG", "per_rail": "per-rail RNG"}


def run(config: dict, log) -> dict:
    run_dir, record = _newest(config["source"])
    u1_dir, u1 = _newest(config["p3u1"])
    extra = [_newest(name) for name in config.get("more_checks", [])]
    checks = record["result"]["checks"] + [c for _, r in extra for c in r["result"]["checks"]]
    points = lp_points(checks, u1["result"]["cases"])
    path = Path(config["figure"])
    _plot(record["result"]["curve"], points, record["config"]["ports"], path)
    log.info("drew %s from %s and %s, %d LP points", path, run_dir, u1_dir, len(points))
    return {"source_run": str(run_dir), "p3u1_run": str(u1_dir), "more_runs": [str(d) for d, _ in extra],
            "figure": str(path), "lp_points": points}


def lp_points(checks: list[dict], u1_cases: list[dict]) -> list[dict]:
    """Every LP-verified design as (rng, ports, gpus, switches, source)."""
    out = []
    for c in u1_cases:
        case = c["case"]
        if case["placement"] != "rail" or tuple(case["hs"]) != (2, 4) or not c.get("found"):
            continue
        n, e, p = c["found"]["n"], case["endpoints"], case["ports"]
        out += [{"rng": "all_rail", "ports": p, "gpus": e, "switches": n, "source": "P3-U1"},
                {"rng": "per_rail", "ports": p, "gpus": RAILS * e, "switches": RAILS * n, "source": "P3-U1"}]
    for c in checks:
        if not c["found"]:
            continue
        n, e, p = c["found"]["n"], c["endpoints"], c["ports"]
        out.append({"rng": "per_rail", "ports": p, "gpus": RAILS * e, "switches": RAILS * n, "source": "P3-U8"})
        if c["rng"] == "all_rail":
            out.append({"rng": "all_rail", "ports": p, "gpus": e, "switches": n, "source": "P3-U8"})
    return out


def _newest(experiment: str) -> tuple[Path, dict]:
    runs = sorted(Path("results", experiment).glob("*/result.json"))
    if not runs:
        raise FileNotFoundError(f"no results/{experiment}/*/result.json")
    return runs[-1].parent, json.loads(runs[-1].read_text())


def _plot(curve: list[dict], points: list[dict], ports: list[int], path: Path) -> None:
    fig = Figure(figsize=(9, 4.2), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, len(ports), sharey=True))
    for ax, p in zip(axes, ports):
        rows = sorted((r for r in curve if r["ports"] == p), key=lambda r: r["gpus"])
        g = np.array([r["gpus"] for r in rows], dtype=float)
        per = lambda key: np.array([r[key]["switches"] for r in rows]) * p / g  # noqa: E731
        ax.step(g, per("per_rail_clos"), where="pre", color=INK, lw=1.8, label="per-rail Clos")
        ax.step(g, per("all_rail_tree"), where="pre", color=MUTED, lw=1.2, ls="--", label="all-rail tree")
        ax.plot(g, per("rng_bound"), color=MUTED, lw=1, ls=":", label="RNG bound 3G/(P+1)")
        for rng in ("all_rail", "per_rail"):
            y = per(f"{rng}_rng")
            model = [r[f"{rng}_rng"].get("per_rail", r[f"{rng}_rng"]) for r in rows]
            valid = np.array([m["regime_d_much_less_than_n"] for m in model])
            ax.plot(g, np.where(valid, y, np.nan), color=COLORS[rng], lw=1.6, label=f"{LABELS[rng]}, Model 7.3")
            ax.plot(g, y, color=COLORS[rng], lw=1, ls=":")
            for source, marker in (("P3-U1", "o"), ("P3-U8", "D")):
                pts = [q for q in points if q["ports"] == p and q["rng"] == rng and q["source"] == source]
                ax.plot([q["gpus"] for q in pts], [q["switches"] * p / q["gpus"] for q in pts], ls="none",
                        marker=marker, ms=6, mfc=COLORS[rng], mec="white", mew=0.8,
                        label=f"{LABELS[rng]}, LP 1:1 ({source})")
        for x, text in ((RAILS * p * p / 2, "rail > P²/2 NICs"), (p * p / 2, "G > P²/2"), (p**3 / 4, "G > P³/4")):
            if g[0] < x < g[-1]:
                ax.axvline(x, color=GRID if text != "rail > P²/2 NICs" else MUTED, lw=1, zorder=0)
                ax.text(x * 1.04, 7.35, text, fontsize=7.5, color=MUTED, rotation=90, va="top")
        ax.set_xscale("log", base=2)
        ticks = [2**k for k in range(10, 19)]
        ax.set_xticks(ticks, [f"{t // 1024}K" for t in ticks])
        ax.set_xlim(g[0] / 1.1, g[-1] * 1.1)
        ax.set_ylim(0, 7.5)
        ax.set_title(f"{p}-port switches", fontsize=10, color=INK)
        ax.set_xlabel("GPUs (8 per server, NIC i on rail i)")
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("switches per P GPUs (switches × P / G)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7.5, ncols=3, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u8"}):
        fig.savefig(path, metadata={"Date": None})
