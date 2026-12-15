"""P3-U5: LP-weighted splitting in GraphSwitch on a cost-saving RNG, against REPS, oblivious spray and
the rail fat tree at the same GPU count (phase3/PLAN.md section 7).

`design` is {gpus, ports, placement, tors, p, h}: the RNG is a P3-U1 candidate (nonblocking_search.
candidate and attachment_for: `tors` ToRs, servers split as evenly as whole servers allow, one
random d-regular graph with d = ports - the larger NIC count), routed by Spraypoint (p, h, seed =
the run seed); the graph of seed s is P3-U1's graph seed s. The tree is aifabric.rail_fat_tree(gpus,
ports) with shortest.build. Hosts are GPU NICs.

For placement per_rail, gpus is the eight-rail total and tors the count on one
rail. Simulate one isolated plane of each fabric with the full job's bytes on
that rail. Its completion time does not estimate the slowest of eight planes.

`workloads` are P3-U4's (htsim_transport._workload) except the permutation: switches of equal NIC
count are deranged as in P3-U1 (nonblocking_search.switch_permutation at traffic seed (seed, 1), its
matrix 0), and NIC j of a switch sends to NIC j of its partner, rotated by one when the two share a
server; one long-lived connection per GPU pair and QP.

Weights (oversub.lp_split, written by htsim_export.write_weights):
  oracle     the LP of the simulated matrix, per (RNG, workload, seed). Every phase of these
             workloads has the same switch-level matrix (the MoE dispatch is symmetric, so the
             combine repeats it), so one LP serves the run; the run fails otherwise.
  agnostic   one LP per graph seed for the uniform all-to-all: every switch sends its NIC capacity
             to all others in proportion to theirs, the average of all switch permutations.
  <name>     a `weightings` entry, computed per graph seed from the topology alone
             (local_weights.split): {kind: distance, base: b} or {kind: hose}; `every_row: true`
             writes even rows too (P3-U9).

`variants` (P3-U9; default one variant, base) runs every job again per variant: `extra` adds
htsim_graph flags (-linkspeed_gbps, -q_bdp), `size_scale` multiplies the workloads' message size
and `workloads` limits the variant to those workloads. A mode's `seeds` limits it to those seeds.

`modes` are P3-U4's plus `weights: oracle | agnostic` and `fabrics`. Stage 1 solves the LPs (in
`lp_workers` processes): per job the LP, ECMP and weighted-split fluid r of each phase, with their
link loads. Stage 2 runs htsim_graph once per (fabric, workload, mode, seed) with -trace, at most
`heavy_workers` of the all-to-all runs with 16 or more connections per pair at a time (each holds
several GB), and records what P3-U4 recorded (completion, slowest pair, imbalance, forwarding, the
LP, ECMP and max-min-on-the-realized-paths references) plus:

  completion.split_over_nic   sum t_nic * max(1, r) of the split the mode applies: the LP split for
                              oracle, the agnostic split, the even split (= ECMP) otherwise
  lp_gap                      realized link loads (traced link shares times each connection's
                              bytes) against the LP's arc flows over fabric links: L1 over the LP
                              total, and the realized peak over the LP peak

Stage 1 and 2 records go to <checkpoint>/ keyed by their inputs and this code, so a killed run resumes.
"""

import hashlib
import json
import multiprocessing
import os
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import cache
from pathlib import Path

import numpy as np

from rnglab import aifabric, attachment, local_weights, oversub, shortest
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_transport as ht
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments.htsim_validation import _illegal, _multipath
from rnglab.experiments.tier_crossover import RAILS
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.traffic import GpuTraffic, Traffic

FABRICS = ("rng", "fat_tree")
LP_WEIGHTS = ("oracle", "agnostic")
PERM_SEED = 1  # nonblocking_search.SWITCH_PERMUTATION: traffic seed (seed, 1) is P3-U1's matrix 0


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    checkpoint = Path(config.get("checkpoint", f"results/{config['experiment']}/checkpoint"))
    (checkpoint / "static").mkdir(parents=True, exist_ok=True)
    context = multiprocessing.get_context("spawn")
    t0 = time.perf_counter()

    modes, variants = config["modes"], config.get("variants", {"base": {}})
    jobs = [{"fabric": f, "workload": w, "mode": m, "variant": v, "seed": s} for v, var in variants.items()
            for f in FABRICS for w in config["workloads"] for m in modes for s in config["seeds"]
            if f in modes[m].get("fabrics", FABRICS) and w in modes[m].get("workloads", [w])
            and s in modes[m].get("seeds", [s]) and w in var.get("workloads", [w])]
    seeds = sorted({j["seed"] for j in jobs})
    with ProcessPoolExecutor(config.get("lp_workers", 1), mp_context=context) as pool:
        agnostic = {}
        if "agnostic" in _weightings(config):
            agnostic = dict(zip(seeds, pool.map(_agnostic, [config] * len(seeds), seeds, [str(checkpoint)] * len(seeds))))
        for seed, a in agnostic.items():
            log.info("agnostic LP seed %d: uniform all-to-all r %.4f (%s), %d spray pairs, %.0f s%s", seed, a["r"],
                     a["status"], a["spray_pairs"], a["lp_s"], " (checkpoint)" if a["from_checkpoint"] else "")
        names = [(n, s) for n in sorted(_weightings(config) - set(LP_WEIGHTS)) for s in seeds]
        local = dict(zip(names, pool.map(_local, [config] * len(names), *zip(*names), [str(checkpoint)] * len(names))))
        for (name, seed), a in local.items():
            log.info("%s weights seed %d: %s, %d spray and %d point rows%s", name, seed, a["spec"],
                     a["weight_rows"]["spray"], a["weight_rows"]["point"], " (checkpoint)" if a["from_checkpoint"] else "")
        keys = sorted({(j["fabric"], j["workload"], j["seed"], _scale(config, j)) for j in jobs})
        f, w, s, scale = zip(*keys) if keys else ((),) * 4
        statics = dict(zip(keys, pool.map(_static, [config] * len(keys), f, w, s, [str(checkpoint)] * len(keys), scale)))
    for (f, w, s, scale), st in statics.items():
        p = st["phases"][0]
        log.info("static %s %s x%g seed %d: LP r %.4f (%s), ECMP r %.4f, split r %s, %d pairs%s", f, w, scale, s,
                 p["lp_r"], p["lp_status"], p["ecmp_r"], {k: round(v, 4) for k, v in p["split_r"].items()},
                 p["pairs"], " (checkpoint)" if st["from_checkpoint"] else "")
    log.info("%d htsim jobs in %d workers (%d heavy at most), htsim %s, checkpoint %s", len(jobs),
             config.get("workers", 1), config.get("heavy_workers", 1), ht._commit(), checkpoint)
    records = []
    for r in _schedule(config, jobs, statics, str(checkpoint), context):
        records.append(r)
        c = r["completion"]
        log.info("[%d/%d %.0f s] %s %s %s %s seed %d%s: T/t_nic %.3f (lp %.2f ecmp %.2f split %.2f fluid %.2f), "
                 "LP link gap %.3f, slowest %.3f, illegal %d multipath %d, %d conns, %.1f M events in %.0f s",
                 len(records), len(jobs), time.perf_counter() - t0, r["variant"], r["fabric"], r["workload"], r["mode"],
                 r["seed"],
                 " (checkpoint)" if r["from_checkpoint"] else "", c["t_over_nic"], c["lp_over_nic"],
                 c["ecmp_over_nic"], c["split_over_nic"], c["fluid_over_nic"], r["lp_gap"]["l1"], r["slowest"]["sim"],
                 r["forwarding"]["illegal"], r["forwarding"]["multipath"], r["connections"], r["sim"]["events"] / 1e6,
                 r["sim"]["wall_s"])
    order = {k: list(config[k]) for k in ("workloads", "modes")} | {"variants": list(variants)}
    records.sort(key=lambda r: (order["variants"].index(r["variant"]), FABRICS.index(r["fabric"]),
                                order["workloads"].index(r["workload"]), order["modes"].index(r["mode"]), r["seed"]))
    return {"htsim_commit": ht._commit(), "agnostic": agnostic,
            "local": [{"name": n} | a for (n, _), a in local.items()],
            "statics": [{"fabric": f, "workload": w, "seed": s, "size_scale": scale}
                        | {k: v for k, v in st.items() if not k.endswith("link")}
                        for (f, w, s, scale), st in statics.items()],
            "records": records, "summary": ht.summarize([r | {"design": r["variant"]} for r in records])}


def _schedule(config, jobs, statics, checkpoint, context):
    """Yield finished job records, longest first, with at most heavy_workers heavy jobs running."""
    pending = sorted(jobs, key=lambda j: _weight(config, j), reverse=True)
    heavy_cap = config.get("heavy_workers", 1)
    running: dict = {}
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        while pending or running:
            while pending and len(running) < config.get("workers", 1):
                heavy_now = sum(_heavy(config, j) for j in running.values())
                pick = next((j for j in pending if not _heavy(config, j) or heavy_now < heavy_cap), None)
                if pick is None:
                    break
                pending.remove(pick)
                static = statics[pick["fabric"], pick["workload"], pick["seed"], _scale(config, pick)]
                running[pool.submit(_job, config, pick, static, checkpoint)] = pick
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                del running[future]
                yield future.result()


def _heavy(config: dict, job: dict) -> bool:
    return (config["workloads"][job["workload"]]["kind"] == "all_to_all"
            and config["modes"][job["mode"]].get("connections", 1) >= 16)


def _weight(config: dict, job: dict):
    kind = config["workloads"][job["workload"]]["kind"]
    return (_heavy(config, job), _scale(config, job), kind == "all_to_all", kind == "ring", job["fabric"] == "rng")


def _scale(config: dict, job: dict) -> float:
    return float(config.get("variants", {"base": {}})[job["variant"]].get("size_scale", 1.0))


def _spec(config: dict, workload: str, scale: float) -> dict:
    spec = dict(config["workloads"][workload])
    if scale != 1.0:
        spec["size"] = spec["size"] * scale
    design = config["design"]
    if design["placement"] == "per_rail" and spec["kind"] == "ring":
        # ring_allreduce assigns 2(G-1)/G * size / R to each network edge.
        # Its single-plane call has G/R ranks and one channel instead.
        g = design["gpus"]
        spec["size"] *= (g - 1) / (RAILS * (g - RAILS))
    return spec


def _weightings(config: dict) -> set:
    return {m["weights"] for m in config["modes"].values() if m.get("weights")}


@cache
def _fabric(design_json: str, fabric: str, seed: int):
    design = json.loads(design_json)
    plane = design["placement"] == "per_rail"
    gpus = design["gpus"]
    if plane:
        gpus, remainder = divmod(gpus, RAILS)
        if remainder or gpus < 2:
            raise ValueError("per_rail needs whole servers and at least two endpoints per plane")
    if fabric == "fat_tree":
        topo, att = aifabric.rail_fat_tree(gpus, design["ports"], gpus_per_server=1 if plane else RAILS)
        return topo, att, shortest.build(topo)
    case = ns.Case("p3u5", "figure14" if plane else design["placement"], gpus, design["ports"], (design["h"],), {})
    cand = ns.candidate(case, design["tors"])
    if isinstance(cand, str):
        raise ValueError(f"no RNG with {design['tors']} ToRs: {cand}")
    if plane:
        att = attachment.Attachment(gpus=gpus, server=np.arange(gpus), rail=np.zeros(gpus, dtype=np.int32),
                                    switch=np.repeat(np.arange(cand.n), cand.capacity().astype(int)),
                                    nic_capacity=1.0, meta={"placement": "per_rail"})
    else:
        att = ns.attachment_for(case, cand)
    topo = attachment.attach(aifabric.regular(cand.n, cand.d, seed), att)
    return topo, att, build(topo, SpraypointConfig(p=design["p"], h=design["h"], seed=seed))


def class_permutation(att, n: int, seed: int) -> GpuTraffic:
    """P3-U1's switch permutation (a derangement per NIC count) lifted to GPUs: NIC j of a switch
    sends to NIC j of its partner, both in GPU order, rotated by one where they share a server."""
    switch_level = ns.switch_permutation(att.switch_capacity(n), (seed, PERM_SEED))
    nics = [np.flatnonzero(att.switch == u) for u in range(n)]
    src, dst = [], []
    for u, v in zip(switch_level.src.tolist(), switch_level.dst.tolist()):
        mine, theirs = nics[u], nics[v]
        if np.any(att.server[mine] == att.server[theirs]):
            theirs = np.roll(theirs, 1)
        if np.any(att.server[mine] == att.server[theirs]):
            raise ValueError(f"switches {u} and {v}: no rotation keeps every pair on different servers")
        src.append(mine)
        dst.append(theirs)
    src, dst = np.concatenate(src), np.concatenate(dst)
    meta = {"collective": "class_permutation", "switches": n, "seed": [seed, PERM_SEED]}
    return GpuTraffic(src=src.astype(np.int32), dst=dst.astype(np.int32), bytes=np.ones(src.size), meta=meta)


def _workload(att, n: int, spec: dict, conns: int, seed: int):
    if spec["kind"] == "permutation":
        flows = class_permutation(att, n, seed)
        return [flows], hc.long_lived(flows, att.server, conns)
    return ht._workload(att, spec, conns, seed)


def uniform_all_to_all(capacity: np.ndarray) -> Traffic:
    """Every switch sends its capacity to all others in proportion to theirs."""
    n = capacity.size
    s, t = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    off = s != t
    rate = (capacity[t] / (capacity.sum() - capacity[s]))[off]
    return Traffic(src=s[off].astype(np.int32), dst=t[off].astype(np.int32), rate=rate,
                   meta={"pattern": "uniform_all_to_all"})


def _weights_cached(path: Path) -> bool:
    return all(path.with_suffix(ext).is_file() for ext in (".json", ".weights", ".npz"))


def _agnostic(config: dict, seed: int, checkpoint: str) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    path = Path(checkpoint) / "static" / f"agnostic-{seed}-{_digest(design, config['lp'])}"
    path.parent.mkdir(parents=True, exist_ok=True)
    if _weights_cached(path):
        return json.loads(path.with_suffix(".json").read_text()) | {"from_checkpoint": True}
    topo, _, routing = _fabric(design, "rng", seed)
    t0 = time.perf_counter()
    result, split = oversub.lp_split(topo, routing, uniform_all_to_all(topo.capacity), **config["lp"])
    np.savez_compressed(path.with_suffix(".npz"), spray=split.spray, point=split.point)
    rows = hx.write_weights(path.with_suffix(".weights"), topo, routing, split)
    record = {"seed": seed, "r": result.r, "status": result.status, "lp_s": time.perf_counter() - t0,
              "columns": result.size["columns"], "spray_pairs": split.meta["spray_pairs"], "weight_rows": rows,
              "weights": str(path.with_suffix(".weights"))}
    _write_json(path.with_suffix(".json"), record)
    return record | {"from_checkpoint": False}


def _local(config: dict, name: str, seed: int, checkpoint: str) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    spec = config["weightings"][name]
    path = Path(checkpoint) / "static" / f"{name}-{seed}-{_digest(design, spec)}"
    path.parent.mkdir(parents=True, exist_ok=True)
    if _weights_cached(path):
        return json.loads(path.with_suffix(".json").read_text()) | {"from_checkpoint": True}
    topo, _, routing = _fabric(design, "rng", seed)
    split = local_weights.split(topo, routing, spec)
    np.savez_compressed(path.with_suffix(".npz"), spray=split.spray, point=split.point)
    rows = hx.write_weights(path.with_suffix(".weights"), topo, routing, split, every_row=spec.get("every_row", False))
    record = {"seed": seed, "spec": spec, "weight_rows": rows, "weights": str(path.with_suffix(".weights")),
              "npz": str(path.with_suffix(".npz"))}
    _write_json(path.with_suffix(".json"), record)
    return record | {"from_checkpoint": False}


def _static(config: dict, fabric: str, workload: str, seed: int, checkpoint: str, scale: float = 1.0) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    spec = _spec(config, workload, scale)
    # The distributed and sensitivity sweeps share a directory. A cached phase
    # contains split_r and weight file paths for exactly the requested schemes.
    schemes = _weightings(config) if fabric == "rng" else set()
    local = {name: config["weightings"][name] for name in schemes - set(LP_WEIGHTS)}
    key = _digest(design, config["lp"], spec, sorted(schemes), local)
    path = Path(checkpoint) / "static" / f"{fabric}-{workload}-{seed}-{key}"
    if path.with_suffix(".json").exists():
        saved = json.loads(path.with_suffix(".json").read_text())
        if all(Path(w).is_file() for w in saved["weights"].values()):
            return saved | {"from_checkpoint": True}
    topo, att, routing = _fabric(design, fabric, seed)
    phases, _ = _workload(att, topo.n, spec, 1, seed)
    demands = [attachment.switch_traffic(att, flows) for flows in phases]
    if not all(_same_matrix(demands[0], d) for d in demands[1:]):
        raise ValueError(f"{workload}: phases differ at switch level; the oracle needs one LP per phase")
    t0 = time.perf_counter()
    result, split = oversub.lp_split(topo, routing, demands[0], **config["lp"])
    lp_s = time.perf_counter() - t0
    ecmp = oversub.ecmp(topo, routing, demands[0])
    split_r = {"oracle": oversub.split_load(topo, routing, demands[0], split).r}
    record = {"static_key": key, "weights": {}}
    if fabric == "rng":
        hx.write_weights(path.with_suffix(".weights"), topo, routing, split)
        record["weights"]["oracle"] = str(path.with_suffix(".weights"))
        stored = {}
        if "agnostic" in schemes:
            stored["agnostic"] = Path(checkpoint) / "static" / f"agnostic-{seed}-{_digest(design, config['lp'])}"
        for name in sorted(local):
            stored[name] = Path(checkpoint) / "static" / f"{name}-{seed}-{_digest(design, local[name])}"
        for name, base in stored.items():
            saved = np.load(base.with_suffix(".npz"))
            split_r[name] = oversub.split_load(topo, routing, demands[0],
                                               oversub.Split(saved["spray"], saved["point"], {})).r
            record["weights"][name] = str(base.with_suffix(".weights"))
    scale = demands[0].meta["peak_nic_bytes"]
    phase = {"lp_r": result.r, "lp_status": result.status, "ecmp_r": ecmp.r, "split_r": split_r,
             "peak_nic_bytes": scale, "pairs": int(demands[0].src.size), "lp_s": lp_s,
             "lp_columns": result.size["columns"]}
    record |= {"phases": [phase] * len(phases),
               "lp_link": (len(phases) * result.utilization / result.lam * scale).tolist(),
               "ecmp_link": (len(phases) * ecmp.utilization * scale).tolist()}
    _write_json(path.with_suffix(".json"), record)
    return record | {"from_checkpoint": False}


def _same_matrix(a: Traffic, b: Traffic) -> bool:
    def key(t):
        order = np.lexsort((t.dst, t.src))
        return t.src[order], t.dst[order], t.rate[order]
    (sa, da, ra), (sb, db, rb) = key(a), key(b)
    return (sa.size == sb.size and np.array_equal(sa, sb) and np.array_equal(da, db)
            and np.allclose(ra, rb, rtol=1e-12, atol=0))


def _job(config: dict, job: dict, static: dict, checkpoint: str) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    mode, sim = config["modes"][job["mode"]], config["sim"]
    variant = config.get("variants", {"base": {}})[job["variant"]]
    workload = _spec(config, job["workload"], _scale(config, job))
    topo, att, routing = _fabric(design, job["fabric"], job["seed"])
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    phases, schedule = _workload(att, topo.n, workload, mode.get("connections", 1), job["seed"])
    end_us = workload.get("end_us", sim["end_us"])
    args = {"transport": mode.get("transport", "uec"), "lb": mode["lb"], "paths": mode.get("paths", 256),
            "end_us": end_us, "window_us": tuple(workload.get("window_us", (0, end_us))), "seed": job["seed"],
            "extra": tuple(sim.get("extra", [])) + tuple(mode.get("extra", [])) + tuple(map(str, variant.get("extra", [])))}
    weights = Path(static["weights"][mode["weights"]]) if mode.get("weights") else None

    with tempfile.TemporaryDirectory(prefix="p3u5-") as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        hc.write(tmp / "matrix.cm", att.gpus, schedule)
        files = [tmp / "graph.txt", tmp / "matrix.cm"] + ([weights] if weights else [])
        key = _key(files, {"args": args, "job": job, "mode": mode, "static_key": static["static_key"]})
        path = Path(checkpoint) / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text()) | {"from_checkpoint": True}
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt", trace=True, weights=weights, **args)

    split = mode.get("weights") or "even"
    record = {**job, "lb": mode["lb"], "paths": args["paths"], "weights": split,
              "connections_per_pair": mode.get("connections", 1), "connections": int(schedule.src.size),
              "switches": int(topo.n), "hosts": int(att.gpus), "key": key}
    record |= _measure(topo, routing, att, hosts, exported, phases, schedule, res, workload["kind"], mode["lb"],
                       static, split)
    record["sim"] = {k: res.header[k] for k in ("events", "wall_s", "process_s", "rtt_ps", "bdp_pkt", "queue_bytes")} | {
        "simulated_s": res.header["end_ps"] * 1e-12, "window_s": res.window_s}
    _write_json(path, record)
    return record | {"from_checkpoint": False}


def _measure(topo, routing, att, hosts, exported, phases, s, res, kind: str, lb: str, static: dict,
             split: str) -> dict:
    """htsim_transport._measure with the stage-1 references, the mode's split and the LP link gap."""
    linkspeed, mtu, fabric = res.header["linkspeed_bps"], res.header["mtu"], exported.fabric
    forwarding = {"illegal": _illegal(res.trace, exported, routing, hosts, s.src, s.dst),
                  "multipath": _multipath(res.trace, exported, routing, hosts, s.src) if lb == "single" else 0}
    paths, untraced = ht._paths(res.trace, s, exported, lb)
    forwarding["untraced"] = untraced
    forwarding["fabric_hops"] = float(np.asarray(paths[:, :fabric].sum(axis=1)).mean())
    lp_link = np.asarray(static["lp_link"])[exported.arc]
    refs_imbalance = {"lp": ht._imbalance(lp_link), "ecmp": ht._imbalance(np.asarray(static["ecmp_link"])[exported.arc])}
    meta = static["phases"]
    split_r = [p["split_r"].get(split, p["ecmp_r"]) if split != "even" else p["ecmp_r"] for p in meta]

    if kind == "permutation":
        conns = np.bincount(s.pair)[s.pair]  # a connection's demand is 1 / its pair's connections
        realized = (paths.T @ (1.0 / conns))[:fabric]
        rate = res.rate()
        pair_rate = np.bincount(s.pair, rate)[np.unique(s.pair)]
        model = hc.maxmin(paths, exported.capacity)
        model_pair = np.bincount(s.pair, model)[np.unique(s.pair)]
        path_r = float((paths.T @ (1.0 / conns) / exported.capacity).max())
        completion = {"t_over_nic": float(1 / pair_rate.min()), "lp_over_nic": max(1.0, meta[0]["lp_r"]),
                      "ecmp_over_nic": max(1.0, meta[0]["ecmp_r"]), "split_over_nic": max(1.0, split_r[0]),
                      "paths_over_nic": max(1.0, path_r), "fluid_over_nic": float(1 / model_pair.min()), "unfinished": 0}
        slowest = {"sim": float(pair_rate.min()), "sim_mean": float(pair_rate.mean()),
                   "lp": min(1.0, 1 / meta[0]["lp_r"]), "ecmp": min(1.0, 1 / meta[0]["ecmp_r"]),
                   "fluid": float(model_pair.min()), "fluid_mean": float(model_pair.mean())}
        sim_imbalance = ht._imbalance(res.link_bytes[:fabric].astype(float))
    else:
        realized = (paths.T @ s.size.astype(np.float64))[:fabric]
        wire = hc.wire_bytes(s.size, mtu)
        finish = np.where(res.finish_ps >= 0, res.finish_ps * 1e-12, np.inf)
        t_nic = np.array([ht._nic_time(s, wire, p, att.gpus, linkspeed) for p in range(len(phases))])
        nic = float(t_nic.sum())
        bound = {name: float((t_nic * np.maximum(1, values)).sum()) / nic
                 for name, values in (("lp", [p["lp_r"] for p in meta]), ("ecmp", [p["ecmp_r"] for p in meta]),
                                      ("split", split_r))}
        capacity = exported.capacity * linkspeed / 8
        model = hc.fluid_finish(s, paths, capacity, wire)
        first = s.phase == 0
        pairs, inverse = np.unique(s.pair[first], return_inverse=True)
        sim_pair = ht._pair_rate(wire[first], finish[first], inverse, pairs.size, linkspeed)
        model_pair = ht._pair_rate(wire[first], model[first], inverse, pairs.size, linkspeed)
        completion = {"t_s": float(finish.max()), "t_nic_s": nic, "t_over_nic": float(finish.max()) / nic,
                      "lp_over_nic": bound["lp"], "ecmp_over_nic": bound["ecmp"], "split_over_nic": bound["split"],
                      "paths_over_nic": float((paths.T @ wire / capacity).max()) / nic,
                      "fluid_over_nic": float(model.max()) / nic, "unfinished": int(np.isinf(finish).sum())}
        if kind == "ring":
            completion["fluid_coupled_over_nic"] = ht._coupled_ring(paths, s, att, exported.capacity)
        slowest = {"sim": float(sim_pair.min()), "sim_mean": float(sim_pair.mean()),
                   "lp": min(1.0, 1 / meta[0]["lp_r"]), "ecmp": min(1.0, 1 / meta[0]["ecmp_r"]),
                   "fluid": float(model_pair.min()), "fluid_mean": float(model_pair.mean())}
        sim_imbalance = ht._imbalance(res.link_bytes[:fabric].astype(float))
    lp_gap = {"l1": float(np.abs(realized - lp_link).sum() / lp_link.sum()),
              "peak": float(realized.max() / lp_link.max())}
    return {"phases": meta, "forwarding": forwarding, "completion": completion, "slowest": slowest,
            "imbalance": {"sim": sim_imbalance, "realized": ht._imbalance(realized)} | refs_imbalance,
            "lp_gap": lp_gap}


def _key(files: list[Path], args: dict) -> str:
    h = hashlib.sha256()
    for path in files:
        h.update(path.read_bytes())
    h.update(json.dumps(args, sort_keys=True, default=list).encode())
    h.update(_code_digest().encode())
    return h.hexdigest()[:24]


@cache
def _code_digest() -> str:
    h = hashlib.sha256(ht._code_digest().encode())
    h.update(Path(__file__).read_bytes())
    return h.hexdigest()


def _digest(*parts) -> str:
    h = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode())
    h.update(Path(__file__).read_bytes())
    for module in (oversub, hx, local_weights, aifabric, attachment, ns, ht):
        h.update(Path(module.__file__).read_bytes())
    return h.hexdigest()[:16]


def _write_json(path: Path, record: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, default=ht._to_json))
    tmp.rename(path)
