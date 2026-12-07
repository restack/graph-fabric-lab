"""U7 gates: ShuffleBox plant constraints, the L and S2 comparison with random regular graphs,
and Figure 7 p=16 CDF(3) from the U2 path_length kind on the ShuffleBox graph.

Run first:
    uv run rnglab run experiments/u7-shufflebox.yaml
    uv run rnglab run experiments/u7-path-length.yaml

Comparison rows pass when both graphs were measured on every seed and every Spraypoint table
passed the verifier; their numbers are the comparison. The one comparison with a criterion is
the paper's claim of equal spectral gap (section 6, p.7), checked degree-free as
lambda / 2 sqrt(mean degree - 1) within 0.05 of the random regular graph's.
"""

PAPER_PORTS = {"d_r": 32, "f_r": 4, "d_c": 4, "f_c": 32}  # section 6, p.6
PLANT_CHECKS = ["cport_slots_not_full_bipartite", "router_rport_count", "router_outside_its_room"]
TRUNK_CHECKS = ["trunk_not_symmetric", "trunk_inside_one_room"]
ACCOUNTING_CHECKS = ["lane_not_ending_one_path", "arc_not_its_path_routers", "edges_not_links",
                     "degree_not_d_minus_idle_lanes"]
COMPARED = ["L", "S2"]
FIGURE7_P16_CDF3 = 0.92  # phase0/paper-unknowns.md section 10, reading precision 0.015 (as the U2 gate)


def check(gate, newest_result, notes) -> None:
    record = newest_result("u7-shufflebox")
    if record is None:
        gate("U7", "u7-shufflebox run", False, "no result.json", "run experiments/u7-shufflebox.yaml")
    else:
        _constraints(gate, record)
        _comparison(gate, notes, record)
    _figure7(gate, notes, newest_result)


def _constraints(gate, record) -> None:
    cases = record["result"]["cases"]
    seeds = len(record["seeds"])
    audits = {name: c["audit"] for name, c in cases.items()}

    bad = [name for name, a in audits.items()
           if a["geometry"] != PAPER_PORTS or not a["geometry_same_all"] or any(a["violations"][k] for k in PLANT_CHECKS)]
    gate("U7", "ShuffleBox ports, router r-ports", not bad,
         f"{len(cases)} cases x {seeds} seeds: d_r 32 x f_r 4 = d_c 4 x f_c 32; every router d/4 r-ports "
         f"in its room; failing: {bad or 'none'}", "32/4/4/32 (section 6), full bipartite")

    bad = [name for name, a in audits.items() if any(a["violations"][k] for k in TRUNK_CHECKS)]
    trunks = ", ".join(f"{name} {a['trunks_per_room_pair'][0]}-{a['trunks_per_room_pair'][1]}" for name, a in audits.items())
    gate("U7", "c-port trunks between rooms", not bad,
         f"trunks per room pair: {trunks}; failing: {bad or 'none'}", "symmetric, never inside a room, alpha*C*d_c/R")

    bad = [name for name, a in audits.items() if a["violations"]["enabled_path_over_limit"] or a["max_connectors_enabled"] > 7]
    limits = ", ".join(f"{name} {a['max_connectors_enabled']}/{a['max_connectors_any']} "
                       f"({a['paths']['too_long']['mean']:.0f} off)" for name, a in audits.items())
    gate("U7", "connectors per enabled path", not bad,
         f"max enabled/any, disabled paths per seed: {limits}", "<= 7 (section 6), Figure 6c = 7")

    for name in COMPARED:
        a = audits[name]
        ok = not any(a["violations"][k] for k in ACCOUNTING_CHECKS)
        lost = ", ".join(f"{k} {a['paths'][k]['mean']:.0f}" for k in ("parallel", "self_loop", "too_long"))
        gate("U7", f"{name} degree vs d={cases[name]['d']}", ok,
             f"mean {_stat(a['degree_mean'])}, min {a['degree_min']}, max {a['degree_max']}; idle paths per seed: {lost}",
             "degree = d - idle lanes for every router")


def _comparison(gate, notes, record) -> None:
    cases = record["result"]["cases"]
    for name in COMPARED:
        case = cases[name]
        sb, rr = case["shufflebox"], case["random_regular"]
        ratio_gap = abs(sb["lambda_over_ramanujan"]["mean"] - rr["lambda_over_ramanujan"]["mean"])
        gate("U7", f"{name} spectral gap", ratio_gap <= 0.05,
             f"gap {_stat(sb['spectral_gap'])}, lambda/2sqrt(d-1) {_stat(sb['lambda_over_ramanujan'])}",
             f"random_regular gap {_stat(rr['spectral_gap'])}, ratio {_stat(rr['lambda_over_ramanujan'])}; ratio +-0.05")
        gate("U7", f"{name} diameter, mean distance", sb["connected_all"] and rr["connected_all"],
             f"diameter {_stat(sb['diameter'], 0)}, mean {_stat(sb['mean_distance'])}",
             f"random_regular {_stat(rr['diameter'], 0)}, {_stat(rr['mean_distance'])}")
        for p, sp in sb["spraypoint"].items():
            rp = rr["spraypoint"][p]
            ok = sp["verify_ok_all"] and rp["verify_ok_all"]
            gate("U7", f"{name} p={p} levels", ok, _levels(sp), f"random_regular {_levels(rp)}")
            gate("U7", f"{name} p={p} path length", ok, _lengths(sp), f"random_regular {_lengths(rp)}")
    for name, case in cases.items():
        if name in COMPARED:
            continue
        sb, a = case["shufflebox"], case["audit"]
        cdf3 = {p: sp["cdf"]["3"]["mean"] for p, sp in sb["spraypoint"].items()}
        notes.append(f"U7 {name} {case['shufflebox_args']}: degree {a['degree_mean']['mean']:.2f}, "
                     f"parallel {a['paths']['parallel']['mean']:.0f}, too long {a['paths']['too_long']['mean']:.0f}, "
                     f"gap {sb['spectral_gap']['mean']:.2f}, mean distance {sb['mean_distance']['mean']:.4f}, "
                     f"CDF(3) {', '.join(f'p={p} {v:.4f}' for p, v in cdf3.items())}")


def _figure7(gate, notes, newest_result) -> None:
    record = newest_result("u7-path-length")
    if record is None:
        gate("U7", "u7-path-length run", False, "no result.json", "run experiments/u7-path-length.yaml")
        return
    cases = record["result"]["cases"]
    base = newest_result("u2-path-length")
    refs = []
    for label, case in (("random_regular", "L-p16"), ("configuration_model", "L-p16-cm")):
        if base and case in base["result"]["cases"]:
            refs.append(f"{label} {base['result']['cases'][case]['variants']['default']['cdf']['3']['mean']:.4f}")
    run = cases["L-p16-shufflebox"]["variants"]["default"]
    cdf3 = run["cdf"]["3"]
    ok = run["verify_ok_all"] and abs(cdf3["min"] - FIGURE7_P16_CDF3) <= 0.015 and abs(cdf3["max"] - FIGURE7_P16_CDF3) <= 0.015
    gate("U7", "Figure 7 p=16 CDF(3) on shufflebox", ok, f"{_stat(cdf3, 4)}, {len(record['seeds'])} seeds",
         f"{FIGURE7_P16_CDF3} +-0.015 (figure); {', '.join(refs)}; pixel re-read 0.925")
    p2 = cases["L-p2-shufflebox"]["variants"]["default"]["cdf"]
    notes.append("U7 Figure 7 p=2 on shufflebox (not a gate): CDF(1..4) "
                 + " / ".join(f"{p2[str(k)]['mean']:.4f}" for k in range(1, 5)) + " against the reading 0.00/0.06/0.19/1.00")


def _stat(s: dict, digits: int = 3) -> str:
    return f"{s['mean']:.{digits}f} [{s['min']:.{digits}f}, {s['max']:.{digits}f}]"


def _levels(sp: dict) -> str:
    return ", ".join(f"{k} {v['mean']:.1f}" for k, v in sp["levels"].items())


def _lengths(sp: dict) -> str:
    pmf = sp["pmf"]
    hops = " ".join(f"{k}:{100 * pmf[k]['mean']:.2f}" for k in sorted(pmf, key=int) if int(k) >= 1)
    return f"% by hops {hops}; mean {sp['mean_length']['mean']:.3f}"
