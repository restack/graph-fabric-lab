"""Tables and figure for the P3-U20 studies, from the checked-in measurements.

Run from the repository root: uv run python scripts/p3u20_report.py
"""

import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "phase3/figures/p3u20-crossover.svg"


def series(block):
    """Highest peak directional load across the five demands at each seed."""
    return [max(r["r_split"] for r in block["records"] if r["seed"] == p["seed"])
            for p in block["plants"]]


def summary(values, digits=5):
    return (f"{np.mean(values):.{digits}f} "
            f"[{min(values):.{digits}f}, {max(values):.{digits}f}]")


def report(case):
    base, found = case["baseline"], case["attempts"][-1]
    print(f"\n{case['case']['gpus']:,} GPUs, {case['selected']} selected per rail")
    print("Attempts", dict(Counter(t["verdict"] for t in case["attempts"])))
    print("Cost", case["cost"])
    payload = [row for t in [*case["attempts"], case["holdout"]] for row in t.get("records", [])]
    print("LPs", len(payload), "statuses", dict(Counter(x["status"] for x in payload)),
          "max seconds", max(x["elapsed_s"] for x in payload))
    for block in [found, case["holdout"]]:
        rows = block["records"]
        print(block["stage"], block["verdict"], "seed maxima", summary(series(block)))
        print("unique per plant", len({(r["seed"], r["traffic_sha"]) for r in rows}))
        for kind, metrics in block["summary"].items():
            print(" ", kind, metrics)
        upper = [Fraction(r["upper"]["num"], r["upper"]["den"]) for r in rows if "upper" in r]
        if upper:
            print("integer upper max", max(upper), "above 1", sum(x > 1 for x in upper))
        for field in ("active_links", "distinct_pairs", "self_loops", "too_long", "boxes", "trunks"):
            print(" ", field, summary([p[field] for p in block["plants"]], 1))
        print("  active link saving", summary([1-p["active_links"]/base["fabric_links"]
                                                for p in block["plants"]]))
    for t in [*case["attempts"], case["holdout"]]:
        lower = [r["lower"]["r_lb"] for r in t.get("records", []) if "lower" in r]
        if lower:
            print(t["stage"], t["n"], "certified rejections", len(lower), summary(lower))


def plot(original, expanded, path):
    """Separate the original 299-ToR design and the six new D plants."""
    navy, teal, gray, red = "#17324D", "#087D72", "#536C82", "#B63D32"
    fig = Figure(figsize=(11.4, 5.1), facecolor="white")
    fig.subplots_adjust(left=.072, right=.974, top=.725, bottom=.258, wspace=.25)
    fig.text(.045, .906, "Five original permutations per ShuffleBox wiring", size=17,
             weight="bold", color=navy)
    fig.text(.045, .84, "Each point shows the highest directional load on one seed. The later reassignment test is reported separately.",
             size=10.5, color=gray)
    for i, (first, case) in enumerate(zip(original, expanded, strict=True)):
        ax = fig.add_subplot(1, 2, i+1)
        selected, holdout = case["attempts"][-1], case["holdout"]
        peaks = np.array(series(selected) + series(holdout))
        xs = np.array([p["seed"] for p in selected["plants"] + holdout["plants"]])
        old = np.array(series(first["attempts"][-1]) + series(first["holdout"]))
        lo = min(1., peaks.min(), old.min())
        hi = max(1., peaks.max(), old.max())
        span = max(.0005, hi-lo)
        ax.set_ylim(lo-.17*span, hi+.16*span)
        ax.set_xlim(.4, 18.6)
        ax.axvspan(12.5, 18.6, color="#E7F6F2", zorder=-3)
        ax.axhline(1., color=red, ls="--", lw=1.1)
        ax.text(0, 1.063, f"{case['case']['gpus']:,} GPUs", transform=ax.transAxes,
                color=navy, weight="bold", fontsize=11)
        ax.text(1, 1.063, f"{case['selected']} ToRs × {selected['d']} fabric ports",
                transform=ax.transAxes, color=teal, ha="right", fontsize=10)
        for idx, marker, color in ((xs <= 12, "o", navy), (xs > 12, "D", teal)):
            ax.scatter(xs[idx], peaks[idx], color=color, s=39,
                       marker=marker, zorder=3, edgecolors="white", linewidth=.8)
        if first["selected"] != case["selected"]:
            ax.scatter(np.arange(1, 7), old, s=54, marker="^", facecolor="#E79640",
                       zorder=4, edgecolor="#8B460A", linewidth=.7)
        ax.set_xticks(xs)
        ax.tick_params(length=0, labelsize=8.6, labelcolor=gray, pad=5)
        ax.yaxis.set_major_locator(mpl.ticker.MultipleLocator(.001 if span < .01 else .02))
        ax.yaxis.set_major_formatter(mpl.ticker.FormatStrFormatter("%.3f" if span < .01 else "%.2f"))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DAE2E9", lw=.65)
        ax.spines[:].set_visible(False)
        for px, label, color in ((.33, "Sizing seeds", navy), (.83, "New seeds", teal)):
            ax.text(px, -.19, label, transform=ax.transAxes, ha="center", color=color, size=9.5)
    fig.text(.045, .091, "The dashed line marks full capacity. The panels use different vertical scales.",
             color=gray, size=9.5)
    fig.text(.045, .039, "Orange triangles show the earlier 299-ToR design. Its validation seeds were 4–6. "
             "At 160 ToRs, the six repeated points coincide.", color=gray, size=9.5)
    with mpl.rc_context({"svg.hashsalt": "p3-u20", "svg.fonttype": "none"}):
        fig.savefig(path, metadata={"Date": None})
    path = Path(path)
    if path.suffix == ".svg":
        path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


RUNS = {
    "baseline": "20261219T032106Z-3825a90",
    "screen": "20261219T030918Z-924721e",
    "physical-crossover": "20261219T030442Z-0ba332b",
    "expanded-sample": "20261219T032818Z-413d5fe",
    "shared-links": "20261219T034336Z-09eb9b8",
    "reassigned-load": "20261219T034958Z-dafec72",
    "reassigned-tight": "20261219T035304Z-bc57a51",
}


def load(name):
    """A new local experiment must not silently replace a reported point."""
    exp, run = f"p3u20-{name}", RUNS[name]
    record = json.loads((ROOT / "results" / exp / run / "result.json").read_bytes())
    if record["run"] != run or record["experiment"] != exp or record["git"]["dirty"] is not False:
        raise ValueError(f"unexpected run for {exp}")
    return record["result"]


def bound(proof):
    return Fraction(proof["num"], proof["den"])


def revisits(original, tight):
    """Intersect proofs only when fabric, forwarding, and demand are identical."""
    def key(r):
        return r["seed"], r["fabric_sha256"], r["traffic_sha"]

    refined = {key(r): r for r in tight}
    if len(refined) != len(tight):
        raise ValueError("duplicate refinement")
    for row in original:
        other = refined.pop(key(row), {})
        proofs = [row, other]
        lower = max([Fraction(row["unrestricted_lower"])] +
                    [bound(r["lower"]) for r in proofs if "lower" in r])
        upper = min((bound(r["upper"]) for r in proofs if "upper" in r), default=None)
        if upper is not None and lower > upper:
            raise ValueError("conflicting bounds")
        yield row["seed"], lower, upper
    if refined:
        raise ValueError("refinement did not match an input")


def report_replays():
    baseline = load("baseline")["lps"]
    for gpus in (20480, 81920):
        rows = [r for r in baseline if r["gpus"] == gpus and r["group"] == "replay"]
        print("A", gpus, "U8", summary([r["u8"]["r_split"] for r in rows]),
              "plant", summary([r["r_split"] for r in rows]))
    for case in load("screen")["scales"]:
        print("B", case["point_status"], "first not excluded", case["first_not_excluded"])


def report_attacks():
    shared = load("shared-links")
    print("Unrestricted lower bounds", shared["summary"])
    for b in shared["blocks"]:
        rejected = [x for x in b["original"] if x["verdict"] == "proven_overload"]
        if rejected:
            print(b["source"], b["n"], b["seed"], "price bounds", [str(bound(x)) for x in rejected])
        if "stress" in b:
            print("Reassigned", b["n"], b["seed"], b["stress"]["status"],
                  bound(b["stress"]), b["stress"]["distinct"], "distinct candidates")
    small, large = load("reassigned-load")["cases"]
    tight, = load("reassigned-tight")["cases"]
    for case in (small, large, tight):
        print("F" if case is not tight else "F2", case["case"]["n"], case["summary"])
    for seed, lo, hi in revisits(large["records"], tight["records"]):
        print(f"300 seed {seed:2d}  bounds {lo} .. {hi if hi is not None else 'unavailable'}")


if __name__ == "__main__":
    report_replays()
    initial = load("physical-crossover")["cases"]
    larger = load("expanded-sample")["cases"]
    for study in (initial, larger):
        for item in study:
            report(item)
    plot(initial, larger, OUTPUT)
    report_attacks()
