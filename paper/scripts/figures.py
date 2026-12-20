r"""Build the paper's figure PDFs in paper/figures/.

Run from the repository root:

    uv run --with cairosvg --with playwright python paper/scripts/figures.py

Every plot is drawn at its printed size, \textwidth or \columnwidth, and included without
scaling, so a font size set here is the size in the paper. check_figure_text.py beside this script
checks the built main.pdf for labels below 7 pt.

- Figure 1 is a restack-style SVG (paper/figures/src/fig1-fabrics.svg). Its colours are CSS custom
  properties, so Chromium renders it with the light colour scheme and prints it to PDF.
- Figure 2 redraws P3-U8's tier-crossover figure from the same stored runs: the closed forms and
  model curves of p3u8-crossover, LP points from p3u8-figure and the clean 131072 rerun.
- Figure 3 is the ring row of P3-U2's collectives figure, drawn by the report's own plotting
  function at the printed size.
- Figure 4 redraws the P3-U5 report figure from the same stored results, with the same marks, seed
  ranges and references (LP bound, ECMP even split, max-min), and adds P3-U9's hose weights.
- Figure 5 compares four modes on a common NIC reference in each P3-U11/P3-U17 plane.
- Figure 6 follows the paused links in the two observed P3-U13 cycles.
- Figure 7 compares the P3-U21 four-lane RNG and Clos on the same 400 Gb/s jobs.
- Figure 8 compares constrained tables with the full breakout weights on six stress permutations.
"""

import json
import os
import sys
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure
from playwright.sync_api import sync_playwright

from rnglab.experiments import collective_lp
from rnglab.experiments.figure13 import COLORS
from rnglab.experiments.tier_crossover import RAILS
from rnglab.experiments.tier_crossover_figure import lp_points

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u21_verify  # noqa: E402
from gate_units import p3u17  # noqa: E402

OUT = ROOT / "paper" / "figures"
RESULTS = ROOT / "results"
P3U2_RUN = RESULTS / "p3u2-collectives" / "20261208T052419Z-eb6b6ec" / "result.json"
P3U5_RUN = RESULTS / "p3u5-weighted" / "20261208T130616Z-dcb2f25" / "result.json"
P3U8_RUN = RESULTS / "p3u8-crossover" / "20261209T025926Z-81058d9" / "result.json"
P3U8_FIGURE_RUN = RESULTS / "p3u8-figure" / "20261209T063733Z-db25cb3" / "result.json"
P3U8_RETRY = RESULTS / "p3u8-resume-131072" / "20261215T050459Z-b7ae8d7" / "result.json"
P3U9_RUN = RESULTS / "p3u9-distributed" / "20261209T024450Z-b7d7dee" / "result.json"
P3U11_RUNS = {
    20480: RESULTS / "p3u11-packets-20480" / "20261215T071917Z-ce21b6b" / "result.json",
    81920: RESULTS / "p3u11-packets-81920" / "20261215T095631Z-62a2b3a" / "result.json",
}
P3U17_RUNS = {
    20480: RESULTS / "p3u17-clos-reps-20480" / "20261216T124910Z-de95006" / "result.json",
    81920: RESULTS / "p3u17-clos-reps-81920" / "20261216T140556Z-1d17607" / "result.json",
}
P3U21_RUNS = {
    20480: RESULTS / "p3u21-packets-20480" / "20261219T090041Z-7454bbc" / "result.json",
    81920: RESULTS / "p3u21-packets-81920" / "20261219T091838Z-bf45c02" / "result.json",
}
P3U13_RUNS = (
    RESULTS / "p3u13-pfc-dependencies" / "20261215T173729Z-65f9ec3" / "result.json",
    RESULTS / "p3u13-pfc-later" / "20261215T174036Z-e073bfe" / "result.json",
)

TEXTWIDTH = 506.295 / 72.27  # acmart sigconf \textwidth in inches
COLUMNWIDTH = 241.14749 / 72.27  # and \columnwidth
PAPER_RC = {
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "pdf.fonttype": 42,
}
MODES = {"single-1": "1 QP", "single-4": "4 QPs", "single-16": "16 QPs", "flowlet": "flowlet",
         "oblivious": "oblivious", "reps": "REPS", "oracle": "oracle", "agnostic": "agnostic", "hose": "hose"}
TITLES = {"ring": "ring all-reduce", "all_to_all": "MoE all-to-all", "permutation": "permutation (1 / slowest rate)"}
SHADE = {"oracle": 1.0, "agnostic": 0.55, "hose": 0.45, "single-16": 0.35, "oblivious": 0.85, "reps": 0.7}
CROSSOVER_COLORS = {"all_rail": COLORS["rng"], "per_rail": "#8a4a9e"}
CROSSOVER_LABELS = {"all_rail": "all-rail RNG", "per_rail": "per-rail RNG"}


def chromium_pdf(svg: Path, pdf: Path) -> None:
    text = svg.read_text()
    head = text[: text.index(">") + 1]
    width = head.split('width="')[1].split('"')[0]
    height = head.split('height="')[1].split('"')[0]
    page_css = f"@page {{ size: {width}px {height}px; margin: 0 }} html, body {{ margin: 0 }} svg {{ display: block }}"
    html = f"<!doctype html><html><head><meta charset='utf-8'><style>{page_css}</style></head><body>{text}</body></html>"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.emulate_media(color_scheme="light", media="print")
        page.set_content(html)
        page.pdf(path=str(pdf), width=f"{width}px", height=f"{height}px", print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, page_ranges="1")
        browser.close()


def crossover(pdf: Path) -> None:
    """P3-U8: switches per P GPUs against GPU count, one panel per port count, text wide."""
    curve = json.loads(P3U8_RUN.read_text())["result"]["curve"]
    points = json.loads(P3U8_FIGURE_RUN.read_text())["result"]["lp_points"]
    retry = json.loads(P3U8_RETRY.read_text())
    check, = retry["result"]["checks"]
    if retry["git"]["dirty"] or not check["found"] or not check["found"]["routing"]["verify_ok"]:
        raise ValueError("Expected the verified 131072-GPU crossover result")
    points.extend(q for q in lp_points([check], []) if q["rng"] == "all_rail")
    ports = sorted({r["ports"] for r in curve})
    fig = Figure(figsize=(TEXTWIDTH, 2.75), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.02, w_pad=0.02, wspace=0.03)
    axes = fig.subplots(1, len(ports), sharey=True)
    for ax, p in zip(axes, ports):
        rows = sorted((r for r in curve if r["ports"] == p), key=lambda r: r["gpus"])
        g = np.array([r["gpus"] for r in rows], dtype=float)

        def per_p(key: str) -> np.ndarray:
            return np.array([r[key]["switches"] for r in rows]) * p / g

        ax.step(g, per_p("per_rail_clos"), where="pre", color="#191919", lw=1.5, label="per-rail Clos")
        ax.step(g, per_p("all_rail_tree"), where="pre", color="#666666", lw=1, ls="--", label="all-rail tree")
        ax.plot(g, per_p("rng_bound"), color="#666666", lw=0.9, ls=":", label="RNG bound 3G/(P+1)")
        for rng in ("all_rail", "per_rail"):
            y = per_p(f"{rng}_rng")
            model = [r[f"{rng}_rng"].get("per_rail", r[f"{rng}_rng"]) for r in rows]
            valid = np.array([m["regime_d_much_less_than_n"] for m in model])
            color = CROSSOVER_COLORS[rng]
            ax.plot(g, np.where(valid, y, np.nan), color=color, lw=1.2, label=f"{CROSSOVER_LABELS[rng]}, Model 7.3")
            ax.plot(g, y, color=color, lw=0.8, ls=":")
            pts = [q for q in points if q["ports"] == p and q["rng"] == rng]
            ax.plot([q["gpus"] for q in pts], [q["switches"] * p / q["gpus"] for q in pts], ls="none", marker="o",
                    ms=4, mfc=color, mec="white", mew=0.6, label=f"{CROSSOVER_LABELS[rng]}, LP sampled 1:1")
        boundary = RAILS * p * p / 2
        ax.axvline(boundary, color="#888888", lw=0.8, zorder=0)
        ax.text(boundary * 1.08, 15.8, "3 tiers above\n4P\u00b2 GPUs", fontsize=7, color="#444444", va="top")
        ax.set_xscale("log", base=2)
        ticks = [2**k for k in range(10, 19)]
        ax.set_xticks(ticks, [f"{t // 1024}K" for t in ticks])
        ax.minorticks_off()
        ax.set_xlim(g[0] / 1.1, g[-1] * 1.1)
        ax.set_yscale("log", base=2)
        ax.set_ylim(0.9, 18)
        ax.set_yticks([1, 2, 3, 5, 7, 10, 16], ["1", "2", "3", "5", "7", "10", "16"])
        ax.set_title(f"{p}-port switches")
        ax.set_xlabel("GPUs (8 per server, NIC i on rail i)")
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#444444", length=2.5, pad=1.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("switches \u00d7 P / GPUs")
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncols=4, loc="outside lower center",
               columnspacing=1.2, handlelength=1.8)
    fig.savefig(pdf)


def ring_row(pdf: Path) -> None:
    """The ring row of P3-U2's collectives figure, drawn by the report's own function at the printed size."""
    run = json.loads(P3U2_RUN.read_text())
    config = dict(run["config"], collectives=[{"name": "ring"}])

    def printed(figsize, **kw):
        fig = Figure(figsize=(TEXTWIDTH, 2.4), **kw)
        fig.get_layout_engine().set(wspace=0.08)
        return fig

    # Keep figure text consistent with the name of the reference fabric in the paper.
    original_labels = collective_lp.LABELS
    collective_lp.LABELS = {**original_labels, collective_lp.FT: "All-rail tree"}
    collective_lp.Figure = printed
    try:
        collective_lp._plot_collectives(run["result"]["curves"], config, pdf)
    finally:
        collective_lp.Figure = Figure
        collective_lp.LABELS = original_labels


def _bar(ax, x, t: dict, color: str, alpha: float, width: float, label=None) -> None:
    ax.bar(x, t["mean"], width, color=color, alpha=alpha, label=label)
    ax.errorbar(x, t["mean"], yerr=[[t["mean"] - t["min"]], [t["max"] - t["mean"]]], fmt="none", ecolor="#333333",
                elinewidth=0.7, capsize=1.5)


def _finish(fig, axes, yticks: list, path: Path, ncols: int, top: float | None = None) -> None:
    for ax in axes.ravel():
        ax.axhline(1.0, color="#888888", lw=0.8, label="NIC reference")
        ax.set_yscale("log")
        if top:
            ax.set_ylim(top=top)
        ax.set_yticks(yticks, [f"{t:g}" for t in yticks])
        ax.minorticks_off()
        ax.tick_params(colors="#444444", length=2.5, pad=1.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.supylabel("completion time / NIC reference", fontsize=8)
    legend = {}
    for ax in axes.ravel():
        for h, label in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(label, h)
    fig.legend(list(legend.values()), list(legend), frameon=False, ncols=ncols, loc="outside lower center",
               columnspacing=1.2, handlelength=1.8)
    fig.savefig(path)


def weighted(pdf: Path) -> None:
    """P3-U5: one panel per workload, RNG modes with P3-U9's hose weights after agnostic, then the tree's."""
    record = json.loads(P3U5_RUN.read_text())
    local = json.loads(P3U9_RUN.read_text())["result"]["summary"]
    modes = record["config"]["modes"]
    workloads = list(record["config"]["workloads"])
    row = {(s["fabric"], s["workload"], s["mode"]): s for s in record["result"]["summary"] + local}
    rng = list(modes)
    rng.insert(rng.index("agnostic") + 1, "hose")
    bars = [("rng", m) for m in rng] + [("fat_tree", m) for m in modes
                                         if "fat_tree" in modes[m].get("fabrics", ["rng", "fat_tree"])]
    fig = Figure(figsize=(TEXTWIDTH, 2.7), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.02, w_pad=0.02, wspace=0.02)
    axes = fig.subplots(1, len(workloads), sharey=True, squeeze=False)
    x = np.arange(len(bars))
    for ax, workload in zip(axes[0], workloads):
        for i, (fabric, mode) in enumerate(bars):
            c = row[fabric, workload, mode]
            _bar(ax, x[i], c["completion.t_over_nic"], COLORS[fabric], SHADE.get(mode, 0.8), 0.7,
                 ("all-rail tree" if fabric == "fat_tree" else "RNG") if mode == "oblivious" else None)
            ax.scatter(x[i], c["completion.fluid_over_nic"]["mean"], marker="_", s=90, color="black", lw=1, zorder=3,
                       label="max-min on its paths")
            ax.scatter(x[i], c["completion.split_over_nic"]["mean"], marker="D", s=14, facecolor="none",
                       edgecolor="black", lw=0.7, zorder=3, label="fluid time for split")
        ecmp = row["rng", workload, "oblivious"]["completion.ecmp_over_nic"]["mean"]
        ax.axhline(ecmp, color=COLORS["rng"], ls="--", lw=0.9, label="RNG even split")
        ax.set_title(TITLES[workload])
        ax.set_xticks(x, [MODES[m] if f == "rng" else f"tree {MODES[m]}" for f, m in bars], rotation=40, ha="right",
                      rotation_mode="anchor")
    top = max(row[b[0], w, b[1]]["completion.t_over_nic"]["max"] for b in bars for w in workloads)
    _finish(fig, axes, [1, 1.5, 2, 3, 5, 10, 20, 50], pdf, ncols=3, top=1.4 * top)


def rail_packets(pdf: Path) -> None:
    """Show the four NIC-normalized times with seed ranges, excluding control replays."""
    fig = Figure(figsize=(COLUMNWIDTH, 2.90))
    ax = fig.add_axes((0.238, 0.16, 0.741, 0.698))
    ax.set_xlim(0.965, 1.90)
    ax.set_ylim(-0.5, 3.5)
    ax.set_xticks([1, 1.2, 1.4, 1.6, 1.8], ["1.0", "1.2", "1.4", "1.6", "1.8"])
    ax.set_xlabel("Completion time / NIC reference", labelpad=3)
    ax.axvline(1, color="#414141", lw=0.8)
    ax.grid(axis="x", color="#dddddd", lw=0.5)
    ax.set_axisbelow(True)
    for y in (0.5, 1.5, 2.5):
        ax.axhline(y, color="#b0b0b0" if y == 1.5 else "#dddddd", lw=0.6)
    labels = []
    modes = [("rng", "oracle", "RNG oracle", "#106397", "o"),
             ("fat_tree", "reps", "Clos REPS", "#166746", "D"),
             ("fat_tree", "oblivious", "Clos even", "#6b4894", "^"),
             ("rng", "oblivious", "RNG even", "#af400f", "s")]
    for gpus, source in P3U11_RUNS.items():
        base = json.loads(source.read_text())
        adaptive = json.loads(P3U17_RUNS[gpus].read_text())
        v = p3u17.judge(adaptive, gpus, base)["validity"]
        if not v["ok"] or v["nonoptimal"] or v["control_nonoptimal"]:
            raise ValueError(f"Incomplete packet comparison at {gpus} GPUs")
        for workload, title in (("ring", "Ring"), ("all_to_all", "MoE")):
            y = 3 - len(labels)
            labels.append(f"{gpus:,}\n{title}")
            for i, (fabric, mode, label, color, marker) in enumerate(modes):
                runs = (adaptive if mode == "reps" else base)["result"]["records"]
                values = [r["completion"]["t_over_nic"] for r in runs
                          if (r["fabric"], r["mode"], r["workload"]) == (fabric, mode, workload)]
                lo, mean, hi = min(values), np.mean(values), max(values)
                center = y + (1.5 - i) * 0.23
                ax.errorbar(mean, center, xerr=[[mean - lo], [hi - mean]], fmt=marker, ms=3.1,
                            lw=1, capsize=1.8, color=color, label=label if y == 3 else None)
                left = hi > 1.65
                ax.annotate(f"{mean:.3f}", (lo if left else hi, center), xytext=(-4 if left else 4, 0),
                            textcoords="offset points", ha="right" if left else "left", va="center",
                            color=color, fontsize=7.1)
    ax.set_yticks([3, 2, 1, 0], labels)
    ax.tick_params(axis="y", length=0, pad=5)
    ax.tick_params(axis="x", length=2, pad=3)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_linewidth(0.6)
    fig.legend(loc="upper center", frameon=False, ncols=2, handletextpad=0.4, columnspacing=1.5,
               labelspacing=0.3, borderaxespad=0.2)
    fig.savefig(pdf)


def pfc_cycles(pdf: Path) -> None:
    """Arrows are physical channels. Each label counts bytes held for the next output."""
    fig = Figure(figsize=(COLUMNWIDTH, COLUMNWIDTH / 2))
    for i, source in enumerate(P3U13_RUNS):
        seed = i + 1
        record = json.loads(source.read_text())
        row, = [r for r in record["result"]["records"] if r["fabric"] == "rng" and r["seed"] == seed]
        cycle = row["persistent"]["cycle"]
        obs = row["observation"]
        if record["git"]["dirty"] or len(cycle) != row["persistent"]["cyclic_channels"] or not cycle:
            raise ValueError(f"Expected one recorded PFC cycle for seed {seed}")
        for edge, following in zip(cycle, cycle[1:] + cycle[:1]):
            a, b, u, v, w, size = edge
            if ([a, b, size] not in obs["held"] or a not in obs["paused"] or size < obs["low_bytes"]
                    or (b, v, w) != (following[0], following[2], following[3])):
                raise ValueError(f"Broken PFC cycle at {u} -> {v}")
        ax = fig.add_axes((0.5 * i, 0, 0.5, 1), xlim=(-60, 60), ylim=(-60, 60))
        ax.set_axis_off()
        angles = np.pi / 2 - np.arange(len(cycle)) * 2 * np.pi / len(cycle)
        points = np.column_stack((np.cos(angles), np.sin(angles)))
        minimum = min(edge[-1] for edge in cycle)
        for j, edge in enumerate(cycle):
            here, nxt = points[j], points[(j + 1) % len(cycle)]
            color = "#a73c0b" if edge[-1] == minimum else "#125981"
            ax.text(*(38 * here), str(edge[2]), ha="center", va="center", fontsize=7.2,
                    bbox=dict(boxstyle="circle,pad=0.22", facecolor="#f0f4f7", edgecolor="#648499", lw=0.6))
            ax.annotate("", xy=38 * nxt, xytext=38 * here,
                        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.25,
                                        shrinkA=10.2, shrinkB=10.2, mutation_scale=8))
            label = (here + nxt) / np.linalg.norm(here + nxt)
            ax.text(*(50 * label), f"{edge[-1] / 1024:.0f}", color=color, ha="center", va="center",
                    fontweight="bold" if edge[-1] == minimum else "normal", fontsize=7.3)
        start, end = (ps // 10**9 for ps in row["sim"]["window_ps"])
        ax.text(0, 5, f"Seed {seed}", ha="center", va="center", fontweight="bold")
        ax.text(0, -5, f"{start}–{end} ms", ha="center", va="center", fontsize=7.5)
    fig.savefig(pdf)


def breakout_packets(pdf: Path) -> None:
    """Reconstruct each paired ratio from the 400 Gb/s runs, excluding the pilot and stress jobs."""
    fig = Figure(figsize=(COLUMNWIDTH, 2.50))
    ax = fig.add_axes((0.177, 0.184, 0.799, 0.69))
    ax.set_xlim(0.89, 1.87)
    ax.set_ylim(-0.5, 3.5)
    ax.set_xticks([1, 1.15, 1.4, 1.6, 1.8], ["1.0", "1.15", "1.4", "1.6", "1.8"])
    ax.set_xlabel("Completion time, breakout RNG / Clos", labelpad=3)
    ax.axvspan(0.89, 1.15, color="#eef3f7", lw=0)
    ax.axvline(1, color="#858585", lw=0.6)
    ax.axvline(1.15, color="#363636", lw=0.85, ls="--")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dddddd", lw=0.5)
    for y in (0.5, 1.5, 2.5):
        ax.axhline(y, color="#adadad" if y == 1.5 else "#d6d6d6", lw=0.6)
    labels = []
    modes = [("oracle", "oblivious", "Oracle / even", "#106397", "o"),
             ("reps", "reps", "REPS / REPS", "#166746", "D"),
             ("oblivious", "oblivious", "Even / even", "#af400f", "s")]
    for gpus, source in P3U21_RUNS.items():
        jobs = p3u21_verify.verify(json.loads(source.read_bytes()), gpus)
        for work, title in (("ring", "Ring"), ("all_to_all", "MoE")):
            y = 3 - len(labels)
            labels.append(f"{gpus:,}\n{title}")
            for i, (mode, control, label, color, marker) in enumerate(modes):
                ratios = p3u21_verify.ratios(jobs, work, ("breakout", mode), ("fat_tree", control))
                lo, mean, hi = min(ratios), np.mean(ratios), max(ratios)
                center = y + (1 - i) * 0.29
                ax.errorbar(mean, center, xerr=[[mean - lo], [hi - mean]], fmt=marker, ms=3.15, lw=1,
                            capsize=1.9, color=color, label=label if y == 3 else None)
                left = hi > 1.55
                ax.annotate(f"{mean:.3f}", (lo if left else hi, center), xytext=(-5 if left else 5, 0),
                            textcoords="offset points", ha="right" if left else "left", va="center",
                            color=color, fontsize=7.1)
    ax.set_yticks([3, 2, 1, 0], labels)
    ax.tick_params(axis="y", length=0, pad=4)
    ax.tick_params(axis="x", length=2, pad=3)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_linewidth(0.6)
    fig.legend(loc="upper center", frameon=False, ncols=3, handletextpad=0.3, handlelength=1.1,
               columnspacing=1.25, borderaxespad=0.3)
    fig.savefig(pdf)


def forwarding_packets(pdf: Path) -> None:
    """U22 stress jobs paired with the original fully weighted breakout RNG on each seed."""
    from gate_units import p3u22d, p3u22f, p3u22g_packets
    from p3u22d_report import DESIGNS, JOINT, SPARSE, read_evidence

    # Read the pinned packet vectors and verify the controls before plotting.
    ratios = {}
    for unit, gate, designs in (("u22d", p3u22d, DESIGNS), ("u22f", p3u22f, SPARSE),
                                ("u22g", p3u22g_packets, JOINT)):
        rows, _, _ = read_evidence(unit, gate, designs)
        for size, variants in designs.items():
            for variant in variants:
                trials = [r for r in rows if r["gpus"] == size and r["variant"] == variant]
                ratios[unit, size, variant] = [r["T_ps"] / r["H_LP_ps"] for r in trials]

    # Show only the row-maximum encoding for sparse tables. The appendix compares both.
    comparisons = [
        ("First hop only", "u22d", "first_only"),
        ("64/128 prefix", "u22d", "slots_narrow"),
        ("72/144 slots", "u22d", "slots_full"),
        ("Sparse", "u22f", "sparse_max"),
        ("128 weighted", "u22d", "neighbors"),
        ("128 + sparse", "u22g", "sparse_max"),
    ]
    fig = Figure(figsize=(COLUMNWIDTH, 2.27))
    ax = fig.add_axes((.263, .185, .712, .705))
    ax.set(xlim=(.94, 1.32), ylim=(-.48, 5.5), xlabel="Time / full-weight RNG time")
    ax.set_xticks([.95, 1, 1.05, 1.1, 1.2, 1.3], ["0.95", "1.00", "1.05", "1.10", "1.20", "1.30"])
    ax.set_yticks(range(5, -1, -1), [row[0] for row in comparisons])
    ax.tick_params(axis="y", length=0, pad=4)
    ax.tick_params(axis="x", length=2, pad=3)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_linewidth(.6)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#e4e5e7", lw=.45)
    ax.axvline(1, color="#7d8389", lw=.65)
    ax.axvline(1.05, color="#373c40", lw=.85, ls="--")
    for y in (.5, 1.5, 2.5, 3.5, 4.5):
        ax.axhline(y, color="#dcdfe2", lw=.5)
    for y, (_, unit, variant) in enumerate(reversed(comparisons)):
        for size, color, marker, offset in ((20480, "#106397", "o", .165), (81920, "#a34213", "D", -.165)):
            if size == 20480 and (variant == "neighbors" or unit == "u22g"):
                continue
            times = ratios[unit, size, variant]
            lo, hi = min(times), max(times)
            mean = np.mean(times)
            pos = y + (offset if y > 1 else 0)
            ax.errorbar(mean, pos, xerr=[[mean - lo], [hi - mean]], fmt=marker, ms=3, capsize=1.6,
                        color=color, lw=.95, label=f"{size:,} GPUs" if y == 5 else None)
            left = hi > 1.25
            # Keep the labels for short ranges clear of the dashed 1.05 guide.
            anchor = lo if left else max(hi, 1.05)
            ax.annotate(f"{mean:.3f}", (anchor, pos), xytext=(-5 if left else 5, 0),
                        textcoords="offset points", ha="right" if left else "left", va="center",
                        color=color, fontsize=7.15, bbox={"facecolor": "white", "edgecolor": "none", "pad": 0})
    fig.legend(loc="upper center", frameon=False, ncols=2, borderaxespad=.22, handlelength=1.2)
    fig.savefig(pdf)


def main() -> None:
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")  # reproducible PDF dates
    OUT.mkdir(parents=True, exist_ok=True)
    chromium_pdf(OUT / "src" / "fig1-fabrics.svg", OUT / "fig1-fabrics.pdf")
    with matplotlib.rc_context(PAPER_RC):
        crossover(OUT / "fig2-crossover.pdf")
        ring_row(OUT / "fig3-collectives.pdf")
        weighted(OUT / "fig4-weighted.pdf")
        rail_packets(OUT / "fig5-rail-packets.pdf")
        pfc_cycles(OUT / "fig6-pfc-cycles.pdf")
        breakout_packets(OUT / "fig7-breakout.pdf")
        forwarding_packets(OUT / "fig8-forwarding.pdf")
    for pdf in sorted(OUT.glob("*.pdf")):
        print(pdf.relative_to(ROOT), pdf.stat().st_size)


if __name__ == "__main__":
    main()
