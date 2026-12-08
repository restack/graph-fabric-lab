"""P3-U5 small-graph check: does GraphSwitch with LP weights put the LP's arc flows on the links?

`fabrics` maps a name to {rng: {n, d, p, h}} with `hosts_per_switch` equal to the ToR capacity (the
P3-U3 shape). Per seed the traffic is P3-U3's ToR permutation lifted to hosts, one long-lived
connection per host pair. `lp` solves it (oversub.lp_split) and its split is written as the weights
file (htsim_export.write_weights). Runs, all UEC with -trace:

  oracle     per-packet spray (lb oblivious, `paths` entropy values) on the LP weights
  ones       the same with every candidate written explicitly at weight 1 (write_weights
             every_row): must equal the run with no weights file, byte for byte
  none       no weights file

Per oracle run the record compares link loads at full demand: realized (each connection's traced
link fractions times its demand, one NIC per host pair) against the LP's arc flows over lam, per
fabric directed link (an arc's flow split over its parallel links). It also gives the fluid load of
the weights as written (the integer file read back into a Split and carried by oversub.split_load),
which isolates rounding from packet sampling.
"""

import multiprocessing
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from rnglab import fluid, oversub, traffic
from rnglab import htsim_export as hx
from rnglab.experiments.fabric_lp import _fabric
from rnglab.experiments.htsim_validation import _host_pairs, _illegal


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    jobs = [(name, seed) for name in config["fabrics"] for seed in config["seeds"]]
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        records = list(pool.map(_one, [config] * len(jobs), *zip(*jobs)))
    for r in records:
        log.info("%s seed %d: LP r %.4f, realized peak / LP peak - 1 %+.4f, L1 gap %.4f (written weights: %+.2e, "
                 "%.2e), illegal %d, ones == none %s", r["fabric"], r["seed"], r["lp_r"], r["realized"]["peak_gap"],
                 r["realized"]["l1_gap"], r["written"]["peak_gap"], r["written"]["l1_gap"], r["illegal"],
                 r["ones_equal_none"])
    return {"records": records}


def _one(config: dict, name: str, seed: int) -> dict:
    spec, sim = config["fabrics"][name], config["sim"]
    topo, routing = _fabric(spec, seed)
    per = spec["hosts_per_switch"]
    endpoints = np.flatnonzero(topo.endpoint)
    if not np.allclose(topo.capacity[endpoints], per):
        raise ValueError(f"{name}: endpoint capacity {topo.capacity[endpoints[0]]} != {per} hosts")
    hosts = hx.hosts_per_switch(topo, per)
    tr = traffic.permutation(endpoints, seed)
    src, dst = _host_pairs(endpoints, per, tr)
    result, split = oversub.lp_split(topo, routing, tr, **config.get("lp", {}))
    args = {"lb": "oblivious", "paths": config["paths"], "end_us": sim["end_us"],
            "window_us": tuple(sim["window_us"]), "seed": seed}
    with tempfile.TemporaryDirectory(prefix="p3u5-check-") as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
        hx.write_matrix(tmp / "matrix.cm", hosts.switch.size, src, dst, 0)
        rows = hx.write_weights(tmp / "lp.txt", topo, routing, split)
        hx.write_weights(tmp / "ones.txt", topo, routing, oversub.even_split(topo, routing), every_row=True)
        written = read_weights(tmp / "lp.txt", topo, routing)
        res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "oracle.txt", trace=True, weights=tmp / "lp.txt",
                     **args)
        hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "ones.txt.out", trace=True, weights=tmp / "ones.txt",
               **args)
        hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "none.txt.out", trace=True, **args)
        same = _same_output(tmp / "ones.txt.out", tmp / "none.txt.out")

    fabric = exported.fabric
    per_link = 1.0 / topo.arc_capacity[exported.arc]
    lp_link = (result.arc_load / result.lam)[exported.arc] * per_link
    traced = fluid.traced_fractions(res.trace, src.size, exported, src)
    realized = (traced.T @ np.ones(src.size))[:fabric]  # one NIC of demand per host pair
    fluid_written = oversub.split_load(topo, routing, tr, written).arc_load[exported.arc] * per_link
    return {
        "fabric": name, "seed": seed, "switches": topo.n, "hosts": int(hosts.switch.size), "lp_r": result.r,
        "lp_status": result.status, "weight_rows": rows, "ecmp_r": oversub.ecmp(topo, routing, tr).r,
        "realized": _compare(realized, lp_link), "written": _compare(fluid_written, lp_link),
        "illegal": _illegal(res.trace, exported, routing, hosts, src, dst), "ones_equal_none": same,
        "mean_rate": float(res.rate().mean()), "events": res.header["events"],
    }


def read_weights(path: Path, topo, routing) -> oversub.Split:
    """The Split a weights file encodes (rows absent from it are even), for checking what was written."""
    split = oversub.even_split(topo, routing)
    spray, point = split.spray.copy(), split.point.copy()
    kind = None
    for line in Path(path).read_text().splitlines():
        words = line.split()
        if not words or words[0].startswith("#") or words[0] in ("htsim-weights", "switches"):
            continue
        if words[0] in ("spray", "point"):
            kind = words[0]
            continue
        t, u = int(words[0]), int(words[1])
        weight = {int(v): int(w) for v, w in (e.split(":") for e in words[2:])}
        row = routing.dst_index[t]
        if kind == "spray":
            heads, links = topo.neighbors(u), topo.arc_capacity[topo.indptr[u] : topo.indptr[u + 1]]
            share = np.array([weight.get(v, 0) for v in heads.tolist()]) * links
            spray[u, row, : heads.size] = share / share.sum()
        else:
            hops = routing.next_hop[row, u]
            valid = hops >= 0
            links = topo.arc_capacity[topo.indptr[u] + np.searchsorted(topo.neighbors(u), hops[valid])]
            share = np.array([weight.get(v, 0) for v in hops[valid].tolist()]) * links
            point[row, u, : valid.sum()] = share / share.sum()
    return oversub.Split(spray=spray, point=point, meta={"source": "file", "path": str(path)})


def _compare(load: np.ndarray, lp: np.ndarray) -> dict:
    return {"peak_gap": float(load.max() / lp.max() - 1), "l1_gap": float(np.abs(load - lp).sum() / lp.sum()),
            "max_link_gap": float(np.abs(load - lp).max() / lp.max())}


def _same_output(a: Path, b: Path) -> bool:
    """Equal outputs but for the wall-time field."""
    return [_drop_wall(line) for line in a.read_text().splitlines()] == \
        [_drop_wall(line) for line in b.read_text().splitlines()]


def _drop_wall(line: str) -> str:
    words = line.split()
    if "wall_s" in words:
        i = words.index("wall_s")
        words = words[:i] + words[i + 2 :]
    return " ".join(words)
