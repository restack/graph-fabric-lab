"""P3-U15 gates: LP weights from one job placement used on another (phase3/notes/u15.md).

Run first (needs third_party/uet-htsim/build.sh):
    uv run rnglab run experiments/p3u15-fluid.yaml                # LPs and fluid replays
    uv run rnglab run experiments/p3u15-placement-transfer.yaml   # replays and transfer runs, hours

The rule, thresholds, controls and integrity checks were fixed in phase3/notes/u15.md and
.audit/p3u15.tsv before any run. `audit_fluid` and `audit_packets` re-derive what the records claim:
the matrices from the config, the replay differences from the archived P3-U5 records, the paired
values and the word. `uv run python scripts/gate_units/p3u15.py --resolve` also re-solves every
source LP in a temporary checkpoint and compares the weight files' SHA-256 and fluid r.
"""

import argparse
import json
import math
import re
import tempfile
from pathlib import Path

import yaml

from rnglab import transfer_weights as tw
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import placement_transfer as pt

UNIT = "P3-U15"
FLUID, PACKETS = "p3u15-fluid", "p3u15-placement-transfer"
ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"
SPRAY = {"lb": "oblivious", "paths": 32768}
BASE = {
    "kind": "placement_transfer", "seeds": [1, 2, 3], "source_seeds": [2, 3, 1],
    "checkpoint": "results/p3u15-checkpoint", "tmpdir": "results/p3u15-checkpoint/tmp", "archive": ARCHIVE,
    "sim": {"end_us": 100000}, "lp": {"solver": "pdlp", "tolerance": 1.0e-5, "threads": 1, "time_limit": 3600},
    "design": {"gpus": 4096, "ports": 64, "placement": "rail", "tors": 232, "p": 46, "h": 4},
    "workloads": {"ring": {"kind": "ring", "size": 100.0e6},
                  "all_to_all": {"kind": "all_to_all", "servers_per_group": 8, "size": 16.0e6}},
    "transfer": {"theta": 1.0e-5, "side_theta": 0.0},
    "modes": {"oblivious": SPRAY, "oracle": SPRAY | {"weights": "oracle", "fabrics": ["rng"]},
              "agnostic": SPRAY | {"weights": "agnostic", "fabrics": ["rng"]},
              "transfer": SPRAY | {"weights": "transfer", "fabrics": ["rng"]}},
    "controls": {"modes": ["oblivious", "oracle", "agnostic"],
                 "replay": [["ring", "oracle", 1], ["all_to_all", "oracle", 1]]},
}
PLANS = {FLUID: {"experiment": FLUID, "stage": "fluid"} | BASE,
         PACKETS: {"experiment": PACKETS, "stage": "packets"} | BASE}
SHA = re.compile("[0-9a-f]{64}")


def check(gate, newest_result, notes) -> None:
    records = {}
    for name, plan in PLANS.items():
        configured = yaml.safe_load((ROOT / "experiments" / f"{name}.yaml").read_text())
        records[name] = newest_result(name)
        ok = configured == plan
        gate(UNIT, f"registered config {name}", ok, "as registered" if ok else "changed", "phase3/notes/u15.md")
    fluid = records[FLUID]
    if fluid is None:
        gate(UNIT, "p3u15-fluid run", False, "no result.json", "run experiments/p3u15-fluid.yaml")
        return
    try:
        summary = audit_fluid(fluid, PLANS[FLUID], rederive=_rederive)
    except (KeyError, TypeError, ValueError, IndexError) as error:
        gate(UNIT, "fluid stage: source-only weights and integrity", False, str(error), "every check")
        return
    gate(UNIT, "fluid stage: weights built from the source placement alone", True,
         f"{summary['cells']} cells: matrices differ (Jaccard {summary['jaccard']}), weight SHA-256 differ from "
         "the oracle's, digests re-derived", "seeds distinct, digests and hashes differ")
    gate(UNIT, "fluid stage: self-transfer, 16-bit file and LP checks", True,
         f"max |self - oracle| {summary['self_gap']:.1e}, max written gap {summary['written_gap']:.1e}, "
         f"{summary['lps']} LPs Optimal, longest {summary['longest_lp_s']:.0f} s",
         f"<= {pt.SELF_TOL}, <= {pt.WRITTEN_TOL} relative, Optimal within 3600 s")
    gate(UNIT, "fluid prediction (registered rule on max(1, r))", True, summary["prediction"], "logged before packets")
    notes.extend(summary["notes"])

    packets = records[PACKETS]
    if packets is None:
        gate(UNIT, "p3u15-placement-transfer run", False, "no result.json",
             "run experiments/p3u15-placement-transfer.yaml")
        return
    archive = json.loads((ROOT / ARCHIVE).read_text())["result"]["records"]
    try:
        out = audit_packets(packets, fluid, archive, PLANS[PACKETS])
    except (KeyError, TypeError, ValueError, IndexError) as error:
        gate(UNIT, "packet stage", False, str(error), "matched controls, valid runs, rule")
        return
    gate(UNIT, "matched seed replay", True, out["replay"], "0 differing fields and 6 equal static cells, else fresh")
    gate(UNIT, "transfer runs valid", True, out["runs"], "6 runs, 0 illegal, untraced or unfinished")
    gate(UNIT, "placement-transfer rule applied (pre-registered)", True, out["word"], "rule in .audit/p3u15.tsv")
    notes.extend(out["notes"])


def audit_fluid(record: dict, plan: dict, rederive=None) -> dict:
    _provenance(record, plan)
    result, config = record["result"], record["config"]
    if result["stage"] != plan["stage"]:
        raise ValueError("stage")
    pairs = dict(zip(config["seeds"], config["source_seeds"]))
    cells = [(w, s) for w in config["workloads"] for s in config["seeds"]]
    builds = _one_each(result["builds"], cells, "build")
    evals = _one_each(result["evaluations"], cells, "evaluation")
    statics = _one_each(result["statics"], cells, "static")
    limit = config["lp"]["time_limit"]
    longest, lps, self_gap, written_gap, jaccard = 0.0, 0, 0.0, 0.0, []
    for a in result["agnostic"].values():
        _lp_ok(a["status"], a["lp_s"], limit, "agnostic")
        longest, lps = max(longest, a["lp_s"]), lps + 1
    for key in cells:
        w, s = key
        b, e, st = builds[key], evals[key], statics[key]
        if b["source_seed"] != pairs[s] or b["source_seed"] == s or e["source_seed"] != b["source_seed"]:
            raise ValueError(f"{key}: source seed {b['source_seed']} for target {s}")
        _lp_ok(b["lp"]["status"], b["lp"]["solve_s"], limit, f"source {key}")
        for phase in st["phases"]:
            _lp_ok(phase["lp_status"], phase["lp_s"], limit, f"target {key}")
        longest, lps = max(longest, b["lp"]["solve_s"], st["phases"][0]["lp_s"]), lps + 2
        if b["theta"] != config["transfer"]["theta"]:
            raise ValueError(f"{key}: theta")
        m = e["matrices"]
        shas = (m["source_sha256"], m["target_sha256"], b["weights_sha256"], e["oracle_weights_sha256"])
        if not all(SHA.fullmatch(x) for x in shas):
            raise ValueError(f"{key}: malformed hash")
        if m["source_sha256"] == m["target_sha256"] or not m["l1_over_target"] > 0:
            raise ValueError(f"{key}: the source matrix equals the target")
        if b["weights_sha256"] == e["oracle_weights_sha256"] or e["transfer_weights_sha256"] != b["weights_sha256"]:
            raise ValueError(f"{key}: transfer weights equal the oracle's or do not match the build")
        if m["source_sha256"] != b["source_sha256"]:
            raise ValueError(f"{key}: evaluated source differs from the built source")
        if rederive is not None and rederive(config, w, s, b["source_seed"]) != (m["source_sha256"], m["target_sha256"]):
            raise ValueError(f"{key}: re-derived matrices differ from the record")
        f = e["fluid"]
        gap_self, gap_written = abs(f["self"] - f["oracle"]), abs(f["written"] - f["transfer"]) / f["transfer"]
        if gap_self > pt.SELF_TOL or gap_written > pt.WRITTEN_TOL or not all(e["checks"].values()):
            raise ValueError(f"{key}: integrity checks {e['checks']}, self gap {gap_self}, written gap {gap_written}")
        c = e["coverage"]
        if not (0 <= c["full_share"] <= c["demand_share"] + 1e-12 <= 1 + 1e-12 and 0 <= c["point_share"] <= 1
                and abs(c["delivered"] - 1) <= 1e-9):
            raise ValueError(f"{key}: coverage out of range")
        phase = st["phases"][0]
        if (f["lp"], f["even"], f["oracle"], f["agnostic"]) != (phase["lp_r"], phase["ecmp_r"],
                                                                 phase["split_r"]["oracle"], phase["split_r"]["agnostic"]):
            raise ValueError(f"{key}: fluid references differ from the target static")
        self_gap, written_gap = max(self_gap, gap_self), max(written_gap, gap_written)
        jaccard.append(m["jaccard"])
    predicted = pt.fluid_words({(e["workload"], e["seed"]): e for e in result["evaluations"]})
    if _strip(predicted) != _strip(result["fluid_prediction"]):
        raise ValueError("stored fluid prediction differs from the rule on the stored fluid values")
    notes = [f"P3-U15 fluid {e['workload']} seed {e['seed']} (weights from placement {e['source_seed']}): r LP "
             f"{e['fluid']['lp']:.3f}, oracle {e['fluid']['oracle']:.3f}, transfer {e['fluid']['transfer']:.3f} "
             f"(theta 0 {e['fluid']['transfer_side']:.3f}), even {e['fluid']['even']:.3f}, agnostic "
             f"{e['fluid']['agnostic']:.3f}; covered pairs {e['coverage']['pair_share']:.3f}, demand "
             f"{e['coverage']['demand_share']:.3f}, full {e['coverage']['full_share']:.3f}; Jaccard "
             f"{e['matrices']['jaccard']:.3f}" for e in result["evaluations"]]
    return {"cells": len(cells), "lps": lps, "longest_lp_s": longest, "self_gap": self_gap, "written_gap": written_gap,
            "jaccard": f"{min(jaccard):.3f}-{max(jaccard):.3f}", "prediction": predicted["overall"], "notes": notes}


def audit_packets(record: dict, fluid: dict, archive: list, plan: dict) -> dict:
    _provenance(record, plan)
    result, config = record["result"], record["config"]
    for part in ("builds", "evaluations", "static_match"):
        if _strip(result[part]) != _strip(fluid["result"][part]):
            raise ValueError(f"{part} differ from the fluid stage")
    seeds, workloads = config["seeds"], list(config["workloads"])
    replays = result["replays"]
    if [[r["workload"], r["mode"], r["seed"]] for r in replays] != config["controls"]["replay"]:
        raise ValueError("replays are not the registered ones")
    for r in replays:
        found = pt.diff(r["record"], pt._archived(archive, r["workload"], r["mode"], r["seed"]))
        if found != r["differences"]:
            raise ValueError(f"replay {r['workload']} {r['mode']}: stored differences do not re-derive")
    matched = all(not r["differences"] for r in replays) and all(m["equal"] for m in result["static_match"])
    if result["controls"] != ("archive" if matched else "fresh"):
        raise ValueError(f"controls {result['controls']} although matched is {matched}")
    runs = result["records"]
    transfer = [r for r in runs if r["mode"] == "transfer"]
    fresh = [r for r in runs if r["mode"] != "transfer"]
    expected_fresh = 0 if matched else len(pt.CONTROL_MODES) * len(workloads) * len(seeds)
    if len(transfer) != len(workloads) * len(seeds) or len(fresh) != expected_fresh:
        raise ValueError(f"{len(transfer)} transfer and {len(fresh)} control runs")
    evals = {(e["workload"], e["seed"]): e for e in result["evaluations"]}
    for r in runs + [x["record"] for x in replays]:
        f, c = r["forwarding"], r["completion"]
        if r["fabric"] != "rng" or f["illegal"] or f["untraced"] or c["unfinished"] or f["multipath"]:
            raise ValueError(f"invalid run {r['workload']} {r['mode']} seed {r['seed']}")
    for r in transfer:
        want = max(1.0, evals[r["workload"], r["seed"]]["fluid"]["transfer"])
        if r["weights"] != "transfer" or not math.isclose(r["completion"]["split_over_nic"], want, rel_tol=1e-12):
            raise ValueError(f"transfer run {r['workload']} seed {r['seed']} did not use the transfer split")
    controls = fresh if result["controls"] == "fresh" else archive
    cells = [pt.paired_cell(runs, controls, w, s, evals[w, s]) for w in workloads for s in seeds]
    if _strip(cells) != _strip(result["cells"]):
        raise ValueError("stored paired cells do not re-derive")
    words = {w: tw.word([c["rho"] for c in cells if c["workload"] == w], [c["kappa"] for c in cells if c["workload"] == w])
             for w in workloads}
    verdict = {"words": words, "overall": tw.overall(words)}
    if _strip(verdict) != _strip(result["verdict"]):
        raise ValueError("stored verdict differs from the rule")
    events = [r["sim"]["events"] for r in transfer]
    word_text = verdict["overall"] + "; " + "; ".join(
        f"{w} {v['word']}{' HARMFUL' if v['harmful'] else ''}{' (within noise)' if v['noise'] else ''}: rho "
        f"{v['rho']:.3f} [{v['rho_range'][0]:.3f}, {v['rho_range'][1]:.3f}], kappa {v['kappa']:.3f} "
        f"[{v['kappa_range'][0]:.3f}, {v['kappa_range'][1]:.3f}]" for w, v in words.items())
    notes = [f"P3-U15 {c['workload']} seed {c['seed']}: T/t_nic transfer {c['t']['transfer']:.3f}, oracle "
             f"{c['t']['oracle']:.3f}, even {c['t']['oblivious']:.3f}, agnostic {c['t']['agnostic']:.3f}; rho "
             f"{c['rho']:.3f}, kappa {c['kappa']:.3f}; fluid transfer r {c['fluid']['transfer']:.3f}" for c in cells]
    return {"replay": f"controls {result['controls']}: replays {[len(r['differences']) for r in replays]} differing "
                      f"fields, events {[r['events'] for r in replays]}, static cells "
                      f"{sum(m['equal'] for m in result['static_match'])}/{len(result['static_match'])} equal",
            "runs": f"{len(transfer)} transfer runs, {len(fresh)} fresh controls, {sum(events) / 1e6:.0f} M events",
            "word": word_text, "notes": notes, "verdict": verdict}


def _provenance(record: dict, plan: dict) -> None:
    if (record["config"] != plan or record["experiment"] != plan["experiment"] or record["kind"] != plan["kind"]
            or record["seeds"] != plan["seeds"] or record["git"]["dirty"] is not False
            or not re.fullmatch("[0-9a-f]{40}", record["git"]["commit"])):
        raise ValueError("config or provenance")


def _one_each(items: list, cells: list, what: str) -> dict:
    found = {(x["workload"], x["seed"]): x for x in items}
    if len(found) != len(items) or set(found) != set(cells):
        raise ValueError(f"missing or duplicate {what}")
    return found


def _lp_ok(status: str, seconds: float, limit: float, what: str) -> None:
    if status != "Optimal" or not 0 <= seconds <= limit:
        raise ValueError(f"{what} LP: {status} in {seconds} s")


def _strip(value):
    """JSON form without checkpoint flags, so a resumed stage compares equal to a fresh one."""
    value = json.loads(json.dumps(value, default=str))

    def drop(v):
        if isinstance(v, dict):
            return {k: drop(x) for k, x in v.items() if k != "from_checkpoint"}
        if isinstance(v, list):
            return [drop(x) for x in v]
        return v
    return drop(value)


def _rederive(config: dict, workload: str, seed: int, source_seed: int) -> tuple[str, str]:
    design = json.dumps(config["design"], sort_keys=True)
    topo, att, _ = hw._fabric(design, "rng", seed)
    spec = hw._spec(config, workload, 1.0)
    return (tw.matrix_digest(pt.matrix(att, topo.n, spec, source_seed)),
            tw.matrix_digest(pt.matrix(att, topo.n, spec, seed)))


def resolve(record: dict) -> list[str]:
    """Re-solve every source LP in a fresh checkpoint; compare weight hashes and fluid r with the record."""
    config = record["config"]
    problems = []
    with tempfile.TemporaryDirectory(prefix="p3u15-resolve-", dir=ROOT / config["tmpdir"]) as tmp:
        for b in record["result"]["builds"]:
            fresh = pt._build(config, b["workload"], b["seed"], b["source_seed"], tmp)
            if fresh["weights_sha256"] != b["weights_sha256"]:
                problems.append(f"{b['workload']} seed {b['seed']}: weights SHA-256 {fresh['weights_sha256'][:12]} "
                                f"!= {b['weights_sha256'][:12]} (LP r {fresh['lp']['r']} vs {b['lp']['r']})")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resolve", action="store_true", help="re-solve the source LPs (minutes)")
    args = parser.parse_args()
    path = max((ROOT / "results" / FLUID).glob("*/result.json"))
    record = json.loads(path.read_text())
    print(path)
    print(audit_fluid(record, PLANS[FLUID], rederive=_rederive)["prediction"])
    if args.resolve:
        print(resolve(record) or "every source LP re-solved to the same weights")
