"""P3-U19 gates: htsim_graph against uet-htsim's recorded load-balancing validation.

Every row re-derives its value from the newest result.json and, where the inputs are on this
machine, from the upstream checkout and the run checkpoints. The registered plan is
phase3/notes/u19.md section 1; the config's canonical digest pins it.

    uv run python scripts/gate_units/p3u19.py    # the rows for the newest run, with checkpoint replay
"""

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import yaml

from rnglab import htsim_export as hx
from rnglab.experiments import reps_calibration as rc
from rnglab.experiments.fabric_lp import _fabric

UNIT = "P3-U19"
NAME = "p3u19-reps-calibration"
ROOT = Path(__file__).resolve().parents[2]
CONFIG_SHA256 = "2939da104fdaa08712bc9a7bb43b8c7f29917c6c0c184ca301c43ec69ae32e1a"


def canonical(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def replay(record: dict, config: dict, checkpoint: Path) -> tuple[int, int, list[str]]:
    """Recompute each run's statistics and digest from its checkpointed FCT vector."""
    checked, missing, problems = 0, 0, []
    for run in record["result"]["runs"]:
        path = checkpoint / f"{run['key']}.json"
        if not path.exists():
            missing += 1
            continue
        saved = json.loads(path.read_text())
        fct = np.array(saved["fct_us"], dtype=float)
        src = np.array(saved["src"], dtype=np.int64)
        stats = rc.fct_stats(fct, int(config["connections"]))
        same = all(stats[k] == run["stats"][k] or (math.isnan(stats[k]) and math.isnan(run["stats"][k]))
                   for k in stats)
        if not same or rc.fct_digest(fct, src) != run["fct_sha256"]:
            problems.append(run["key"])
        checked += 1
    return checked, missing, problems


def rows(record: dict, config: dict, *, recompute_inputs: bool = True) -> list[tuple[str, bool, str, str]]:
    out = []
    result = record["result"]
    runs = result["runs"]

    want = rc.jobs(config)
    got = [{k: r[k] for k in ("layer", "experiment", "seed", "repeat")} for r in runs]
    out.append(("run plan", got == want, f"{len(got)} runs", f"{len(want)} registered runs in order"))

    sources = result["sources"]
    fresh = rc.check_sources(config) if recompute_inputs and (hx.HTSIM_DIR / "src" / ".git").exists() else None
    ok = sources["ok"] and (fresh is None or fresh["ok"])
    out.append(("I1 upstream sources", ok, "4 files at 2 commits, 10 recorded rows" + ("" if fresh else
               " (stored check only)"), "registered sha256, record and spec"))

    b = result["binaries"]
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    ok = (b["recorded"]["commit"] == config["upstream"]["recorded_commit"] and b["pinned"]["commit"] == pinned
          and b["graph"]["commit"] == pinned and all(x["clean"] for x in b.values()))
    out.append(("I2 binaries", ok, ", ".join(f"{k} {v['commit'][:8]} {v['sha256'][:8]}" for k, v in b.items()),
                "recorded 26582774, pinned COMMIT, clean checkouts"))

    fabric = result["fabric"]
    if recompute_inputs:
        topo, routing = _fabric(config["fabric"], 0)
        fresh = rc.check_fabric(topo, routing, hx.hosts_per_switch(topo, config["fabric"]["hosts_per_switch"]),
                                config["fabric"])
        ok = fabric["ok"] and fresh == fabric
    else:
        ok = fabric["ok"]
    out.append(("S1 fabric", ok, f"{fabric['switches']} switches, {fabric['links']} links, {fabric['hosts']} hosts",
                "upstream k=16 wiring and ECMP candidates"))

    static = result["static"]
    rtts = sorted({r["rtt_ps"] for r in runs if r["binary"] == "graph"})
    worst = max(static["nscc_relative"].values(), default=0.0)
    out.append(("S2 derived constants", static["ok"], f"htsim_graph rtt_ps {rtts}; largest NSCC constant gap "
                f"{worst:.1e}", "exactly upstream's (rtt_ps 14022720, 43 packets, 178450 B, ECN 37350/145250)"))

    bad = [f"{r['layer']}/{r['experiment']}/{r['seed']}" for r in runs if not rc.valid(r)]
    out.append(("V valid runs", not bad, f"{len(runs) - len(bad)}/{len(runs)} finished 1024/1024", "every run"))

    v = rc.verdicts(runs, config)
    out.append(("verdict rule applied", v == result["verdicts"], v["overall"], "stored verdicts = recomputed"))
    for layer, label in (("L0", "recorded commit"), ("L1", "pinned commit")):
        rep = v["reproduction"][layer]
        differs = [k for k, row in rep["rows"].items() if not row["ok"]]
        worst = max((abs(row.get("tail_delta_us", 0)) for row in rep["rows"].values()), default=0)
        out.append((f"{layer} reproduces the record ({label})", rep["ok"],
                    f"{10 - len(differs)}/10 rows exact; differing {differs or 'none'}; largest tail gap {worst:.3f} us",
                    "tail, min, counters as printed"))
    det = v["determinism"]
    out.append(("D determinism", bool(det["seed13_equals_default"]) and det["graph_rerun_identical"],
                f"-seed 13 = default {det['seed13_equals_default']}, htsim_graph rerun {det['graph_rerun_identical']}",
                "identical FCT vectors"))
    for key, row in v["calibration"].items():
        if row["invalid"]:
            out.append((f"C {key}", False, "INVALID", "complete, valid runs"))
            continue
        c1 = row["c1"]
        out.append((f"C1 {key} tail FCT", c1["word"] == "PASS",
                    f"{c1['word']}{' (noise)' if c1['in_noise'] else ''} d {100 * c1['d']:+.2f}% "
                    f"[{100 * c1['ci'][0]:+.2f}, {100 * c1['ci'][1]:+.2f}]; graph {row['graph']['mean']:.2f} us, "
                    f"upstream {row['upstream']['mean']:.2f} us", "|d| <= 3% (NEAR <= 6%)"))
        out.append((f"C2 {key} tail/min", row["c2"]["ok"], f"{row['c2']['diff']:+.4f}", "|diff| <= 0.03"))
        out.append((f"C3 {key} median", row["c3"]["ok"], f"{100 * row['c3']['d']:+.2f}%", "|d| <= 2%"))
        if row["c4"] is not None:
            c4 = row["c4"]
            out.append((f"C4 {key} / oblivious", c4["ok"], f"graph {c4['rho_graph']:.4f}, upstream "
                        f"{c4['rho_upstream']:.4f}", "|diff| <= 0.03"))
    return out


def check(gate, newest_result, notes):
    record = newest_result(NAME)
    config = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    registered = canonical(config) == CONFIG_SHA256
    valid = bool(registered and record and record.get("config") == config and record["git"]["dirty"] is False
                 and re.fullmatch("[0-9a-f]{40}", record["git"]["commit"]))
    gate(UNIT, "registered design and provenance", valid,
         "present" if valid else "missing, changed or from a dirty tree", f"{NAME}, config sha256 {CONFIG_SHA256[:12]}")
    if not valid:
        return
    try:
        table = rows(record, config)
    except (KeyError, TypeError, ValueError, IndexError) as error:
        gate(UNIT, "record", False, str(error), "readable record")
        return
    for name, ok, measured, target in table:
        gate(UNIT, name, ok, measured, target)
    checked, missing, problems = replay(record, config, ROOT / config["checkpoint"])
    if checked:
        gate(UNIT, "checkpoint replay", not problems and not missing,
             f"{checked} runs replayed, {missing} missing, {len(problems)} differ", "statistics and digests")
    notes.append(f"{UNIT} calibrates htsim_graph on a fat tree against upstream htsim_uec at the same commit. "
                 "It does not test Spraypoint forwarding or any RNG result.")


if __name__ == "__main__":
    path = max((ROOT / "results" / NAME).glob("*/result.json"))
    record = json.loads(path.read_text())
    config = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    print(path)
    for name, ok, measured, target in rows(record, config):
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {measured}  [{target}]")
    print("checkpoint replay (checked, missing, differing):", replay(record, config, ROOT / config["checkpoint"]))
