"""P2-U1b gates: fat-tree pod-size sensitivity under random link failures.

Run first:
    uv run rnglab run experiments/p2u1b-pod-size.yaml

Fixed before the full run (.audit/p2u1b.tsv, phase "gates"):
- the cut bound (pod_size_failures.pod_cut: pod, ToR and intra-pod pair cuts) equals the LP:
  max |LP r / bound - 1| <= 1e-3 over the checked states;
- the 512-uplink curve (24 ToRs per pod, P2-U1's fat tree) reproduces P2-U1's matchings fat-tree
  LP mean under (a) at x = 0.3 within 0.01;
- the curves are ordered by pool size: at every x > 0 the (a) mean falls strictly as the pod's
  uplink pool grows.
"""

X = 0.3
LP_TOL = 1e-3
U1_TOL = 0.01
U1_POOL = 512


def check(gate, newest_result, notes) -> None:
    record = newest_result("p2u1b-pod-size")
    if record is None:
        gate("P2-U1b", "p2u1b-pod-size run", False, "no result.json", "run experiments/p2u1b-pod-size.yaml")
        return
    res = record["result"]
    lp = res["lp_check"]
    worst = max(lp, key=lambda c: abs(c["rel_gap"]))
    ok = abs(worst["rel_gap"]) <= LP_TOL and all(c["status"] == "Optimal" and c["verify_ok"] for c in lp)
    gate("P2-U1b", "cut bound = LP", ok,
         f"{len(lp)} states, max |LP/bound - 1| {abs(worst['rel_gap']):.1e} (t={worst['tors_per_pod']}, "
         f"x={worst['x']}, k={worst['trial']}), status {sorted({c['status'] for c in lp})}", f"<= {LP_TOL:g}, Optimal")

    built = sorted((s for s in res["sizes"] if s["accepted"]), key=lambda s: s["uplinks_per_pod"])
    at = {s["uplinks_per_pod"]: next(p for p in res["curves"][str(s["tors_per_pod"])] if p["x"] == X)["a"]
          for s in built}
    u1 = newest_result("p2u1-link-failures")
    u1_mean = next(p for p in u1["result"]["curves"]["matchings"]["fat_tree"] if p["x"] == X)["lp"]["a"]["mean"]
    gap = at[U1_POOL]["mean"] - u1_mean
    gate("P2-U1b", f"pool {U1_POOL} reproduces P2-U1 at x={X}", abs(gap) <= U1_TOL,
         f"{at[U1_POOL]['mean']:.4f} over {res['trials']} draws vs P2-U1 LP {u1_mean:.4f}, gap {gap:+.4f}",
         f"|gap| <= {U1_TOL}")

    bad = [p0["x"] for p0 in res["curves"][str(built[0]["tors_per_pod"])] if p0["x"] > 0 and not all(
        _mean(res, a, p0["x"]) > _mean(res, b, p0["x"]) for a, b in zip(built, built[1:]))]
    gate("P2-U1b", "curves ordered by pool size", not bad,
         f"pools {[s['uplinks_per_pod'] for s in built]}, out of order at x {bad or 'none'}",
         "mean falls as the pool grows at every x > 0")

    notes.append(f"P2-U1b at x={X} (a): " + ", ".join(
        f"pool {p} {s['mean']:.3f} [{s['min']:.3f}, {s['max']:.3f}]" for p, s in at.items()))
    close = res["closest"]
    notes.append(f"P2-U1b closest to the slide: {close} ToRs per pod, max |mean - slide| "
                 f"{res['slide_distance'][str(close)]['max_abs_gap']:.3f}; model fit {res['model_fit']}")


def _mean(res: dict, size: dict, x: float) -> float:
    return next(p for p in res["curves"][str(size["tors_per_pod"])] if p["x"] == x)["a"]["mean"]
