"""P3-U15: LP weights from one job placement on another placement of the same job, same graph
(phase3/notes/u15.md).

The evaluation is P3-U5's: its RNG design, graph and Spraypoint seed s, rail attachment, target job
(ring order and MoE groups drawn from seed s), transport and LP settings
(htsim_weighted._fabric, _workload, _static, _job). Only the matrix the weights come from changes:
the same workload drawn with placement seed `source_seeds[i]` for graph seed `seeds[i]`.

Config:
  seeds, source_seeds  graph seeds and, position for position, the source placement seed of each
  stage                fluid: weights and fluid replays only; packets: also htsim runs
  archive              P3-U5's result.json; design, lp, sim, workloads and the control modes must
                       equal its config
  transfer             {theta, side_theta}: pointing states below theta source flow fall back to even
                       (transfer_weights.restrict); side_theta is a fluid-only variant
  modes                P3-U5's oblivious, oracle and agnostic, and transfer (weights: transfer)
  controls             {modes, replay}: replay lists [workload, mode, seed] runs to rerun against the
                       archive. All replays and all static cells equal -> archived controls; else
                       every control mode runs fresh here and only those are used
  checkpoint, tmpdir   this unit's checkpoint and temporary directory (htsim files, traces)

Stage 1 per graph seed: the agnostic LP (htsim_weighted._agnostic); per (workload, seed) the target
static (_static: target LP, ECMP, oracle and agnostic splits, oracle weights), then `_build` (source
matrix, its LP, the transfer split and weights: no target input) and `_evaluate` (target fluid on each
split, coverage, matrix comparison, leakage and self checks). Stage 2 (packets) runs one htsim job at
a time with htsim_weighted._job: the replays, the transfer runs, then fresh controls if needed.
"""

import copy
import hashlib
import json
import os
import resource
import tempfile
import time
from pathlib import Path

import numpy as np

from rnglab import attachment, oversub
from rnglab import htsim_export as hx
from rnglab import transfer_weights as tw
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments.htsim_weighted_check import read_weights

CONTROL_MODES = ("oblivious", "oracle", "agnostic")
MATCHED = ("design", "lp", "sim")
STATIC_FIELDS = ("lp_r", "lp_status", "ecmp_r", "split_r", "peak_nic_bytes", "pairs", "lp_columns")
VOLATILE = {"wall_s", "process_s", "lp_s", "key", "from_checkpoint", "variant"}
SELF_TOL, WRITTEN_TOL = 1e-3, 1e-3


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    tmp = Path(config["tmpdir"]).resolve()
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)
    tempfile.tempdir = str(tmp)
    checkpoint = Path(config["checkpoint"])
    (checkpoint / "static").mkdir(parents=True, exist_ok=True)
    archive = json.loads(Path(config["archive"]).read_text())
    validate(config, archive["config"])
    t0 = time.perf_counter()
    pairs = list(zip(config["seeds"], config["source_seeds"]))
    u5 = static_view(config)

    agnostic = {}
    for seed, _ in pairs:
        agnostic[seed] = hw._agnostic(u5, seed, str(checkpoint))
        a = agnostic[seed]
        log.info("agnostic LP seed %d: r %.4f (%s), %.0f s%s", seed, a["r"], a["status"], a["lp_s"],
                 " (checkpoint)" if a["from_checkpoint"] else "")
    statics, builds, evals = {}, {}, {}
    for w in config["workloads"]:
        for seed, source_seed in pairs:
            statics[w, seed] = hw._static(u5, "rng", w, seed, str(checkpoint))
            p = statics[w, seed]["phases"][0]
            log.info("target %s seed %d: LP r %.4f (%s, %d columns), ECMP r %.4f, oracle split r %.4f, agnostic %.4f%s",
                     w, seed, p["lp_r"], p["lp_status"], p["lp_columns"], p["ecmp_r"], p["split_r"]["oracle"],
                     p["split_r"]["agnostic"], " (checkpoint)" if statics[w, seed]["from_checkpoint"] else "")
            builds[w, seed] = _build(config, w, seed, source_seed, str(checkpoint))
            b = builds[w, seed]
            log.info("source %s graph %d placement %d: LP r %.4f (%s), %.0f s, %d spray rows, %d of %d states "
                     "(theta %g), weights %s%s", w, seed, source_seed, b["lp"]["r"], b["lp"]["status"],
                     b["lp"]["solve_s"], b["weight_rows"]["spray"], b["states"]["covered"], b["states"]["choice"],
                     b["theta"], b["weights_sha256"][:12], " (checkpoint)" if b["from_checkpoint"] else "")
            evals[w, seed] = _evaluate(config, w, seed, builds[w, seed], statics[w, seed], str(checkpoint))
            e = evals[w, seed]
            f, cov = e["fluid"], e["coverage"]
            log.info("fluid %s seed %d: r LP %.4f oracle %.4f transfer %.4f (theta 0: %.4f, written %.4f) even %.4f "
                     "agnostic %.4f self %.4f; pairs covered %.3f, demand %.3f, pointing %.3f, full %.3f, peak link "
                     "covered %.3f; Jaccard %.3f, L1 %.3f", w, seed, f["lp"], f["oracle"], f["transfer"],
                     f["transfer_side"], f["written"], f["even"], f["agnostic"], f["self"], cov["pair_share"],
                     cov["demand_share"], cov["point_share"], cov["full_share"], cov["peak_covered_share"],
                     e["matrices"]["jaccard"], e["matrices"]["l1_over_target"])
    prediction = fluid_words(evals)
    log.info("fluid prediction (registered rule on max(1, r)): %s", prediction["overall"])
    static_match = [_static_match(w, s, statics[w, s], archive["result"]["records"]) for w, s in statics]
    result = {"stage": config["stage"], "htsim_commit": hw.ht._commit(), "agnostic": agnostic,
              "statics": [{"workload": w, "seed": s} | {k: v for k, v in st.items() if not k.endswith("link")}
                          for (w, s), st in statics.items()],
              "builds": list(builds.values()), "evaluations": list(evals.values()),
              "fluid_prediction": prediction, "static_match": static_match}
    if config["stage"] == "fluid":
        result["resources"] = _resources(time.perf_counter() - t0)
        return result

    jobs = job_view(config)
    replays = []
    for w, m, s in config["controls"]["replay"]:
        rec = _run(jobs, {"fabric": "rng", "workload": w, "mode": m, "variant": "base", "seed": s},
                   statics[w, s], str(checkpoint), log, t0)
        old = _archived(archive["result"]["records"], w, m, s)
        replays.append({"workload": w, "mode": m, "seed": s, "differences": diff(rec, old),
                        "events": [rec["sim"]["events"], old["sim"]["events"] if old else None], "record": rec})
        log.info("replay %s %s seed %d: %d differing fields, events %s", w, m, s, len(replays[-1]["differences"]),
                 replays[-1]["events"])
    matched = all(not r["differences"] for r in replays) and all(m["equal"] for m in static_match)
    controls = "archive" if matched else "fresh"
    log.info("controls: %s (replays %s, static cells %d of %d equal)", controls,
             [len(r["differences"]) for r in replays], sum(m["equal"] for m in static_match), len(static_match))

    records = []
    for w in config["workloads"]:
        for seed, _ in pairs:
            static = transfer_static(statics[w, seed], builds[w, seed], evals[w, seed])
            records.append(_run(jobs, {"fabric": "rng", "workload": w, "mode": "transfer", "variant": "base",
                                       "seed": seed}, static, str(checkpoint), log, t0))
    if controls == "fresh":
        for m in config["controls"]["modes"]:
            for w in config["workloads"]:
                for seed, _ in pairs:
                    records.append(_run(jobs, {"fabric": "rng", "workload": w, "mode": m, "variant": "base",
                                               "seed": seed}, statics[w, seed], str(checkpoint), log, t0))
    source = records if controls == "fresh" else archive["result"]["records"]
    cells = [paired_cell(records, source, w, s, evals[w, s]) for w in config["workloads"] for s, _ in pairs]
    words = {w: tw.word([c["rho"] for c in cells if c["workload"] == w], [c["kappa"] for c in cells if c["workload"] == w])
             for w in config["workloads"]}
    verdict = {"words": words, "overall": tw.overall(words)}
    log.info("verdict: %s", verdict["overall"])
    return result | {"replays": replays, "controls": controls, "records": records, "cells": cells, "verdict": verdict,
                     "resources": _resources(time.perf_counter() - t0)}


def validate(config: dict, archived: dict) -> None:
    seeds, sources = config["seeds"], config["source_seeds"]
    if len(seeds) != len(sources) or len(set(seeds)) != len(seeds):
        raise ValueError("source_seeds must pair one to one with distinct seeds")
    if any(s == t for s, t in zip(seeds, sources)):
        raise ValueError("a source placement seed equals its target seed: the weights would see the target")
    if config["stage"] not in ("fluid", "packets"):
        raise ValueError(f"unknown stage {config['stage']!r}")
    for key in MATCHED:
        if config[key] != archived[key]:
            raise ValueError(f"{key} differs from the archived P3-U5 config")
    for w, spec in config["workloads"].items():
        if archived["workloads"].get(w) != spec or spec["kind"] not in ("ring", "all_to_all"):
            raise ValueError(f"workload {w} is not P3-U5's ring or MoE all-to-all")
    for m in CONTROL_MODES:
        if config["modes"][m] != archived["modes"][m]:
            raise ValueError(f"mode {m} differs from the archived P3-U5 config")
    expected = {"lb": "oblivious", "paths": 32768, "weights": "transfer", "fabrics": ["rng"]}
    if config["modes"]["transfer"] != expected:
        raise ValueError("the transfer mode must be P3-U5's oracle mode with transfer weights")
    if set(config["controls"]["modes"]) != set(CONTROL_MODES):
        raise ValueError("controls must be oblivious, oracle and agnostic")
    for w, m, s in config["controls"]["replay"]:
        if w not in config["workloads"] or m not in CONTROL_MODES or s not in seeds:
            raise ValueError(f"replay {w} {m} {s} is not a control of this run")
    theta = config["transfer"]["theta"]
    if not theta > 0 or config["transfer"]["side_theta"] != 0:
        raise ValueError("theta must be positive and side_theta 0")


def static_view(config: dict) -> dict:
    """The config htsim_weighted._static and _agnostic read: P3-U5's weightings oracle and agnostic."""
    return {k: config[k] for k in ("design", "lp", "sim", "workloads")} | {
        "modes": {m: config["modes"][m] for m in CONTROL_MODES}}


def job_view(config: dict) -> dict:
    return static_view(config) | {"modes": {m: config["modes"][m] for m in (*CONTROL_MODES, "transfer")}}


def matrix(att, n: int, spec: dict, placement_seed: int):
    """Switch-level matrix of a workload drawn with this placement seed (its phases must agree)."""
    phases, _ = hw._workload(att, n, spec, 1, placement_seed)
    demands = [attachment.switch_traffic(att, flows) for flows in phases]
    if not all(hw._same_matrix(demands[0], d) for d in demands[1:]):
        raise ValueError("phases differ at switch level")
    return demands[0]


def _build(config: dict, workload: str, seed: int, source_seed: int, checkpoint: str) -> dict:
    """Source matrix, its LP and the transfer weights for graph `seed`. Never builds the target."""
    if source_seed == seed:
        raise ValueError("source placement equals the target placement")
    design = json.dumps(config["design"], sort_keys=True)
    spec = hw._spec(config, workload, 1.0)
    key = _digest("build", design, config["lp"], spec, seed, source_seed, config["transfer"])
    path = Path(checkpoint) / "static" / f"transfer-{workload}-{seed}-from-{source_seed}-{key}"
    path.parent.mkdir(parents=True, exist_ok=True)
    weights = path.with_suffix(".weights")
    files = [path.with_suffix(ext) for ext in (".json", ".npz", ".split.npz")]
    if all(f.is_file() for f in files) and weights.is_file():
        saved = json.loads(path.with_suffix(".json").read_text())
        if _sha(weights) == saved["weights_sha256"]:
            return saved | {"from_checkpoint": True}
    topo, att, routing = hw._fabric(design, "rng", seed)
    source = matrix(att, topo.n, spec, source_seed)
    t0 = time.perf_counter()
    result, split, transfer = tw.transfer_split(topo, routing, source, config["lp"], config["transfer"]["theta"])
    lp_s = time.perf_counter() - t0
    side = tw.restrict(topo, routing, source, split, config["transfer"]["side_theta"])
    rows = hx.write_weights(weights, topo, routing, transfer.split)
    side_weights = path.with_suffix(".side.weights")
    hx.write_weights(side_weights, topo, routing, side.split)
    record = {"key": key, "workload": workload, "seed": seed, "source_seed": source_seed,
              "theta": config["transfer"]["theta"], "source_sha256": tw.matrix_digest(source),
              "source_pairs": int(source.src.size),
              "lp": {"r": result.r, "lam": result.lam, "dual_bound": result.dual_bound, "status": result.status,
                     "elapsed_s": lp_s} | result.size | result.timing,
              "states": {"choice": transfer.meta["choice_states"], "covered": transfer.meta["point_states"],
                         "source_positive": transfer.meta["source_positive_states"],
                         "side_covered": side.meta["point_states"]},
              "spray_rows": transfer.meta["spray_rows"], "weight_rows": rows, "weights": str(weights),
              "weights_sha256": _sha(weights), "side_weights": str(side_weights), "side_sha256": _sha(side_weights)}
    np.savez_compressed(path.with_suffix(".npz"), spray_covered=transfer.spray_covered,
                        point_covered=transfer.point_covered, side_covered=side.point_covered)
    np.savez_compressed(path.with_suffix(".split.npz"), spray=transfer.split.spray, point=transfer.split.point)
    _write_json(path.with_suffix(".json"), record)
    return record | {"from_checkpoint": False}


def load_transfer(topo, routing, build: dict, which: str = "") -> tw.Transfer:
    """The transfer split as written (16-bit weights read back) with its coverage masks."""
    masks = np.load(Path(build["weights"]).with_suffix(".npz"))
    weights = build["side_weights"] if which == "side" else build["weights"]
    split = read_weights(Path(weights), topo, routing)
    choice = (routing.next_hop >= 0).sum(axis=2) >= 2
    covered = masks["side_covered"] if which == "side" else masks["point_covered"]
    return tw.Transfer(split=split, spray_covered=masks["spray_covered"], point_covered=covered, choice=choice,
                       meta={"source": "file"})


def _evaluate(config: dict, workload: str, seed: int, build: dict, static: dict, checkpoint: str) -> dict:
    """Target-side checks and fluid replays of the built weights. Runs after the weights exist."""
    design = json.dumps(config["design"], sort_keys=True)
    spec = hw._spec(config, workload, 1.0)
    key = _digest("evaluate", design, config["lp"], spec, seed, build["key"], build["weights_sha256"],
                  static["static_key"])
    path = Path(checkpoint) / "static" / f"evaluate-{workload}-{seed}-{key}.json"
    if path.is_file():
        return json.loads(path.read_text()) | {"from_checkpoint": True}
    topo, att, routing = hw._fabric(design, "rng", seed)
    target = matrix(att, topo.n, spec, seed)
    source = matrix(att, topo.n, spec, build["source_seed"])
    if tw.matrix_digest(source) != build["source_sha256"]:
        raise ValueError("the source matrix changed since the weights were built")
    compared = tw.compare(source, target, topo.capacity)
    oracle_sha = _sha(Path(static["weights"]["oracle"]))
    if compared["source_sha256"] == compared["target_sha256"] or build["weights_sha256"] == oracle_sha:
        raise ValueError("leak: the source matrix or the transfer weights equal the target's")
    masks = np.load(Path(build["weights"]).with_suffix(".npz"))
    float_split = _float_split(build)
    transfer = tw.Transfer(split=float_split, spray_covered=masks["spray_covered"],
                           point_covered=masks["point_covered"], choice=(routing.next_hop >= 0).sum(axis=2) >= 2,
                           meta={})
    replayed = tw.replay(topo, routing, target, transfer)
    written = tw.replay(topo, routing, target, load_transfer(topo, routing, build))
    side = tw.replay(topo, routing, target, load_transfer(topo, routing, build, "side"))
    oracle_file = read_weights(Path(static["weights"]["oracle"]), topo, routing)
    self_split = tw.restrict(topo, routing, target, oracle_file, config["transfer"]["theta"])
    phase = static["phases"][0]
    fluid = {"lp": phase["lp_r"], "oracle": phase["split_r"]["oracle"], "transfer": replayed["r"],
             "transfer_side": side["r"], "written": written["r"], "even": phase["ecmp_r"],
             "agnostic": phase["split_r"]["agnostic"],
             "self": oversub.split_load(topo, routing, target, self_split.split).r}
    checks = {"self": abs(fluid["self"] - fluid["oracle"]) <= SELF_TOL,
              "written": abs(fluid["written"] - fluid["transfer"]) <= WRITTEN_TOL * fluid["transfer"],
              "delivered": abs(replayed["delivered"] - 1) <= 1e-9,
              "load": bool(np.allclose(replayed["arc_load"], oversub.split_load(topo, routing, target, float_split)
                                       .arc_load, rtol=1e-9, atol=1e-9))}
    if not all(checks.values()):
        raise ValueError(f"{workload} seed {seed}: integrity checks failed {checks}")
    record = {"key": key, "workload": workload, "seed": seed, "source_seed": build["source_seed"],
              "matrices": compared, "oracle_weights_sha256": oracle_sha,
              "transfer_weights_sha256": build["weights_sha256"], "fluid": fluid, "checks": checks,
              "coverage": {k: v for k, v in written.items() if k not in ("r", "arc_load")},
              "coverage_float": {k: v for k, v in replayed.items() if k not in ("r", "arc_load")},
              "coverage_side": {k: v for k, v in side.items() if k not in ("r", "arc_load")}}
    _write_json(path, record)
    return record | {"from_checkpoint": False}


def _float_split(build: dict) -> oversub.Split:
    """The unrounded transfer split saved when the weights were built."""
    saved = np.load(Path(build["weights"]).with_suffix(".split.npz"))
    return oversub.Split(spray=saved["spray"], point=saved["point"], meta={"source": "transfer"})


def transfer_static(static: dict, build: dict, evaluation: dict) -> dict:
    """The target static of P3-U5 with the transfer weights and their fluid r added."""
    out = copy.deepcopy({k: v for k, v in static.items() if k != "from_checkpoint"})
    out["weights"]["transfer"] = build["weights"]
    for phase in out["phases"]:
        phase["split_r"]["transfer"] = evaluation["fluid"]["transfer"]
    out["static_key"] = f"{static['static_key']}+transfer-{build['key']}"
    return out


def fluid_words(evals: dict) -> dict:
    """The registered rule on the fluid bounds max(1, r): the prediction logged before packet runs."""
    cells = {}
    for (w, s), e in evals.items():
        f = e["fluid"]
        bound = {m: max(1.0, f[m]) for m in ("oracle", "transfer", "even")}
        rho, kappa = (tw.paired(bound["transfer"], bound["oracle"], bound["even"]) if bound["even"] > bound["oracle"]
                      else (bound["transfer"] / bound["oracle"], float("nan")))
        cells.setdefault(w, []).append({"seed": s, "rho": rho, "kappa": kappa})
    words = {w: tw.word([c["rho"] for c in cs], [c["kappa"] for c in cs]) for w, cs in cells.items()}
    return {"cells": cells, "words": words, "overall": tw.overall(words)}


def paired_cell(records: list, controls: list, workload: str, seed: int, evaluation: dict) -> dict:
    t = {m: _t(controls, workload, m, seed) for m in CONTROL_MODES} | {"transfer": _t(records, workload, "transfer", seed)}
    rho, kappa = tw.paired(t["transfer"], t["oracle"], t["oblivious"])
    return {"workload": workload, "seed": seed, "t": t, "rho": rho, "kappa": kappa,
            "minus_agnostic": t["transfer"] - t["agnostic"], "fluid": evaluation["fluid"],
            "coverage": evaluation["coverage"]}


def _t(records: list, workload: str, mode: str, seed: int) -> float:
    found = [r["completion"]["t_over_nic"] for r in records
             if r["fabric"] == "rng" and r["workload"] == workload and r["mode"] == mode and r["seed"] == seed]
    if len(found) != 1:
        raise ValueError(f"{len(found)} records for {workload} {mode} seed {seed}")
    return found[0]


def _run(config: dict, job: dict, static: dict, checkpoint: str, log, t0: float) -> dict:
    rec = hw._job(config, job, static, checkpoint)
    f, c = rec["forwarding"], rec["completion"]
    log.info("[%.0f s] %s %s seed %d%s: T/t_nic %.4f (split %.3f, paths max-min %.3f), LP link gap %.3f, hops %.2f, "
             "illegal %d untraced %d unfinished %d, %.1f M events in %.0f s, peak child RSS %.0f MB",
             time.perf_counter() - t0, job["workload"], job["mode"], job["seed"],
             " (checkpoint)" if rec["from_checkpoint"] else "", c["t_over_nic"], c["split_over_nic"],
             c["fluid_over_nic"], rec["lp_gap"]["l1"], f["fabric_hops"], f["illegal"], f["untraced"], c["unfinished"],
             rec["sim"]["events"] / 1e6, rec["sim"]["wall_s"], _child_rss_mb())
    if f["illegal"] or f["untraced"] or c["unfinished"]:
        raise ValueError(f"invalid run {job}: illegal {f['illegal']}, untraced {f['untraced']}, "
                         f"unfinished {c['unfinished']}")
    return rec


def _archived(records: list, workload: str, mode: str, seed: int) -> dict | None:
    found = [r for r in records if r["fabric"] == "rng" and r["workload"] == workload and r["mode"] == mode
             and r["seed"] == seed]
    return found[0] if len(found) == 1 else None


def _static_match(workload: str, seed: int, static: dict, archived: list) -> dict:
    old = _archived(archived, workload, "oracle", seed)
    new = static["phases"]
    if old is None:
        return {"workload": workload, "seed": seed, "equal": False, "differences": ["no archived oracle record"]}
    diffs = [f"phase {i} {k}: {a.get(k)!r} != {b.get(k)!r}" for i, (a, b) in enumerate(zip(new, old["phases"]))
             for k in STATIC_FIELDS if a.get(k) != b.get(k)]
    if len(new) != len(old["phases"]):
        diffs.append(f"{len(new)} phases, archived {len(old['phases'])}")
    return {"workload": workload, "seed": seed, "equal": not diffs, "differences": diffs}


def diff(new: dict, old: dict | None, path: str = "") -> list[str]:
    """Every differing field but the volatile ones, lists element by element."""
    if old is None:
        return [f"{path or 'record'} missing from the archive"]
    out = []
    for k in sorted(set(new) | set(old)):
        if k in VOLATILE:
            continue
        a, b = new.get(k), old.get(k)
        if isinstance(a, dict) and isinstance(b, dict):
            out += diff(a, b, f"{path}.{k}")
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and any(isinstance(x, dict) for x in a):
            for i, (x, y) in enumerate(zip(a, b)):
                out += diff(x, y, f"{path}.{k}[{i}]") if isinstance(x, dict) else ([] if x == y else [f"{path}.{k}[{i}]"])
        elif a != b:
            out.append(f"{path}.{k}: {a!r} != {b!r}")
    return out


def _resources(elapsed: float) -> dict:
    me, children = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"elapsed_s": elapsed, "self_maxrss_mb": me.ru_maxrss / 1024, "children_maxrss_mb": children.ru_maxrss / 1024,
            "self_cpu_s": me.ru_utime + me.ru_stime, "children_cpu_s": children.ru_utime + children.ru_stime}


def _child_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _digest(*parts) -> str:
    h = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode())
    h.update(Path(__file__).read_bytes())
    h.update(Path(tw.__file__).read_bytes())
    h.update(hw._digest().encode())
    return h.hexdigest()[:16]


def _write_json(path: Path, record: dict) -> None:
    hw._write_json(path, record)
