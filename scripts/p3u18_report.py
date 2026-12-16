"""Tables for phase3/notes/u18.md from the newest P3-U18 record and the P3-U14 record it pins.

Usage: uv run python scripts/p3u18_report.py [results/p3u18-unrestricted-flow/<run>/result.json]

Everything here is descriptive. Verdicts come from the record, which scripts/gate_units/p3u18.py audits.
"""

import json
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
NAME = "p3u18-unrestricted-flow"
EPS = Fraction(1, 10**4)


def spread(values):
    values = [float(v) for v in values]
    return {"mean": mean(values), "min": min(values), "max": max(values)}


def u14_pass(case):
    u14 = case["inputs"]["u14"]
    return max(u14[k] for k in ("r", "r_dual", "r_feasible", "r_split")) <= 1 + float(EPS)


def relay_use(case, centers):
    """Per outside case: load on relay out- and in-arcs, and flow that passes through a relay."""
    out_load, in_load, through = defaultdict(Fraction), defaultdict(Fraction), Fraction(0)
    src = sorted({int(p.split("@")[1].split(".")[0]) for p in case["certificate"]["paths"]})
    for text in case["certificate"]["paths"]:
        items = [item.split("@") for item in text.split(";") if item]
        weights = [Fraction(w) for w, _ in items]
        scale = Fraction(case["inputs"]["demand"]) / sum(weights)
        for w, (_, nodes) in zip(weights, items):
            path = [int(v) for v in nodes.split(".")]
            for u, v in zip(path, path[1:]):
                if u in centers:
                    out_load[u] += w * scale
                if v in centers:
                    in_load[v] += w * scale
            through += w * scale * sum(1 for v in path[1:-1] if v in centers)
    return out_load, in_load, through, src


def analyse(record, u14):
    cases = record["result"]["cases"]
    by = {(c["seed"], c["policy"], c["draw"]): c for c in cases}
    centers = {(c["seed"], c["policy"]): set(c["plan"]["centers"]) for c in u14["result"]["cases"] if c["racks"] == 16}
    out = {"summary": record["result"]["summary"], "policies": {}}
    for policy in ("full", "outside", "inside"):
        rows = [c for c in cases if c["policy"] == policy]
        pairs = [(c, by[(c["seed"], "full", c["draw"])]) for c in rows]
        transitions = Counter((("pass" if u14_pass(c) else "fail"), c["verdict"]) for c in rows)
        out["policies"][policy] = {
            "r_up": spread(Fraction(c["r_up"]) for c in rows),
            "r_lo": spread(Fraction(c["r_lo"]) for c in rows),
            "gap_max": max(float(Fraction(c["r_up"]) - Fraction(c["r_lo"])) for c in rows),
            "ratio_full": spread(Fraction(c["r_up"]) / Fraction(f["r_up"]) for c, f in pairs),
            "u14_r_split": spread(c["inputs"]["u14"]["r_split"] for c in rows),
            "split_minus_r": spread(c["inputs"]["u14"]["r_split"] - float(Fraction(c["r_up"])) for c in rows),
            "split_over_r": spread(c["inputs"]["u14"]["r_split"] / float(Fraction(c["r_up"])) for c in rows),
            "u14_ratio_full": spread(c["inputs"]["u14"]["r_split"] / f["inputs"]["u14"]["r_split"] for c, f in pairs),
            "transitions": {f"{a}->{b}": n for (a, b), n in sorted(transitions.items())},
            "exact_commodities": spread(c["certificate"]["exact_commodities"] for c in rows),
            "refined": sum(c["refine"] is not None for c in rows),
            "refine_adopted": sum(bool(c["refine"] and c["refine"].get("adopted")) for c in rows),
        }
        if policy == "outside":
            relay = []
            for c in rows:
                roots = centers[(c["seed"], "outside")]
                out_load, in_load, through, _ = relay_use(c, roots)
                relay.append({"seed": c["seed"], "draw": c["draw"],
                              "out_min": float(min(out_load.get(r, 0) for r in roots)),
                              "in_min": float(min(in_load.get(r, 0) for r in roots)),
                              "through": float(through)})
            out["policies"][policy]["relays"] = relay
    stats = [c["stats"] for c in cases] + [c["refine"]["stats"] for c in cases if c["refine"]]
    out["solver"] = {"lps": len(stats), "solve_s_total": sum(s["solve_s"] for s in stats),
                     "solve_s_max": max(s["solve_s"] for s in stats),
                     "peak_rss_mb_max": max(s["peak_rss_mb"] for s in stats),
                     "ipm_iterations": spread(s["ipm_iterations"] for s in stats),
                     "crossover_iterations": spread(s["crossover_iterations"] for s in stats),
                     "statuses": dict(Counter(c["status"] for c in cases)),
                     "refine_statuses": dict(Counter(c["refine"]["status"] for c in cases if c["refine"])),
                     "columns": spread(c["size"]["columns"] for c in cases),
                     "paths": spread(c["paths"] for c in cases)}
    return out


def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else max((ROOT / "results" / NAME).glob("*/result.json"))
    record = json.loads(path.read_text())
    u14 = json.loads((ROOT / record["config"]["source"]["record"]).read_text())
    print(path)
    print(json.dumps(analyse(record, u14), indent=1))


if __name__ == "__main__":
    main(sys.argv)
