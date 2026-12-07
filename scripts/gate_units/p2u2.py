"""P2-U2 gates (phase2/PLAN.md section 2): correlated failures against random links, H5.

Run first:
    uv run rnglab run experiments/p2u2-correlated-failures.yaml

Every number here is recomputed from the stored per-scenario records, not read from the
experiment's summary table. The H5 rule is the one registered in .audit/p2u2.tsv before the run.
"""

import numpy as np

EXPERIMENT = "p2u2-correlated-failures"
LP_HOUR = 3600.0
LP_TOL = 1e-4

# Fixed unit sizes at this scale (phase0/paper-unknowns.md 6.2, fattree.topology): links per unit.
LINKS_PER_UNIT = {"trunk": 32, "agg": 128, "spine": 128, "pod": 24 * 64 + 16 * 32}
TORS_PER_ROOM = 96

# The registered H5 rule (.audit/p2u2.tsv, "PRE-REGISTERED H5 RULE").
BANDS = {"10%": {"rng": [("tor", 48), ("box", 26), ("trunk", 96)],
                 "fat_tree": [("agg", 64), ("spine", 64), ("pod", 4)]},
         "20%": {"rng": [("tor", 96), ("box", 52), ("trunk", 192), ("panel", 1), ("room", 1)],
                 "fat_tree": [("agg", 128), ("spine", 128), ("pod", 8)]}}
THRESHOLD = 0.05
SINGLE = {"rng": ("tor", "box", "trunk", "panel", "room"), "fat_tree": ("agg", "spine", "pod")}
STRAND_MIN = 0.01


def check(gate, newest_result, notes) -> None:
    record = newest_result(EXPERIMENT)
    if record is None:
        gate("P2-U2", f"{EXPERIMENT} run", False, "no result.json", f"run experiments/{EXPERIMENT}.yaml")
        return
    res = record["result"]
    records = res["records"]
    _units(gate, records)
    _lp(gate, records, record)
    _h5(gate, notes, records)
    _stranding(gate, notes, records)
    _min_cut(gate, notes, records, res["min_cut_pairs"])
    _table(notes, res["table"])


def _units(gate, records):
    bad = []
    for r in records:
        name = f"{r['fabric']}/{r['model']}{'~random' if r['twin'] else ''}/k{r['size']}/t{r['trial']}"
        if r["twin"]:
            ok = r["lost_links"] == r["correlated_lost_links"] and r["failed_nodes"] == 0
        else:
            ok = r["lost_links"] == r["expected_links"]
            if r["model"] in LINKS_PER_UNIT:
                ok &= r["lost_links"] == LINKS_PER_UNIT[r["model"]] * r["size"]
            if r["model"] == "box":
                ok &= r["lost_links"] <= 128 * r["size"]
            if r["model"] == "tor":
                ok &= r["failed_nodes"] == r["size"]
            if r["model"] == "panel":
                ok &= r["isolated_endpoints"] == TORS_PER_ROOM * r["size"] and r["failed_nodes"] == 0
            if r["model"] == "room":
                ok &= r["failed_nodes"] == TORS_PER_ROOM * r["size"]
            if r["model"] == "none":
                ok &= r["lost_links"] == 0
        if not ok:
            bad.append(name)
    twins = sum(r["twin"] for r in records)
    gate("P2-U2", "failure units fail what their definition says", not bad,
         f"{len(records) - twins} unit scenarios: lost links == fiber-path or switch recount; trunk 32, agg 128, "
         f"spine 128, pod 2048 links per unit; panel isolates and room kills 96 ToRs per room; {twins} random twins "
         f"fail the same link count; failing: {bad[:5] or 'none'}",
         "every scenario")
    unverified = [f"{r['fabric']}/{r['model']}/k{r['size']}" for r in records if not r["verify_ok"]]
    gate("P2-U2", "rebuilt routing verifies after every failure", not unverified,
         f"{len(records)} routings (Spraypoint p=13 h=2, ECMP shortest path), failing: {unverified[:5] or 'none'}",
         "verify ok")


def _lp(gate, records, record):
    statuses = sorted({r["lp"]["status"] for r in records})
    walls = [r["lp"]["wall_s"] for r in records]
    feasible = max(r["lp"]["r_feasible"] / r["lp"]["r"] for r in records)
    cols = [r["lp"]["columns"] for r in records]
    gate("P2-U2", "LP Optimal and under 1 h", statuses == ["Optimal"] and max(walls) < LP_HOUR and feasible <= 1 + LP_TOL,
         f"{len(records)} LPs, status {statuses}, wall {min(walls):.0f}-{max(walls):.0f} s "
         f"({record['config']['workers']} concurrent), {min(cols) / 1e6:.2f}-{max(cols) / 1e6:.2f}M columns, "
         f"r_feasible/r max {feasible:.6f}, run {record['elapsed_s'] / 60:.0f} min",
         f"all Optimal, each < {LP_HOUR:.0f} s, r_feasible/r <= 1 + {LP_TOL:g}")


def penalty(records, fabric, model, size):
    """Per trial (r_unit - r_random) / r0, and the unit's and twin's relative r increases."""
    r0 = {r["trial"]: r["lp"]["r"] for r in records if r["fabric"] == fabric and r["model"] == "none"}
    pick = {(r["twin"], r["trial"]): r for r in records if (r["fabric"], r["model"], r["size"]) == (fabric, model, size)}
    trials = sorted(r0)
    unit = [pick[(False, t)]["lp"]["r"] / r0[t] - 1 for t in trials if (False, t) in pick]
    twin = [pick[(True, t)]["lp"]["r"] / r0[t] - 1 for t in trials if (True, t) in pick]
    gaps = [u - w for u, w in zip(unit, twin)]
    lost = [pick[(False, t)]["lost_fraction"] for t in trials if (False, t) in pick]
    return {"gaps": gaps, "unit": unit, "twin": twin, "lost": lost, "complete": len(gaps) == len(trials) > 0}


def h5_verdict(records) -> dict:
    bands = {}
    for band, sides in BANDS.items():
        cells = {fabric: {f"{m}{k}": penalty(records, fabric, m, k) for m, k in models} for fabric, models in sides.items()}
        means = {fabric: {name: float(np.mean(c["gaps"])) for name, c in cs.items()} for fabric, cs in cells.items()}
        best_rng = max(means["rng"], key=means["rng"].get)
        best_ft = max(means["fat_tree"], key=means["fat_tree"].get)
        p_rng, p_ft = means["rng"][best_rng], means["fat_tree"][best_ft]
        every = min(cells["rng"][best_rng]["gaps"]) > 0
        bands[band] = {"cells": cells, "means": means, "best_rng": best_rng, "best_ft": best_ft,
                       "holds": p_rng >= THRESHOLD and every and p_rng > p_ft, "every_trial": every,
                       "complete": all(c["complete"] for cs in cells.values() for c in cs.values())}
    return {"bands": bands, "holds": any(b["holds"] for b in bands.values()),
            "complete": all(b["complete"] for b in bands.values())}


def _h5(gate, notes, records):
    verdict = h5_verdict(records)
    parts = []
    for band, b in verdict["bands"].items():
        p_rng, p_ft = b["means"]["rng"][b["best_rng"]], b["means"]["fat_tree"][b["best_ft"]]
        parts.append(f"{band}: worst RNG {b['best_rng']} {100 * p_rng:+.1f} pts (every trial >0: {b['every_trial']}), "
                     f"worst FT {b['best_ft']} {100 * p_ft:+.1f} pts -> {'holds' if b['holds'] else 'no'}")
        for fabric, cs in b["cells"].items():
            for name, c in cs.items():
                notes.append(f"P2-U2 H5 {band} {fabric} {name}: lost {100 * np.mean(c['lost']):.1f}%, r/r0-1 unit "
                             f"{_pts(c['unit'])}, random twin {_pts(c['twin'])}, penalty {_pts(c['gaps'])}")
    word = "HOLDS" if verdict["holds"] else "REJECTED on r"
    gate("P2-U2", "H5 verdict, pre-registered rule", verdict["complete"], f"H5 {word}. " + "; ".join(parts),
         f"rule evaluable on every trial of every cell; holds iff worst RNG penalty >= {100 * THRESHOLD:.0f} pts, >0 in every "
         f"trial, and > worst FT penalty in one band")


def _stranding(gate, notes, records):
    def strands(fabric, model, twin):
        rows = [r for r in records if (r["fabric"], r["model"], r["size"], r["twin"]) == (fabric, model, 1, twin)]
        return [r["demand"]["stranded"] / (1 - r["demand"]["dead"]) for r in sorted(rows, key=lambda r: r["trial"])]

    rng = {m: (strands("rng", m, False), strands("rng", m, True)) for m in SINGLE["rng"]}
    ft = {m: strands("fat_tree", m, False) for m in SINGLE["fat_tree"]}
    rng_ok = [m for m, (unit, twin) in rng.items() if unit and min(unit) >= STRAND_MIN and max(twin) == 0]
    ft_clean = all(max(v) == 0 for v in ft.values())
    holds = bool(rng_ok) and ft_clean
    measured = ", ".join(f"RNG {m} {100 * min(u):.1f}-{100 * max(u):.1f}% (twin max {100 * max(w):.2f}%)"
                         for m, (u, w) in rng.items())
    measured += "; " + ", ".join(f"FT {m} {100 * max(v):.2f}%" for m, v in ft.items())
    gate("P2-U2", "H5-stranding (secondary), single unit", all(rng[m][0] for m in rng),
         f"{'HOLDS' if holds else 'does not hold'} via {rng_ok or 'no RNG unit'}: stranded live demand {measured}",
         f"reported: some RNG k=1 unit strands >= {100 * STRAND_MIN:.0f}% of live demand in every trial, its twin "
         "none, no FT k=1 unit any")


def _min_cut(gate, notes, records, pairs):
    sampled = all(r["min_cut"]["pairs"] == pairs and r["min_cut"]["pairs"] > r["min_cut"]["dead_pairs"] for r in records)
    gate("P2-U2", "min cut tables produced", sampled,
         f"{len(records)} scenarios x {pairs} uniform ordered ToR pairs per trial (same pairs in every scenario of a "
         "trial), Spraypoint p=13 h=2 on RNG, ECMP shortest path on the fat tree",
         "every scenario has a live-pair distribution")
    for band, sides in BANDS.items():
        for fabric, models in sides.items():
            for model, size in [("none", 0), *models]:
                rows = [r for r in records if (r["fabric"], r["model"], r["size"], r["twin"]) == (fabric, model, size, False)]
                twins = [r for r in records if (r["fabric"], r["model"], r["size"], r["twin"]) == (fabric, model, size, True)]
                if model == "none" and band != "10%":
                    continue
                line = f"P2-U2 min cut {band} {fabric} {model}{size or ''}: {_cut(rows)}"
                if twins:
                    line += f" | random twin {_cut(twins)}"
                notes.append(line)


def _cut(rows):
    def mean(key, sub=None):
        return float(np.mean([r["min_cut"][key] if sub is None else r["min_cut"][sub][key] for r in rows]))

    return (f"mean {mean('mean'):.1f}, q05 {mean('q05'):.1f}, median {mean('median'):.1f}, min "
            f"{min(r['min_cut']['min'] for r in rows)}, pairs that lost a path {100 * mean('lost_any', 'change'):.0f}%, "
            f"lost >= 1/4 {100 * mean('lost_quarter', 'change'):.1f}%, dead pairs {mean('dead_pairs'):.0f}")


def _table(notes, table):
    for row in table:
        line = (f"P2-U2 r {row['fabric']} {row['model']} k={row['size']}: lost {100 * row['lost_fraction']['mean']:.2f}%, "
                f"LP r {_spread(row['r'])}, ECMP r {_spread(row['ecmp_r'])}, dead {100 * row['dead']['mean']:.1f}%, "
                f"stranded {100 * row['stranded']['mean']:.1f}%")
        if "random" in row:
            line += f" | random twin LP r {_spread(row['random']['r'])}, penalty {_pts_spread(row['penalty'])}"
        notes.append(line)


def _spread(s):
    return f"{s['mean']:.3f} [{s['min']:.3f}, {s['max']:.3f}]"


def _pts_spread(s):
    return f"{100 * s['mean']:+.1f} [{100 * s['min']:+.1f}, {100 * s['max']:+.1f}] pts"


def _pts(values):
    return f"{100 * np.mean(values):+.1f} [{100 * min(values):+.1f}, {100 * max(values):+.1f}] pts"
