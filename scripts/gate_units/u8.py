"""U8 gates: Figure 11's LP ("RNG") curves against the paper's readings, the direction of each
panel, the default point against U4, and the Model 7.3 (and footnote 7) error per variable.

Run first:
    uv run rnglab run experiments/u8-figure11-lp.yaml
"""

from rnglab.experiments.figure11_lp import FIGURE11_RNG_READINGS, VARIABLES
from rnglab.experiments.model_oversub import FIGURE11_MODEL_READINGS

TOLERANCE = 0.1  # reproduction check against readings of +-0.03 precision
NOISE = 0.02  # a step this small against the expected direction counts as flat, not a reversal
FLAT = 0.1  # "flattens": the h panel's last converged step is at most this fraction of its first
LIMIT_S = 3600  # brief section 6: one LP may take an hour; an LP stopped there has no r
DIRECTION = {"n": "rises", "d": "falls", "p": "falls", "h": "falls then flattens"}


def check(gate, newest_result, notes) -> None:
    record = newest_result("u8-figure11-lp")
    if record is None:
        gate("U8", "u8-figure11-lp run", False, "no result.json", "run experiments/u8-figure11-lp.yaml")
        return
    result = record["result"]
    points = result["points"]
    converged = [p for p in points if p["lp_status"] == ["Optimal"]]
    panels = {var: sorted((p for p in converged if var in p["panel_x"]), key=lambda p: p[var]) for var in VARIABLES}
    for p in points:
        if p not in converged:
            var, x = next(iter(p["panel_x"].items()))
            notes.append(f"U8 {var}={x} skipped: {p['lp_status']} at {p['lp_wall_s']['max']:.0f} s, "
                         f"{p['lp_size']['columns']} columns, primal-dual gap {p['lp_dual_gap_rel']:.1e}; the "
                         f"unconverged iterate's r {p['lp_worst']['mean']:.3f} is not a result (paper RNG reads "
                         f"{FIGURE11_RNG_READINGS[var][x]}, Model 7.3 {p['model']:.3f})")

    for var, rows in panels.items():
        readings = FIGURE11_RNG_READINGS[var]
        devs = {p[var]: max(p["lp_worst"]["min"] - readings[p[var]], p["lp_worst"]["max"] - readings[p[var]],
                            key=abs) for p in rows}
        worst = max(devs, key=lambda x: abs(devs[x]))
        gate("U8", f"Figure 11 {var} panel LP vs paper RNG", abs(devs[worst]) <= TOLERANCE,
             f"max |LP - reading| {abs(devs[worst]):.3f} at {var}={worst}; LP - reading "
             + ", ".join(f"{x}: {d:+.3f}" for x, d in devs.items()),
             f"+-{TOLERANCE} of each reading, every seed")
        _direction(gate, var, [p["lp_worst"]["mean"] for p in rows])

    _against_u4(gate, newest_result, points)
    walls = [p["lp_wall_s"]["max"] for p in points]
    verified = all(p["verify_ok_all"] for p in points)
    gate("U8", "LPs capped at 1 h, tables verified", max(walls) < LIMIT_S + 60 and verified,
         f"{len(converged)} of {len(points)} points optimal, slowest LP {max(walls):.0f} s, "
         f"tables verified: {verified}", f"time limit {LIMIT_S} s per LP")
    _errors(notes, panels)


def _direction(gate, var, r) -> None:
    steps = [b - a for a, b in zip(r, r[1:])]
    sign = 1 if var == "n" else -1
    against = [s for s in steps if sign * s < -NOISE]
    ok = not against and sign * (r[-1] - r[0]) > TOLERANCE
    measured = " -> ".join(f"{x:.3f}" for x in r)
    if var == "h":
        ok = ok and abs(steps[-1]) <= FLAT * abs(steps[0])
        measured += f"; last step / first step {steps[-1] / steps[0]:.2f}"
    gate("U8", f"Figure 11 {var} panel direction", ok, measured,
         f"r {DIRECTION[var]} ({NOISE} noise per step" + (f", last step <= {FLAT} x first)" if var == "h" else ")"))


def _against_u4(gate, newest_result, points) -> None:
    """The default point uses U4's graph and traffic seeds, so its LPs must repeat U4's."""
    u4 = newest_result("u4-oversub-l")
    default = next(p for p in points if len(p["panel_x"]) == len(VARIABLES))
    if u4 is None:
        gate("U8", "default point repeats U4", False, "no u4-oversub-l result", "run experiments/u4-oversub-l.yaml")
        return
    theirs = {s["seed"]: [m["lp"]["r"] for m in s["matrices"]] for s in u4["result"]["cases"]["L"]["per_seed"]}
    diffs = [abs(r - theirs[s["seed"]][k]) for s in default["per_seed"] for k, r in enumerate(s["r"])]
    gate("U8", "default point repeats U4's LPs", max(diffs) <= 1e-4,
         f"{len(diffs)} LPs, max |r - U4 r| {max(diffs):.1e}", "<= 1e-4 (PDLP KKT tolerance 1e-5)")


def _errors(notes, panels) -> None:
    """Model minus LP per variable, beside the paper's own model-curve minus RNG-curve readings."""
    for var, rows in panels.items():
        model = {p[var]: p["model_minus_lp"] for p in rows}
        paper = {x: FIGURE11_MODEL_READINGS[var][x] - y for x, y in FIGURE11_RNG_READINGS[var].items()}
        line = (f"U8 Model 7.3 - LP, {var} panel: " + ", ".join(f"{x}: {e:+.3f}" for x, e in model.items())
                + f"; max |err| {max(map(abs, model.values())):.3f}, mean {sum(model.values()) / len(model):+.3f}"
                + f". Paper model - RNG readings: max |err| {max(map(abs, paper.values())):.2f}")
        if var == "n":
            fn7 = {p[var]: p["footnote7_minus_lp"] for p in rows}
            line += (". Footnote 7 - LP: " + ", ".join(f"{x}: {e:+.3f}" for x, e in fn7.items())
                     + f"; max |err| {max(map(abs, fn7.values())):.3f}")
        notes.append(line)
