"""P3-U4: transport modes on an RNG and the rail fat tree at the same GPU count, in uet-htsim (H3).

`designs` maps a name to {gpus, ports, nics, p, h}: the RNG `aifabric.rng(gpus, ports, nics,
placement="per_rack")` routed by Spraypoint (p, h, seed = the run seed) and the rail-optimized fat
tree `aifabric.rail_fat_tree(gpus, ports)` routed by `shortest.build`. Hosts are the GPU NICs, one
link unit each. A seed draws the RNG graph, its Spraypoint hashes, the traffic and htsim's switch
salts; the fat tree has one graph.

`workloads` (traffic draws use numpy default_rng([seed, code])):
  permutation   collectives.switch_permutation, long-lived connections; rates inside the window
  ring          collectives.ring_allreduce over the servers in a random rank order (code 1), so
                rail leaves do not keep the ring local; one connection per QP per ring edge for
                all 2(N - 1) steps (htsim_collectives.ring)
  all_to_all    MoE dispatch and combine: servers in random blocks of `servers_per_group` (code
                2), rail r of a block's servers is one expert group; combine waits per GPU for
                its dispatch (htsim_collectives.all_to_all)

`modes` name htsim_export.run's transport (uec unless given), lb, paths, extra and the connections
per GPU pair; `workloads` and `designs` in a mode limit where it runs. Every job runs htsim_graph
once with -trace and records:

  completion   max finish over connections and per phase, NIC bound t_nic (the busiest NIC's wire
               bytes at line rate, per phase), unfinished connections
  slowest      per GPU pair of the first phase (start 0): wire bytes over its last finish, in NIC
               units; for the permutation, rates inside the window
  imbalance    max / mean bytes over fabric directed links (whole run; the window for the
               permutation)
  refs         beside each number: LP and ECMP r per phase (`oversub.lp`, `oversub.ecmp` on
               `attachment.switch_traffic`), t_lp = sum t_nic * max(1, r_lp), t_ecmp likewise,
               their link-load imbalance; on the paths the run traced, the work bound (the
               busiest link's bytes at line rate), the max-min fluid (`htsim_collectives.
               fluid_finish`; `htsim_collectives.maxmin` rates for the permutation), its slowest
               pair at t = 0, and for the ring the fully pipelined, step-coupled fluid
               (`_coupled_ring`), which brackets what the persistent-QP ring leaves out
  forwarding   illegal (connection, link) entries and multi-path single-entropy connections, the
               P3-U3 V1 and V2 checks on every run

Each job's record is written to <checkpoint>/<key>.json, key = sha256 of htsim_graph's inputs
(graph and matrix files, arguments, pinned commit, overlay sources) and of this module and
htsim_collectives; a rerun loads matching records and runs the rest, so a killed sweep resumes.
"""

import hashlib
import json
import multiprocessing
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import cache
from pathlib import Path

import numpy as np
import scipy.sparse

from rnglab import aifabric, attachment, collectives, fluid, oversub, shortest
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.experiments.htsim_validation import _illegal, _multipath
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.traffic import GpuTraffic

FABRICS = ("rng", "fat_tree")
RING_CODE, A2A_CODE, PERM_CODE = 1, 2, 3
STALLED = 1e-3  # a long-lived pair below this share of its NIC counts as stalled (RoCE over PFC)


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    checkpoint = Path(config.get("checkpoint", f"results/{config['experiment']}/checkpoint"))
    checkpoint.mkdir(parents=True, exist_ok=True)
    modes = config["modes"]
    jobs = [{"design": d, "fabric": f, "workload": w, "mode": m, "seed": s}
            for d in config["designs"] for f in config.get("fabrics", FABRICS) for w in config["workloads"]
            for m in modes for s in config["seeds"]
            if w in modes[m].get("workloads", [w]) and d in modes[m].get("designs", [d])]
    log.info("%d htsim jobs in %d workers, htsim %s, checkpoint %s", len(jobs), config.get("workers", 1), _commit(),
             checkpoint)
    records, t0 = [], time.perf_counter()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        futures = [pool.submit(_job, config, job, str(checkpoint)) for job in _heaviest_first(jobs, config)]
        for done, future in enumerate(as_completed(futures), start=1):
            r = future.result()
            records.append(r)
            c = r["completion"]
            log.info("[%d/%d %.0f s] %s %s %s %s seed %d%s: T/t_nic %.2f (lp %.2f ecmp %.2f fluid %.2f), slowest %.3f, "
                     "imbalance %.2f, illegal %d multipath %d, %d conns, %.1f M events in %.0f s", done, len(jobs),
                     time.perf_counter() - t0, r["design"], r["fabric"], r["workload"], r["mode"], r["seed"],
                     " (checkpoint)" if r["from_checkpoint"] else "", c["t_over_nic"], c["lp_over_nic"],
                     c["ecmp_over_nic"], c["fluid_over_nic"], r["slowest"]["sim"], r["imbalance"]["sim"],
                     r["forwarding"]["illegal"], r["forwarding"]["multipath"], r["connections"],
                     r["sim"]["events"] / 1e6, r["sim"]["wall_s"])
    order = {k: list(config[k]) for k in ("designs", "workloads", "modes")}
    records.sort(key=lambda r: (order["designs"].index(r["design"]), FABRICS.index(r["fabric"]),
                                order["workloads"].index(r["workload"]), order["modes"].index(r["mode"]), r["seed"]))
    return {"htsim_commit": _commit(), "records": records, "summary": summarize(records)}


def summarize(records: list[dict]) -> list[dict]:
    """Mean, min and max over seeds of every reported number, per (design, fabric, workload, mode)."""
    groups: dict = {}
    for r in records:
        groups.setdefault((r["design"], r["fabric"], r["workload"], r["mode"]), []).append(r)
    out = []
    for (design, fabric, workload, mode), rs in groups.items():
        row = {"design": design, "fabric": fabric, "workload": workload, "mode": mode, "seeds": [r["seed"] for r in rs]}
        for section in ("completion", "slowest", "imbalance"):
            for key in rs[0][section]:
                if isinstance(rs[0][section][key], (int, float)):
                    row[f"{section}.{key}"] = _spread([r[section][key] for r in rs])
        out.append(row)
    return out


def _job(config: dict, job: dict, checkpoint: str) -> dict:
    design = config["designs"][job["design"]]
    workload = config["workloads"][job["workload"]]
    mode = config["modes"][job["mode"]]
    sim = config["sim"]
    topo, att, routing = _fabric(json.dumps(design, sort_keys=True), job["fabric"], job["seed"])
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    phases, schedule = _workload(att, workload, mode.get("connections", 1), job["seed"])
    end_us = workload.get("end_us", sim["end_us"])
    window = tuple(workload.get("window_us", (0, end_us)))
    args = {"transport": mode.get("transport", "uec"), "lb": mode["lb"], "paths": mode.get("paths", 256),
            "end_us": end_us, "window_us": window, "seed": job["seed"],
            "extra": tuple(sim.get("extra", [])) + tuple(mode.get("extra", []))}

    with tempfile.TemporaryDirectory(prefix="p3u4-") as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        hc.write(tmp / "matrix.cm", att.gpus, schedule)
        key = _key(tmp / "graph.txt", tmp / "matrix.cm", args)
        path = Path(checkpoint) / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text()) | {"from_checkpoint": True}
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt", trace=True, **args)

    record = {**job, "lb": mode["lb"], "paths": args["paths"], "connections_per_pair": mode.get("connections", 1),
              "connections": int(schedule.src.size), "switches": int(topo.n), "hosts": int(att.gpus), "key": key}
    record |= _measure(topo, routing, att, hosts, exported, phases, schedule, res, workload["kind"], mode["lb"])
    record["sim"] = {k: res.header[k] for k in ("events", "wall_s", "process_s", "rtt_ps", "bdp_pkt", "queue_bytes")} | {
        "simulated_s": res.header["end_ps"] * 1e-12, "window_s": res.window_s}
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(record, default=_to_json))
    tmp_path.rename(path)
    return record | {"from_checkpoint": False}


def _measure(topo, routing, att, hosts, exported, phases, s: hc.Schedule, res: hx.SimResult, kind: str,
             lb: str) -> dict:
    linkspeed, mtu = res.header["linkspeed_bps"], res.header["mtu"]
    fabric = exported.fabric
    forwarding = {"illegal": _illegal(res.trace, exported, routing, hosts, s.src, s.dst),
                  "multipath": _multipath(res.trace, exported, routing, hosts, s.src) if lb == "single" else 0}
    paths, untraced = _paths(res.trace, s, exported, lb)
    forwarding["untraced"] = untraced
    forwarding["fabric_hops"] = float(np.asarray(paths[:, :fabric].sum(axis=1)).mean())
    static = [_static(topo, routing, att, flows) for flows in phases]
    link_load_lp = sum(x["lp_link"] for x in static)[exported.arc]
    link_load_ecmp = sum(x["ecmp_link"] for x in static)[exported.arc]
    refs_imbalance = {"lp": _imbalance(link_load_lp), "ecmp": _imbalance(link_load_ecmp)}
    phase_meta = [{k: v for k, v in x.items() if not k.endswith("_link")} for x in static]

    if kind == "permutation":
        rate = res.rate()
        pair_rate = np.bincount(s.pair, rate)[np.unique(s.pair)]
        model = hc.maxmin(paths, exported.capacity)
        model_pair = np.bincount(s.pair, model)[np.unique(s.pair)]
        lp_lam, ecmp_lam = 1 / static[0]["lp_r"], 1 / static[0]["ecmp_r"]
        conns = np.bincount(s.pair)[s.pair]  # a connection's demand is 1 / its pair's connections
        path_r = float((paths.T @ (1.0 / conns) / exported.capacity).max())
        return {
            "phases": phase_meta, "forwarding": forwarding,
            "completion": {"t_over_nic": float(1 / pair_rate.min()), "lp_over_nic": max(1.0, static[0]["lp_r"]),
                           "ecmp_over_nic": max(1.0, static[0]["ecmp_r"]), "paths_over_nic": max(1.0, path_r),
                           "fluid_over_nic": float(1 / model_pair.min()), "unfinished": 0},
            "slowest": {"sim": float(pair_rate.min()), "sim_mean": float(pair_rate.mean()), "lp": min(1.0, lp_lam),
                        "ecmp": min(1.0, ecmp_lam), "fluid": float(model_pair.min()),
                        "fluid_mean": float(model_pair.mean()), "stalled": int((pair_rate < STALLED).sum())},
            "imbalance": {"sim": _imbalance(res.link_bytes[:fabric].astype(float))} | refs_imbalance,
        }

    wire = hc.wire_bytes(s.size, mtu)
    finish = np.where(res.finish_ps >= 0, res.finish_ps * 1e-12, np.inf)
    t_nic = np.array([_nic_time(s, wire, p, att.gpus, linkspeed) for p in range(len(phases))])
    lp_t = float((t_nic * np.maximum(1, [x["lp_r"] for x in static])).sum())
    ecmp_t = float((t_nic * np.maximum(1, [x["ecmp_r"] for x in static])).sum())
    capacity = exported.capacity * linkspeed / 8  # bytes per second
    model = hc.fluid_finish(s, paths, capacity, wire)
    first = s.phase == 0
    pairs, inverse = np.unique(s.pair[first], return_inverse=True)
    sim_pair = _pair_rate(wire[first], finish[first], inverse, pairs.size, linkspeed)
    model_pair = _pair_rate(wire[first], model[first], inverse, pairs.size, linkspeed)
    start = hc.maxmin(paths[np.flatnonzero(first)], exported.capacity)  # NIC units, every first-phase QP active
    start_pair = np.bincount(inverse, start, minlength=pairs.size)
    nic = float(t_nic.sum())
    # Work bound of the realized paths: no schedule beats its busiest link's bytes at line rate.
    path_t = float((paths.T @ wire / capacity).max())
    coupled = _coupled_ring(paths, s, att, exported.capacity) if kind == "ring" else None
    per_phase = [{"t_nic_s": float(t_nic[p]), "sim_s": float(finish[s.phase == p].max()),
                  "fluid_s": float(model[s.phase == p].max()),
                  "sim_p50_s": float(np.median(finish[s.phase == p])),
                  "sim_p99_s": float(np.quantile(finish[s.phase == p], 0.99))} for p in range(len(phases))]
    return {
        "phases": [m | q for m, q in zip(phase_meta, per_phase)], "forwarding": forwarding,
        "completion": {"t_s": float(finish.max()), "t_nic_s": nic, "t_over_nic": float(finish.max()) / nic,
                       "lp_over_nic": lp_t / nic, "ecmp_over_nic": ecmp_t / nic, "paths_over_nic": path_t / nic,
                       "fluid_over_nic": float(model.max()) / nic, "unfinished": int(np.isinf(finish).sum())}
                      | ({"fluid_coupled_over_nic": coupled} if coupled is not None else {}),
        "slowest": {"sim": float(sim_pair.min()), "sim_mean": float(sim_pair.mean()),
                    "lp": min(1.0, 1 / static[0]["lp_r"]), "ecmp": min(1.0, 1 / static[0]["ecmp_r"]),
                    "fluid": float(model_pair.min()), "fluid_mean": float(model_pair.mean()),
                    "fluid_start": float(start_pair.min())},
        "imbalance": {"sim": _imbalance(res.link_bytes[:fabric].astype(float))} | refs_imbalance,
    }


def _paths(trace: np.ndarray, s: hc.Schedule, exported: hx.Links, lb: str) -> tuple[scipy.sparse.csr_array, int]:
    """[C, D] link shares each connection's packets took (fluid.traced_fractions), all 1 on the
    one path of a single-entropy connection. A connection with no packet on record (a PFC stall
    before its first send) keeps only its host links; the count of those is returned."""
    flows = s.src.size
    seen = np.zeros(flows, dtype=bool)
    seen[trace[:, 0]] = True
    remapped = trace.copy()
    remapped[:, 0] = (np.cumsum(seen) - 1)[trace[:, 0]]
    traced = fluid.traced_fractions(remapped, int(seen.sum()), exported, s.src[seen])
    if lb == "single":  # one entropy: every link on the path carries all of the connection
        traced = scipy.sparse.csr_array((np.ones_like(traced.data), traced.indices, traced.indptr), shape=traced.shape)
    missing = np.flatnonzero(~seen)
    if not missing.size:
        return traced, 0
    hosts_only = scipy.sparse.csr_array(
        (np.ones(2 * missing.size), (np.repeat(np.arange(missing.size), 2),
                                     np.column_stack([exported.uplink(s.src[missing]),
                                                      exported.downlink(s.dst[missing])]).ravel())),
        shape=(missing.size, exported.capacity.size))
    stacked = scipy.sparse.vstack([traced, hosts_only]).tocsr()
    return scipy.sparse.csr_array(stacked[np.argsort(np.concatenate([np.flatnonzero(seen), missing]))]), int(missing.size)


def _coupled_ring(paths: scipy.sparse.csr_array, s: hc.Schedule, att, capacity: np.ndarray) -> float:
    """1 / the slowest channel's rate, NIC units, when every ring edge of a channel moves at one
    rate (a fully pipelined ring: an edge forwards what it receives) and channels share links
    max-min fairly. Channel c is rail c; a QP carries 1 / Q of its edge, so channel c's row is the
    sum of its QPs' path shares over Q. The ring's edges carry equal bytes, so this is its
    completion time over the NIC bound under that model."""
    channel = att.rail[s.src]
    per_pair = np.bincount(s.pair)[s.pair]
    weights = scipy.sparse.csr_array((1.0 / per_pair, (channel, np.arange(s.src.size))),
                                     shape=(att.gpus_per_server, s.src.size))
    return float(1 / hc.maxmin(weights @ paths, capacity).min())


def _static(topo, routing, att, flows: GpuTraffic) -> dict:
    """LP and ECMP r of one phase, and their link loads in bytes at full demand (per arc, over
    its parallel links) so phases add up."""
    demand = attachment.switch_traffic(att, flows)
    lp, ecmp = oversub.lp(topo, routing, demand), oversub.ecmp(topo, routing, demand)
    scale = demand.meta["peak_nic_bytes"]  # switch_traffic's demand unit is the busiest NIC's bytes
    return {"lp_r": lp.r, "lp_status": lp.status, "ecmp_r": ecmp.r, "peak_nic_bytes": scale,
            "lp_link": lp.utilization / lp.lam * scale, "ecmp_link": ecmp.utilization * scale}


def _nic_time(s: hc.Schedule, wire: np.ndarray, phase: int, hosts: int, linkspeed: float) -> float:
    mine = s.phase == phase
    sent = np.bincount(s.src[mine], wire[mine], minlength=hosts)
    received = np.bincount(s.dst[mine], wire[mine], minlength=hosts)
    return float(max(sent.max(), received.max()) * 8 / linkspeed)


def _pair_rate(wire, finish, inverse, pairs: int, linkspeed: float) -> np.ndarray:
    """float64[P]: each pair's wire bytes over its last connection's finish, in NIC units."""
    last = np.zeros(pairs)
    np.maximum.at(last, inverse, finish)
    return np.bincount(inverse, wire, minlength=pairs) * 8 / last / linkspeed


def _imbalance(load: np.ndarray) -> float:
    return float(load.max() / load.mean())


def _workload(att, spec: dict, conns: int, seed: int) -> tuple[list[GpuTraffic], hc.Schedule]:
    kind = spec["kind"]
    if kind == "permutation":
        flows = collectives.switch_permutation(att, 1.0, [seed, PERM_CODE])
        return [flows], hc.long_lived(flows, att.server, conns)
    if kind == "ring":
        order = np.random.default_rng([seed, RING_CODE]).permutation(att.servers)
        flows = collectives.ring_allreduce(order, float(spec["size"]), gpus_per_server=att.gpus_per_server)
        return [_network(flows, att)], hc.ring(flows, att.server, conns)
    if kind == "all_to_all":
        g, block = att.gpus_per_server, spec["servers_per_group"]
        servers = np.random.default_rng([seed, A2A_CODE]).permutation(att.servers).reshape(-1, block)
        groups = (servers[:, None, :] * g + np.arange(g)[None, :, None]).reshape(-1, block)  # rail r of a block
        flows = collectives.all_to_all(groups, float(spec["size"]))
        dispatch = _network(flows, att)
        combine = GpuTraffic(src=dispatch.dst, dst=dispatch.src, bytes=dispatch.bytes, meta=dispatch.meta)
        return [dispatch, combine], hc.all_to_all(flows, att.server, conns)
    raise ValueError(f"unknown workload kind {kind!r}")


def _network(flows: GpuTraffic, att) -> GpuTraffic:
    keep = hc.network_pairs(flows, att.server)
    return GpuTraffic(src=flows.src[keep], dst=flows.dst[keep], bytes=flows.bytes[keep], meta=flows.meta)


@cache
def _fabric(design_json: str, fabric: str, seed: int):
    design = json.loads(design_json)
    if fabric == "rng":
        topo, att = aifabric.rng(design["gpus"], design["ports"], design["nics"], placement="per_rack", seed=seed)
        routing = build(topo, SpraypointConfig(p=design["p"], h=design["h"], seed=seed))
    elif fabric == "fat_tree":
        topo, att = aifabric.rail_fat_tree(design["gpus"], design["ports"])
        routing = shortest.build(topo)
    else:
        raise ValueError(f"unknown fabric {fabric!r}")
    return topo, att, routing


def _heaviest_first(jobs: list[dict], config: dict) -> list[dict]:
    """Longest jobs first so the pool's tail is short: all-to-all, then more connections, RNG first."""
    def weight(job):
        return (config["workloads"][job["workload"]]["kind"] == "all_to_all",
                config["modes"][job["mode"]].get("connections", 1), job["fabric"] == "rng")
    return sorted(jobs, key=weight, reverse=True)


def _key(graph: Path, matrix: Path, args: dict) -> str:
    h = hashlib.sha256()
    for path in (graph, matrix):
        h.update(path.read_bytes())
    h.update(json.dumps(args, sort_keys=True, default=list).encode())
    h.update(_code_digest().encode())
    return h.hexdigest()[:24]


@cache
def _code_digest() -> str:
    """The pinned htsim commit, the overlay sources and the Python that builds and measures a run."""
    h = hashlib.sha256(_commit().encode())
    overlay = hx.HTSIM_DIR / "overlay"
    here = Path(__file__).resolve()
    for path in sorted(overlay.iterdir()) + [here, here.parents[1] / "htsim_collectives.py"]:
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def _commit() -> str:
    return (hx.HTSIM_DIR / "COMMIT").read_text().strip()


def _spread(values) -> dict:
    values = np.asarray(values, dtype=float)
    return {"mean": float(values.mean()), "min": float(values.min()), "max": float(values.max())}


def _to_json(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")
