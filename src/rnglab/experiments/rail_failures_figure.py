"""P3-U10 figure: slowdown after failures per failure class and routing, from the newest result of `source`
(a rail_failures experiment). A separate kind so redrawing never reruns the LPs.

Left panel: S, completion over the same fabric's no-failure completion. Right panel: A, completion over
the per-rail Clos's no-failure completion (ECMP). Per routing and class, each failure instance (fabric,
seed, state) contributes its worst value over the three workloads, with stranded NICs moved by pxn1. The
filled marker is the worst instance (what the rule compares), the bar spans the instances' min to max.
"""

import json
from pathlib import Path

import matplotlib
import matplotlib.lines
from matplotlib.figure import Figure

from rnglab.experiments.rail_failures import ROUTINGS, failure_class

matplotlib.use("Agg")
CLASSES = {"SPINE": "spine or agg.", "LEAF": "leaf or ToR\n(pxn1)", "LINK1": "one link",
           "R1": "1% links", "R5": "5% links", "R10": "10% links"}
STYLE = {"clos ECMP": ("#1f6f8b", "o"), "tree ECMP": ("#8a8a8a", "s"), "rng even": ("#d1495b", "v"),
         "rng oracle": ("#edae49", "D")}


def run(config: dict, log) -> dict:
    runs = sorted(Path("results", config["source"]).glob("*/result.json"))
    if not runs:
        raise FileNotFoundError(f"no results/{config['source']}/*/result.json")
    record = json.loads(runs[-1].read_text())
    spans = instance_spans(record["result"]["slowdowns"])
    path = Path(config["figure"])
    _plot(spans, path)
    log.info("drew %s from %s", path, runs[-1].parent)
    return {"source_run": str(runs[-1].parent), "figure": str(path), "spans": spans}


def instance_spans(rows: list[dict]) -> dict:
    """{value: {routing: {class: {min, median, max, n}}}} of the per-instance worst over workloads."""
    out = {}
    for value in ("self", "over_clos"):
        out[value] = {}
        for routing, (fabric, method, _) in ROUTINGS.items():
            per = {}
            for r in rows:
                cls = _figure_class(r)
                if r["fabric"] != fabric or r["method"] != method or cls is None or r["treatment"] not in ("intact", "pxn1"):
                    continue
                key = (cls, r["seed"], r["model"], r["k"], r["x"])
                per[key] = max(per.get(key, float("-inf")), r[value])
            out[value][routing] = {}
            for cls in CLASSES:
                vals = sorted(v for k, v in per.items() if k[0] == cls)
                if vals:
                    out[value][routing][cls] = {"min": vals[0], "median": vals[len(vals) // 2], "max": vals[-1],
                                                "n": len(vals)}
    return out


def _figure_class(row: dict) -> str | None:
    cls = failure_class(row)
    if cls == "SWITCH":
        return "LEAF" if row["model"] in ("leaf", "tor") else "SPINE"
    return cls


def _plot(spans: dict, path: Path) -> None:
    fig = Figure(figsize=(11, 4.2), layout="constrained")
    axes = fig.subplots(1, 2, sharey=True)
    titles = {"self": "slowdown over the same fabric without failure",
              "over_clos": "completion over the per-rail Clos without failure"}
    for ax, value in zip(axes, ("self", "over_clos")):
        for i, routing in enumerate(ROUTINGS):
            color, marker = STYLE[routing]
            label = routing
            for j, cls in enumerate(CLASSES):
                c = spans[value][routing].get(cls)
                if c is None:
                    continue
                x = j + (i - 1.5) * 0.17
                ax.vlines(x, c["min"], c["max"], color=color, lw=1.2)
                ax.scatter(x, c["max"], marker=marker, s=34, color=color, zorder=3, label=label)
                label = None
        ax.axhline(1.0, color="#bbbbbb", lw=0.8)
        ax.set_yscale("log")
        ax.set_yticks([1, 1.25, 1.5, 2, 3, 4, 6], ["1", "1.25", "1.5", "2", "3", "4", "6"])
        ax.set_xticks(range(len(CLASSES)), list(CLASSES.values()), fontsize=8)
        ax.set_title(titles[value], fontsize=10)
        ax.tick_params(colors="#555555")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("completion time ratio")
    handles = {}
    for h, label in zip(*axes[0].get_legend_handles_labels()):
        handles.setdefault(label, h)
    handles["worst instance (marker), min-max over instances (bar)"] = matplotlib.lines.Line2D([], [], color="#555555")
    fig.legend(list(handles.values()), list(handles), frameon=False, fontsize=8, ncols=5, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u10"}):
        fig.savefig(path, metadata={"Date": None})
