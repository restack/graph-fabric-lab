"""U5 gates: Model 7.3 at the default point, Figure 11 model curves, Model 7.2 against the U2
measurements, Figure 14 bars, and the 1:1 design points Phase 3 RQ3 starts from.

Run first:
    uv run rnglab run experiments/u5-path-models.yaml
    uv run rnglab run experiments/u5-figure11-model.yaml
    uv run rnglab run experiments/u5-figure14.yaml
"""

from rnglab.experiments.figure14 import FIGURE14_READINGS, OVERSUB
from rnglab.experiments.model_oversub import FIGURE11_MODEL_READINGS

# Figure 7 RNG p=16 CDF(3) read from the paper (phase0/paper-unknowns.md section 10).
FIGURE7_P16_CDF3 = 0.92


def check(gate, newest_result, notes) -> None:
    _figure11(gate, newest_result, notes)
    _path_lengths(gate, newest_result, notes)
    _figure14(gate, newest_result, notes)


def _figure11(gate, newest_result, notes) -> None:
    record = newest_result("u5-figure11-model")
    if record is None:
        gate("U5", "u5-figure11-model run", False, "no result.json", "run experiments/u5-figure11-model.yaml")
        return
    result = record["result"]
    ratio = result["default"]["ratio"]
    gate("U5", "Model 7.3 at n=1000 d=64 p=4 h=2", abs(ratio - 3.27) <= 0.01, f"{ratio:.4f}",
         "3.27 +-0.01 (Figure 11 model curve)")
    for panel, readings in FIGURE11_MODEL_READINGS.items():
        model = {row["x"]: row["ratio"] for row in result["panels"][panel]}
        diffs = {x: model[x] - y for x, y in readings.items()}
        worst = max(diffs, key=lambda x: abs(diffs[x]))
        detail = f"max |model - reading| {abs(diffs[worst]):.3f} at {panel}={worst}, {len(diffs)} points"
        if panel == "n":
            approx = {row["x"]: row["footnote7"] for row in result["panels"]["n"]}
            worst_approx = max(abs(approx[x] - y) for x, y in readings.items())
            notes.append(f"U5 Figure 11 n panel (E8, not a gate): Model 7.3 {detail}; model - reading "
                         + ", ".join(f"{x}: {d:+.3f}" for x, d in diffs.items())
                         + f". Footnote 7's log_d(n/p) + 2 is within {worst_approx:.3f} of all {len(readings)} "
                         "readings, so the n panel plots that approximation, not Model 7.3")
        else:
            gate("U5", f"Figure 11 {panel} panel model curve", abs(diffs[worst]) <= 0.03, detail,
                 "+-0.03 of each reading")


def _path_lengths(gate, newest_result, notes) -> None:
    model = newest_result("u5-path-models")
    measured = newest_result("u2-path-length")
    if model is None or measured is None:
        gate("U5", "u5-path-models and u2-path-length runs", False, "missing result.json",
             "run both configs")
        return
    for case, key, lengths in (("L-p2", "cdf", (1, 2, 3)), ("L-p4", "pmf", (1, 2, 3, 4))):
        ours = model["result"]["cases"][case][key]
        theirs = measured["result"]["cases"][case]["variants"]["default"][key]
        worst = max(max(abs(ours[str(k)] - theirs[str(k)]["min"]), abs(ours[str(k)] - theirs[str(k)]["max"]))
                    for k in lengths)
        pairs = ", ".join(f"{ours[str(k)]:.4f}/{theirs[str(k)]['mean']:.4f}" for k in lengths)
        gate("U5", f"Model 7.2 {case} {key} vs U2, lengths {lengths[0]}-{lengths[-1]}", worst <= 0.01,
             f"model/measured {pairs}; max |diff| {worst:.4f}", "+-0.01 of every U2 seed")
    ours = model["result"]["cases"]["L-p16"]["cdf"]
    theirs = measured["result"]["cases"]["L-p16"]["variants"]["default"]["cdf"]
    notes.append(f"U5 Model 7.2 at p=16 (not a gate): CDF(1..3) {ours['1']:.3f}/{ours['2']:.3f}/{ours['3']:.3f}. "
                 f"pd/n = 1.024 > 1 overflows the 3-hop term, so the model puts every path at <= 3 hops; "
                 f"U2 measures CDF(3) {theirs['3']['mean']:.3f}, Figure 7 RNG reads {FIGURE7_P16_CDF3}. "
                 "The model does not decide the U2 gap.")
    edp = model["result"]["cases"]["L-p4"]["edge_disjoint_paths"]
    notes.append(f"U5 Model 7.1 at n=1000 d=64 p=4 h=2 (not a gate): {edp['non_neighbor']:.1f} edge-disjoint "
                 f"paths (s not adjacent to t), {edp['neighbor']:.1f} (adjacent); Figure 12 Spraypoint median "
                 "reads 58.6; the model sits below it, as paper-unknowns 11.1 expects of Theorem F.6's lower bound (for U3)")


def _figure14(gate, newest_result, notes) -> None:
    record = newest_result("u5-figure14")
    if record is None:
        gate("U5", "u5-figure14 run", False, "no result.json", "run experiments/u5-figure14.yaml")
        return
    result = record["result"]
    bars = {(b["ports"], b["servers"], b["oversub"]): b for b in result["bars"]}
    for ports in (32, 128):
        diffs = {(s, r): bars[(ports, s, r)]["reduction_pct"] - FIGURE14_READINGS[(ports, s)][j]
                 for (p, s) in FIGURE14_READINGS if p == ports for j, r in enumerate(OVERSUB)}
        worst = max(diffs, key=lambda k: abs(diffs[k]))
        gate("U5", f"Figure 14 {ports}-port bars", abs(diffs[worst]) <= 0.5,
             f"max |ours - reading| {abs(diffs[worst]):.2f} point at s={worst[0]} {worst[1]}:1, {len(diffs)} bars",
             "+-0.5 point of each bar")
    model_bound = sum(1 for b in result["bars"] if b["oversub"] <= 3)
    notes.extend([
        "U5 Figure 14 fat tree: generalized 3-tier, ToR P/2 down and P/2 up (not oversubscribed), "
        "aggregation split r:1 down:up so r:1 sits between aggregation and spine, spine all P ports down; "
        "(s/P)(3 + 2/r) switches kept fractional. 2:1 is not integral for 32 or 128 ports; the paper "
        "assumes 3-way splittable ports (section 9.4), which the fractional count stands for.",
        "U5 Figure 14 RNG: section 7.4 as read in paper-unknowns 5.2, ToR not oversubscribed (d >= P/2), "
        "h = 2, no ECMP bound on h, no regime floor on d; switches = n ToRs. "
        f"{model_bound} of 30 bars (1:1 to 3:1) depend on Model 7.3; at 7:1 and 15:1 d = P/2 always "
        "passes and the bar is pure arithmetic.",
    ])
    for point in result["design_points_1to1"]:
        at, low = point["at"]["p"], point["at"]["p_min"]
        broken = [k for k, ok in at["regime"].items() if not ok]
        notes.append(
            f"U5 1:1 design P={point['ports']} s={point['servers']}: n={point['n']} d={point['d']} h={point['h']} "
            f"p={at['p']} (section 7.4 pick, largest feasible; smallest feasible p={low['p']}), "
            f"mesh target {point['mesh_target']:.3f}, mesh r at p_min {low['mesh_ratio']:.3f}, "
            f"saving {point['reduction_pct']:.1f}%; section 7 regime {'inside' if at['in_regime'] else 'outside: ' + ', '.join(broken)}; "
            f"pd/n {low['pd_over_n']:.2f}-{at['pd_over_n']:.2f}; Figure 11 range: "
            f"{'inside' if at['in_figure11_range'] else 'outside'} at p, {'inside' if low['in_figure11_range'] else 'outside'} at p_min")
