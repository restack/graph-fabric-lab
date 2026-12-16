"""P3-U16: P3-U5's oracle LP weights at finite precision (phase3/notes/u16.md).

The fabric, workloads, LP and packet measures are P3-U5's (htsim_weighted): the 232-ToR rail RNG
(d = 46, Spraypoint p = 46, h = 4), ring and MoE all-to-all, the LP of the simulated matrix per
(workload, seed). Only the weights file changes. Config keys beyond P3-U5's:

  transport    {lb, paths}: every packet run uses this sprayer (oblivious over 32768 entropies)
  conditions   name -> {interpretation, bits, packets}
                 exporter  htsim_export.write_weights as P3-U5 called it (bits must be 16)
                 scale     write_weights(scale=2**bits): the same rule at another scale
                 slots     weight_precision.table(slots): exactly 2**bits slots per weighted group
               packets: true, false, or conditional (slots only: run when SLOT_TRIGGER fires)
  jobs         optional [{workload, seed}] subset (the pilot)
  checkpoint   resumable LP and run records; tmpdir: htsim's input, output and trace files

Stage 1, per (workload, seed): the LP (cached with its split), ECMP r, the full split's fluid load,
then per condition its weights file, the table parsed back from that file, whether it equals the
rule's table, the replayed split's fluid r (r_hat) and its support loss (weight_precision).
Stage 2 runs htsim once per (workload, seed, condition with packets), one at a time, in the
registered order, and records htsim_weighted._measure plus

  integrity    the weights file's sha256 against stage 1, off_support (traced hops whose group gave
               that link weight 0), and q_gap: realized link loads against the replayed split's
  resources    htsim wall and process time, peak RSS of htsim children so far and of this process
"""

import hashlib
import json
import os
import resource
import tempfile
import time
from functools import cache
from pathlib import Path

import numpy as np

from rnglab import attachment, oversub
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab import weight_precision as wp
from rnglab.experiments import htsim_transport as ht
from rnglab.experiments import htsim_weighted as hw

SLOT_TRIGGER = 0.02  # registered: slots-b packets if r_hat(slots-b) - r_hat(scale-b) > this or r_hat(slots-b) > 1


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    checkpoint, tmpdir = Path(config["checkpoint"]), Path(config["tmpdir"])
    for d in (checkpoint / "static", checkpoint / "runs", tmpdir):
        d.mkdir(parents=True, exist_ok=True)
    _check_conditions(config["conditions"])
    t0 = time.perf_counter()
    cells = [(w, s) for s in config["seeds"] for w in config["workloads"]
             if "jobs" not in config or {"workload": w, "seed": s} in config["jobs"]]
    statics = {}
    for w, s in cells:
        st = _static(config, w, s, checkpoint)
        statics[w, s] = st
        log.info("static %s seed %d: LP r %.6f (%s, %d columns, %.0f s%s), full split r %.6f, ECMP r %.4f", w, s,
                 st["lp_r"], st["lp_status"], st["lp_columns"], st["lp_s"],
                 ", checkpoint" if st["lp_from_checkpoint"] else "", st["full_r"], st["ecmp_r"])
        for name, c in st["conditions"].items():
            drop = c["support"]["spray"]["entries_dropped"] + c["support"]["point"]["entries_dropped"]
            log.info("  %s: r_hat %.6f (x%.4f of full), %d dropped entries, dropped flow %.2e, moved flow %.2e, "
                     "file = rule %s, sha256 %s", name, c["r_hat"], c["rho"], drop,
                     c["support"]["spray"]["dropped_flow_fraction"] + c["support"]["point"]["dropped_flow_fraction"],
                     c["support"]["spray"]["moved_flow_fraction"], c["matches_rule"], c["sha256"][:12])
    trigger = _slot_trigger(config["conditions"], statics)
    for name, t in trigger.items():
        log.info("slot trigger %s: %s (largest r_hat gap to %s %.4f, largest r_hat %.4f)", name,
                 "fires, packets run" if t["fires"] else "does not fire, static only", t["scale"], t["max_gap"],
                 t["max_r_hat"])
    jobs = [{"workload": w, "seed": s, "condition": name} for w, s in cells for name, c in config["conditions"].items()
            if c["packets"] is True or (c["packets"] == "conditional" and trigger[name]["fires"])]
    log.info("%d htsim runs, one at a time, htsim %s, checkpoint %s", len(jobs), ht._commit(), checkpoint)
    records = []
    for job in jobs:
        r = _job(config, job, statics[job["workload"], job["seed"]], checkpoint, tmpdir)
        records.append(r)
        c, f = r["completion"], r["forwarding"]
        log.info("[%d/%d %.0f s] %s seed %d %s%s: T/t_nic %.4f (split %.4f, paths max-min %.4f), LP link gap %.4f, "
                 "q gap %.4f, slowest %.3f, illegal %d off-support %d untraced %d unfinished %d, %.1f M events in "
                 "%.0f s, htsim peak RSS so far %.2f GB", len(records), len(jobs), time.perf_counter() - t0,
                 r["workload"], r["seed"], r["condition"], " (checkpoint)" if r["from_checkpoint"] else "",
                 c["t_over_nic"], c["split_over_nic"], c["fluid_over_nic"], r["lp_gap"]["l1"], r["q_gap"]["l1"],
                 r["slowest"]["sim"], f["illegal"], f["off_support"], f["untraced"], c["unfinished"],
                 r["sim"]["events"] / 1e6, r["sim"]["wall_s"], r["resources"]["children_maxrss_kb"] / 2**20)
    return {"htsim_commit": ht._commit(), "binary_sha256": wp.file_digest(hx.BINARY),
            "statics": [{"workload": w, "seed": s} | {k: v for k, v in st.items() if not k.endswith("_link")}
                        for (w, s), st in statics.items()],
            "slot_trigger": trigger, "records": records,
            "resources": {"self_maxrss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          "children_maxrss_kb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                          "cgroup_memory_peak_bytes": _cgroup_peak(), "elapsed_s": time.perf_counter() - t0}}


def _check_conditions(conditions: dict) -> None:
    for name, c in conditions.items():
        if c["interpretation"] not in ("exporter", "scale", "slots"):
            raise ValueError(f"{name}: unknown interpretation {c['interpretation']!r}")
        if c["interpretation"] == "exporter" and c["bits"] != 16:
            raise ValueError(f"{name}: the exporter writes at 2^16")
        if c["packets"] not in (True, False, "conditional") or (c["packets"] == "conditional"
                                                                and c["interpretation"] != "slots"):
            raise ValueError(f"{name}: packets must be true, false or (slots only) conditional")


def _slot_trigger(conditions: dict, statics: dict) -> dict:
    """The registered rule for conditional slot packets, per conditional condition."""
    out = {}
    for name, c in conditions.items():
        if c["packets"] != "conditional":
            continue
        scale = next((n for n, d in conditions.items() if d["interpretation"] == "scale" and d["bits"] == c["bits"]), None)
        if scale is None:
            raise ValueError(f"{name}: no scale condition at {c['bits']} bits to compare with")
        gaps = [st["conditions"][name]["r_hat"] - st["conditions"][scale]["r_hat"] for st in statics.values()]
        highs = [st["conditions"][name]["r_hat"] for st in statics.values()]
        out[name] = {"scale": scale, "max_gap": max(gaps), "max_r_hat": max(highs),
                     "fires": bool(max(gaps) > SLOT_TRIGGER or max(highs) > 1.0)}
    return out


def _static(config: dict, workload: str, seed: int, checkpoint: Path) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    spec = hw._spec(config, workload, 1.0)
    topo, att, routing = hw._fabric(design, "rng", seed)
    wp.require_simple(topo)
    phases, _ = hw._workload(att, topo.n, spec, 1, seed)
    demands = [attachment.switch_traffic(att, flows) for flows in phases]
    if not all(hw._same_matrix(demands[0], d) for d in demands[1:]):
        raise ValueError(f"{workload}: phases differ at switch level; the oracle needs one LP per phase")
    demand = demands[0]
    key = _digest(design, config["lp"], spec, seed)
    base = checkpoint / "static" / f"{workload}-{seed}-{key}"
    if base.with_suffix(".json").is_file() and base.with_suffix(".npz").is_file():
        record = json.loads(base.with_suffix(".json").read_text()) | {"lp_from_checkpoint": True}
        saved = np.load(base.with_suffix(".npz"))
        split = oversub.Split(spray=saved["spray"], point=saved["point"], meta={"source": "lp"})
        lp_link, ecmp_link = saved["lp_link"], saved["ecmp_link"]
    else:
        t0 = time.perf_counter()
        result, split = oversub.lp_split(topo, routing, demand, **config["lp"])
        lp_s = time.perf_counter() - t0
        ecmp = oversub.ecmp(topo, routing, demand)
        scale = demand.meta["peak_nic_bytes"]
        lp_link = len(phases) * result.utilization / result.lam * scale  # htsim_weighted._static's
        ecmp_link = len(phases) * ecmp.utilization * scale
        record = {"static_key": key, "lp_r": result.r, "lp_status": result.status, "lp_dual_bound": result.dual_bound,
                  "lp_r_feasible": result.r_feasible, "lp_columns": result.size["columns"], "lp_size": result.size,
                  "lp_timing": result.timing, "lp_s": lp_s, "ecmp_r": ecmp.r, "pairs": int(demand.src.size),
                  "peak_nic_bytes": scale, "phases": len(phases), "lp_from_checkpoint": False}
        np.savez_compressed(base.with_suffix(".npz"), spray=split.spray, point=split.point, lp_link=lp_link,
                            ecmp_link=ecmp_link)
        _write_json(base.with_suffix(".json"), record)
    full = oversub.split_load(topo, routing, demand, split)
    pairs = oversub._Commodities(topo, routing, demand)
    record["full_r"] = full.r
    record["lp_link"], record["ecmp_link"] = lp_link, ecmp_link
    conditions, q_links = {}, {}
    for name, cond in config["conditions"].items():
        c, q_link = _condition(topo, routing, demand, split, full, pairs, base, name, cond, len(phases))
        conditions[name], q_links[name] = c, q_link
    record["conditions"] = conditions
    record["q_link"] = q_links
    record["split_r"] = {name: c["r_hat"] for name, c in conditions.items()}
    return record


def _condition(topo, routing, demand, split, full, pairs, base: Path, name: str, cond: dict, phases: int):
    """Write one condition's weights file, parse it back and replay it."""
    bits, interpretation = cond["bits"], cond["interpretation"]
    path = Path(f"{base}-{name}.weights")
    if interpretation == "slots":
        intended, classes = wp.table(topo, routing, split, "slots", bits)
        wp.write_table(path, intended, topo.n, f"rnglab.weight_precision slots-{bits}, split lp")
    else:
        intended, classes = wp.table(topo, routing, split, "scale", bits)
        if interpretation == "exporter":
            hx.write_weights(path, topo, routing, split)
        else:
            hx.write_weights(path, topo, routing, split, scale=1 << bits)
    parsed = wp.parse_weights(path, topo.n)
    wp.validate(parsed, topo, routing)
    hat = wp.replay_split(parsed, topo, routing)
    load = oversub.split_load(topo, routing, demand, hat)
    r_full = full.r
    record = {"interpretation": interpretation, "bits": bits, "file": str(path), "sha256": wp.file_digest(path),
              "table_sha256": wp.table_digest(parsed), "matches_rule": parsed == intended, "classes": classes,
              "r_hat": load.r, "rho": load.r / r_full, "bound": max(1.0, load.r),
              "support": wp.support_stats(routing, split, hat, pairs, full.through, parsed, bits)}
    return record, phases * load.utilization * demand.meta["peak_nic_bytes"]


def _job(config: dict, job: dict, static: dict, checkpoint: Path, tmpdir: Path) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    spec = hw._spec(config, job["workload"], 1.0)
    cond = static["conditions"][job["condition"]]
    topo, att, routing = hw._fabric(design, "rng", job["seed"])
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    phases, schedule = hw._workload(att, topo.n, spec, 1, job["seed"])
    end_us = spec.get("end_us", config["sim"]["end_us"])
    transport = config["transport"]
    args = {"transport": "uec", "lb": transport["lb"], "paths": transport["paths"], "end_us": end_us,
            "window_us": (0, end_us), "seed": job["seed"], "extra": tuple(config["sim"].get("extra", []))}
    weights = Path(cond["file"])
    if wp.file_digest(weights) != cond["sha256"]:
        raise RuntimeError(f"{weights} changed after stage 1")
    with tempfile.TemporaryDirectory(prefix="p3u16-", dir=tmpdir) as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        hc.write(tmp / "matrix.cm", att.gpus, schedule)
        key = _key([tmp / "graph.txt", tmp / "matrix.cm", weights],
                   {"args": args, "job": job, "condition": {k: cond[k] for k in ("interpretation", "bits")},
                    "static_key": static["static_key"]})
        path = checkpoint / "runs" / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text()) | {"from_checkpoint": True}
        inputs = {"graph_sha256": wp.file_digest(tmp / "graph.txt"), "matrix_sha256": wp.file_digest(tmp / "matrix.cm"),
                  "weights_sha256": wp.file_digest(weights), "table_sha256": cond["table_sha256"]}
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt", trace=True, weights=weights, **args)
    children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    hat = wp.replay_split(wp.parse_weights(weights, topo.n), topo, routing)
    measure_static = {"phases": [{"lp_r": static["lp_r"], "lp_status": static["lp_status"], "ecmp_r": static["ecmp_r"],
                                  "split_r": static["split_r"], "peak_nic_bytes": static["peak_nic_bytes"],
                                  "pairs": static["pairs"]}] * len(phases),
                      "lp_link": static["lp_link"], "ecmp_link": static["ecmp_link"]}
    record = {**job, "interpretation": cond["interpretation"], "bits": cond["bits"], "lb": args["lb"],
              "paths": args["paths"], "connections": int(schedule.src.size), "switches": int(topo.n),
              "hosts": int(att.gpus), "key": key, "inputs": inputs}
    record |= hw._measure(topo, routing, att, hosts, exported, phases, schedule, res, spec["kind"], args["lb"],
                          measure_static, job["condition"])
    record["forwarding"]["off_support"] = off_support(res.trace, exported, topo, routing, hosts, schedule.src,
                                                      schedule.dst, hat)
    paths, _ = ht._paths(res.trace, schedule, exported, args["lb"])
    realized = (paths.T @ schedule.size.astype(np.float64))[: exported.fabric]
    expected = np.asarray(static["q_link"][job["condition"]])[exported.arc]
    record["q_gap"] = {"l1": float(np.abs(realized - expected).sum() / expected.sum()),
                       "peak": float(realized.max() / expected.max())}
    record["sim"] = {k: res.header[k] for k in ("events", "wall_s", "process_s", "rtt_ps", "bdp_pkt", "queue_bytes")} | {
        "simulated_s": res.header["end_ps"] * 1e-12, "window_s": res.window_s}
    record["resources"] = {"children_maxrss_kb": children,
                           "self_maxrss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    _write_json(path, record)
    return record | {"from_checkpoint": False}


def off_support(trace, exported: hx.Links, topo, routing, hosts: hx.Hosts, src, dst, hat: oversub.Split) -> int:
    """Traced (connection, fabric link) entries no group with a positive weight could have picked: a
    link (u, v) needs a positive spray weight at u = the source switch, or v a next hop of u toward
    the destination with a positive point weight. A packet may return to its source switch, so a
    link out of it passes on either."""
    flow, link = trace[:, 0], trace[:, 1]
    fabric = link < exported.fabric
    flow, link = flow[fabric], link[fabric]
    u, v = exported.tail[link], exported.head[link]
    s_sw, row = hosts.switch[src[flow]], routing.dst_index[hosts.switch[dst[flow]]]
    j = exported.arc[link] - topo.indptr[u]
    spray_ok = (u == s_sw) & (hat.spray[u, row, j] > 0) if hat.spray.size else np.zeros(u.size, dtype=bool)
    point_ok = ((routing.next_hop[row, u] == v[:, None]) & (hat.point[row, u] > 0)).any(axis=1)
    return int((~(spray_ok | point_ok)).sum())


def _cgroup_peak() -> int | None:
    """memory.peak of this process's cgroup (the systemd-run scope), when readable."""
    try:
        line = Path("/proc/self/cgroup").read_text().splitlines()[0]
        return int((Path("/sys/fs/cgroup") / line.split("::", 1)[1].lstrip("/") / "memory.peak").read_text())
    except (OSError, IndexError, ValueError):
        return None


def _key(files: list[Path], args: dict) -> str:
    h = hashlib.sha256()
    for path in files:
        h.update(path.read_bytes())
    h.update(json.dumps(args, sort_keys=True, default=list).encode())
    h.update(_code_digest().encode())
    return h.hexdigest()[:24]


@cache
def _code_digest() -> str:
    h = hashlib.sha256(hw._code_digest().encode())
    for module in (Path(__file__), Path(wp.__file__)):
        h.update(module.read_bytes())
    return h.hexdigest()


def _digest(*parts) -> str:
    h = hashlib.sha256(hw._digest(*parts).encode())
    for module in (Path(__file__), Path(wp.__file__)):
        h.update(module.read_bytes())
    return h.hexdigest()[:16]


def _write_json(path: Path, record: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, default=ht._to_json))
    tmp.rename(path)
