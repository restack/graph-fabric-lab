"""P3-U2: collective traffic on 1:1 fabrics, LP and ECMP r against the job's share f (H1, RQ3, RQ4).

Fabrics, per design (ports, gpus) at the same GPU count, built as P3-U0 builds them:
  rail_fat_tree: `aifabric.rail_fat_tree`, routed by `shortest.build` (up-down ECMP). No seed.
  rng: the Model 7.3 size `aifabric.rng_size` picks, Spraypoint h at the smallest feasible p, one
    graph per seed, under each NIC placement in rng.placements (per_rack, rail).

Traffic. A job is `round(f * S)` whole servers out of S, placed `contiguous`, `random` (a seeded
subset ranked in host order, `collectives.place_job`; at f = 1 it is the contiguous job) or
`shuffled` (a seeded subset in seeded rank order, a launcher blind to topology). Mode `single`
runs one job on an otherwise idle fabric, the paper's f; mode `filled` packs the fabric with S / k
such jobs, each running the same collective, the contiguous blocks or a seeded random partition
of the servers. Collectives:
  ring: `collectives.ring_allreduce` over the job's servers in rank order.
  all_to_all: groups of `group` consecutive ranks (expert parallelism innermost, TP = 1), each a
    `collectives.all_to_all` with Zipf `skew`. A point whose GPU count the group does not divide
    is not planned. A group of 8 is one server and stays on NVLink.
  parameter_server: one shard server per `ps_every` job servers, at ranks ps_every - 1,
    2 ps_every - 1, ... (the last server when the job is smaller), every GPU of the others a worker.
With `pxn`, every flow between servers leaves from the sender's NIC on the receiver's rail, as
NCCL's PXN forwards it over NVLink first on rail-optimized fabrics [추론]; ring flows are already
rail-aligned. `attachment.switch_traffic` then aggregates per fabric, so r is how far the fabric
stretches the transfer past the busiest NIC at line rate, and max(1, r) is the completion stretch.
The paper's patterns (`traffic.PATTERNS`, a random fraction f of the NIC switches at full
capacity) run on the same fabrics for the approximation comparison; their RNG demand does not
depend on NIC placement, so they run on the per_rack attachment only.

Seeds. Graph and Spraypoint hash seed s; traffic seed (s, collective code, placement code,
round(1e4 f), mode code), the same on every fabric so the curves are paired. A matrix that repeats
on one fabric (contiguous uniform traffic on the fat tree, whose seed does not matter) is solved
once. The fat tree's r also has a closed form, the busiest leaf's fabric send or receive over its
NIC capacity, since even splitting over a uniformly wired non-blocking Clos loads no link above
its leaves'. That bound is below LP r and ECMP r is above it, so where ECMP equals it the LP
optimum is known exactly. Fat-tree LPs are solved on the `fat_tree_lp` sample of seeds and f, as
a check; every other fat-tree point takes the certified value (`lp_certified`).
"""

import hashlib
import itertools
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import aifabric, attachment, collectives, oversub, shortest, traffic
from rnglab.experiments import spread
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.traffic import GpuTraffic, Traffic
from rnglab.verify import verify

COLLECTIVE_CODE = {"ring": 1, "all_to_all": 2, "parameter_server": 3}
PATTERN_CODE = {"matchings": 4, "clique": 5, "hubs": 6}
PLACEMENT_CODE = {"contiguous": 0, "random": 1, "shuffled": 2}
MODE_CODE = {"single": 0, "filled": 1}
# The paper pattern each collective is read as (brief section 4 Phase 3 step 2).
APPROXIMATION = {"ring": "matchings", "all_to_all": "clique", "parameter_server": "hubs"}
PATTERN_NAMES = set(PATTERN_CODE)
# Mean r closer than this counts as tied; PDLP at KKT 1e-5 moves r by about 1e-5.
TIE = 1e-3
FT = "rail_fat_tree"


def label(coll: dict) -> str:
    """ring, a2a64, a2a64-skew0.5, ps."""
    if coll["name"] == "ring":
        return "ring"
    if coll["name"] == "parameter_server":
        return "ps"
    skew = coll.get("skew", 0)
    return f"a2a{coll['group']}" + (f"-skew{skew:g}" if skew else "")


def job_servers(servers: int, f: float, how: str, mode: str, seed) -> list[np.ndarray]:
    """The jobs' server lists in rank order: one job, or servers // k jobs that fill the fabric.
    contiguous and random are `collectives.place_job` (random: a seeded subset ranked in host
    order); shuffled is a seeded subset in seeded rank order, a launcher that ignores topology."""
    k = max(1, round(f * servers))
    if mode == "single":
        if how == "shuffled":
            return [np.random.default_rng(seed).permutation(servers)[:k]]
        return [collectives.place_job(servers, f, how, seed)]
    if servers % k:
        raise ValueError(f"{servers} servers do not split into jobs of {k}")
    order = np.arange(servers) if how == "contiguous" else np.random.default_rng(seed).permutation(servers)
    blocks = order.reshape(-1, k)
    return list(blocks) if how == "shuffled" else [np.sort(block) for block in blocks]


def collective_flows(coll: dict, servers: np.ndarray, g: int, seed) -> GpuTraffic | None:
    """One job's collective, or None when an all-to-all group does not divide the job."""
    if coll["name"] == "ring":
        return collectives.ring_allreduce(servers, 1.0, gpus_per_server=g)
    if coll["name"] == "all_to_all":
        gpus = collectives.job_gpus(servers, g)
        group = coll["group"]
        if gpus.size % group:
            return None
        return collectives.all_to_all(gpus.reshape(-1, group), 1.0, skew=coll.get("skew", 0.0),
                                      seed=[*np.atleast_1d(seed), 1])
    if coll["name"] == "parameter_server":
        rank = np.arange(servers.size)
        every = coll["ps_every"]
        shard = rank % every == every - 1 if servers.size >= every else rank == servers.size - 1
        return collectives.parameter_server(collectives.job_gpus(servers[~shard], g),
                                            collectives.job_gpus(servers[shard], g), 1.0)
    raise ValueError(f"unknown collective {coll['name']!r}")


def merge(parts: list[GpuTraffic]) -> GpuTraffic:
    meta = {**parts[0].meta, "jobs": len(parts)}
    return GpuTraffic(src=np.concatenate([p.src for p in parts]), dst=np.concatenate([p.dst for p in parts]),
                      bytes=np.concatenate([p.bytes for p in parts]), meta=meta)


def rail_align(flows: GpuTraffic, g: int) -> GpuTraffic:
    """PXN: a flow between servers leaves from the sender's NIC on the receiver's rail; the NVLink
    hop to that NIC's GPU is free. Same-server flows stay as they are."""
    src, dst = flows.src.astype(np.int64), flows.dst.astype(np.int64)
    cross = src // g != dst // g
    aligned = np.where(cross, src // g * g + dst % g, src)
    return GpuTraffic(src=aligned.astype(np.int32), dst=flows.dst, bytes=flows.bytes, meta={**flows.meta, "pxn": True})


def busiest_endpoint(topo, tr: Traffic) -> float:
    """max over endpoints of max(fabric send, fabric receive) / capacity: the fat tree's r."""
    if tr.src.size == 0:
        return 0.0
    demand = traffic.demand(tr, topo.capacity)
    out = np.bincount(tr.src, demand, minlength=topo.n)
    into = np.bincount(tr.dst, demand, minlength=topo.n)
    ends = topo.endpoint
    return float((np.maximum(out, into)[ends] / topo.capacity[ends]).max())


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    g = config["gpus_per_server"]
    fabrics, designs, checks = _fabrics(config, log)
    jobs, unique = _plan(config, fabrics, designs, log)
    solved = _solve(unique, fabrics, config, log)
    records = [{k: v for k, v in job.items() if k != "key"} | solved[job["key"]] for job in jobs]
    records.sort(key=lambda r: (r["design"], r["traffic"], r["placement"], r["mode"], r["f"], r["fabric"],
                                r["nic_placement"], r["seed"]))
    curves = _curves(records)
    summary = _summary(curves, config)
    figures = config.get("figures", {})
    if "collectives" in figures:
        _plot_collectives(curves, config, Path(figures["collectives"]))
    if "patterns" in figures:
        _plot_patterns(curves, config, Path(figures["patterns"]))
    lp = {}
    for kind in (FT, "rng"):
        runs = [s["lp"] for key, s in solved.items() if s["lp"] and key[0][1] == kind]
        lp[kind] = {"count": len(runs), "status": sorted({x["status"] for x in runs}),
                    "columns_max": max(x["columns"] for x in runs), "wall_s": spread([x["wall_s"] for x in runs]),
                    "wall_s_total": sum(x["wall_s"] for x in runs),
                    "peak_rss_mb_max": max(x["peak_rss_mb"] for x in runs)}
    return {"gpus_per_server": g, "designs": designs, "checks": checks, "lp": lp,
            "no_fabric_demand": sum(bool(x.get("empty")) for x in solved.values()),
            "fat_tree_certified": sum(bool(x.get("lp_certified")) for x in solved.values()), "summary": summary,
            "curves": curves, "records": records}


def _fabrics(config, log):
    """(design, kind, nic placement, seed) -> (topo, routing, attachment); per-design sizes; verify."""
    g, h = config["gpus_per_server"], config["rng"]["h"]
    fabrics, designs, checks = {}, {}, {}
    for d in config["designs"]:
        ports, gpus = d["ports"], d["gpus"]
        key = f"{ports}p-{gpus}"
        topo, att = aifabric.rail_fat_tree(gpus, ports, gpus_per_server=g)
        fabrics[(key, FT, "rail", 0)] = (topo, shortest.build(topo), att)
        size = aifabric.rng_size(gpus, ports, h=h, gpus_per_server=g)
        p = size.p_feasible[0] if config["rng"]["p"] == "p_min" else int(config["rng"]["p"])
        for seed in config["seeds"]:
            for placement in config["rng"]["placements"]:
                rtopo, ratt = aifabric.rng(gpus, ports, size.nics, placement=placement, seed=seed, gpus_per_server=g)
                fabrics[(key, "rng", placement, seed)] = (rtopo, build(rtopo, SpraypointConfig(p=p, h=h, seed=seed)),
                                                          ratt)
        ft_counts = aifabric.counts(topo, att)
        rng_counts = aifabric.counts(*fabrics[(key, "rng", config["rng"]["placements"][0], config["seeds"][0])][::2])
        designs[key] = {"ports": ports, "gpus": gpus, "servers": att.servers,
                        "rail_fat_tree": {"counts": ft_counts},
                        "rng": {"counts": rng_counts, "nics": size.nics, "tors": size.tors, "d": size.d, "p": p, "h": h,
                                "model_ratio": size.model_ratio(p)},
                        "switch_ratio": rng_counts["switches"] / ft_counts["switches"]}
        log.info("%s: rail fat tree %s, %d switches; RNG %d ToRs of %d NICs, d=%d, p=%d (Model 7.3 %.3f), "
                 "RNG/FT switches %.2f", key, ft_counts["tiers"], ft_counts["switches"], size.tors, size.nics, size.d,
                 p, size.model_ratio(p), designs[key]["switch_ratio"])
    for fkey, (topo, routing, _) in fabrics.items():
        report = verify(topo, routing)
        checks["/".join(map(str, fkey))] = {"verify_ok": report.ok, "violations": report.violations,
                                            "nodes": topo.n, "endpoints": int(topo.endpoint.sum())}
        if not report.ok:
            log.warning("%s: verify failed %s", fkey, report.violations)
    return fabrics, designs, checks


def _plan(config, fabrics, designs, log):
    """One job per (design, traffic, placement, mode, f, seed, fabric); unique maps a matrix key
    (fabric key, digest) to [Traffic, fat-tree closed form or None, a name for the log, solve the
    LP]. Every RNG matrix gets an LP; a fat-tree matrix gets one when a job on it falls in the
    fat_tree_lp sample, and otherwise the certificate in `_solve`."""
    g, pxn = config["gpus_per_server"], config.get("pxn", True)
    sample = config.get("fat_tree_lp", {})
    jobs, unique = [], {}

    def add(base, flows_or_pattern, design, seed):
        for fkey, (topo, _, att) in fabrics.items():
            if fkey[0] != design or (fkey[1] == "rng" and fkey[3] != seed):
                continue
            if base["traffic"] in PATTERN_NAMES and fkey[1] == "rng" and fkey[2] != config["rng"]["placements"][0]:
                continue
            if isinstance(flows_or_pattern, GpuTraffic):
                tr = attachment.switch_traffic(att, flows_or_pattern)
            else:
                tr = flows_or_pattern(topo)
            digest = hashlib.sha1(b"".join(a.tobytes() for a in (tr.src, tr.dst, tr.rate))).hexdigest()
            key = (fkey, digest)
            if key not in unique:
                name = f"{base['traffic']} {base['placement']} {base['mode']} f={base['f']:.4f} seed {seed}"
                unique[key] = [tr, busiest_endpoint(topo, tr) if fkey[1] == FT else None, name, fkey[1] != FT]
            if fkey[1] == FT and seed in sample.get("seeds", []) and base["f"] in sample.get("f", []):
                unique[key][3] = True
            jobs.append({**base, "fabric": fkey[1], "nic_placement": fkey[2] if fkey[1] == "rng" else "rail",
                         "pairs": int(tr.src.size), "peak_nic_bytes": tr.meta.get("peak_nic_bytes"),
                         "bytes": tr.meta.get("bytes"), "key": key})

    shares = [("single", f) for f in config["f"]] + [("filled", f) for f in config.get("filled_f", [])]
    for design, d in designs.items():
        servers = d["servers"]
        for seed, coll, how, (mode, f) in itertools.product(config["seeds"], config["collectives"],
                                                             config["placements"], shares):
            tseed = (seed, COLLECTIVE_CODE[coll["name"]], PLACEMENT_CODE[how], round(1e4 * f), MODE_CODE[mode])
            parts = [collective_flows(coll, s, g, tseed) for s in job_servers(servers, f, how, mode, tseed)]
            if any(p is None for p in parts):
                continue
            flows = rail_align(merge(parts), g) if pxn else merge(parts)
            base = {"design": design, "traffic": label(coll), "collective": coll["name"], "placement": how,
                    "mode": mode, "f": f, "seed": seed, "traffic_seed": list(tseed), "job_servers": round(f * servers),
                    "jobs": len(parts)}
            add(base, flows, design, seed)
        for seed, pattern, f in itertools.product(config["seeds"], config.get("patterns", []), config["f"]):
            tseed = (seed, PATTERN_CODE[pattern], PLACEMENT_CODE["random"], round(1e4 * f), MODE_CODE["single"])
            base = {"design": design, "traffic": pattern, "collective": None, "placement": "random", "mode": "single",
                    "f": f, "seed": seed, "traffic_seed": list(tseed)}
            add(base, lambda topo, p=pattern, f=f, s=tseed: traffic.PATTERNS[p](np.flatnonzero(topo.endpoint), f, s),
                design, seed)
    log.info("%d points, %d distinct matrices", len(jobs), len(unique))
    return jobs, unique


_FABRICS = {}


def _init_worker(fabrics):
    _FABRICS.update(fabrics)


def _solve(unique, fabrics, config, log) -> dict:
    lp_options = config.get("lp", {})
    work = {k: v for k, v in unique.items() if v[0].src.size}
    solved = {k: _empty(v[1]) for k, v in unique.items() if not v[0].src.size}
    log.info("%d LPs, %d fat-tree matrices certified, %d with no fabric demand", sum(v[3] for v in work.values()),
             sum(not v[3] for v in work.values()), len(solved))
    # LPs largest first (spray columns grow with pairs times degree), the ECMP-only checks last.
    order = sorted(work, key=lambda k: (not work[k][3], -work[k][0].src.size * fabrics[k[0]][0].degree.max()))
    context = multiprocessing.get_context("spawn")
    t0 = time.perf_counter()
    lean = {k: v[:2] for k, v in fabrics.items()}
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context, initializer=_init_worker,
                             initargs=(lean,)) as pool:
        futures = {pool.submit(_one, key[0], work[key][0], lp_options if work[key][3] else None): key for key in order}
        for done, future in enumerate(as_completed(futures), start=1):
            key = futures[future]
            out = future.result()
            _, closed, name, _ = work[key]
            out["closed_form"] = closed
            where = f"[{done}/{len(futures)} {time.perf_counter() - t0:.0f} s] {'/'.join(map(str, key[0]))} {name}"
            if out["lp"] is None:
                _certify(out, closed, where)
                log.info("%s: ECMP r %.4f = closed form, LP r certified", where, out["ecmp_r"])
            else:
                x = out["lp"]
                log.info("%s: LP r %.4f (%s, %d cols, %.1f s, %.0f MB) ECMP r %.4f%s", where, x["r"], x["status"],
                         x["columns"], x["wall_s"], x["peak_rss_mb"], out["ecmp_r"],
                         "" if closed is None else f", closed form {closed:.4f}")
            solved[key] = out
    return solved


def _certify(out: dict, closed: float, where: str) -> None:
    """A fat-tree matrix without an LP: the busiest leaf bounds LP r from below (all its traffic
    crosses its NIC-sized uplinks or downlinks) and ECMP bounds it from above, so ECMP equal to that
    bound is the LP optimum."""
    if abs(out["ecmp_r"] - closed) > 1e-9 * max(1.0, closed):
        raise ValueError(f"{where}: ECMP r {out['ecmp_r']} is above the leaf bound {closed}, LP r is not certified")
    out["lp_r"], out["lp_certified"] = closed, True


def _empty(closed_form) -> dict:
    """No pair crosses the fabric: every byte stays on NVLink or turns at its switch."""
    return {"lp": None, "lp_r": 0.0, "ecmp_r": 0.0, "closed_form": closed_form, "empty": True}


def _one(fkey, tr: Traffic, lp_options: dict | None) -> dict:
    """LP and ECMP r, or ECMP alone when lp_options is None."""
    topo, routing = _FABRICS[fkey]
    if lp_options is None:
        return {"lp": None, "lp_r": None, "ecmp_r": oversub.ecmp(topo, routing, tr).r}
    t0 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    wall = time.perf_counter() - t0
    return {"lp": {"r": result.r, "r_feasible": result.r_feasible, "status": result.status,
                   "dual_bound": result.dual_bound, "columns": result.size["columns"], "rows": result.size["rows"],
                   "wall_s": wall, "peak_rss_mb": result.timing["peak_rss_mb"]},
            "lp_r": result.r, "ecmp_r": oversub.ecmp(topo, routing, tr).r}



def _variant(r: dict) -> str:
    return FT if r["fabric"] == FT else f"rng/{r['nic_placement']}"


def _curves(records) -> dict:
    """curves[design][traffic][placement][mode][variant] = per f: LP and ECMP mean, min, max."""
    groups = {}
    for r in records:
        groups.setdefault((r["design"], r["traffic"], r["placement"], r["mode"], _variant(r)), {}) \
              .setdefault(r["f"], []).append(r)
    curves = {}
    for (design, tr, how, mode, variant), by_f in sorted(groups.items()):
        points = []
        for f in sorted(by_f):
            rows = by_f[f]
            lp, ecmp = [r["lp_r"] for r in rows], [r["ecmp_r"] for r in rows]
            points.append({"f": f, "count": len(rows), "lp": spread(lp), "ecmp": spread(ecmp),
                           "stretch_lp": spread(np.maximum(1.0, lp)), "stretch_ecmp": spread(np.maximum(1.0, ecmp)),
                           "fabric_bytes_share": spread([r["bytes"]["fabric"] / r["bytes"]["total"]
                                                         if r.get("bytes") and r["bytes"]["total"] else 0.0
                                                         for r in rows])})
        curves.setdefault(design, {}).setdefault(tr, {}).setdefault(how, {}).setdefault(mode, {})[variant] = points
    return curves


def side(ft: float, rng: float) -> str:
    gap = ft - rng
    return "rng_lower" if gap > TIE else "fat_tree_lower" if gap < -TIE else "tie"


def crossing(f, ft, rng) -> dict:
    """Where the RNG's mean r drops below the fat tree's (ft - rng turns above TIE; the f where the
    gap is 0, linear between grid points) and where it comes back above."""
    f, ft, rng = (np.asarray(x, dtype=float) for x in (f, ft, rng))
    gap = ft - rng
    above = gap > TIE
    cross = [float(np.clip(f[i] - (f[i + 1] - f[i]) * gap[i] / (gap[i + 1] - gap[i]), f[i], f[i + 1]))
             for i in range(f.size - 1) if not above[i] and above[i + 1]]
    back = [float(f[i + 1]) for i in range(f.size - 1) if above[i] and not above[i + 1]]
    return {"crossover_f": cross, "back_above_f": back, "low_f": float(f[0]), "low": side(ft[0], rng[0]),
            "high_f": float(f[-1]), "high": side(ft[-1], rng[-1])}


def h1_case(ft_pts, rng_pts, split: str, margin: float) -> dict:
    """The pre-registered H1 rule on one case (.audit/p3u2.tsv): at the smallest f the fat tree's
    mean r is at least `margin` below the RNG's with the seed ranges apart, and at f = 1 the RNG's
    is at least `margin` below the fat tree's with the ranges apart, which forces a crossing."""
    f = [p["f"] for p in ft_pts]
    if f != [p["f"] for p in rng_pts]:
        raise ValueError("fat tree and RNG curves cover different f")
    a, b = ft_pts[0][split], rng_pts[0][split]
    c, d = ft_pts[-1][split], rng_pts[-1][split]
    low = a["max"] < b["min"] and a["mean"] <= (1 - margin) * b["mean"]
    high = f[-1] == 1.0 and d["max"] < c["min"] and d["mean"] <= (1 - margin) * c["mean"]
    out = crossing(f, [p[split]["mean"] for p in ft_pts], [p[split]["mean"] for p in rng_pts])
    return {**out, "fat_tree_lower_at_low_f": bool(low), "rng_lower_at_f1": bool(high), "holds": bool(low and high),
            "headroom_only": bool(c["mean"] <= 1 and d["mean"] <= 1),
            "ends": {"fat_tree": [a["mean"], c["mean"]], "rng": [b["mean"], d["mean"]]}}


def _summary(curves, config) -> dict:
    margin = config["h1"]["margin"]
    variants = [f"rng/{p}" for p in config["rng"]["placements"]]
    labels = {label(c): c["name"] for c in config["collectives"]}
    cases, filled, approx = [], [], []
    overload = {}
    for design, by_traffic in curves.items():
        for tr, by_place in by_traffic.items():
            if tr in PATTERN_NAMES:
                continue
            for how, by_mode in by_place.items():
                single, packed = by_mode.get("single", {}), by_mode.get("filled", {})
                # The same tree serves both comparisons. Count each attachment once.
                for name, points in single.items():
                    counts = overload.setdefault(name, {"grid": 0, "active": 0, "over": 0})
                    counts["grid"] += len(points)
                    counts["active"] += sum(p["fabric_bytes_share"]["max"] > 0 for p in points)
                    counts["over"] += sum(p["ecmp"]["mean"] > 1 for p in points)
                for variant in variants:
                    if FT not in single or variant not in single:
                        continue
                    case = {"design": design, "traffic": tr, "placement": how, "rng": variant}
                    ft, rng = single[FT], single[variant]
                    cases.append({**case, "points": len(rng),
                                  "lp": h1_case(ft, rng, "lp", margin), "ecmp": h1_case(ft, rng, "ecmp", margin),
                                  "rng_lp_over_1": sum(p["lp"]["mean"] > 1 for p in rng),
                                  "rng_ecmp_over_1": sum(p["ecmp"]["mean"] > 1 for p in rng)})
                    filled += [_filled(case, ft, rng, fp, next(p for p in packed[variant] if p["f"] == fp["f"]))
                               for fp in packed.get(FT, [])]
                    pat = curves[design].get(APPROXIMATION[labels[tr]], {}).get("random", {}).get("single", {})
                    if FT in pat and variants[0] in pat:
                        approx.append(_approximation(case, cases[-1], ft, rng, pat[FT], pat[variants[0]],
                                                     APPROXIMATION[labels[tr]]))
    verdict = {}
    for split in ("lp", "ecmp"):
        holding = [c for c in cases if c[split]["holds"]]
        verdict[split] = {
            "verdict": "holds" if holding else "rejected", "cases": len(cases), "holds": len(holding),
            "headroom_only": sum(c[split]["headroom_only"] for c in holding),
            "by_placement": {how: [sum(c[split]["holds"] for c in cases if c["placement"] == how),
                                   sum(c["placement"] == how for c in cases)] for how in config["placements"]},
            "by_traffic": {tr: [sum(c[split]["holds"] for c in cases if c["traffic"] == tr),
                                sum(c["traffic"] == tr for c in cases)] for tr in labels},
            "clause1": [sum(x[split]["supports_clause1"] for x in filled),
                        sum(x[split]["single_side"] == "fat_tree_lower" for x in filled)],
        }
    return {"h1": verdict, "cases": cases, "filled": filled, "approximation": approx, "overload": overload}


def _filled(case, ft, rng, fp, rp) -> dict:
    """H1 clause 1 at one f: the fabric filled with 1/f jobs against one job alone and against f = 1."""
    alone = [(a, b) for a, b in zip(ft, rng) if a["f"] == fp["f"]]
    out = {**case, "f": fp["f"]}
    for split in ("lp", "ecmp"):
        single = side(alone[0][0][split]["mean"], alone[0][1][split]["mean"]) if alone else None
        packed = side(fp[split]["mean"], rp[split]["mean"])
        whole = side(ft[-1][split]["mean"], rng[-1][split]["mean"])
        out[split] = {"filled": {"fat_tree": fp[split]["mean"], "rng": rp[split]["mean"]}, "filled_side": packed,
                      "single_side": single, "f1_side": whole,
                      "supports_clause1": single == "fat_tree_lower" and packed == "rng_lower"}
    return out


def _approximation(case, row, ft, rng, pat_ft, pat_rng, pattern) -> dict:
    """The paper pattern at the same f against the collective, per fabric (LP), and the crossovers.
    error[fabric] is pattern r - collective r over the collective's f."""
    out = {**case, "pattern": pattern, "error": {}}
    for name, coll, pat in ((FT, ft, pat_ft), ("rng", rng, pat_rng)):
        by_f = {p["f"]: p["lp"]["mean"] for p in pat}
        diffs = np.array([by_f[p["f"]] - p["lp"]["mean"] for p in coll if p["f"] in by_f])
        out["error"][name] = {"mean": float(diffs.mean()), "mean_abs": float(np.abs(diffs).mean()),
                              "max_abs": float(np.abs(diffs).max())}
    out["pattern_crossing"] = crossing([p["f"] for p in pat_ft], [p["lp"]["mean"] for p in pat_ft],
                                       [p["lp"]["mean"] for p in pat_rng])
    out["collective_crossing"] = {k: row["lp"][k] for k in ("crossover_f", "low", "high")}
    return out



# Categorical slots 1-3 of the dataviz reference palette, light mode, as in figure13.
COLORS = {FT: "#257de0", "rng/per_rack": "#f47230", "rng/rail": "#00b894"}
LABELS = {FT: "Rail fat tree", "rng/per_rack": "RNG, per-rack NICs", "rng/rail": "RNG, rail NICs"}


def _style(ax, title):
    ax.set_title(title, fontsize=9, color="#191919")
    ax.axhline(1.0, color="#999999", lw=0.8, ls=":")
    ax.grid(color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors="#666666", labelsize=8)
    ax.set_xlim(0, 1)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def _shown(curves, config) -> list[dict]:
    """The uniform collectives that reach the fabric on the main design; skewed and NVLink-only
    ones stay in the tables."""
    design = curves[config["figure_design"]]
    return [c for c in config["collectives"] if not c.get("skew") and label(c) in design
            and any(p["lp"]["mean"] > 0 for by_mode in design[label(c)].values() for pts in by_mode["single"].values()
                    for p in pts)]


def _plot_collectives(curves, config, path: Path) -> None:
    """The main design: one row per shown collective, one column per job placement, one job alone."""
    design = config["figure_design"]
    traffics = [label(c) for c in _shown(curves, config)]
    places = config["placements"]
    fig = Figure(figsize=(8.5, 2.0 * len(traffics) + 0.6), layout="constrained")
    axes = np.atleast_2d(fig.subplots(len(traffics), len(places), sharex=True, sharey="row"))
    for i, tr in enumerate(traffics):
        top = 1.05 * max(max(p["lp"]["max"], p["ecmp"]["mean"]) for how in places
                         for pts in curves[design][tr][how]["single"].values() for p in pts)
        for j, how in enumerate(places):
            ax = axes[i, j]
            for variant, pts in curves[design][tr][how]["single"].items():
                f = [p["f"] for p in pts]
                color = COLORS[variant]
                ax.fill_between(f, [p["lp"]["min"] for p in pts], [p["lp"]["max"] for p in pts], color=color,
                                alpha=0.2, lw=0)
                ax.plot(f, [p["lp"]["mean"] for p in pts], color=color, lw=1.8, marker="o", ms=2.5,
                        label=f"{LABELS[variant]}, LP" + (" = ECMP" if variant == FT else ""), zorder=3 if variant == FT
                        else 2)
                if variant != FT:
                    ax.plot(f, [p["ecmp"]["mean"] for p in pts], color=color, lw=1.2, ls=(0, (4, 2)),
                            label=f"{LABELS[variant]}, ECMP")
            _style(ax, f"{tr}, {how}")
            ax.set_ylim(0, max(top, 1.05))
            if j == 0:
                ax.set_ylabel("r", fontsize=8)
    for ax in axes[-1]:
        ax.set_xlabel("Job share of the fabric (f)", fontsize=8)
    handles, labels = axes[0, -1].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8, ncols=3, loc="outside lower center")
    _save(fig, path)


def _plot_patterns(curves, config, path: Path) -> None:
    """The main design: each paper pattern beside the collective it stands for under shuffled
    placement, the one without rank locality, as the paper's random active sets have none."""
    design = config["figure_design"]
    pairs = {}
    for c in _shown(curves, config):
        pairs.setdefault(APPROXIMATION[c["name"]], label(c))
    how = "shuffled" if "shuffled" in config["placements"] else config["placements"][-1]
    rng0 = f"rng/{config['rng']['placements'][0]}"
    fig = Figure(figsize=(8.5, 2.8), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, len(pairs), sharey=True))
    for ax, (pattern, tr) in zip(axes, pairs.items()):
        for variant in (FT, rng0):
            color = COLORS[variant]
            pts = curves[design][tr][how]["single"][variant]
            ax.plot([p["f"] for p in pts], [p["lp"]["mean"] for p in pts], color=color, lw=1.8, marker="o", ms=2.5,
                    label=f"{LABELS[variant]}, collective")
            pts = curves[design][pattern]["random"]["single"][variant]
            ax.plot([p["f"] for p in pts], [p["lp"]["mean"] for p in pts], color=color, lw=1.2, ls=(0, (1, 1.5)),
                    marker="s", ms=2.5, mfc="white", label=f"{LABELS[variant]}, paper pattern")
        _style(ax, f"{tr} ({how}) vs {pattern}, LP")
        ax.set_ylim(0, 1.1)
        ax.set_xlabel("f", fontsize=8)
    axes[0].set_ylabel("r", fontsize=8)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8, ncols=4, loc="outside lower center")
    _save(fig, path)


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u2"}):
        fig.savefig(path, metadata={"Date": None})
