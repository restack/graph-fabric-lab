"""U3 gates: the F.3 table (operator decision D1), Figure 12 at L, and the §3 table-size
count. phase1/notes/u3.md says how the F.3 rows map to Spraypoint settings.

Run first:
    uv run rnglab run experiments/u3-min-cut.yaml
    uv run rnglab run experiments/u3-table-size.yaml
Notes only: u3-s2-crosscheck.yaml (external cross-check), u3-k-ties.yaml (k-shortest ties).
"""

H = (1, 2, 4)
# F.3 [paper appendix F.3, p.24]: row label, Spraypoint p at d=64, pair class, values for h=1, 2, 4.
# Row p=0 is the bound for s not in Nbr(t), which does not depend on p; p=4 is Figure 12's.
F3_ROWS = [
    ("p=0", 4, "nonadjacent", (0.63, 0.86, 0.98)),
    ("p=d/4", 16, "adjacent", (0.53, 0.75, 0.75)),
    ("p=d/3", 21, "adjacent", (0.49, 0.66, 0.66)),
    ("p=d/2", 32, "adjacent", (0.39, 0.50, 0.50)),
]
D1_MARGIN = 0.05
# Figure 12 readings, +-0.5 path (phase0/paper-unknowns.md section 10).
FIG12_SPRAYPOINT = {"q1": 57.4, "median": 58.6, "q3": 59.8}
FIG12_SPRAYPOINT_CDF = {55: 0.07, 58: 0.38, 60: 0.76, 61: 0.91}
FIG12_K = {"8": {"q1": 4.4, "median": 4.9, "q3": 5.5}, "64": {"q1": 33.0, "median": 34.4, "q3": 35.9}}
SPRAYPOINT_TOL, K_TOL = 2.0, 1.0
EXTERNAL = {"adjacent": 58, "nonadjacent": 59}  # external repo medians at L, seed 561
L_CASES = ("L-rr", "L-cm")
PAPER_ENTRIES = 320_000


def check(gate, newest_result, notes) -> None:
    record = newest_result("u3-min-cut")
    if record is None:
        gate("U3", "u3-min-cut run", False, "no result.json", "run experiments/u3-min-cut.yaml")
    else:
        cases = record["result"]["cases"]
        seeds = len(record["seeds"])
        for name in L_CASES:
            _f3(gate, cases[name], name, seeds)
        for name in L_CASES:
            _figure12(gate, notes, cases[name], name, seeds)
        if "regime-rr" in cases:
            _regime_note(notes, cases["regime-rr"])
    _table_size(gate, notes, newest_result("u3-table-size"))
    _crosscheck_note(notes, newest_result("u3-s2-crosscheck"))
    _ties_note(notes, newest_result("u3-k-ties"))


def _f3(gate, case, name, seeds):
    d = case["d"]
    for label, p, cls, values in F3_ROWS:
        for h, value in zip(H, values):
            stat = case["spraypoint"][f"p{p}-h{h}"][cls]["median"]
            floor = value - D1_MARGIN
            gate("U3", f"D1 F.3 {label} h={h} {name}", stat["min"] / d >= floor - 1e-9,
                 f"{_frac(stat, d)}, p={p} {cls} median/{d}, {seeds} seeds", f">= {value:.2f} - 0.05 = {floor:.2f}")


def _figure12(gate, notes, case, name, seeds):
    sp = case["spraypoint"]["p4-h2"]
    med = sp["all"]["median"]
    target = FIG12_SPRAYPOINT["median"]
    gate("U3", f"Fig 12 Spraypoint median {name}", _within(med, target, SPRAYPOINT_TOL),
         f"{_paths(med)} of {sp['all']['pairs']['mean']:.0f} pairs, {seeds} seeds",
         f"{target} (0.916 d) +-{SPRAYPOINT_TOL:.0f}")
    for k, readings in FIG12_K.items():
        stats = case["k_shortest"][k]["all"]
        ok = all(_within(stats[q], target, K_TOL) for q, target in readings.items())
        measured = ", ".join(f"{q} {_paths(stats[q])}" for q in readings)
        gate("U3", f"Fig 12 {k}-shortest quartiles {name}", ok,
             f"{measured}; {stats['pairs']['mean']:.0f} sampled pairs/seed",
             " ".join(f"{v}" for v in readings.values()) + f" +-{K_TOL:.0f}")
    split = ", ".join(f"{cls} {_paths(sp[cls]['median'])} (external {v})" for cls, v in EXTERNAL.items())
    notes.append(f"U3 {name} mean degree {case['mean_degree']['mean']:.2f}; Spraypoint p=4 h=2 medians: {split}")
    quart = ", ".join(f"{q} {_paths(sp['all'][q])} (fig {v})" for q, v in FIG12_SPRAYPOINT.items())
    cdf = ", ".join(f"CDF({x}) {sp['all']['cdf'][str(x)]['mean']:.2f} (fig {v})" for x, v in FIG12_SPRAYPOINT_CDF.items())
    notes.append(f"U3 {name} Spraypoint curve: {quart}; {cdf}; min {_paths(sp['all']['min'])}")
    for k in FIG12_K:
        stats = case["k_shortest"][k]
        notes.append(f"U3 {name} {k}-shortest: min {_paths(stats['all']['min'])}, max {_paths(stats['all']['max'])}, "
                     f"routers/path {stats['routers_per_path']['mean']:.3f}, fewest paths found "
                     f"{stats['min_paths_found']['min']:.0f}")


def _regime_note(notes, case):
    d = case["d"]
    cells = []
    for label, p, cls, values in F3_ROWS:
        row = [f"h={h} {case['spraypoint'][f'p{p}-h{h}'][cls]['median']['mean'] / d:.3f} ({v:.2f})"
               for h, v in zip(H, values)]
        cells.append(f"{label}: " + ", ".join(row))
    notes.append(f"U3 regime-rr n={case['n']} d={d}, {case['destinations']} destinations (not a gate), "
                 "median/d (table): " + "; ".join(cells))


def _table_size(gate, notes, record):
    if record is None:
        gate("U3", "u3-table-size run", False, "no result.json", "run experiments/u3-table-size.yaml")
        return
    result, config = record["result"], record["config"]
    per_path = result["routers_per_path"]
    entries = result["k_shortest_entries"]
    gate("U3", f"8-shortest entries/router n={config['n']}", 3.5 <= per_path["min"] and per_path["max"] < 4.5,
         f"{entries['mean']:.0f} [{entries['min']:.0f}, {entries['max']:.0f}], {per_path['mean']:.3f} routers/path, "
         f"{config['pairs']} pairs x {len(record['seeds'])} seeds",
         f"{result['paper_entries']} (4kn), routers/path rounds to 4")
    sp = result["spraypoint_entries"]
    notes.append(f"U3 Spraypoint entries/router n={config['n']} p={config['spraypoint']['p']} "
                 f"h={config['spraypoint']['h']}, same count: {sp['mean']:.0f} [{sp['min']:.0f}, {sp['max']:.0f}] "
                 f"= {result['spraypoint_next_hop_entries']['mean']:.0f} next hops + "
                 f"{result['spraypoint_spray_group']['mean']:.0f} spray group; "
                 f"{entries['mean'] / sp['mean']:.1f}x fewer than 8-shortest; verify {result['spraypoint_verify_ok_all']}")


def _crosscheck_note(notes, record):
    if record is None:
        return
    sp = record["result"]["cases"]["S2"]["spraypoint"]["p4-h2"]
    means = {cls: sp[cls]["mean"] for cls in ("nonadjacent", "adjacent")}
    shown = {cls: f"{m['mean']:.2f} [{m['min']:.2f}, {m['max']:.2f}]" for cls, m in means.items()}
    notes.append(f"U3 S2 n=256 d=16 p=4 h=2 mean min cut over all pairs: non-adjacent {shown['nonadjacent']} "
                 f"(external 13.9), adjacent {shown['adjacent']} (external 12.3)")


def _ties_note(notes, record):
    """k-shortest with uniform random ties among equal-length paths, the evidence for the
    Figure 12 k-shortest gap (phase1/notes/u3.md)."""
    if record is None:
        return
    for name in L_CASES:
        for k, readings in FIG12_K.items():
            stats = record["result"]["cases"][name]["k_shortest"][k]["all"]
            quart = ", ".join(f"{q} {_paths(stats[q])} (fig {v})" for q, v in readings.items())
            notes.append(f"U3 {name} {k}-shortest with uniform ties (not a gate): {quart}")


def _within(stat, target, tol):
    return abs(stat["min"] - target) <= tol and abs(stat["max"] - target) <= tol


def _paths(stat):
    return f"{stat['mean']:.1f} [{stat['min']:.1f}, {stat['max']:.1f}]"


def _frac(stat, d):
    return f"{stat['mean'] / d:.3f} [{stat['min'] / d:.3f}, {stat['max'] / d:.3f}]"
