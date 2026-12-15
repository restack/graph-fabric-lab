"""P3-U3: uet-htsim with GraphSwitch against the static LP and ECMP numbers, and its speed.

`fabrics` maps a name to {rng: {n, d, p, h}} (Spraypoint) or {fat_tree: {ports, oversub, pods}}
(shortest path) plus `hosts_per_switch`; every endpoint switch's capacity must equal its host
count, so a host's demand is one NIC and the static lambda per host is 1 / r. Per seed the
traffic is the ToR permutation traffic.permutation(endpoints, seed), lifted to hosts: host k of
ToR s sends to host k of ToR pi(s), `connections` connections per host pair. A fat tree has one
graph; the seed still changes the permutation and the switch hash salts.

`modes` name UEC entropy modes (htsim_export.run's lb, paths, connections). Every run traces
which links each connection's packets took, and the record holds:

  forwarding   illegal (flow, link) entries under the Routing, connections whose packets left a
               switch on more than one link (a Spraypoint source may use two: spray, then point
               after a return), the realized peak link load next to oversub.ecmp r, and the L1
               gap between realized and even-split link loads
  hot_links    on every realized hottest fabric link, the goodput of the connections on it, each
               weighted by the share of its delivered packets that came over the link (all of it
               for one entropy), divided by the link's load to give a rate per unit of demand;
               times the load (ratio) it is 1 when the link the model makes hottest is full of
               the flows the model puts there. most_loaded retains the worst absolute error.
               The trace spans the simulation, goodput and utilization only the byte window.
  rates        per host pair (its connections summed), in NIC units: min, p10, median, mean,
               Jain index, and the same for the max-min fluid model on the traced paths
  static       LP and ECMP r of the ToR permutation, and the max-min model on the even split

`speed` runs serially after the pool, without tracing, on random regular graphs of the listed
sizes, and records events, wall time and simulated time.
"""

import multiprocessing
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import scipy.sparse

from rnglab import fluid, oversub, traffic
from rnglab import htsim_export as hx
from rnglab.experiments.fabric_lp import _fabric


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    sim = config["sim"]
    jobs = [(name, seed, mode) for name in config["fabrics"] for seed in config["seeds"] for mode in config["modes"]]
    followup = config.get("followup")
    extra = []
    if followup:
        seeds = config["seeds"] + followup["holdout_seeds"]
        if len(set(seeds)) != len(seeds):
            raise ValueError("follow-up seeds must be distinct from each other and the original seeds")
        extra = [(name, seed, mode) for name, mode in followup["modes"].items() for seed in seeds]
    total = len(jobs) + len(extra)
    log.info("%d htsim runs in %d workers, htsim %s", total, config.get("workers", 1), _commit())
    records, longer = [], []
    t0 = time.perf_counter()
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        futures = {}
        for batch, target in ((extra, longer), (jobs, records)):
            for name, seed, mode in batch:
                window = followup["sim"] if target is longer else sim
                future = pool.submit(_one, config["fabrics"][name], window, seed, mode, config["modes"][mode], name)
                futures[future] = target
        for done, future in enumerate(as_completed(futures), start=1):
            r = future.result()
            futures[future].append(r)
            log.info("[%d/%d %.0f s] %s seed %d %s %g us: illegal %d, multipath %d, peak load %.2f (ECMP r %.2f, LP r %.2f), "
                     "most loaded %.3f, min %.3f mean %.3f (max-min on paths %.3f / %.3f), %d events in %.1f s",
                     done, total, time.perf_counter() - t0, r["fabric"], r["seed"], r["mode"], r["sim"]["simulated_s"] * 1e6,
                     r["forwarding"]["illegal"], r["forwarding"]["multipath"], r["forwarding"]["peak_load"],
                     r["static"]["ecmp_r"], r["static"]["lp_r"], r["most_loaded"]["ratio"], r["rates"]["sim"]["min"],
                     r["rates"]["sim"]["mean"], r["rates"]["maxmin_traced"]["min"], r["rates"]["maxmin_traced"]["mean"],
                     r["sim"]["events"], r["sim"]["wall_s"])
    records.sort(key=lambda r: (r["fabric"], r["seed"], list(config["modes"]).index(r["mode"])))
    speed = [_speed(config["speed"], sim, n, mode, log) for n in config["speed"]["sizes"]
             for mode in config["speed"]["modes"]]
    longer.sort(key=lambda r: (r["fabric"], r["seed"]))
    return {"htsim_commit": _commit(), "records": records, "speed": speed, "followup": longer}


def _hot_links(load, traced, carried, rate, utilization, fabric: int) -> list[dict]:
    """Evaluate all exact ties, including a link whose flows also cross another bottleneck."""
    ids = np.flatnonzero(load[:fabric] == load[:fabric].max())
    ratios = carried[:, ids].T @ rate
    rows = []
    paths = traced[:, :fabric].tocsr()
    for link, ratio in zip(ids, ratios):
        flows = paths[:, [link]].nonzero()[0]
        # Remove the link being measured before looking for congestion on the same flows.
        other = utilization[:fabric].copy()
        other[link] = 0
        busiest = [other[paths.indices[paths.indptr[f]:paths.indptr[f+1]]].max() for f in flows]
        rows.append({"link": int(link), "load": float(load[link]), "flows": len(flows),
                     "ratio": float(ratio), "per_demand_rate": float(ratio / load[link]),
                     "utilization": float(utilization[link]),
                     "min_peak_other_utilization": float(min(busiest))})
    return rows


def _one(spec: dict, sim: dict, seed: int, mode_name: str, mode: dict, fabric_name: str) -> dict:
    topo, routing = _fabric(spec, seed)
    per = spec["hosts_per_switch"]
    endpoints = np.flatnonzero(topo.endpoint)
    if not np.allclose(topo.capacity[endpoints], per):
        raise ValueError(f"{fabric_name}: endpoint capacity {topo.capacity[endpoints[0]]} != {per} hosts")
    hosts = hx.hosts_per_switch(topo, per)
    tr = traffic.permutation(endpoints, seed)
    pair_src, pair_dst = _host_pairs(endpoints, per, tr)
    conns = mode.get("connections", 1)
    src, dst = np.repeat(pair_src, conns), np.repeat(pair_dst, conns)
    with tempfile.TemporaryDirectory(prefix="p3u3-") as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        hx.write_matrix(tmp / "matrix.cm", hosts.switch.size, src, dst, 0)
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt", lb=mode["lb"], paths=mode.get("paths", 256),
                     end_us=sim["end_us"], window_us=tuple(sim["window_us"]), trace=True, seed=seed,
                     extra=tuple(sim.get("extra", [])))

    lp, ecmp = oversub.lp(topo, routing, tr), oversub.ecmp(topo, routing, tr)
    weight = np.full(src.size, 1.0 / conns)  # each connection's demand in NIC units
    traced = fluid.traced_fractions(res.trace, src.size, exported, src)
    carried = fluid.traced_fractions(res.trace, src.size, exported, src, dst)
    if mode["lb"] == "single":
        # Every packet a sink delivers crossed each link of the one path whole.
        traced = scipy.sparse.csr_array((np.ones_like(traced.data), traced.indices, traced.indptr), shape=traced.shape)
        carried = traced
    load = traced.T @ weight
    rate = res.rate()
    hot = _hot_links(load, traced, carried, rate, res.utilization(exported), exported.fabric)
    even = fluid.ecmp_fractions(topo, routing, hosts, exported, pair_src, pair_dst)
    even_load = np.asarray(even.sum(axis=0)).ravel()[: exported.fabric]
    model_traced = fluid.maxmin(traced, exported.capacity)

    return {
        "fabric": fabric_name, "seed": seed, "mode": mode_name, "lb": mode["lb"], "paths": mode.get("paths"),
        "connections": conns, "switches": topo.n, "hosts": int(hosts.switch.size), "flows": int(src.size),
        "static": {"lp_r": lp.r, "lp_status": lp.status, "ecmp_r": ecmp.r,
                   "maxmin_even": _stats(fluid.maxmin(even, exported.capacity))},
        "forwarding": {
            "illegal": _illegal(res.trace, exported, routing, hosts, src, dst),
            "multipath": _multipath(res.trace, exported, routing, hosts, src),
            "peak_load": float(load[: exported.fabric].max()),
            "even_peak_load": float(even_load.max()),
            "load_l1_gap": float(np.abs(load[: exported.fabric] - even_load).sum() / even_load.sum()),
            "source_links_per_flow": _source_links(res.trace, exported, hosts, src),
        },
        "hot_links": hot,
        "most_loaded": max(hot, key=lambda row: abs(row["ratio"] - 1)),
        "rates": {"sim": _stats(_per_pair(rate, conns)), "maxmin_traced": _stats(_per_pair(model_traced, conns))},
        "sim": {k: res.header[k] for k in ("events", "wall_s", "process_s", "rtt_ps", "bdp_pkt", "queue_bytes")}
               | {"simulated_s": res.header["end_ps"] * 1e-12, "window_s": res.window_s},
    }


def _speed(spec: dict, sim: dict, n: int, mode_name: str, log) -> dict:
    fabric = {"rng": {"n": n, "d": spec["d"], "p": spec["p"], "h": spec["h"]}}
    topo, routing = _fabric(fabric, spec["seed"])
    per = spec["hosts_per_switch"]
    hosts = hx.hosts_per_switch(topo, per)
    endpoints = np.flatnonzero(topo.endpoint)
    src, dst = _host_pairs(endpoints, per, traffic.permutation(endpoints, spec["seed"]))
    mode = spec["modes"][mode_name]
    with tempfile.TemporaryDirectory(prefix="p3u3-speed-") as tmp:
        tmp = Path(tmp)
        t0 = time.perf_counter()
        hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        export_s = time.perf_counter() - t0
        hx.write_matrix(tmp / "matrix.cm", hosts.switch.size, src, dst, 0)
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt", lb=mode["lb"], paths=mode.get("paths", 256),
                     end_us=spec["end_us"], seed=spec["seed"], extra=tuple(sim.get("extra", [])))
    simulated = res.header["end_ps"] * 1e-12
    record = {"n": n, "d": spec["d"], "hosts": int(hosts.switch.size), "mode": mode_name, "export_s": export_s,
              "events": res.header["events"], "wall_s": res.header["wall_s"], "process_s": res.header["process_s"],
              "simulated_s": simulated, "events_per_s": res.header["events"] / res.header["wall_s"],
              "simulated_us_per_wall_s": simulated * 1e6 / res.header["wall_s"],
              "mean_rate": float(res.rate().mean())}
    log.info("speed n=%d hosts=%d %s: %d events in %.1f s (%.2f M events/s), %.1f us simulated per wall s, "
             "export %.1f s", n, record["hosts"], mode_name, record["events"], record["wall_s"],
             record["events_per_s"] / 1e6, record["simulated_us_per_wall_s"], export_s)
    return record


def _host_pairs(endpoints: np.ndarray, per: int, tr: traffic.Traffic) -> tuple[np.ndarray, np.ndarray]:
    """Host k of ToR s -> host k of ToR pi(s); hosts are numbered switch-major."""
    first = np.full(endpoints.max() + 1, -1)
    first[endpoints] = np.arange(endpoints.size) * per
    k = np.arange(per)
    return (first[tr.src][:, None] + k).ravel(), (first[tr.dst][:, None] + k).ravel()


def _illegal(trace, exported: hx.Links, routing, hosts: hx.Hosts, src, dst) -> int:
    """Traced (connection, link) entries the routing does not allow: a fabric link (u, v) needs v
    among u's next hops toward the destination switch, or u the source switch of a spraying
    routing; a host link must be the connection's own uplink or downlink."""
    flow, link = trace[:, 0], trace[:, 1]
    fabric = link < exported.fabric
    u, v = exported.tail[link], exported.head[link]
    s_sw, t_sw = hosts.switch[src[flow]], hosts.switch[dst[flow]]
    hops = routing.next_hop[routing.dst_index[t_sw], np.where(fabric, u, 0)]
    ok = (hops == v[:, None]).any(axis=1) | ((routing.first_hop == "all_neighbors") & (u == s_sw))
    up = (link - exported.fabric) % 2 == 0
    own = np.where(up, src[flow], dst[flow]) == exported.host[link]
    return int(np.where(fabric, ~ok, ~own).sum())


def _multipath(trace, exported: hx.Links, routing, hosts: hx.Hosts, src) -> int:
    """Connections that left some switch on more links than one path allows."""
    flow, link = trace[:, 0], trace[:, 1]
    fabric = link < exported.fabric
    flow, link = flow[fabric], link[fabric]
    tail = exported.tail[link]
    keys, counts = np.unique(flow.astype(np.int64) * (1 << 32) + tail, return_counts=True)
    key_flow, key_tail = keys >> 32, keys & 0xFFFFFFFF
    allowed = np.where((routing.first_hop == "all_neighbors") & (key_tail == hosts.switch[src[key_flow]]), 2, 1)
    return int(np.unique(key_flow[counts > allowed]).size)


def _source_links(trace, exported: hx.Links, hosts: hx.Hosts, src) -> float:
    """Mean number of links a connection's packets left its source switch on."""
    flow, link = trace[:, 0], trace[:, 1]
    fabric = link < exported.fabric
    at_source = fabric & (exported.tail[link] == hosts.switch[src[flow]])
    return float(np.bincount(flow[at_source], minlength=src.size).mean())


def _per_pair(values: np.ndarray, conns: int) -> np.ndarray:
    return values.reshape(-1, conns).sum(axis=1)


def _stats(x: np.ndarray) -> dict:
    x = np.asarray(x, dtype=np.float64)
    return {"min": float(x.min()), "p10": float(np.quantile(x, 0.1)), "median": float(np.median(x)),
            "mean": float(x.mean()), "max": float(x.max()), "jain": float(x.sum() ** 2 / (x.size * (x ** 2).sum()))}


def _commit() -> str:
    return (hx.HTSIM_DIR / "COMMIT").read_text().strip()
