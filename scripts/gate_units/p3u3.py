"""P3-U3 gates (phase3/PLAN.md section 3): uet-htsim with GraphSwitch against the static numbers.

Run first (about 2 min, needs third_party/uet-htsim/build.sh):
    uv run rnglab run experiments/p3u3-htsim-validation.yaml

Tolerances were fixed in .audit/p3u3.tsv before the full run. V1-V5 gate the simulator: does
it forward by the routing tables, and does the link the model makes hottest fill with the flows
the model puts there. How a transport shares that link among flows is a transport result, so the
per-flow rates and the brief's spray-versus-single reading of (ii) are notes, not gates.
"""

import numpy as np

UNIT = "P3-U3"
SPLIT_TOL = 0.03  # V3: 32768 entropy values, about 1.5% sampling error per first-hop link
SHARE_TOL = 0.10  # V4, V5: trim and retransmitted bytes a bottleneck carries that sinks do not count
AGG_TOL = 0.05  # V5: fat-tree mean rate against the even-split max-min mean
SINGLE = ("single-1", "single-4", "single-16")
SPRAY = "oblivious-32768"


def check(gate, newest_result, notes) -> None:
    record = newest_result("p3u3-htsim-validation")
    if record is None:
        gate(UNIT, "p3u3-htsim-validation run", False, "no result.json", "run experiments/p3u3-htsim-validation.yaml")
        return
    result = record["result"]
    runs = result["records"]
    seeds = sorted(record["seeds"])

    illegal = sum(r["forwarding"]["illegal"] for r in runs)
    gate(UNIT, "V1 forwarding follows the routing", illegal == 0,
         f"{illegal} illegal (flow, link) entries over {len(runs)} runs", "0: spray only at the source, else next hops")
    single = [r for r in runs if r["mode"] in SINGLE]
    multi = sum(r["forwarding"]["multipath"] for r in single)
    gate(UNIT, "V2 one entropy is one path", multi == 0,
         f"{multi} multipath connections over {len(single)} runs ({', '.join(SINGLE)})", "0")

    for fabric in sorted({r["fabric"] for r in runs}):
        mine = [r for r in runs if r["fabric"] == fabric]
        spray = [r for r in mine if r["mode"] == SPRAY]
        gaps = [r["forwarding"]["peak_load"] / r["static"]["ecmp_r"] - 1 for r in spray]
        gate(UNIT, f"V3 {fabric} spray split = ECMP even split",
             sorted(r["seed"] for r in spray) == seeds and _within(gaps, SPLIT_TOL),
             f"peak load / oversub.ecmp r - 1: {_span(gaps)} over {len(spray)} seeds; L1 load gap "
             f"{_span([r['forwarding']['load_l1_gap'] for r in spray])}", f"|.| <= {SPLIT_TOL}, every seed")
        for mode in ("single-1", SPRAY):
            sample = [r for r in mine if r["mode"] == mode]
            share = _share_errors(sample)
            gate(UNIT, f"V4 {fabric} {mode} most loaded flows = model",
                 sorted(r["seed"] for r in sample) == seeds and _within(share, SHARE_TOL),
                 f"rate x load - 1: {_span(share)} ({len(share)} links across {len(sample)} seeds)",
                 f"|.| <= {SHARE_TOL}, every recorded peak link and seed")
            for r in sample:
                links = r.get("hot_links", [])
                if len(links) > 1:
                    notes.append(_tie_note(r))

    tree = [r for r in runs if r["fabric"] == "fat_tree" and r["mode"] == SPRAY]
    lam = [r["most_loaded"]["per_demand_rate"] * r["static"]["lp_r"] - 1 for r in tree]
    agg = [r["rates"]["sim"]["mean"] / r["static"]["maxmin_even"]["mean"] - 1 for r in tree]
    gate(UNIT, "V5 fat tree spray reaches its LP", sorted(r["seed"] for r in tree) == seeds
         and _within(lam, SHARE_TOL) and _within(agg, AGG_TOL),
         f"most loaded rate x LP r - 1: {_span(lam)}; mean rate / even max-min mean - 1: {_span(agg)}",
         f"|.| <= {SHARE_TOL} and <= {AGG_TOL}, every seed")
    _notes(result, notes)
    if "followup" in record["config"]:
        _followup(gate, record, notes)


def _within(errors, tol):
    return bool(errors) and all(abs(error) <= tol for error in errors)


def _share_errors(rows):
    # Archived records have only the first maximum. New runs test every maximum.
    return [link["ratio"] - 1 for r in rows for link in r.get("hot_links", [r["most_loaded"]])]


def _tie_note(r):
    links = r["hot_links"]
    errors = _share_errors([r])
    detail = ", ".join(f'{h["link"]}: goodput {h["ratio"]:.4f}, utilization {h["utilization"]:.4f}, '
                       f'min flow peak elsewhere {h["min_peak_other_utilization"]:.4f}' for h in links)
    return (f'P3-U3 {r["fabric"]} {r["mode"]} seed {r["seed"]} peak ties: {detail}. '
            f'Errors {_span(errors)}, median {np.median(errors):+.4f}, worst absolute {max(map(abs, errors)):.4f}')


def _followup(gate, record, notes):
    """Keep the original calls. Check the longer run on independent seeds, show paired repeats separately."""
    cfg = record["config"]["followup"]
    original, holdout = sorted(record["seeds"]), sorted(cfg["holdout_seeds"])
    for fabric, mode, label, tol in (("fat_tree", SPRAY, "V3", SPLIT_TOL), ("rng", "single-1", "V4", SHARE_TOL)):
        rows = [r for r in record["result"]["followup"] if r["fabric"] == fabric and r["mode"] == mode]
        paired = [r for r in rows if r["seed"] in original]
        fresh = [r for r in rows if r["seed"] in holdout]
        valid = (sorted(r["seed"] for r in rows) == sorted(original + holdout)
                 and len(set(original + holdout)) == len(original) + len(holdout)
                 and all(r["forwarding"]["illegal"] == 0 and r["hot_links"]
                         and (mode != "single-1" or r["forwarding"]["multipath"] == 0)
                         and np.isclose(r["sim"]["simulated_s"], 0.008)
                         and np.isclose(r["sim"]["window_s"], 0.007) for r in rows))
        def errors(sample):
            if label == "V4":
                return _share_errors(sample)
            return [r["forwarding"]["peak_load"] / r["static"]["ecmp_r"] - 1 for r in sample]

        gaps = errors(fresh)
        gate(UNIT, f"{label} {fabric} {mode} 8 ms holdout", valid and _within(gaps, tol),
             f"seeds {holdout}: {_span(gaps)}; paired repeats {original}: {_span(errors(paired))}",
             f"|.| <= {tol} on every holdout seed, 8 ms trace, 7 ms byte window, valid forwarding")
        if label == "V4":
            notes.extend("8 ms " + _tie_note(r) for r in rows if len(r.get("hot_links", [])) > 1)


def _notes(result: dict, notes: list) -> None:
    runs = result["records"]
    for fabric in sorted({r["fabric"] for r in runs}):
        mine = [r for r in runs if r["fabric"] == fabric]
        lp = np.mean([r["static"]["lp_r"] for r in mine])
        ecmp = np.mean([r["static"]["ecmp_r"] for r in mine])
        notes.append(f"P3-U3 {fabric}: LP r {lp:.2f}, ECMP r {ecmp:.2f} (seed means); rates per host pair in NIC "
                     f"units, mean [min, max] over seeds, against LP lambda {1 / lp:.3f} and ECMP lambda {1 / ecmp:.3f}")
        for mode in dict.fromkeys(r["mode"] for r in mine):
            rs = [r for r in mine if r["mode"] == mode]
            notes.append(
                f"P3-U3 {fabric} {mode}: peak load / ECMP r {_mmm([r['forwarding']['peak_load'] / r['static']['ecmp_r'] for r in rs])}; "
                f"min rate {_mmm([r['rates']['sim']['min'] for r in rs])} (max-min on its paths "
                f"{_mmm([r['rates']['maxmin_traced']['min'] for r in rs])}); mean rate "
                f"{_mmm([r['rates']['sim']['mean'] for r in rs])} (max-min {_mmm([r['rates']['maxmin_traced']['mean'] for r in rs])}); "
                f"Jain {_mmm([r['rates']['sim']['jain'] for r in rs])}; source links per connection "
                f"{_mmm([r['forwarding']['source_links_per_flow'] for r in rs])}")
    for s in result["speed"]:
        notes.append(f"P3-U3 speed n={s['n']} hosts={s['hosts']} {s['mode']}: {s['events'] / 1e6:.1f} M events in "
                     f"{s['wall_s']:.1f} s ({s['events_per_s'] / 1e6:.2f} M/s), {s['simulated_us_per_wall_s']:.0f} us "
                     f"simulated per wall s, export {s['export_s']:.1f} s")


def _span(values) -> str:
    return f"[{min(values):+.3f}, {max(values):+.3f}]" if values else "none"


def _mmm(values) -> str:
    return f"{np.mean(values):.3f} [{min(values):.3f}, {max(values):.3f}]"
