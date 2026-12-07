"""P2-U1 gates (phase2/PLAN.md section 2): random link failures against the NANOG 98 slide.

Run first:
    uv run rnglab run experiments/p2u1-link-failures.yaml

Fixed before the full run (.audit/p2u1.tsv, phase "gates"), all on LP r at x = 0.3 under the
normalization `link_failures.choose` picks:
- direction, per panel: the fat tree's min-max band is wider than RNG's and its mean is higher;
- value, per panel and fabric: |our mean - slide reading| <= 0.04. The slide's RNG and fat-tree
  means at 0.3 are 0.09 apart, so 0.04 keeps the two windows disjoint: a pass says which
  fabric's curve we reproduce. It is 8 times the reading precision (+-0.005);
- every LP Optimal and under 1 h.
"""

from rnglab.experiments.link_failures import FABRICS, NORMALIZATIONS, SLIDE, choose

X = 0.3
TOL = 0.04
LP_HOUR = 3600.0


def check(gate, newest_result, notes) -> None:
    record = newest_result("p2u1-link-failures")
    if record is None:
        gate("P2-U1", "p2u1-link-failures run", False, "no result.json", "run experiments/p2u1-link-failures.yaml")
        return
    res = record["result"]
    choice = choose(res["curves"], X)  # the rule as fixed, also for runs stored before 5c0d16c
    norm = choice["normalization"]
    at = {(panel, fabric): next(p for p in pts if p["x"] == X)
          for panel, by_fabric in res["curves"].items() for fabric, pts in by_fabric.items()}

    for panel in res["curves"]:
        ft, rng = (at[(panel, f)]["lp"][norm] for f in FABRICS)
        widths = [p["max"] - p["min"] for p in (ft, rng)]
        gate("P2-U1", f"direction at x={X}, {panel}", widths[0] > widths[1] and ft["mean"] > rng["mean"],
             f"({norm}) fat tree {_stat(ft)} width {widths[0]:.3f}; RNG {_stat(rng)} width {widths[1]:.3f}",
             "fat-tree band wider and mean higher than RNG's")
    for panel in res["curves"]:
        for fabric in FABRICS:
            mean = at[(panel, fabric)]["lp"][norm]["mean"]
            slide = SLIDE[panel][fabric][-1]
            gate("P2-U1", f"value at x={X}, {panel} {fabric}", abs(mean - slide) <= TOL,
                 f"({norm}) mean {mean:.3f}, slide {slide:.3f}, gap {mean - slide:+.3f}", f"|gap| <= {TOL}")

    lp = res["lp"]
    gate("P2-U1", "every LP Optimal and under 1 h", lp["status"] == ["Optimal"] and lp["wall_s"]["max"] < LP_HOUR,
         f"{lp['count']} LPs, status {lp['status']}, wall max {lp['wall_s']['max']:.0f} s, "
         f"{record['config']['workers']} concurrent, peak RSS {lp['peak_rss_mb_max']:.0f} MB",
         "all Optimal, each < 3600 s")

    distance = choice["distance"]
    notes.append(f"P2-U1 normalization {norm} chosen (stored run: {res['choice']['normalization']}); largest "
                 f"|mean - slide| at x={X}: " + ", ".join(f"{c} {distance[c]:.4f}" for c in NORMALIZATIONS))
    for panel in res["curves"]:
        line = ", ".join(f"{fabric} " + " / ".join(f"{c} {at[(panel, fabric)]['ecmp'][c]['mean']:.2f}"
                                                   for c in NORMALIZATIONS) for fabric in FABRICS)
        notes.append(f"P2-U1 ECMP r / ideal at x={X}, {panel}: {line}")
    checks = res["checks"]
    notes.append(f"P2-U1 {len(res['states'])} failure states and {len(res['regular_graphs'])} regular graphs: "
                 f"verify ok={checks['verify_ok_all']}, lost demand max {checks['lost_demand_max']:.2g}, "
                 f"{res['trials']} draws per fraction")


def _stat(s: dict) -> str:
    return f"{s['mean']:.3f} [{s['min']:.3f}, {s['max']:.3f}]"
