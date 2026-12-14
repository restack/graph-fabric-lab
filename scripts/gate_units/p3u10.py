"""P3-U10 gates: collective completion after failures, per-rail Clos against the RNG (and the 3-tier tree).

The rule was fixed in .audit/p3u10.tsv before any failure state ran. Run first:
    uv run rnglab run experiments/p3u10-failures.yaml

Checks: every job present and its rebuilt routing verified; no demand lost when stranded NICs are moved
(pxn1, pxn7) or none are stranded; LPs Optimal and never above ECMP; the stranded-NIC counts and byte
accounting of each treatment; the max-min fluid never below the bound of its own split; the no-failure
RNG LP and ECMP r equal P3-U5's stored values and the Clos's equal P3-U7's. Then the rule: per routing and
failure class the worst slowdown S (completion over the same fabric's no-failure completion) and A (over
the Clos's), the RNG against the Clos per class, and the verdicts. Robustness (fluid values, pxn7) goes
to the notes.
"""

import json
from pathlib import Path

from rnglab.experiments.rail_failures import ROUTINGS, failure_class, state_specs

UNIT = "P3-U10"
REPO = Path(__file__).resolve().parents[2]
P3U5_RUN = REPO / "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"
P3U7_RUN = REPO / "results/p3u7-rail-clos/20261209T024254Z-e672cea/result.json"

DECISIVE = ("SWITCH", "R1", "R5", "R10")
CLASSES = DECISIVE + ("LINK1",)
MARGIN = {"static": 0.99, "fluid": 0.97}  # lower means at most this times the other's worst


def worst(rows: list[dict], routing: str, cls: str, value: str = "self", model: str = "static",
          pxn: str = "pxn1") -> tuple[float, dict | None]:
    """The largest S ("self") or A ("over_clos") of a routing in a class, over workloads, instances and
    seeds, and the row that sets it. Switch states that strand NICs use the `pxn` treatment."""
    fabric, static, fluid = ROUTINGS[routing]
    method = static if model == "static" else fluid
    best, arg = float("-inf"), None
    for r in rows:
        if r["fabric"] != fabric or r["method"] != method or failure_class(r) != cls:
            continue
        if r["treatment"] not in ("intact", pxn):
            continue
        if r[value] > best:
            best, arg = r[value], r
    return best, arg


def compare(rng: float, clos: float, margin: float) -> str:
    if rng <= margin * clos:
        return "rng"
    if clos <= margin * rng:
        return "clos"
    return "tie"


def verdict(by_class: dict, kind: str) -> str:
    """kind "S": who degrades more gracefully; "A": who is faster after failure."""
    sides = [by_class[c] for c in DECISIVE]
    if all(s == "rng" for s in sides):
        return "RNG DEGRADES MORE GRACEFULLY" if kind == "S" else "RNG FASTER AFTER FAILURE"
    if all(s == "clos" for s in sides):
        return "CLOS DEGRADES MORE GRACEFULLY" if kind == "S" else "CLOS FASTER AFTER FAILURE"
    return "MIXED (" + ", ".join(f"{c} {by_class[c]}" for c in DECISIVE) + ")"


def judge(rows: list[dict], routing: str, model: str = "static", pxn: str = "pxn1") -> dict:
    """The rule for one RNG routing: per class S and A comparisons, the two verdicts and the argument."""
    out = {"routing": routing, "model": model, "pxn": pxn, "classes": {}}
    for kind, value in (("S", "self"), ("A", "over_clos")):
        sides = {}
        for cls in CLASSES:
            rng, _ = worst(rows, routing, cls, value, model, pxn)
            clos, _ = worst(rows, "clos ECMP", cls, value, model, pxn)
            sides[cls] = compare(rng, clos, MARGIN[model])
            out["classes"].setdefault(cls, {})[kind] = {"rng": rng, "clos": clos, "lower": sides[cls]}
        out[kind] = verdict(sides, kind)
    s_rng = out["S"] == "RNG DEGRADES MORE GRACEFULLY"
    a_ok = all(out["classes"][c]["A"]["lower"] != "clos" for c in DECISIVE)
    out["argument_for_rng"] = s_rng and a_ok
    return out


def packet_sim_cases(rows: list[dict], routing: str) -> list[str]:
    """Decisive classes the pre-registered clause sends to packet simulation: 0.97 <= W_rng / W_clos <= 1.03
    with the two worst cases not both within 1e-3 of their NIC bound."""
    nic = {(r["fabric"], r["seed"], r["model"], r["k"], r["x"], r["workload"], r["treatment"]): r["time"]
           for r in rows if r["method"] == "nic"}

    def at_nic(row):
        key = (row["fabric"], row["seed"], row["model"], row["k"], row["x"], row["workload"], row["treatment"])
        return abs(row["time"] - nic[key]) <= 1e-3

    out = []
    for cls in DECISIVE:
        rng, rng_row = worst(rows, routing, cls)
        clos, clos_row = worst(rows, "clos ECMP", cls)
        if 0.97 <= rng / clos <= 1.03 and not (at_nic(rng_row) and at_nic(clos_row)):
            out.append(cls)
    return out


def check(gate, newest_result, notes) -> None:
    record = newest_result("p3u10-failures")
    if record is None:
        gate(UNIT, "failures run", False, "no result.json", "run experiments/p3u10-failures.yaml")
        return
    config, result = record["config"], record["result"]
    recs, rows = result["records"], result["slowdowns"]
    _checks(gate, config, recs, rows)
    _seed_control(gate, config)
    for routing in ("rng even", "rng oracle"):
        j = judge(rows, routing)
        cells = "; ".join(f"{c} S {j['classes'][c]['S']['rng']:.3f}/{j['classes'][c]['S']['clos']:.3f} "
                          f"A {j['classes'][c]['A']['rng']:.3f}/{j['classes'][c]['A']['clos']:.3f}" for c in CLASSES)
        gate(UNIT, f"rule, {routing} against Clos ECMP: {j['S']}; {j['A']}", True, cells,
             "pre-registered rule applied (RNG/Clos worst per class)")
        notes.append(f"{UNIT} {routing}: argument for the RNG = {j['argument_for_rng']}")
        sim = packet_sim_cases(rows, routing)
        gate(UNIT, f"packet simulation clause, {routing}: {'none needed' if not sim else 'needed for ' + ', '.join(sim)}",
             not sim, "close classes not at the NIC bound: " + (", ".join(sim) or "none"),
             "pre-registered: simulate only a close decisive class (0.97-1.03) not settled by the NIC bound")
        for model, pxn in (("fluid", "pxn1"), ("static", "pxn7"), ("fluid", "pxn7")):
            k = judge(rows, routing, model, pxn)
            same = (k["S"], k["A"]) == (j["S"], j["A"])
            notes.append(f"{UNIT} robustness {routing} {model} {pxn}: {k['S']}; {k['A']}"
                         f"{'' if same else ' (differs from the static pxn1 verdict: model-dependent)'}")
    for routing in ROUTINGS:
        notes.append(f"{UNIT} worst S / A {routing}: " + ", ".join(
            f"{c} {worst(rows, routing, c)[0]:.3f}/{worst(rows, routing, c, 'over_clos')[0]:.3f}" for c in CLASSES))


def _checks(gate, config, recs, rows) -> None:
    expected = sum(len(state_specs(config, f, s)) for f in config["fabrics"] for s in config["seeds"])
    ok_verify = all(r["verify_ok"] for r in recs)
    gate(UNIT, "every state ran and its rebuilt routing verifies", len(recs) == expected and ok_verify,
         f"{len(recs)} of {expected} states, verify ok {sum(r['verify_ok'] for r in recs)}",
         "all states, all verify")

    vals = [(r, w, t, v) for r in recs for w, by in r["workloads"].items() for t, v in by.items()]
    lost = max(v["lost_demand_share"] for r, w, t, v in vals if t != "drop")
    gate(UNIT, "no demand lost with stranded NICs moved (pxn1, pxn7) or none stranded", lost == 0,
         f"max lost share {lost:.2e}", "0")

    lps = [(v, i) for r, w, t, v in vals if "lp_r" in v for i in range(len(v["lp_r"]))]
    optimal = all(v["lp_status"][i] == "Optimal" for v, i in lps)
    below = max((v["lp_r"][i] - v["ecmp_r"][i]) / v["ecmp_r"][i] for v, i in lps)
    gate(UNIT, "LPs Optimal and never above ECMP", optimal and below <= 1e-4,
         f"{len(lps)} LPs, Optimal {sum(v['lp_status'][i] == 'Optimal' for v, i in lps)}, max (LP - ECMP)/ECMP "
         f"{below:.1e}", "all Optimal, <= 1e-4")

    nics = {"clos": {32}, "tree": {32}, "rng": {17, 18}}
    stranded_ok = all((r["stranded_nics"] in nics[r["fabric"]]) == (r["state"]["model"] in ("leaf", "tor"))
                      for r in recs)
    moved_ok = all(abs(v["dropped_bytes_share"]) < 1e-9 for r, w, t, v in vals if t != "drop")
    drop_ok = all(v["dropped_bytes_share"] > 0 for r, w, t, v in vals if t == "drop")
    gate(UNIT, "stranded NICs: a leaf strands 32, a ToR 17 or 18, nothing else strands; PXN keeps every byte",
         stranded_ok and moved_ok and drop_ok,
         f"counts {sorted({(r['fabric'], r['state']['model'], r['stranded_nics']) for r in recs if r['stranded_nics']})}",
         "as stated")

    low = []
    for r, w, t, v in vals:
        two = w == "all_to_all"
        for method, r_key in (("fluid_even", "ecmp_r"), ("fluid_lp", "lp_r_feasible")):
            if method not in v:
                continue
            phase = [v["nic"] / (2 if two else 1) * max(1.0, x) for x in v[r_key]]
            bound = max(phase) if two else sum(phase)
            low.append(v[method] / bound)
    gate(UNIT, "max-min fluid at or above its split's bound (one phase; each all-to-all phase alone)",
         min(low) >= 1 - 1e-3, f"min fluid / bound {min(low):.4f} over {len(low)}", ">= 0.999")

    _reproduction(gate, recs)


def _reproduction(gate, recs) -> None:
    base = {(r["fabric"], r["seed"]): r["workloads"] for r in recs if r["state"]["model"] == "none"}
    diffs = []
    if P3U5_RUN.exists():
        p3u5 = json.loads(P3U5_RUN.read_text())["result"]["statics"]
        for st in p3u5:
            if st["fabric"] != "rng" or (("rng", st["seed"]) not in base) or st["workload"] not in base["rng", st["seed"]]:
                continue
            mine = base["rng", st["seed"]][st["workload"]]["intact"]
            theirs = st["phases"][0]
            diffs += [abs(mine["lp_r"][0] / theirs["lp_r"] - 1), abs(mine["ecmp_r"][0] / theirs["ecmp_r"] - 1)]
    clos = []
    if P3U7_RUN.exists():
        for row in json.loads(P3U7_RUN.read_text())["result"]["collectives"]:
            if row["workload"] in ("ring", "all_to_all") and row["part"] == 0 and ("clos", row["seed"]) in base:
                mine = base["clos", row["seed"]][row["workload"]]["intact"]
                clos.append(abs(mine["ecmp_r"][0] - row["ecmp_r"]))
    gate(UNIT, "no-failure r reproduces P3-U5 (RNG LP, ECMP) and P3-U7 (Clos ECMP)",
         len(diffs) == 18 and max(diffs) <= 1e-6 and len(clos) == 6 and max(clos) <= 1e-9,
         f"RNG {len(diffs)} values max rel diff {max(diffs, default=float('nan')):.1e}; Clos {len(clos)} max abs diff "
         f"{max(clos, default=float('nan')):.1e}", "<= 1e-6 (RNG), <= 1e-9 (Clos)")


def _seed_control(gate, config):
    """Post-hoc control for the seed-1 permutation in section 7.2."""
    from dataclasses import replace

    import numpy as np

    from rnglab import attachment, failures, oversub
    from rnglab.experiments import rail_failures as rf

    fab = rf._fabric(json.dumps(config["design"], sort_keys=True), "rng", 1)
    flows = rf.workload_flows(fab, config["workloads"]["permutation"], 1)
    demand = attachment.switch_traffic(fab.att, flows)
    base = fab.route(fab.topo)
    control = replace(fab, spraypoint=replace(fab.spraypoint, seed=2)).route(fab.topo)
    intact = oversub.ecmp(fab.topo, base, demand).r
    alternate = oversub.ecmp(fab.topo, control, demand).r
    measured = [f"intact r {intact:.6f} (seed 2 control {alternate:.6f})"]
    passed = base.meta["seed"] == 1 and control.meta["seed"] == 2
    passed &= (round(intact, 3), round(alternate, 3)) == (2.734, 3.130)
    expected = {0.01: (6.2, 2.988), 0.05: (28.2, 3.350)}
    for state in rf.state_specs(config, "rng", 1):
        if state["model"] != "random" or state["k"] != 1 or state["x"] not in expected:
            continue
        links, nodes = rf.failed(fab, state, 1)
        topo = failures.fail(fab.topo, links=links, nodes=nodes)
        route = fab.route(topo)
        changed = np.any(base.next_hop != route.next_hop, axis=2).mean()
        load = oversub.ecmp(topo, route, demand).r
        passed &= route.meta["seed"] == 1 and (round(100 * changed, 1), round(load, 3)) == expected[state["x"]]
        measured.append(f"{state['x']:.0%} links, seed {route.meta['seed']}, {changed:.3%} rows changed, "
                        f"r {load:.6f}")
    gate(UNIT, "post-hoc fixed hash seed control", passed and len(measured) == 3, ", ".join(measured),
         "seed 1 retained at 1% and 5% loss, changed next-hop rows, seed 2 only on intact control")
