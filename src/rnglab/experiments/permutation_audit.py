"""P3-U7 check 2: held-out and adversarial switch permutations and pair min cuts on one P3-U1 design (review M1).

`design` {gpus, ports, placement, tors, h} names a P3-U1 candidate (nonblocking_search.candidate). Every p in
`p` routes Spraypoint on aifabric.regular(n, d, seed), as P3-U1's LP job does, and LPs these switch-level
matrices (rate 1 is a switch's whole NIC capacity):
  search:      matrices 0 and 1 of each graph seed in `seeds`, the ones P3-U1 decided on (when `search`);
  held_out:    matrices m in the inclusive range `held_out_matrices` of each graph seed, traffic seed (s, 1, m);
  new_graph:   matrix 0 on each graph seed in the inclusive range `new_graph_seeds`;
  nonadjacent: `adversarial.nonadjacent` draws per graph seed, a within-class permutation with no adjacent
               pair (capacity_bound.nonadjacent_permutation);
  cross_class: draws that ignore the NIC-count classes: a non-adjacent permutation sigma over all switches,
               each switch sending min(c_u, c_sigma(u)) to sigma(u); a switch whose partner has fewer NICs
               sends the rest to a switch left with idle receive capacity, again not a neighbour, so every
               NIC sends and receives at line rate;
  counting:    draws of capacity_bound.counting_permutation, the within-class arc-count adversary.
Draw k of a kind on graph seed s uses np.random.default_rng([s, code, k]), the same for every p, so draw 0 of
counting is the permutation p3u7-capacity-bound scored. An LP record keeps r, r_feasible, r_split (the exact
load of the LP's own per-hop split, oversub.lp_split then split_load: a realizable r), ECMP r, and the
counting bound of its matrix (capacity_bound.counting_r, which no routing beats).
`min_cut_seeds`: per p and graph seed, the min cut (paths.min_cut) of every ordered pair's routing graph against
what the pair carries alone: c for a within-class pair, min(c_s, c_t) across classes.
1:1 survives at a p when every search, held_out, new_graph, nonadjacent and counting LP has r_feasible at most
1 + pass_tolerance and no within-class pair's cut is below c; cross_class is reported as its own verdict.
"""

import hashlib
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import cache

import numpy as np
from scipy.optimize import linear_sum_assignment

from rnglab import aifabric, oversub
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import nonblocking_search as ns
from rnglab.paths import min_cut
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.traffic import Traffic
from rnglab.verify import verify

ONE_TO_ONE_KINDS = ("search", "held_out", "new_graph", "nonadjacent", "counting")
CODES = {"nonadjacent": cb.NONADJACENT, "cross_class": cb.CROSS_CLASS, "counting": cb.COUNTING}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    cand = _candidate(config["design"])
    specs, cuts = _specs(config, cand), _cut_specs(config, cand)
    log.info("design n %d d %d c %d-%d (%d at c_hi), h %d, p %s: %d LPs, %d min-cut chunks, %d workers", cand.n,
             cand.d, cand.c_lo, cand.c_hi, cand.count_hi, config["design"]["h"], config["p"], len(specs), len(cuts),
             config.get("workers", 1))
    context = multiprocessing.get_context("spawn")
    t0 = time.perf_counter()
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        lp_futures = [pool.submit(_lp_job, spec, config["lp"]) for spec in specs]
        cut_futures = [pool.submit(_cut_job, spec) for spec in cuts]
        records = []
        for future in lp_futures:
            r = future.result()
            records.append(r)
            log.info("[%d/%d, %.0f s] p=%d %s %d seed %d: r_feasible %.5f r_split %.5f (%s, %.0f s) count %.4f "
                     "ECMP %.3f adjacent %d", len(records), len(specs), time.perf_counter() - t0, r["p"], r["kind"],
                     r["index"], r["seed"], r["r_feasible"], r["r_split"], r["status"], r["lp_s"], r["r_count"],
                     r["ecmp_r"], r["adjacent_pairs"])
        chunks = [f.result() for f in cut_futures]
    limit = 1 + config.get("pass_tolerance", 0.0)
    out = {"candidate": ns._cand_fields(cand), "records": records, "min_cut": _cut_summary(chunks, cand),
           "by_p": []}
    for p in config["p"]:
        mine = [r for r in records if r["p"] == p]
        kinds = {}
        for kind in dict.fromkeys(r["kind"] for r in mine):
            rs = [r for r in mine if r["kind"] == kind]
            worst = max(rs, key=lambda r: r["r_feasible"])
            kinds[kind] = {"lps": len(rs), "r_feasible_max": worst["r_feasible"],
                           "r_feasible_mean": float(np.mean([r["r_feasible"] for r in rs])),
                           "r_split_max": max(r["r_split"] for r in rs), "r_count_max": max(r["r_count"] for r in rs),
                           "worst": {k: worst[k] for k in ("seed", "index", "r", "r_split", "r_count")},
                           "pass": worst["r_feasible"] <= limit}
        cut = out["min_cut"].get(str(p))
        within = [kinds[k]["pass"] for k in ONE_TO_ONE_KINDS if k in kinds]
        row = {"p": p, "kinds": kinds,
               "worst_one_to_one_kinds": max((kinds[k]["r_feasible_max"] for k in ONE_TO_ONE_KINDS if k in kinds),
                                             default=None),
               "cuts_ok": None if cut is None else cut["within_class_below_demand"] == 0,
               "all_optimal": all(r["status"] == "Optimal" for r in mine)}
        row["survives"] = all(within) and row["cuts_ok"] is not False and row["all_optimal"]
        row["cross_class_pass"] = kinds["cross_class"]["pass"] if "cross_class" in kinds else None
        out["by_p"].append(row)
        log.info("p=%d: %s; worst r_feasible over the 1:1 kinds %s; pair cuts ok %s -> 1:1 %s; cross-class %s", p,
                 ", ".join(f"{k} {v['r_feasible_max']:.4f}" for k, v in kinds.items()),
                 row["worst_one_to_one_kinds"], row["cuts_ok"], "survives" if row["survives"] else "fails",
                 row["cross_class_pass"])
    return out


def nonadjacent_traffic(adj: np.ndarray, capacity: np.ndarray, rng) -> Traffic:
    dst = np.empty(capacity.size, dtype=np.int64)
    for nodes in cb.classes(capacity):
        perm = cb.nonadjacent_permutation(adj, nodes, rng)
        if perm is None:
            raise ValueError(f"no non-adjacent permutation inside the class of {capacity[nodes[0]]} NICs")
        dst[nodes] = perm
    nodes = np.arange(capacity.size)
    return _traffic(nodes, dst, np.ones(capacity.size), "nonadjacent")


def cross_class_traffic(adj: np.ndarray, capacity: np.ndarray, rng) -> Traffic:
    n = capacity.size
    nodes = np.arange(n)
    sigma = cb.nonadjacent_permutation(adj, nodes, rng)
    if sigma is None:
        raise ValueError("no non-adjacent permutation over all switches")
    main = np.minimum(capacity, capacity[sigma])
    inverse = np.empty(n, dtype=np.int64)
    inverse[sigma] = nodes
    spare_out, spare_in = capacity - main, capacity - main[inverse]
    senders, receivers = nodes[spare_out > 0], nodes[spare_in > 0]
    if senders.size != receivers.size or np.unique(spare_out[senders]).size > 1 or \
            np.unique(np.concatenate([spare_out[senders], spare_in[receivers]])).size > 1:
        raise ValueError("cross-class traffic needs two NIC-count classes")
    cost = rng.random((senders.size, receivers.size))
    cost[adj[np.ix_(senders, receivers)] | (senders[:, None] == receivers[None, :])] = cb.FORBIDDEN
    rows, cols = linear_sum_assignment(cost)
    if senders.size and cost[rows, cols].max() >= cb.FORBIDDEN:
        raise ValueError("no non-adjacent pairing of spare senders and receivers")
    src = np.concatenate([nodes, senders[rows]])
    dst = np.concatenate([sigma, receivers[cols]])
    demand = np.concatenate([main, spare_out[senders[rows]]])
    return _traffic(src, dst, demand / capacity[src], "cross_class")


def counting_traffic(adj: np.ndarray, cn: np.ndarray, capacity: np.ndarray, rng) -> Traffic:
    nodes = np.arange(capacity.size)
    return _traffic(nodes, cb.counting_permutation(adj, cn, capacity, rng), np.ones(capacity.size), "counting")


def _candidate(design: dict) -> ns.Candidate:
    case = ns.Case("audit", design["placement"], design["gpus"], design["ports"], (design["h"],), {})
    cand = ns.candidate(case, design["tors"])
    if isinstance(cand, str):
        raise ValueError(f"no RNG with {design['tors']} ToRs: {cand}")
    return cand


def _specs(config: dict, cand: ns.Candidate) -> list[dict]:
    base = ns._cand_fields(cand) | {"h": config["design"]["h"]}
    out = []
    for p in config["p"]:
        def add(kind, seed, index):
            out.append(base | {"p": p, "kind": kind, "seed": seed, "index": index})
        for s in config["seeds"]:
            if config.get("search", True):
                for m in (0, 1):
                    add("search", s, m)
            lo, hi = config.get("held_out_matrices", (2, 1))
            for m in range(lo, hi + 1):
                add("held_out", s, m)
            for kind, draws in config.get("adversarial", {}).items():
                for k in range(draws):
                    add(kind, s, k)
        if config.get("new_graph_seeds"):
            lo, hi = config["new_graph_seeds"]
            for s in range(lo, hi + 1):
                add("new_graph", s, 0)
    return out


def _cut_specs(config: dict, cand: ns.Candidate) -> list[dict]:
    chunks = np.array_split(np.arange(cand.n), max(1, config.get("cut_chunks", 8)))
    return [ns._cand_fields(cand) | {"h": config["design"]["h"], "p": p, "seed": s, "targets": c.tolist()}
            for p in config["p"] for s in config.get("min_cut_seeds", []) for c in chunks]


@cache
def _fabric(n: int, d: int, c_lo: int, c_hi: int, count_hi: int, seed: int, p: int, h: int):
    cand = ns.Candidate(n, d, c_lo, c_hi, count_hi)
    topo = replace(aifabric.regular(n, d, seed), capacity=ns._frozen(cand.capacity(), np.float64))
    routing = build(topo, SpraypointConfig(p=p, h=h, seed=seed))
    adj, cn = cb.structure(topo)
    return topo, routing, adj, cn


def _matrix(spec: dict, topo, adj, cn) -> Traffic:
    capacity = topo.capacity
    kind, seed, index = spec["kind"], spec["seed"], spec["index"]
    if kind in ("search", "held_out", "new_graph"):
        return ns.switch_permutation(capacity, ns.traffic_seed(seed, index))
    rng = np.random.default_rng([seed, CODES[kind], index])
    if kind == "nonadjacent":
        return nonadjacent_traffic(adj, capacity, rng)
    if kind == "cross_class":
        return cross_class_traffic(adj, capacity, rng)
    if kind == "counting":
        return counting_traffic(adj, cn, capacity, rng)
    raise ValueError(f"unknown matrix kind {kind!r}")


def _lp_job(spec: dict, lp_options: dict) -> dict:
    t0 = time.perf_counter()
    topo, routing, adj, cn = _fabric(*(spec[k] for k in ("n", "d", "c_lo", "c_hi", "count_hi", "seed", "p", "h")))
    tr = _matrix(spec, topo, adj, cn)
    demand = tr.rate * topo.capacity[tr.src]
    t1 = time.perf_counter()
    result, split = oversub.lp_split(topo, routing, tr, **lp_options)
    lp_s = time.perf_counter() - t1
    adjacent = adj[tr.src, tr.dst]
    sha = hashlib.sha1(np.concatenate([tr.src, tr.dst]).astype(np.int64).tobytes() + demand.tobytes()).hexdigest()
    return {**spec, "r": result.r, "r_feasible": result.r_feasible, "status": result.status,
            "r_split": oversub.split_load(topo, routing, tr, split).r, "ecmp_r": oversub.ecmp(topo, routing, tr).r,
            "r_count": cb.counting_r(tr.src, tr.dst, demand, adj, cn, float(adj.sum())),
            "adjacent_pairs": int(adjacent.sum()), "pairs": int(tr.src.size),
            "mean_cn": float(cn[tr.src, tr.dst].mean()), "verify_ok": verify(topo, routing).ok,
            "columns": result.size["columns"], "build_s": t1 - t0, "lp_s": lp_s,
            "peak_rss_mb": result.timing["peak_rss_mb"], "traffic_sha": sha[:12]}


def _cut_job(spec: dict) -> dict:
    topo, routing, _, _ = _fabric(*(spec[k] for k in ("n", "d", "c_lo", "c_hi", "count_hi", "seed", "p", "h")))
    targets = np.asarray(spec["targets"], dtype=np.int64)
    src = np.tile(np.arange(topo.n), targets.size)
    dst = np.repeat(targets, topo.n)
    keep = src != dst
    cuts = np.full(src.size, -1, dtype=np.int64)
    cuts[keep] = min_cut(topo, routing, src[keep], dst[keep])
    return {"p": spec["p"], "seed": spec["seed"], "targets": spec["targets"],
            "cuts": cuts.reshape(targets.size, topo.n)}


def _cut_summary(chunks: list[dict], cand: ns.Candidate) -> dict:
    """Per p: each seed's cut matrix against what each pair carries alone."""
    capacity = cand.capacity()
    out = {}
    for p in sorted({c["p"] for c in chunks}):
        seeds = []
        for seed in sorted({c["seed"] for c in chunks if c["p"] == p}):
            cut = np.full((cand.n, cand.n), -1, dtype=np.int64)  # [target, source]
            for c in chunks:
                if c["p"] == p and c["seed"] == seed:
                    cut[c["targets"]] = np.asarray(c["cuts"])
            t, s = np.nonzero(cut >= 0)
            same = capacity[s] == capacity[t]
            need = np.minimum(capacity[s], capacity[t])
            ratio = need / cut[t, s]
            worst = np.argsort(ratio)[::-1][:5]
            seeds.append({"seed": seed, "pairs": int(t.size), "min_cut": int(cut[t, s].min()),
                          "within_class_below_demand": int(np.sum(same & (cut[t, s] < need))),
                          "cross_class_below_demand": int(np.sum(~same & (cut[t, s] < need))),
                          "worst_within_ratio": float(ratio[same].max()),
                          "worst_cross_ratio": float(ratio[~same].max()) if (~same).any() else None,
                          "histogram": np.bincount(cut[t, s]).tolist(),
                          "worst_pairs": [{"src": int(s[i]), "dst": int(t[i]), "cut": int(cut[t[i], s[i]]),
                                           "need": float(need[i])} for i in worst]})
        out[str(p)] = {"seeds": seeds, "min_cut": min(x["min_cut"] for x in seeds),
                       "within_class_below_demand": sum(x["within_class_below_demand"] for x in seeds),
                       "worst_within_ratio": max(x["worst_within_ratio"] for x in seeds)}
    return out


def _traffic(src, dst, rate, pattern: str) -> Traffic:
    return Traffic(src=ns._frozen(src, np.int32), dst=ns._frozen(dst, np.int32), rate=ns._frozen(rate, np.float64),
                   meta={"pattern": pattern})
