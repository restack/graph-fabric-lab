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
    save_plot(fig, path, "p3-u20")


def save_plot(fig, path, salt):
    with mpl.rc_context({"svg.hashsalt": salt, "svg.fonttype": "none"}):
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
    "fixed-confirmation": "20261219T040059Z-42e4f12",
    "breakout": "20261219T040925Z-98bdd5f",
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


def groups(batch):
    """Disjoint reporting groups. H's two historical random draws also appear in U8."""
    rows = [r for b in batch["blocks"] for r in b["records"]]
    if "controls" not in batch:
        return {"six draws": rows}
    if batch["stage"] != "historical":
        raise ValueError("control in holdout")
    controls = batch["controls"]
    original = ([r for r in controls if r["kind"] == "u8_counting"]
                + [r for r in rows if r["kind"] == "search"])
    witnesses = [r for r in controls if r["kind"] in ("a_plant", "a_template")]
    adaptive = [r for r in rows if r["kind"] in ("counting", "reassigned")]
    if len(original) + len(witnesses) + len(adaptive) != len(rows) + len(controls):
        raise ValueError("missing reporting group")
    return {"U8": original, "A witnesses": witnesses, "new attacks": adaptive}


def fixed_evidence(rows):
    """Report strict capacity separately from the experiment's 1.0001 verdicts."""
    good, high, unsure = [], [], []
    for r in rows:
        hi = bound(r["upper"]) if "upper" in r else None
        lo = bound(r["lower"]) if "lower" in r else None
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("inconsistent interval")
        if hi is not None and hi <= 1:
            good.append(hi)
        elif lo is not None and lo > 1:
            high.append(lo)
        else:
            unsure.append(r)
    return len(good), len(high), len(unsure)


def path_bounds(batch):
    """Compare the two price bounds only for the selected reassignment in each plant."""
    for block in batch["blocks"]:
        row, = [r for r in block["records"] if r["kind"] == "reassigned"]
        if row["seed"] != block["plant"]["seed"] or row["fabric_sha256"] != block["plant"]["sha256"]:
            raise ValueError("reassigned input moved between plants")
        any_path = bound(block["stress"])
        restricted = bound(row["lower"]) if "lower" in row else None
        upper = bound(row["upper"]) if "upper" in row else None
        if upper is not None and upper < max(any_path, restricted or 0):
            raise ValueError("selected attack contradicts its flow")
        yield row["seed"], any_path, restricted, upper


def report_fixed(batch):
    n = batch["case"]["n"]
    plants = [b["plant"] for b in batch["blocks"]]
    print(f"\n{n} ToRs, {batch['stage']}, {len(plants)} plants")
    print("cost", batch["cost"])
    for field in ("active_links", "distinct_pairs", "self_loops", "too_long", "boxes", "trunks"):
        print(field, "per rail", summary([p[field] for p in plants], 2))
    print("neighbors per ToR", summary([2 * p["distinct_pairs"] / n for p in plants], 3))
    print("active pairs, eight rails", summary([8 * p["active_links"] for p in plants], 2))
    attacks = [b["stress"] for b in batch["blocks"]]
    print("distinct stress candidates", sum(a["distinct"] for a in attacks),
          "unrestricted lower", summary([float(bound(a)) for a in attacks]))
    for seed, any_path, restricted, upper in path_bounds(batch):
        if upper is None or upper > 1:
            print("selected attack", seed, "unrestricted lower", any_path,
                  "Spraypoint lower", restricted, "upper", upper)
    if "d" in batch["case"]:
        standard = [r for b in batch["blocks"] for r in b["records"] if r["kind"] != "reassigned"]
        print("five original draws per plant", dict(Counter(r["verdict"] for r in standard)),
              "strict", fixed_evidence(standard))
        for label, subset in (("original draws", standard),
                              ("selected attacks", [r for b in batch["blocks"] for r in b["records"]
                                                    if r["kind"] == "reassigned"])):
            vals = [r["r_split"] for r in subset if r["r_split"] is not None]
            print(label, "replayed split", len(vals), summary(vals) if vals else "unavailable",
                  "even split", summary([r["ecmp_r"] for r in subset]))
    all_rows = []
    for label, rows in groups(batch).items():
        all_rows.extend(rows)
        print(label, dict(Counter(r["verdict"] for r in rows)),
              "strict (within, above, unknown)", fixed_evidence(rows))
        for metric in ("r_split", "ecmp_r"):
            values = [r[metric] for r in rows if r[metric] is not None]
            print(" ", metric, len(values), summary(values) if values else "unavailable")
    unique = len({(r["fabric_sha256"], r["traffic_sha"]) for r in all_rows})
    print("LPs", len(all_rows), "distinct problems", unique, "strict", fixed_evidence(all_rows))
    print("statuses", dict(Counter(r["status"] for r in all_rows)),
          "max seconds", max(r["elapsed_s"] for r in all_rows))
    upper = [bound(r["upper"]) for r in all_rows if "upper" in r]
    if upper:
        top = max((r for r in all_rows if "upper" in r), key=lambda r: bound(r["upper"]))
        print("max integer upper", max(upper), "seed", top["seed"], top["kind"], top["index"],
              "exactly one", upper.count(Fraction(1)))
    print("scales", dict(Counter(r["upper"]["scale"] for r in all_rows if "upper" in r)))
    for kind in sorted({r["kind"] for r in all_rows}):
        selected = [r for r in all_rows if r["kind"] == kind]
        vals = [r["r_split"] for r in selected if r["r_split"] is not None]
        print(kind, dict(Counter(r["verdict"] for r in selected)),
              "observed splits", len(vals), summary(vals) if vals else "unavailable")
    for r in all_rows:
        if "upper" not in r or bound(r["upper"]) > 1:
            print("boundary or rejected", r["seed"], r["kind"], r["index"], r["verdict"],
                  bound(r["lower"]) if "lower" in r else None, bound(r["upper"]) if "upper" in r else None)


def matched_loads(baseline, batch):
    """U8 and A used 400G units. H reuses those permutations with 100G units.

    Only U8 counting controls carry original_sha. The H gate separately
    reconstructs the two random draws in 400G units on every historical seed.
    """
    gpus = batch["case"]["gpus"]
    original = [r for r in baseline if r["gpus"] == gpus and r["group"] == "replay"]
    by_key = {(r["seed"], r["kind"], r["index"]): r for r in original}
    if len(by_key) != len(original):
        raise ValueError("duplicate baseline input")
    triples = []
    for row in groups(batch)["U8"]:
        kind = row["kind"].removeprefix("u8_")
        r = by_key.pop((row["seed"], kind, row["index"]), None)
        if r is None or (kind == "counting" and row["original_sha"] != r["traffic_sha"]):
            raise ValueError("unmatched H input")
        triples.append((r["u8"]["r_split"], r["r_split"], row["r_split"]))
    if by_key or len(triples) != 15:
        raise ValueError("incomplete comparison")
    loads = np.asarray(triples, dtype=float)
    if not np.isfinite(loads).all():
        raise ValueError("incomplete LP loads")
    return loads


def plot_breakout(baseline, batches, path):
    """Connect only the same U8 traffic input at the same switch count."""
    navy, teal, gray, rust = "#17324D", "#087D72", "#536C82", "#A94B19"
    fig = Figure(figsize=(11.4, 5.25), facecolor="white")
    fig.subplots_adjust(left=.078, right=.97, top=.734, bottom=.247, wspace=.23)
    fig.text(.045, .904, "The same 30 permutations on three network models", size=17,
             weight="bold", color=navy)
    fig.text(.045, .836, "Each line follows one demand. The vertical axis shows peak directional load "
             "divided by capacity. The dashed line marks 1:1.", size=10.1, color=gray)
    historical = [b for b in batches if b["stage"] == "historical"]
    if [b["case"]["n"] for b in historical] != [147, 291]:
        raise ValueError("expected both U8 designs in order")
    for i, batch in enumerate(historical):
        case = batch["case"]
        n, d = case["n"], case["fabric_ports"]
        plants = [p["plant"] for b in batches if b["case"]["n"] == n for p in b["blocks"]]
        print(n, "all H plants, active lanes across eight rails",
              summary([8 * p["active_links"] for p in plants], 1))
        loads = matched_loads(baseline, batch)
        print(n, "matched U8, A, H", [summary(x) for x in loads.T],
              "H below U8", (loads[:, 2] < loads[:, 0]).sum(),
              "H below A", (loads[:, 2] < loads[:, 1]).sum())
        for pattern in ("u8_counting", "search"):
            include = [r["kind"] == pattern for r in groups(batch)["U8"]]
            print(" ", pattern, [summary(x) for x in loads[include].T])
        ax = fig.add_subplot(1, 2, i + 1)
        ax.set_ylim(.902, 1.064)
        if not (ax.get_ylim()[0] < loads.min() and loads.max() < ax.get_ylim()[1]):
            raise ValueError("archived point outside plot range")
        ax.set_xlim(-.36, 2.36)
        ax.axhline(1., color="#B63D32", ls="--", lw=1.1)
        ax.set_yticks(np.arange(.92, 1.061, .02))
        ax.set_xticks([0, 1, 2], ["U8 logical", f"A: {d // 4 * 4} × 400G", f"H: {4 * d} × 100G"])
        ax.tick_params(length=0, labelsize=9, labelcolor=gray, pad=5)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DAE2E9", lw=.65)
        ax.spines[:].set_visible(False)
        ax.text(0, 1.066, f"{case['gpus']:,} GPUs", transform=ax.transAxes, color=navy,
                weight="bold", fontsize=11)
        ax.text(1, 1.066, f"{n} ToRs per rail", transform=ax.transAxes,
                color=navy, ha="right", fontsize=10)
        ax.plot([0, 1, 2], loads.T, lw=.85, color="#849CB1", alpha=.6)
        for j, (values, color) in enumerate(zip(loads.T, (navy, rust, teal), strict=True)):
            ax.scatter(np.full(len(values), j), values, color=color, s=24,
                       zorder=3, edgecolors="white", linewidth=.5)
            ax.text(j, -.225, f"Mean {values.mean():.4f}", transform=ax.get_xaxis_transform(),
                    ha="center", color=color, weight="bold", size=9.4)
    fig.text(.045, .039, "A groups four 400G ports per connector. H splits each 400G port into four "
             "100G lanes. At 147 ToRs, A uses 44 of 46 available ports.", color=gray, size=9.45)
    save_plot(fig, path, "p3-u20-matched")


if __name__ == "__main__":
    report_replays()
    initial = load("physical-crossover")["cases"]
    larger = load("expanded-sample")["cases"]
    for study in (initial, larger):
        for item in study:
            report(item)
    plot(initial, larger, OUTPUT)
    report_attacks()
    for batch in load("fixed-confirmation")["batches"]:
        report_fixed(batch)
    breakout = load("breakout")["batches"]
    for batch in breakout:
        report_fixed(batch)
    plot_breakout(load("baseline")["lps"], breakout, OUTPUT.with_name("p3u20-matched.svg"))
