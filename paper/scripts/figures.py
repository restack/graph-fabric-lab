r"""Build the paper's figure PDFs in paper/figures/.

Run from the repository root:

    uv run --with playwright python paper/scripts/figures.py

Every plot is drawn at its printed size, \textwidth or \columnwidth, and included without
scaling, so a font size set here is the size in the paper. check_figure_text.py beside this script
checks the built main.pdf for labels below 7 pt.

- Figure 1 is a restack-style SVG (paper/figures/src/fig1-fabrics.svg). Its colours are CSS custom
  properties, so Chromium renders it with the light colour scheme and prints it to PDF.
- Figure 3 is the ring row of P3-U2's collectives figure, drawn by the report's own plotting
  function at the printed size.
- Figures 2, 4 and 5 redraw the P3-U1, P3-U4 and P3-U5 report figures from the same stored
  results, with the same marks, seed ranges and references (LP bound, ECMP even split, max-min),
  laid out for the page.
"""

import json
import os
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure
from playwright.sync_api import sync_playwright

from rnglab.experiments import collective_lp
from rnglab.experiments.figure13 import COLORS, LABELS
from rnglab.experiments.nonblocking_search import COLORS as SWITCH_COLORS

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper" / "figures"
RESULTS = ROOT / "results"
P3U1_RUN = RESULTS / "p3u1-ai-search" / "20261208T043159Z-55b1f9e" / "result.json"
P3U2_RUN = RESULTS / "p3u2-collectives" / "20261208T052419Z-eb6b6ec" / "result.json"
P3U4_RUN = RESULTS / "p3u4-transport" / "20261208T052445Z-c4f3b90" / "result.json"
P3U5_RUN = RESULTS / "p3u5-weighted" / "20261208T130616Z-dcb2f25" / "result.json"

TEXTWIDTH = 506.295 / 72.27  # acmart sigconf \textwidth in inches
COLUMNWIDTH = 241.14749 / 72.27  # and \columnwidth
PAPER_RC = {
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "pdf.fonttype": 42,
}
MODES = {"single-1": "1 QP", "single-4": "4 QPs", "single-16": "16 QPs", "flowlet": "flowlet",
         "oblivious": "oblivious", "reps": "REPS", "oracle": "oracle", "agnostic": "agnostic"}
TITLES = {"ring": "ring all-reduce", "all_to_all": "MoE all-to-all", "permutation": "permutation (1 / slowest rate)"}
SHADE = {"oracle": 1.0, "agnostic": 0.55, "single-16": 0.35, "oblivious": 0.85, "reps": 0.7}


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


def switches(pdf: Path) -> None:
    """P3-U1: RNG over tree switches per GPU count, one panel per port count, one column wide."""
    done = [o for o in json.loads(P3U1_RUN.read_text())["result"]["cases"] if o["case"]["placement"] != "figure14"]
    ports = sorted({o["case"]["ports"] for o in done})
    gpus = sorted({o["case"]["endpoints"] for o in done})
    fig = Figure(figsize=(COLUMNWIDTH, 2.35), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.02, w_pad=0.02, wspace=0.03)
    axes = fig.subplots(1, len(ports), sharey=True)
    for ax, p in zip(axes, ports):
        for k, placement in enumerate(("per_rack", "rail")):
            for hs, filled in (((2, 4), True), ((2,), False)):
                pts = [o for o in done if o["case"]["ports"] == p and o["case"]["placement"] == placement
                       and tuple(o["case"]["hs"]) == hs and o["found"]]
                x = [gpus.index(o["case"]["endpoints"]) + (k - 0.5) * 0.3 + (0 if filled else 0.07) for o in pts]
                ax.plot(x, [1 - o["saving"]["switches"] for o in pts], ls="none", marker="o", ms=4, mew=1,
                        mec=SWITCH_COLORS[placement], mfc=SWITCH_COLORS[placement] if filled else "white",
                        label=f"{placement.replace('_', '-')}, " + ("h \u2208 {2, 4}" if filled else "h = 2"))
        ax.axhline(1, color="#666666", lw=0.8)
        ax.axhline(0.55, color="#191919", lw=0.8, ls="--", label="paper's 45% saving at 3:1")
        ax.set_xticks(range(len(gpus)), [f"{g:,}" for g in gpus])
        ax.set_xlim(-0.5, len(gpus) - 0.5)
        ax.set_title(f"{p}-port switches")
        ax.set_xlabel("GPUs")
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#444444", length=2.5, pad=1.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("RNG / fat tree switches")
    axes[0].set_ylim(0.4, 2.2)
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncols=2, loc="outside lower center",
               columnspacing=1.0, handlelength=1.6)
    fig.savefig(pdf)


def ring_row(pdf: Path) -> None:
    """The ring row of P3-U2's collectives figure, drawn by the report's own function at the printed size."""
    run = json.loads(P3U2_RUN.read_text())
    config = dict(run["config"], collectives=[{"name": "ring"}])

    def printed(figsize, **kw):
        fig = Figure(figsize=(TEXTWIDTH, 2.4), **kw)
        fig.get_layout_engine().set(wspace=0.08)
        return fig

    collective_lp.Figure = printed
    try:
        collective_lp._plot_collectives(run["result"]["curves"], config, pdf)
    finally:
        collective_lp.Figure = Figure


def _bar(ax, x, t: dict, color: str, alpha: float, width: float, label=None) -> None:
    ax.bar(x, t["mean"], width, color=color, alpha=alpha, label=label)
    ax.errorbar(x, t["mean"], yerr=[[t["mean"] - t["min"]], [t["max"] - t["mean"]]], fmt="none", ecolor="#333333",
                elinewidth=0.7, capsize=1.5)


def _finish(fig, axes, yticks: list, path: Path, ncols: int, top: float | None = None) -> None:
    for ax in axes.ravel():
        ax.axhline(1.0, color="#888888", lw=0.8, label="LP bound (= NIC bound)")
        ax.set_yscale("log")
        if top:
            ax.set_ylim(top=top)
        ax.set_yticks(yticks, [f"{t:g}" for t in yticks])
        ax.minorticks_off()
        ax.tick_params(colors="#444444", length=2.5, pad=1.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.supylabel("completion time / NIC bound", fontsize=8)
    legend = {}
    for ax in axes.ravel():
        for h, label in zip(*ax.get_legend_handles_labels()):
            legend.setdefault(label, h)
    fig.legend(list(legend.values()), list(legend), frameon=False, ncols=ncols, loc="outside lower center",
               columnspacing=1.2, handlelength=1.8)
    fig.savefig(path)


def transport(pdf: Path) -> None:
    """P3-U4: rows are the sparse and dense designs, columns the workloads, bars RNG and tree per mode."""
    record = json.loads(P3U4_RUN.read_text())
    src = record["config"]
    row = {(s["design"], s["fabric"], s["workload"], s["mode"]): s for s in record["result"]["summary"]}
    modes = [m for m in src["modes"] if not src["modes"][m].get("workloads")]  # the H3 modes, every workload
    designs = sorted(src["designs"], key=lambda d: d != "sparse")
    workloads = list(src["workloads"])
    fig = Figure(figsize=(TEXTWIDTH, 3.7), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.02, w_pad=0.02, hspace=0.04, wspace=0.02)
    axes = fig.subplots(len(designs), len(workloads), sharex=True, sharey=True, squeeze=False)
    x = np.arange(len(modes))
    width = 0.4
    for i, design in enumerate(designs):
        for j, workload in enumerate(workloads):
            ax = axes[i, j]
            for k, fabric in enumerate(("rng", "fat_tree")):
                cells = [row[design, fabric, workload, m] for m in modes]
                pos = x + (k - 0.5) * width
                for p, c in zip(pos, cells):
                    _bar(ax, p, c["completion.t_over_nic"], COLORS[fabric], 0.85, width,
                         LABELS[fabric] if p == pos[0] else None)
                ax.scatter(pos, [c["completion.fluid_over_nic"]["mean"] for c in cells], marker="_", s=60,
                           color="black", lw=1, zorder=3, label="max-min on its paths")
                if "completion.fluid_coupled_over_nic" in cells[0]:
                    ax.scatter(pos, [c["completion.fluid_coupled_over_nic"]["mean"] for c in cells], marker="x",
                               s=12, color="black", lw=0.7, zorder=3, label="step-coupled max-min (ring)")
                ecmp = np.mean([c["completion.ecmp_over_nic"]["mean"] for c in cells])
                ax.axhline(ecmp, color=COLORS[fabric], ls="--", lw=0.9, label=f"{LABELS[fabric]} ECMP even split")
            ax.set_title(f"{design}: {TITLES[workload]}")
            ax.set_xticks(x, [MODES[m] for m in modes], rotation=40, ha="right", rotation_mode="anchor")
    _finish(fig, axes, [1, 2, 5, 10, 20, 50, 100], pdf, ncols=4)


def weighted(pdf: Path) -> None:
    """P3-U5: one panel per workload, RNG modes then the tree's."""
    record = json.loads(P3U5_RUN.read_text())
    modes = record["config"]["modes"]
    workloads = list(record["config"]["workloads"])
    row = {(s["fabric"], s["workload"], s["mode"]): s for s in record["result"]["summary"]}
    bars = [("rng", m) for m in modes] + [("fat_tree", m) for m in modes
                                           if "fat_tree" in modes[m].get("fabrics", ["rng", "fat_tree"])]
    fig = Figure(figsize=(TEXTWIDTH, 2.45), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.02, w_pad=0.02, wspace=0.02)
    axes = fig.subplots(1, len(workloads), sharey=True, squeeze=False)
    x = np.arange(len(bars))
    for ax, workload in zip(axes[0], workloads):
        for i, (fabric, mode) in enumerate(bars):
            c = row[fabric, workload, mode]
            _bar(ax, x[i], c["completion.t_over_nic"], COLORS[fabric], SHADE.get(mode, 0.8), 0.7,
                 LABELS[fabric] if mode == "oblivious" else None)
            ax.scatter(x[i], c["completion.fluid_over_nic"]["mean"], marker="_", s=90, color="black", lw=1, zorder=3,
                       label="max-min on its paths")
            ax.scatter(x[i], c["completion.split_over_nic"]["mean"], marker="D", s=14, facecolor="none",
                       edgecolor="black", lw=0.7, zorder=3, label="fluid r of its split")
        ecmp = row["rng", workload, "oblivious"]["completion.ecmp_over_nic"]["mean"]
        ax.axhline(ecmp, color=COLORS["rng"], ls="--", lw=0.9, label=f"{LABELS['rng']} ECMP even split")
        ax.set_title(TITLES[workload])
        ax.set_xticks(x, [MODES[m] if f == "rng" else f"tree {MODES[m]}" for f, m in bars], rotation=40, ha="right",
                      rotation_mode="anchor")
    top = max(c["completion.t_over_nic"]["max"] for c in record["result"]["summary"])
    _finish(fig, axes, [1, 1.5, 2, 3, 5, 10, 20, 50], pdf, ncols=6, top=1.4 * top)


def main() -> None:
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")  # reproducible PDF dates
    OUT.mkdir(parents=True, exist_ok=True)
    chromium_pdf(OUT / "src" / "fig1-fabrics.svg", OUT / "fig1-fabrics.pdf")
    with matplotlib.rc_context(PAPER_RC):
        switches(OUT / "fig2-switches.pdf")
        ring_row(OUT / "fig3-collectives.pdf")
        transport(OUT / "fig4-transport.pdf")
        weighted(OUT / "fig5-weighted.pdf")
    for pdf in sorted(OUT.glob("*.pdf")):
        print(pdf.relative_to(ROOT), pdf.stat().st_size)


if __name__ == "__main__":
    main()
