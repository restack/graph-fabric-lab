"""Draw the two interpretations of a fiber pair used in P3-U20."""

from pathlib import Path

import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "phase3/figures/p3u20-port-units.svg"


def draw(path=DEFAULT):
    navy, slate, rule = "#132F49", "#48617A", "#D7E2EA"
    left, right = "#986015", "#076F68"
    figure = Figure(figsize=(11.4, 4.42), facecolor="white")
    ax = figure.add_axes((0, 0, 1, 1), xlim=(0, 1140), ylim=(442, 0))
    ax.set_axis_off()

    def label(x, y, text, size=10.5, color=navy, *, bold=False, align="left"):
        ax.text(x, y, text, color=color, fontsize=size, fontweight="bold" if bold else "normal",
                va="center", ha=align)

    def box(x, y, width, height, edge, fill, radius=7):
        ax.add_patch(FancyBboxPatch((x, y), width, height,
                                   boxstyle=f"round,pad=0,rounding_size={radius}",
                                   facecolor=fill, edgecolor=edge, lw=1))

    label(28, 34, "How much traffic fits on one fiber pair?", 17, bold=True)
    label(28, 68, "Both models keep the NIC and physical switch port at 400 Gb/s. Each ShuffleBox r-port accepts four fiber pairs.", color=slate)
    ax.plot([570, 570], [97, 367], lw=.9, color=rule)
    for offset, split, accent, shade in ((0, False, left, "#FFF4E2"), (567, True, right, "#E5F5F1")):
        x = 29 + offset
        title = "H    One port with four lanes" if split else "A–G    Four ports in one bundle"
        label(x, 114, title, 13.1, accent, bold=True)
        label(x, 150, "Switch", 10, slate)
        label(x+258, 150, "Each fiber pair", 10, slate, align="center")
        label(x+456, 150, "ShuffleBox", 10, slate, align="center")
        box(x+397, 170, 118, 144, accent, shade)
        label(x+456, 229, "1 r-port", 11.5, accent, bold=True, align="center")
        label(x+456, 257, "400 Gb/s" if split else "1.6 Tb/s", 10.6, accent, align="center")
        if split:
            box(x, 170, 112, 144, accent, shade)
            label(x+56, 229, "1 port", 11, accent, bold=True, align="center")
            label(x+56, 257, "400 Gb/s", 10.6, accent, align="center")
        for index in range(4):
            y = 188+index*36
            if not split:
                box(x, y-14, 112, 28, accent, shade, 5)
                label(x+56, y, "400 Gb/s", 10.5, accent, align="center")
            for start, stop in ((112, 214), (302, 397)):
                ax.plot([x+start, x+stop], [y]*2, lw=1.25 if split else 2.05, color=accent)
            ax.scatter([x+112, x+397], [y]*2, s=14, color=accent, zorder=3)
            label(x+258, y, "100 Gb/s" if split else "400 Gb/s", 10, accent, align="center")
        label(x, 348, "1 NIC injects 4 lane units." if split else "1 NIC injects 1 lane unit.", 11.4, bold=True)
        label(x, 376, "46 ports use 46 r-ports and 184 lanes." if split else
              "46 ports allow 11 full bundles and 44 lanes.", 10.5, slate)
    ax.plot([29, 1110], [399, 399], color=rule, lw=.9)
    label(29, 422, "The right panel applies the RNG paper’s example. Hardware support for these port counts and rates is unverified.", 9.6, slate)
    with mpl.rc_context({"svg.hashsalt": "p3u20-port-units", "svg.fonttype": "none"}):
        figure.savefig(path, metadata={"Date": None})
    path = Path(path)
    if path.suffix == ".svg":
        path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


if __name__ == "__main__":
    draw()
