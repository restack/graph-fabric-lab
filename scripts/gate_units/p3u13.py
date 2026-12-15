"""Audit H4 using the fixed U4 cells. The last two rows report the findings."""

import json
import math
import tempfile
from pathlib import Path

import yaml

from rnglab.experiments import pfc_dependencies as audit

UNIT = "P3-U13"
NAME = "p3u13-pfc-dependencies"
LATER = "p3u13-pfc-later"
REPO = Path(__file__).resolve().parents[2]
PLAN = {
    "experiment": NAME, "kind": "pfc_dependencies", "seeds": [1, 2, 3],
    "design": {"gpus": 1024, "ports": 32, "nics": 8, "p": 4, "h": 2},
    "fabrics": ["rng", "fat_tree"],
    "workload": {"kind": "permutation", "end_us": 2000, "window_us": [1000, 2000]},
}


def judge(counts):
    if any(counts["fat_tree"]):
        return "control_cycle"
    if all(counts["rng"]):
        return "supported_in_sample"
    return "mixed" if any(counts["rng"]) else "unsupported_in_sample"


def matches(row, old):
    sim = row["sim"]
    return (row["connections"] == old["connections"] == 1024
            and row["forwarding"] == dict.fromkeys(("illegal", "multipath", "untraced"), 0)
            and row["stalled"] == old["slowest"]["stalled"]
            and math.isclose(row["mean_rate"], old["slowest"]["sim_mean"], rel_tol=0, abs_tol=1e-12)
            and all(sim[k] == old["sim"][k] for k in ("events", "rtt_ps", "bdp_pkt", "queue_bytes"))
            and (sim["transport"], sim["lb"], sim["paths"]) == ("roce", "single", 256)
            and sim["end_ps"] == 2 * 10**9
            and (sim["mtu"], sim["linkspeed_bps"], sim["window_ps"]) == (4096, 10**11, [10**9, 2 * 10**9])
            and row["observation"]["low_bytes"] == sim["mtu"] * sim["bdp_pkt"] // 2)


def check(gate, newest_result, notes):
    record = newest_result(NAME)
    rows = record["result"]["records"] if record else []
    keyed = {(r["fabric"], r["seed"]): r for r in rows}
    expected = {(f, s) for f in PLAN["fabrics"] for s in PLAN["seeds"]}
    valid = bool(record and not record["git"]["dirty"]
                 and record["experiment"] == NAME and record["kind"] == PLAN["kind"]
                 and record["config"] == PLAN == yaml.safe_load((REPO / f"experiments/{NAME}.yaml").read_text())
                 and record["seeds"] == PLAN["seeds"] and record["result"]["htsim_commit"] == audit.u4._commit()
                 and keyed.keys() == expected and len(rows) == len(expected))
    gate(UNIT, "registered inputs and all six cells", valid, f"{len(rows)} records", "clean tree, U4 sparse, seeds 1-3")
    if not valid:
        return
    baseline = json.loads((REPO / "results" / audit.BASELINE).read_text())
    old = {(r["fabric"], r["seed"]): r for r in baseline["result"]["records"] if r["mode"] == "roce-pfc"}
    replay = all(matches(r, old[key]) for key, r in keyed.items())
    gate(UNIT, "U4 replay", replay, f"stalled pairs {[r['stalled'] for r in rows]}",
         "same events, rates and stall counts, valid forwarding")
    errors = []
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for (fabric, seed), row in keyed.items():
            data = audit.inputs(PLAN, fabric, seed, tmp)
            try:
                values = audit.analyze(*data, row["observation"])
            except ValueError as e:
                errors.append(f"{fabric}-{seed} {e}")
                continue
            if audit.digests(tmp) != row["inputs"] or any(row[k] != v for k, v in values.items()):
                errors.append(f"{fabric}-{seed} input or analysis mismatch")
    gate(UNIT, "dependency graphs and byte accounting", not errors, ", ".join(errors) or "6/6",
         "inputs, permitted turns, SCCs and retained sets reproduce")
    if errors:
        return
    for scope in ("all_pairs", "persistent"):
        counts = {f: [keyed[f, s][scope]["cyclic_channels"] for s in PLAN["seeds"]] for f in PLAN["fabrics"]}
        verdict = judge(counts) if scope == "all_pairs" else ("reported" if replay else "unvalidated")
        ok = verdict not in ("control_cycle", "unvalidated")
        gate(UNIT, f"{scope} cyclic channels", ok, f"{verdict}, {counts}",
             "static rule with acyclic control" if scope == "all_pairs" else "report separately on matching replays")

    later = newest_result(LATER)
    extra = later["result"]["records"] if later else []
    expected = {**PLAN, "experiment": LATER, "fabrics": ["rng"],
                "workload": {"kind": "permutation", "end_us": 3000, "window_us": [2000, 3000]}}
    valid = bool(later and not later["git"]["dirty"] and later["experiment"] == LATER
                 and later["kind"] == PLAN["kind"] and later["seeds"] == PLAN["seeds"]
                 and later["config"] == expected == yaml.safe_load((REPO / f"experiments/{LATER}.yaml").read_text())
                 and later["result"]["htsim_commit"] == record["result"]["htsim_commit"]
                 and sorted((r["fabric"], r["seed"]) for r in extra) == [("rng", i) for i in PLAN["seeds"]])
    if valid:
        with tempfile.TemporaryDirectory() as folder:
            for r in extra:
                seed = r["seed"]
                ref = keyed["rng", seed]
                sim = r["sim"]
                same = ("transport", "lb", "paths", "linkspeed_bps", "mtu", "bdp_pkt", "rtt_ps", "queue_bytes")
                valid &= (all(r[k] == ref[k] for k in ("inputs", "connections", "forwarding"))
                          and all(sim[k] == ref["sim"][k] for k in same)
                          and sim["window_ps"] == [2 * 10**9, 3 * 10**9] and sim["end_ps"] == 3 * 10**9
                          and r["observation"]["low_bytes"] == ref["observation"]["low_bytes"])
                data = audit.inputs(PLAN, "rng", seed, Path(folder))
                try:
                    analysis = audit.analyze(*data, r["observation"])
                    valid &= all(r[k] == v for k, v in analysis.items())
                except ValueError:
                    valid = False
    gate(UNIT, "exploratory 2-3 ms replay", valid and replay,
         f"cyclic channels {[r['persistent']['cyclic_channels'] for r in extra]}",
         "three RNGs, same inputs and settings, later window, separate from H4")
