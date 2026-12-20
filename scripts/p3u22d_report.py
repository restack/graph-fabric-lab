"""Recalculate U22d, U22f and U22g comparisons from connection times, then render the figure.

Run uv run --frozen python scripts/p3u22d_report.py [--sparse | --joint] [--check] in a full checkout.
The report always uses the original runs. Research gates check the newest run.
For the separate finite-entropy replay see p3u22d_entropy.py.
"""

import argparse
import base64
import csv
import io
import json
import math
import struct
import zlib
from statistics import fmean

import matplotlib as mpl
from gate_units import p3u22d, p3u22f, p3u22g_packets
from matplotlib.figure import Figure
from matplotlib.ticker import MultipleLocator, PercentFormatter

from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import reassigned_load as source

NOTES = bi.ROOT / "phase3/notes"
IMAGE = bi.ROOT / "phase3/figures/p3u22d-packets.svg"
DESIGNS = {20480: {"slots_full": "≤72 slots", "slots_narrow": "64 slots", "first_only": "First hop only"},
           81920: {"slots_full": "≤144 slots", "slots_narrow": "128 slots", "first_only": "First hop only",
                   "neighbors": "≤128 neighbors"}}
SPARSE = {size: {"sparse_scale": "Fixed scale", "sparse_max": "Row maximum"} for size in DESIGNS}
JOINT = {81920: {"sparse_max": "Joint constraints"}}
ARCHIVED_RUNS = {
    p3u22d.NAME: ("20261220T033037Z-9c07331",
                  "e49791ab2e7727c077366f4a8690a60e26e63bdb4b5030178515373300c1346b"),
    p3u22f.NAME: ("20261220T042955Z-427c9ef",
                  "55ec8b0987d0f33e37a3ee34981b97401d6c852871c3aa1691cacc118f205c64"),
    p3u22g_packets.NAME: ("20261220T053602Z-752e40d",
                          "42cefd0d6f0ac49372291560bdfd1b82048a438e60ea0bd2d4cedcbebca681e3"),
}
NAVY, TEAL, GRAY, RUST = "#17324D", "#087D72", "#536C82", "#A94B19"


def times(packet, n):
    """In this permutation every transfer starts at zero. Nearest-rank p99."""
    reader = zlib.decompressobj()
    raw = reader.decompress(base64.b64decode(packet["finish_ps"], validate=True), 8 * n + 1)
    if not reader.eof or reader.unused_data or len(raw) != 8 * n or n < 2:
        raise ValueError("invalid completion vector")
    values = sorted(struct.unpack(f"<{n}q", raw))
    if values[0] <= 0 or values[-1] != round(1e12 * packet["completion"]["t_s"]):
        raise ValueError("invalid transfer time")
    return values[-1], values[(99 * n - 1) // 100], values[-1] - values[-2]


def compare(prefix, packet, static):
    """Check the packet budget and the replay's link accounting, not queue dynamics."""
    stats = packet["trace"]
    lanes = stats["lanes_trace"]
    if (prefix["weight_sha256"] != packet["weight_sha256"] or prefix["weight_sha256"] != static["weight_sha256"]
            or prefix["fluid_r"] != f"{static['quantized_r']:.9f}"):
        raise ValueError("different forwarding table")
    p = int(prefix["packets_per_flow"])
    for key, n in (("", 3969), ("cycle_", 32768)):
        peak = int(prefix[key + "peak_packets"])
        visits = int(prefix[key + "crossings"])
        flows = stats["connections"]
        if (int(prefix[key + "packets_per_flow"]) != n
                or not flows * n <= visits <= 3 * flows * n
                or not 0 <= int(prefix[key + "peak_lane"]) < lanes["lanes"]
                or not 0 < peak <= visits <= lanes["lanes"] * peak
                or prefix[key + "peak_over_nic"] != f"{4 * peak / n:.9f}"):
            raise ValueError("inconsistent entropy profile")
    extra = stats["data_packets"] - p * stats["connections"]
    hops = round(lanes["mean_packets"] * lanes["lanes"]) - int(prefix["crossings"])
    delta = int(lanes["max_packets"]) - int(prefix["peak_packets"])
    if (extra < stats["trimmed_packets"] or not extra <= hops <= 3 * extra
            or not 0 <= delta <= hops or stats["lost_packets"] or packet["rx_mismatch"]):
        raise ValueError("finite-prefix comparison not applicable")
    return extra, delta, int(prefix["peak_lane"]) == lanes["busiest"]["link"]


def collect(record, prefixes, designs):
    """Join U21 by the actual fabric, workload, matrix and placement seed."""
    latest = record["result"]["records"]
    jobs = {(s["gpus"], s["case"]["seed"], s["variant"]): (s, item["packet"])
            for item in latest for s in [item["static"]]}
    count = sum(map(len, designs.values())) * 3
    if len(jobs) != len(latest) or len(jobs) != count + len(designs):
        raise ValueError("unexpected jobs")
    entropy = {(int(e["gpus"]), int(e["seed"]), e["variant"]): e for e in prefixes}
    if len(entropy) != len(prefixes) or len(entropy) != count + 3 * len(designs):
        raise ValueError("missing or duplicate entropy rows")
    plan = source._read(record["config"]["sources"]["first_only"])["config"]
    rows = []
    for ref in plan["packet_sources"]:
        old = source._read(ref)
        size = old["config"]["design"]["gpus"]
        if size not in designs:
            continue
        trial = old["result"]
        for seed in (1, 2, 3):
            inputs = {"workload": "reassigned", "seed": seed}
            h = dict(inputs, fabric="breakout")
            c = dict(inputs, fabric="fat_tree")
            oracle, = (p for p in trial["records"] if p["case"] == h and p["mode"] == "oracle")
            clos, = (p for p in trial["records"] if p["case"] == c and p["mode"] == "oblivious")
            full, = (s for s in trial["statics"] if s["key"] == oracle["static_key"])
            tree, = (s for s in trial["statics"] if s["key"] == clos["static_key"])
            n = size // 8
            nic = 3969 * 4096 * 20  # ps at 400 Gb/s
            for link in (full, tree):
                inp = link["inputs"]
                if (inp["matrix_sha256"] != full["inputs"]["matrix_sha256"] or inp["connections"] != n
                        or inp["phases"] != 1 or nic != round(1e12 * inp["t_nic_s"])):
                    raise ValueError("U21 comparison inputs differ")
            t_h, p99_h, _ = times(oracle, n)
            t_c = times(clos, n)[0]
            if seed == 1:
                _, repeat = jobs.pop((size, seed, "repeat"))
                if repeat["finish_ps"] != oracle["finish_ps"] or repeat["weight_sha256"] != oracle["weight_sha256"]:
                    raise ValueError("U21 repeat")
            for variant in ("u21", *designs[size]):
                key = size, seed, variant
                st, p = (full, oracle) if variant == "u21" else jobs.pop(key)
                if st["inputs"] != full["inputs"] or p["case"] != h or p["args"] != oracle["args"]:
                    raise ValueError("different simulation")
                t, p99, gap = times(p, n)
                prefix = entropy.pop(key)
                extra, delta, same = compare(prefix, p, st)
                trace = p["trace"]
                rows.append({"gpus": size, "seed": seed, "variant": variant, "T_ps": t, "p99_ps": p99, "H_LP_ps": t_h,
                             "Clos_ps": t_c, "NIC_ps": nic, "vs_H": t / t_h, "vs_Clos": t / t_c, "vs_NIC": t / nic,
                             "p99_vs_H": p99 / p99_h, "last_gap_ps": gap,
                             "point_rows": st.get("rows", st)["point"], "fluid_r": st["quantized_r"],
                             "cycle": prefix["cycle_peak_over_nic"], "prefix": prefix["peak_over_nic"],
                             "extra_packets": extra, "trimmed": trace["trimmed_packets"],
                             "peak_packets": int(trace["lanes_trace"]["max_packets"]), "peak_delta": delta,
                             "same_peak_lane": same, "weight_sha256": st["weight_sha256"]})
    if jobs or entropy:
        raise ValueError("unpaired evidence")
    return rows


def groups(rows, findings, designs):
    expected = {(size, label): rest for size, label, *rest in findings}
    if len(expected) != len(findings):
        raise ValueError("duplicate gate comparison")
    for size, labels in designs.items():
        for variant, title in labels.items():
            group = sorted((r for r in rows if r["gpus"] == size and r["variant"] == variant),
                           key=lambda r: r["seed"])
            if [r["seed"] for r in group] != [1, 2, 3]:
                raise ValueError("unpaired seeds")
            count = sum(100 * r["T_ps"] <= 105 * r["H_LP_ps"] for r in group)
            verdict = {0: "slower", 3: "within"}.get(count, "mixed")
            ratios = tuple(r["vs_H"] for r in group)
            clos = [r["vs_Clos"] for r in group]
            if expected.pop((size, variant)) != [verdict, ratios, clos]:
                raise ValueError("different gate result")
            yield size, title, ratios, clos, verdict
    if expected:
        raise ValueError("unknown comparison")


def chart(comparisons):
    fig = Figure(figsize=(11.5, 5.75), facecolor="white")
    fig.text(.038, .917, "Packet completion with constrained forwarding tables", weight="bold", size=16, color=NAVY)
    fig.text(.038, .857, "4 × 100 Gb/s fabric    /    Stress permutations    /    16 MB per NIC    /    Three seeds",
             size=10.5, color=GRAY)
    ax = fig.add_axes((.27, .195, .492, .526))
    left = min(0, min(min(r) - 1 for _, _, r, _, _ in comparisons))
    right = max(.10, max(max(r) - 1 for _, _, r, _, _ in comparisons))
    ax.set_xlim(math.floor((left - .006) * 40) / 40, math.ceil((right + .006) * 40) / 40)
    ax.set_ylim(-.5, 6.95)
    ax.spines[:].set_visible(False)
    ax.axvspan(ax.get_xlim()[0], .05, color="#EFF8F6")
    ax.axvline(.05, color=TEAL, linewidth=1.2, linestyle=(0, (3, 3)))
    ax.axvline(0, color="#A6B7C7", linewidth=1)
    ax.axhline(3.72, color="#CDDBE2")
    ax.xaxis.set_major_locator(MultipleLocator(.05))
    ax.xaxis.set_major_formatter(PercentFormatter(1, 0))
    ax.set_yticks([])
    ax.tick_params(axis="x", colors=GRAY, labelsize=10, length=0, pad=6)
    transform = ax.get_yaxis_transform()
    columns = (-.47, -.258, .5, 1.15, 1.37)
    heads = ("GPUs", "Table", "Time change vs full LP", "vs LP", "vs Clos")
    for i, title in enumerate(heads):
        ax.text(columns[i], 7.38, title, transform=transform, ha="left" if i < 2 else "center",
                color=NAVY, weight="bold", size=10)
    previous = None
    ys = [6.42, 5.42, 4.42, 3, 2, 1, 0]
    for y, (size, title, ratios, clos, verdict) in zip(ys, comparisons, strict=True):
        if size != previous:
            ax.text(columns[0], y, f"{size:,}", transform=transform, va="center", color=NAVY, size=11, weight="bold")
            previous = size
        ax.text(columns[1], y, title, transform=transform, va="center", color=NAVY, size=10)
        color = {"within": TEAL, "slower": RUST, "mixed": "#6564AA"}[verdict]
        ax.plot([min(ratios) - 1, max(ratios) - 1], [y, y], color=color, lw=2)
        ax.scatter([r - 1 for r in ratios], [y] * 3, marker="|", color=color, s=67, zorder=3)
        ax.scatter(fmean(ratios) - 1, y, color=color, s=54, edgecolors="white", linewidths=.8, zorder=4)
        for x, series, ink in [(columns[3], ratios, color), (columns[4], clos, NAVY)]:
            ax.text(x, y, f"{fmean(series):.3f}×", transform=transform, ha="center", va="center",
                    color=ink, weight="bold", size=10)
    fig.text(.038, .075, "Dots show paired means. Ticks mark seeds. The dashed line marks +5% vs the full LP on "
             "the same wiring.", color=GRAY, size=9.5)
    fig.text(.038, .036, "The Clos comparison uses even spray. All times exclude computing and installing the weights.",
             color=GRAY, size=9.5)
    return fig


def comparison_rows(sparse, joint):
    """Percentage changes relative to U21. Give each matched seed equal weight."""
    for cohort, design, size, code, title in (
        (sparse, "u22f", 20480, "sparse_scale", "Fixed scale"),
        (sparse, "u22f", 20480, "sparse_max", "Row maximum"),
        (sparse, "u22f", 81920, "sparse_scale", "Fixed scale"),
        (sparse, "u22f", 81920, "sparse_max", "Row maximum"),
        (joint, "u22g", 81920, "sparse_max", "Max, ≤128 neighbors"),
    ):
        values = {(r["seed"], r["variant"]): r for r in cohort if r["gpus"] == size}
        lines = [values[i, code] for i in (1, 2, 3)]
        from_file = []
        for r in lines:
            ref = values[r["seed"], "u21"]
            from_file.append(1 - r["point_rows"] / ref["point_rows"])
        yield design, size, title, fmean(from_file), [r["fluid_r"] for r in lines], [r["vs_H"] for r in lines]


def sparse_chart(sparse, joint):
    fig = Figure(figsize=(12, 5.2), facecolor="white")
    fig.text(.036, .91, "Fewer pointing rows on the same four-lane wiring", weight="bold", size=16, color=NAVY)
    fig.text(.036, .845, "After rounding the weights    /    Stress permutations    /    16 MB per NIC    /    "
             "Three paired seeds", size=10.5, color=GRAY)
    data = list(comparison_rows(sparse, joint))
    panels = ((.458, .218, 4, .0, "Fluid load vs capacity"), (.744, .218, 5, .05, "Time vs full LP"))
    for left, width, field, limit, title in panels:
        ax = fig.add_axes((left, .252, width, .455))
        ax.spines[:].set_visible(False)
        ax.set_ylim(-.53, 4.90)
        ax.set_yticks([])
        ax.set_title(title, fontsize=10, weight="bold", color=NAVY, pad=10)
        axis = [v - 1 for row in data for v in row[field]]
        tick, decimals = (.002, 1) if field == 4 else (.02, 0)
        lo = min(0, min(axis))
        hi = max(limit, max(axis))
        if hi - lo > tick * 6:
            tick *= 2
        ax.set_xlim(tick * math.floor(lo / tick - .12), tick * math.ceil(hi / tick + .12))
        ax.axvspan(ax.get_xlim()[0], limit, color="#EFF8F6")
        ax.axvline(limit, color=TEAL, linewidth=1.2, linestyle=(0, (3, 3)))
        if limit:
            ax.axvline(0, color="#A6B7C7", linewidth=1)
        ax.xaxis.set_major_locator(MultipleLocator(tick))
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals))
        ax.tick_params(axis="x", colors=GRAY, labelsize=9, length=0, pad=6)
        ax.axhline(2.75, color="#CDDBE2")
        for y, row in zip((4.35, 3.35, 2.15, 1.15, .15), data, strict=True):
            values = row[field]
            ink = TEAL if max(values) <= 1 + limit else RUST if min(values) > 1 + limit else "#6564AA"
            ax.plot([min(values) - 1, max(values) - 1], [y, y], color=ink, lw=2)
            ax.scatter([v - 1 for v in values], [y] * 3, marker="|", color=ink, s=65, zorder=3)
            ax.scatter(fmean(values) - 1, y, color=ink, s=51, edgecolors="white", linewidths=.7, zorder=4)
    for x, heading in ((.036, "GPUs"), (.129, "Encoding"), (.333, "Fewer rows")):
        fig.text(x, .735, heading, size=10, weight="bold", color=NAVY)
    prev = 0
    for y, (_, size, title, saving, _, _) in zip((4.35, 3.35, 2.15, 1.15, .15), data, strict=True):
        at = .252 + .455 * (y + .53) / 5.43
        if size != prev:
            fig.text(.036, at, f"{size:,}", va="center", size=11, weight="bold", color=NAVY)
            prev = size
        fig.text(.129, at, title, va="center", size=10, color=NAVY)
        fig.text(.371, at, f"{saving:.1%}", va="center", ha="center", weight="bold", size=10, color=NAVY)
    fig.text(.036, .097, "Dashed lines mark capacity and +5% in packet time. Dots show means. Ticks mark seeds.",
             color=GRAY, size=9.6)
    fig.text(.036, .048, "Row counts and times use the full LP table as the reference. Times exclude weight "
             "computation and installation.", color=GRAY, size=9.6)
    return fig


def svg(fig):
    buf = io.StringIO()
    with mpl.rc_context({"svg.hashsalt": "p3u22d", "svg.fonttype": "none"}):
        fig.savefig(buf, format="svg", metadata={"Date": None})
    return "\n".join(line.rstrip() for line in buf.getvalue().splitlines()) + "\n"


def table(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, delimiter="\t", fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({name: f"{v:.9f}" if isinstance(v, float) else v for name, v in row.items()})
    return buf.getvalue()


def profiles(unit, designs):
    def read(tag):
        with (NOTES / f"{tag}-entropy.tsv").open() as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    controls = read("u22d")
    if unit == "u22d":
        return controls
    return read(unit) + [r for r in controls if r["variant"] == "u21" and int(r["gpus"]) in designs]


def read_evidence(unit, gate, designs):
    pinned = ARCHIVED_RUNS[gate.NAME]
    path = bi.ROOT / "results" / gate.NAME / pinned[0] / "result.json"
    record = json.loads(path.read_bytes())
    findings = gate.validate(record, pinned=pinned)
    rows = collect(record, profiles(unit, designs), designs)
    return rows, findings, list(groups(rows, findings, designs))


def summarize(label, seq):
    print(f"{label} {fmean(seq):.6f} [{min(seq):.6f}, {max(seq):.6f}]")


def paired_times(rows, size, variant):
    pairs = sorted((r["seed"], r["T_ps"]) for r in rows if r["gpus"] == size and r["variant"] == variant)
    if [seed for seed, _ in pairs] != [1, 2, 3]:
        raise ValueError("need one time per seed")
    return [time for _, time in pairs]


def contrast(label, trials, controls):
    summarize(label, [a / b for a, b in zip(trials, controls, strict=True)])


def joint_comparisons(rows, earlier):
    """Use the validated prior times and require the same per-seed control."""
    for data, variant in zip(earlier, ("neighbors", "sparse_max"), strict=True):
        controls = [r for r in data if r["gpus"] == 81920 and r["variant"] == "u21"]
        if controls != [r for r in rows if r["variant"] == "u21"]:
            raise ValueError("unpaired U21 control")
        contrast(f"81920 joint / {variant}", paired_times(rows, 81920, "sparse_max"),
                 paired_times(data, 81920, variant))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--sparse", action="store_true", help="U22f")
    choice.add_argument("--joint", action="store_true", help="U22g with paired U22d and U22f comparisons")
    args = p.parse_args()
    if args.joint:
        unit, gate, designs = "u22g", p3u22g_packets, JOINT
    elif args.sparse:
        unit, gate, designs = "u22f", p3u22f, SPARSE
    else:
        unit, gate, designs = "u22d", p3u22d, DESIGNS
    rows, findings, results = read_evidence(unit, gate, designs)
    outputs = [(NOTES / f"{unit}-times.tsv", table(rows))]
    if unit == "u22d":
        outputs.append((IMAGE, svg(chart(results))))
    print(*p3u22d.describe(findings), sep="\n")
    if args.joint:
        controls = read_evidence("u22d", p3u22d, DESIGNS)[0]
        sparse = read_evidence("u22f", p3u22f, SPARSE)[0]
        joint_comparisons(rows, [controls, sparse])
        outputs.append((IMAGE.with_name("p3u22g-forwarding.svg"), svg(sparse_chart(sparse, rows))))
    else:
        a, b = ("sparse_max", "sparse_scale") if args.sparse else ("slots_narrow", "slots_full")
        for size in designs:
            contrast(f"{size} {a} / {b}", paired_times(rows, size, a), paired_times(rows, size, b))
    for output, text in outputs:
        if args.check:
            if output.read_text() != text:
                raise SystemExit(f"stale {output.name}")
        else:
            output.write_text(text)
        print(output.relative_to(bi.ROOT))


if __name__ == "__main__":
    main()
