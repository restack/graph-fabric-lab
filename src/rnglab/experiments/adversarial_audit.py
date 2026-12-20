"""P3-U12: adversarial full-rate switch permutations on one recorded P3-U8 design (phase3/notes/u12.md).

Design: the `found` RNG of the all-rail check in `source` (a tier_crossover result.json), checked against
`expect`: n ToRs, d mesh links, c_hi NICs on the first count_hi ToRs and c_lo on the rest, Spraypoint
(p, h, seed = graph seed) on aifabric.regular(n, d, seed), exactly as nonblocking_search._job builds it. The
routing hash of every graph seed must equal the one the source run recorded.

Matrices: per graph seed s and draw k < adversarial.counting, capacity_bound.counting_permutation with
np.random.default_rng([s, COUNTING, k]), built by permutation_audit._matrix: a derangement inside each NIC
class maximising the arc-count floor sum_i f_i(c_i). Every ToR sends its whole NIC capacity to one ToR.

Per matrix:
  r_count       capacity_bound.counting_r; 1:1 under any routing needs r_count <= 1 (necessary only). The
                exact test is the integer sum_i f_i(c_i) against n d.
  LP            oversub's LP (`solve` builds the same model with the same HiGHS options and also returns the
                capacity-row duals), r, r_feasible, HiGHS's r_dual, status.
  r_split       the load of the LP's own per-hop split (`realized_load`, oversub.lp_split then split_load
                without lp_split's dense (n, n_dst, d) spray array): a split a switch can apply.
  certificate   weak duality. For arc lengths l >= 0, every flow on the routing that carries lambda times the
                demand puts at least lambda sum_k d_k dist_l(k) length-units on the arcs, where dist_l(k) is
                the l-shortest allowed path of pair k (any first hop, then t's pointing DAG), and at most
                sum_a cap_a l_a. So r >= sum_k d_k dist_l(k) / sum_a cap_a l_a for every split. l is the LP's
                capacity duals, clipped at 0 (both signs tried) and floored to integers below 2^scale_bits,
                so numerator and denominator are exact integers whatever the LP's convergence.
  adversary     with the same l, the within-class derangement sigma* maximising sum_i c_i dist_l(i,
                sigma*(i)) (assignment), and its certified bound. It is at least the matrix's own bound.
Secondary search (search.rounds > 0), after every counting LP, per graph seed whose counting matrices hold no
proven overload: LP the best response sigma* of the latest LP while it is a new permutation, else the best
response to the mean of every LP's normalized lengths so far (fictitious play, stage `mixture`, whose own bound
is also certified), up to search.rounds LPs, stopping at a repeated permutation or a proven overload. Search
LPs are classified like counting matrices but kept out of the registered verdict.
Class of a matrix (tolerance tol = pass_tolerance, exact rational test for the certificate):
  pass              Optimal, routing verified, max(r_feasible, r_split) <= 1 + tol
  proven_overload   certified r_lb > 1 + tol, whatever the LP status
  fail_unproven     Optimal and verified, max(r_feasible, r_split) > 1 + tol, no certificate above 1 + tol
  unresolved        anything else: a time limit, another status, a failed check, a worker error
  not_run           stopped before it started (early stop)
  inconsistent      pass and proven_overload together, which means a bug: the run's verdict is void
Early stop: a process (LP, certificate, preparation) has budget.process_s of wall time, LP setup included;
HiGHS stops at that minus post_reserve_s so the split and duals of its last iterate survive. After the first
LP that ends at a time limit, no further LP starts. An LP starts only with min_free_gb of MemAvailable; after
memory_wait_s of waiting the remaining LPs do not run. At most `workers` heavy processes run at once.
"""

import base64
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import highspy
import numpy as np
from scipy.optimize import linear_sum_assignment

from rnglab import oversub
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import permutation_audit as pa
from rnglab.experiments import spread
from rnglab.experiments.lp_checkpoint import HOUR, REAP_RESERVE, _fingerprint
from rnglab.topology import arc_index
from rnglab.verify import verify

INF = np.int64(1) << 60
SIGMA_DTYPE = np.uint16  # ToR ids below 2^16
FIELDS = ("n", "d", "c_lo", "c_hi", "count_hi")
TIMEOUT = "Time limit reached"
KILLED = "Time limit reached (process killed)"
UNRESOLVED = ("unresolved", "not_run")


# ----- design and matrices -----

def design(config: dict) -> dict:
    """The source run's all-rail design, checked against `expect`, with each graph seed's routing hash."""
    source = json.loads(Path(config["source"]).read_text())
    want = config["expect"]
    check = next(c for c in source["result"]["checks"] if c["rng"] == "all_rail" and c["endpoints"] ==
                 want["endpoints"] and c["ports"] == want["ports"])
    found = check["found"]
    out = {k: found[k] for k in FIELDS} | {"p": found["routing"]["p"], "h": found["routing"]["h"],
                                            "endpoints": check["endpoints"], "ports": check["ports"],
                                            "placement": "rail", "source_run": source["run"]}
    if any(out[k] != v for k, v in want.items()):
        raise ValueError(f"source design {out} differs from the registered {want}")
    if out["c_hi"] * out["count_hi"] + out["c_lo"] * (out["n"] - out["count_hi"]) != out["endpoints"]:
        raise ValueError("NIC loads do not add up to the endpoints")
    sha = {}
    for r in source["result"]["lps"]:
        if r["p"] == out["p"] and r["h"] == out["h"] and all(r[k] == out[k] for k in FIELDS):
            sha.setdefault(r["seed"], set()).add(r["routing_sha"])
    if any(len(sha.get(s, ())) != 1 for s in config["seeds"]):
        raise ValueError(f"source run lacks one routing hash per graph seed: {sha}")
    out["routing_sha"] = {str(s): sha[s].pop() for s in config["seeds"]}
    return out


def specs(config: dict, des: dict) -> list[dict]:
    """One spec per (draw, graph seed), draw-major: the first wave is draw 0 on every seed."""
    base = {k: des[k] for k in (*FIELDS, "p", "h")}
    return [base | {"kind": "counting", "seed": s, "index": k}
            for k in range(config["adversarial"]["counting"]) for s in config["seeds"]]


def fabric(spec: dict):
    """(topo, routing, adj, cn) of permutation_audit, the P3-U1 job's graph and routing."""
    return pa._fabric(*(spec[k] for k in (*FIELDS, "seed", "p", "h")))


def matrix(spec: dict, topo, adj, cn):
    """The counting draw of the spec, or the packed permutation of a secondary-search spec."""
    if "sigma" in spec:
        sigma = unpack(spec["sigma"], SIGMA_DTYPE)
        check_permutation(np.arange(topo.n), sigma, topo.capacity)
        return pa._traffic(np.arange(topo.n), sigma, np.ones(topo.n), spec["kind"])
    return pa._matrix({"kind": spec["kind"], "seed": spec["seed"], "index": spec["index"]}, topo, adj, cn)


def sigma_of(tr) -> np.ndarray:
    return np.asarray(tr.dst)[np.argsort(tr.src)].astype(np.int64)


def traffic_sha(tr, capacity) -> str:
    demand = tr.rate * capacity[tr.src]
    return hashlib.sha1(np.concatenate([tr.src, tr.dst]).astype(np.int64).tobytes() + demand.tobytes()).hexdigest()[:12]


def routing_sha(routing) -> str:
    return hashlib.sha1(routing.next_hop.tobytes()).hexdigest()[:12]


def check_permutation(src, dst, capacity) -> None:
    """Every ToR sends once and receives once, inside its NIC class, never to itself."""
    n = capacity.size
    if not (np.array_equal(np.sort(src), np.arange(n)) and np.array_equal(np.sort(dst), np.arange(n))):
        raise ValueError("not a permutation of the ToRs")
    if np.any(src == dst) or np.any(capacity[src] != capacity[dst]):
        raise ValueError("a fixed point or a pair across NIC classes")


def integer_demand(tr, capacity) -> np.ndarray:
    demand = tr.rate * capacity[tr.src]
    if not np.array_equal(demand, np.rint(demand)):
        raise ValueError("the certificate needs integer demands")
    return np.rint(demand).astype(np.int64)


# ----- LP with duals and the realized split -----

def solve(topo, routing, traffic, *, solver: str = "ipm", tolerance: float = 1e-7, threads: int = 1,
          time_limit: float = math.inf, allowed_spray: np.ndarray | None = None):
    """Solve the path-set LP. An optional arc mask restricts only the initial spray."""
    oversub._reset_peak_rss()
    t0 = time.perf_counter()
    c = oversub._Commodities(topo, routing, traffic)
    matrix_, row_upper, var_arc, size, point_index = oversub._lp_matrix(topo, c)
    t1 = time.perf_counter()

    model = highspy.HighsLp()
    model.num_col_, model.num_row_ = matrix_.shape[1], matrix_.shape[0]
    model.col_cost_ = np.eye(1, matrix_.shape[1]).ravel()
    model.col_lower_ = np.zeros(matrix_.shape[1])
    bounds = np.full(matrix_.shape[1], highspy.kHighsInf)
    if allowed_spray is not None:
        if not c.spray_arc.size or allowed_spray.shape != topo.nbr.shape or allowed_spray.dtype != np.bool_:
            raise ValueError("expected a Boolean arc mask for spray variables")
        # LP column order is lambda, pointing variables, then spray variables.
        bounds[1 + point_index[0].size:] = np.where(allowed_spray[c.spray_arc], highspy.kHighsInf, 0.)
    model.col_upper_ = bounds
    model.row_lower_ = np.where(row_upper == 0, 0.0, -highspy.kHighsInf)
    model.row_upper_ = row_upper
    model.sense_ = highspy.ObjSense.kMaximize
    model.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    model.a_matrix_.start_ = matrix_.indptr
    model.a_matrix_.index_ = matrix_.indices
    model.a_matrix_.value_ = matrix_.data
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("solver", solver)
    h.setOptionValue("threads", threads)
    h.setOptionValue("time_limit", time_limit)
    for option in ("kkt_tolerance", "ipm_optimality_tolerance", "pdlp_optimality_tolerance"):
        h.setOptionValue(option, tolerance)
    if solver == "ipm":
        h.setOptionValue("run_crossover", "off")
    h.passModel(model)
    del model, matrix_
    h.run()
    t2 = time.perf_counter()

    status = h.modelStatusToString(h.getModelStatus())
    solution = h.getSolution()
    info = h.getInfo()
    x = np.asarray(solution.col_value)
    duals = np.asarray(solution.row_dual)
    lam = float(x[0]) if x.size else 0.0
    arc_load = np.bincount(var_arc, weights=x[1:], minlength=topo.nbr.size) if x.size else np.zeros(topo.nbr.size)
    timing = {"build_s": t1 - t0, "solve_s": t2 - t1, "peak_rss_mb": oversub._peak_rss_mb(),
              "ipm_iterations": int(info.ipm_iteration_count), "simplex_iterations": int(info.simplex_iteration_count),
              "pdlp_iterations": int(info.pdlp_iteration_count)}
    result = oversub.LPResult(r=1 / lam if lam > 0 else math.inf, lam=lam,
                              dual_bound=float(abs(duals @ row_upper)) if duals.size else math.nan,
                              arc_load=arc_load, utilization=arc_load / topo.arc_capacity, status=status, size=size,
                              timing=timing)
    cap0 = size["conservation_rows"] + size["spray_rows"]
    solver_info = {"value_valid": bool(solution.value_valid), "dual_valid": bool(solution.dual_valid),
                   "max_relative_primal_residual": float(info.max_relative_primal_residual_error),
                   "max_relative_dual_residual": float(info.max_relative_dual_residual_error)}
    del h
    return result, x, c, point_index, duals[cap0:] if duals.size else np.zeros(0), solver_info


def realized_load(topo, routing, c, x: np.ndarray, point_index) -> np.ndarray:
    """float64[A]: the arc load at full demand of the LP split (oversub.lp_split, then split_load).

    Shares follow lp_split: a pair's spray over its spray flows, a node's pointing toward t over row t's arc
    flows, the even split where the LP sends nothing. The pairs must be distinct (src, dst), as in a
    permutation, so a pair's spray is its own row of spray columns."""
    if not c.spraying:
        raise ValueError("realized_load expects a spraying routing")
    keys = c.pair_src.astype(np.int64) * routing.destinations.size + c.pair_row
    if np.unique(keys).size != keys.size:
        raise ValueError("repeated (source, destination) pairs")
    r, u, j = point_index
    x = np.maximum(x, 0.0)
    rows, n = c.valid.shape[:2]
    point = c.hop_links / c.links_safe[..., None]
    flow = np.zeros_like(point)
    flow[r, u, j] = x[1 : 1 + r.size]
    total = flow.sum(axis=2)
    has = total > 0
    point[has] = flow[has] / total[has][:, None]
    del flow, total, has

    s_flow = x[1 + r.size :]
    pair_sum = np.bincount(c.spray_pair, weights=s_flow, minlength=c.pair_row.size)
    even = topo.arc_capacity[c.spray_arc] / topo.link_degree[c.pair_src[c.spray_pair]]
    mine = pair_sum[c.spray_pair]
    share = np.where(mine > 0, s_flow / np.where(mine > 0, mine, 1.0), even)
    amount = c.pair_amount[c.spray_pair] * share

    current = np.zeros(rows * n)
    np.add.at(current, c.entry_row * n + c.entry_node, amount)
    through = current.copy()
    flat_valid = c.valid.reshape(rows * n, -1)
    share_of = np.flatnonzero(flat_valid.any(axis=1))
    tail = np.repeat(np.arange(rows * n), flat_valid.sum(axis=1))
    head = (np.arange(rows)[:, None, None] * n + c.next_hop)[c.valid]
    hop_share = point[c.valid]
    del point
    for _ in range(n + 1):
        if not current[share_of].any():
            break
        current = np.bincount(head, weights=current[tail] * hop_share, minlength=rows * n)
        through += current
    else:
        raise ValueError("pointing graph has a cycle")
    through = through.reshape(rows, n)
    pointing = np.bincount(c.nh_arc[c.valid], weights=through[c.valid.nonzero()[:2]] * hop_share,
                           minlength=topo.nbr.size)
    return pointing + np.bincount(c.spray_arc, weights=amount, minlength=topo.nbr.size)


# ----- weak-duality certificate -----

def lengths_from_duals(duals: np.ndarray, sign: int, bits: int) -> np.ndarray | None:
    """int64[A] in [0, 2^bits): sign * duals clipped at 0, scaled to the largest and floored; None if all 0."""
    y = np.maximum(sign * np.asarray(duals, dtype=np.float64), 0.0)
    y[~np.isfinite(y)] = 0.0
    top = y.max(initial=0.0)
    if top <= 0:
        return None
    return np.floor(y / top * ((1 << bits) - 1)).astype(np.int64)


def distances(topo, routing, lengths: np.ndarray) -> np.ndarray:
    """int64[n_dst, n]: the l-shortest pointing path from each node to each row's destination, INF if none."""
    hops = routing.next_hop
    valid = hops >= 0
    rows, n, _ = hops.shape
    tails = np.broadcast_to(np.arange(n)[None, :, None], hops.shape)
    step = np.full(hops.shape, INF, dtype=np.int64)
    step[valid] = np.asarray(lengths, dtype=np.int64)[arc_index(topo, tails[valid], hops[valid])]
    head = np.where(valid, hops, 0)
    dist = np.full((rows, n), INF, dtype=np.int64)
    every = np.arange(rows)
    dist[every, routing.destinations] = 0
    row_ix = every[:, None, None]
    for _ in range(n + 1):
        new = np.minimum(np.minimum(step + dist[row_ix, head], INF).min(axis=2), dist)
        new[every, routing.destinations] = 0
        if np.array_equal(new, dist):
            return dist
        dist = new
    raise ValueError("pointing graph has a cycle")


def first_hop_distances(topo, lengths: np.ndarray, dist: np.ndarray, src, rows) -> np.ndarray:
    """int64[m]: for pairs (src[i], row rows[i]), min over arcs a out of src of l_a + dist[row, head(a)]."""
    src = np.asarray(src, dtype=np.int64)
    deg = topo.degree[src].astype(np.int64)
    pair = np.repeat(np.arange(src.size), deg)
    arc = topo.indptr[src][pair] + np.arange(pair.size) - np.repeat(np.cumsum(deg) - deg, deg)
    value = np.asarray(lengths, dtype=np.int64)[arc] + dist[np.asarray(rows)[pair], topo.nbr[arc]]
    out = np.full(src.size, INF, dtype=np.int64)
    np.minimum.at(out, pair, value)
    return out


def bound(demand: np.ndarray, pair_dist: np.ndarray, topo, lengths: np.ndarray) -> dict:
    """Exact weak-duality bound num / den on r, as Python integers."""
    if np.any(pair_dist >= INF):
        raise ValueError("a pair has no allowed path")
    num = sum(int(a) * int(b) for a, b in zip(demand, pair_dist))
    den = sum(int(a) * int(b) for a, b in zip(topo.arc_capacity, lengths))
    return {"num": num, "den": den, "r_lb": num / den if den else math.inf}


def above(num: int, den: int, tol) -> bool:
    """num / den > 1 + tol in exact arithmetic; tol is read from its decimal string."""
    return den > 0 and Fraction(num, den) > 1 + Fraction(str(tol))


def all_pair_distances(topo, routing, lengths: np.ndarray, dist: np.ndarray) -> np.ndarray:
    """int64[n, n_dst]: the certificate's pair distance from every source to every destination row."""
    lengths = np.asarray(lengths, dtype=np.int64)
    out = np.empty((topo.n, routing.destinations.size), dtype=np.int64)
    for s in range(topo.n):
        a = slice(topo.indptr[s], topo.indptr[s + 1])
        out[s] = (lengths[a][None, :] + dist[:, topo.nbr[a]]).min(axis=1)
    return out


def dual_adversary(capacity: np.ndarray, pair_dist: np.ndarray, dst_index: np.ndarray) -> np.ndarray:
    """int64[n]: the within-class derangement maximising sum_i c_i pair_dist[i, row(sigma(i))]."""
    sigma = np.empty(capacity.size, dtype=np.int64)
    for nodes in cb.classes(capacity):
        weight = capacity[nodes][0] * pair_dist[np.ix_(nodes, dst_index[nodes])].astype(np.float64)
        np.fill_diagonal(weight, -1e15)
        rows, cols = linear_sum_assignment(weight, maximize=True)
        sigma[nodes[rows]] = nodes[cols]
    check_permutation(np.arange(capacity.size), sigma, capacity)
    return sigma


def pack(values: np.ndarray, dtype) -> str:
    return base64.b64encode(zlib.compress(np.ascontiguousarray(values, dtype=dtype).tobytes(), 9)).decode()


def unpack(text: str, dtype) -> np.ndarray:
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype=dtype).astype(np.int64)


# ----- classification -----

def classify(lp: dict | None, cert: dict | None, tol: float) -> str:
    proven = bool(cert) and above(cert["num"], cert["den"], tol)
    if lp is None:
        return "proven_overload" if proven else "not_run"
    ok = lp.get("status") == "Optimal" and lp.get("verify_ok") is True and lp.get("r_split") is not None
    passes = ok and max(lp["r_feasible"], lp["r_split"]) <= 1 + tol
    if passes and proven:
        return "inconsistent"
    if passes:
        return "pass"
    if proven:
        return "proven_overload"
    return "fail_unproven" if ok else "unresolved"


def verdict(classes: list[str]) -> str:
    if "inconsistent" in classes:
        return "inconsistent"
    if "proven_overload" in classes:
        return "proven_fail"
    if "fail_unproven" in classes:
        return "fail"
    if any(c in UNRESOLVED for c in classes):
        return "unresolved"
    return "pass_sample"


# ----- worker stages, each in its own process -----

def _prepare(args: dict) -> dict:
    """Graph, routing, the counting matrices, their counting bounds and the hop-count certificate."""
    t0 = time.perf_counter()
    spec = args["spec"]
    topo, routing, adj, cn = fabric(spec)
    report = verify(topo, routing)
    capacity = topo.capacity
    ones = np.ones(topo.nbr.size, dtype=np.int64)
    hops = distances(topo, routing, ones)
    arc_units = int(adj.sum())
    out = {"seed": spec["seed"], "routing_sha": routing_sha(routing), "verify_ok": report.ok, "arc_units": arc_units,
           "matrices": []}
    for k in range(args["draws"]):
        tr = matrix(spec | {"index": k}, topo, adj, cn)
        check_permutation(tr.src, tr.dst, capacity)
        demand = integer_demand(tr, capacity)
        a, common = adj[tr.src, tr.dst], cn[tr.src, tr.dst]
        floor = int(cb.arc_floor(demand, a, common).sum())
        rows = routing.dst_index[tr.dst]
        uniform = bound(demand, first_hop_distances(topo, ones, hops, tr.src, rows), topo, ones)
        out["matrices"].append({
            "index": k, "traffic_sha": traffic_sha(tr, capacity), "sigma": pack(sigma_of(tr), SIGMA_DTYPE),
            "adjacent_pairs": int(a.sum()),
            "no_common_neighbour_pairs": int(((common == 0) & ~a).sum()), "mean_cn": float(common.mean()),
            "arc_floor": floor, "arc_floor_above_arc_units": floor > arc_units,
            "r_count": cb.counting_r(tr.src, tr.dst, demand, adj, cn, float(arc_units)),
            "hop_bound": uniform})
    hop_pairs = all_pair_distances(topo, routing, ones, hops)
    sigma = dual_adversary(capacity, hop_pairs, routing.dst_index)
    nodes = np.arange(topo.n)
    out["hop_adversary"] = bound(capacity.astype(np.int64), hop_pairs[nodes, routing.dst_index[sigma]], topo, ones)
    off_diagonal = nodes[:, None] != routing.destinations[None, :]
    out["hop_histogram"] = np.bincount(hop_pairs[off_diagonal]).tolist()
    out["wall_s"] = time.perf_counter() - t0
    return out


def _lp(args: dict) -> dict:
    """The LP of one matrix under the process budget, its realized split and ECMP; duals to args['duals']."""
    start = args["started"]
    spec, lp_options, budget = args["spec"], args["lp"], args["budget"]
    t0 = time.perf_counter()
    topo, routing, adj, cn = fabric(spec)
    report = verify(topo, routing)
    tr = matrix(spec, topo, adj, cn)
    sha = traffic_sha(tr, topo.capacity)
    del adj, cn
    t1 = time.perf_counter()
    left = budget["process_s"] - (time.monotonic() - start) - budget["post_reserve_s"]
    limit = max(1.0, min(float(lp_options.get("time_limit", HOUR)), left))
    result, x, c, point_index, duals, solver_info = solve(topo, routing, tr, **(lp_options | {"time_limit": limit}))
    t2 = time.perf_counter()
    r_split = float(realized_load(topo, routing, c, x, point_index).max()) if x.size else None
    del c, x
    ecmp_r = oversub.ecmp(topo, routing, tr).r
    if duals.size:
        tmp = Path(args["duals"] + ".tmp.npy")
        np.save(tmp, duals)
        tmp.replace(args["duals"])
    return {**spec, "status": result.status, "verify_ok": report.ok, "routing_sha": routing_sha(routing),
            "traffic_sha": sha, "r": result.r, "r_feasible": result.r_feasible if result.lam > 0 else None,
            "r_dual": 1 / result.dual_bound if result.dual_bound > 0 else math.inf, "r_split": r_split,
            "ecmp_r": ecmp_r, "time_limit_s": limit, "columns": result.size["columns"], "rows": result.size["rows"],
            "nonzeros": result.size["nonzeros"], "build_s": t1 - t0, "lp_s": t2 - t1,
            "matrix_s": result.timing["build_s"], "solve_s": result.timing["solve_s"],
            "post_s": time.perf_counter() - t2, "peak_rss_mb": result.timing["peak_rss_mb"],
            "pdlp_iterations": result.timing["pdlp_iterations"], **solver_info,
            "duals_saved": bool(duals.size)}


def _certify(args: dict) -> dict:
    """Weak-duality bounds from the saved duals: the matrix itself, then the dual-guided adversary."""
    t0 = time.perf_counter()
    spec = args["spec"]
    topo, routing, adj, cn = fabric(spec)
    tr = matrix(spec, topo, adj, cn)
    del adj, cn
    duals = np.load(args["duals"])
    demand = integer_demand(tr, topo.capacity)
    rows = routing.dst_index[tr.dst]
    best = None
    for sign in (1, -1):
        lengths = lengths_from_duals(duals, sign, args["scale_bits"])
        if lengths is None:
            continue
        dist = distances(topo, routing, lengths)
        b = bound(demand, first_hop_distances(topo, lengths, dist, tr.src, rows), topo, lengths)
        if best is None or Fraction(b["num"], b["den"]) > Fraction(best[1]["num"], best[1]["den"]):
            best = (sign, b, lengths, dist)
    if best is None:
        return {**spec, "certificate": None, "wall_s": time.perf_counter() - t0}
    sign, b, lengths, dist = best
    y = np.maximum(sign * duals, 0.0)
    y[~np.isfinite(y)] = 0.0
    exact = {"sign": sign, "scale_bits": args["scale_bits"], **b,
             "r_lb_unrounded_float": float(demand @ _float_pair_dist(topo, routing, tr, y)
                                           / (topo.arc_capacity @ y)),
             "lengths_nonzero": int((lengths > 0).sum()), "traffic_sha": traffic_sha(tr, topo.capacity)}
    out = {**spec, "certificate": exact}
    if args.get("adversary", True):
        pair_dist = all_pair_distances(topo, routing, lengths, dist)
        sigma = dual_adversary(topo.capacity, pair_dist, routing.dst_index)
        nodes = np.arange(topo.n)
        adv = bound(topo.capacity.astype(np.int64), pair_dist[nodes, routing.dst_index[sigma]], topo, lengths)
        out["adversary"] = {**adv, "sigma": pack(sigma, SIGMA_DTYPE),
                            "pairs_shared_with_matrix": int((sigma == sigma_of(tr)).sum())}
    store = above(b["num"], b["den"], 0) or ("adversary" in out and above(out["adversary"]["num"],
                                                                          out["adversary"]["den"], 0))
    if store:  # a claim above line rate carries its lengths, so it can be checked without the LP
        out["lengths"] = pack(lengths, np.uint32)
    out["wall_s"] = time.perf_counter() - t0
    return out


def _float_pair_dist(topo, routing, tr, y: np.ndarray) -> np.ndarray:
    """Float pair distances under the unrounded lengths, for comparison with the integer certificate."""
    scale = 2.0 ** 40 / max(y.max(), 1e-300)
    lengths = np.rint(y * scale).astype(np.int64)
    dist = distances(topo, routing, lengths)
    return first_hop_distances(topo, lengths, dist, tr.src, routing.dst_index[tr.dst]) / scale


def _mixture(args: dict) -> dict:
    """Fictitious play: the best response to the mean of the normalized dual lengths of every LP so far."""
    t0 = time.perf_counter()
    spec = args["spec"]
    topo, routing, _, _ = fabric(spec)
    mean = np.zeros(topo.nbr.size)
    for path, sign in args["duals"]:
        y = np.maximum(sign * np.load(path), 0.0)
        y[~np.isfinite(y)] = 0.0
        mean += y / (topo.arc_capacity @ y) / len(args["duals"])
    lengths = lengths_from_duals(mean, 1, args["scale_bits"])
    dist = distances(topo, routing, lengths)
    pair_dist = all_pair_distances(topo, routing, lengths, dist)
    sigma = dual_adversary(topo.capacity, pair_dist, routing.dst_index)
    nodes = np.arange(topo.n)
    b = bound(topo.capacity.astype(np.int64), pair_dist[nodes, routing.dst_index[sigma]], topo, lengths)
    out = {**b, "sigma": pack(sigma, SIGMA_DTYPE), "lps": len(args["duals"]), "wall_s": time.perf_counter() - t0}
    if above(b["num"], b["den"], 0):
        out["lengths"] = pack(lengths, np.uint32)
    return out


STAGES = {"prepare": _prepare, "lp": _lp, "certify": _certify, "mixture": _mixture}


def _stage(stage: str, args: dict, limit: float) -> dict:
    """Run one stage in a fresh process with a hard wall limit; a kill or a crash is a status."""
    start = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, "-m", "rnglab.experiments.adversarial_audit", stage],
                              input=json.dumps(args), capture_output=True, text=True, timeout=limit, check=True)
    except subprocess.TimeoutExpired:
        return {"status": KILLED, "wall_s": time.monotonic() - start}
    except subprocess.CalledProcessError as exc:
        return {"status": f"worker exited {exc.returncode}: {exc.stderr[-800:]}", "wall_s": time.monotonic() - start}
    out = json.loads(proc.stdout)
    out["wall_s"] = time.monotonic() - start
    return out


def mem_available_gb() -> float:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 2**20
    return math.inf


# ----- the run -----

def run(config: dict, log, *, run_dir: Path | None = None, resume_from: Path | None = None) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    if run_dir is None:
        raise ValueError("adversarial_audit writes LP checkpoints and needs the run directory")
    des = design(config)
    tol = config["pass_tolerance"]
    budget = config["budget"]
    limit = min(float(budget["process_s"]), HOUR - REAP_RESERVE)
    lp_dir = Path(run_dir) / "lp"
    lp_dir.mkdir(exist_ok=True)
    code = _fingerprint()
    jobs = specs(config, des)
    log.info("design %s; %d matrices, %d workers, tolerance %g, process budget %.0f s", des, len(jobs),
             config["workers"], tol, limit)

    base = {k: des[k] for k in (*FIELDS, "p", "h")} | {"kind": "counting"}
    with ThreadPoolExecutor(config["workers"]) as pool:
        prepared = list(pool.map(lambda s: _stage("prepare", {"spec": base | {"seed": s, "index": 0},
                                                              "draws": config["adversarial"]["counting"]}, limit),
                                 config["seeds"]))
    for seed, prep in zip(config["seeds"], prepared):
        if "matrices" not in prep:
            raise RuntimeError(f"preparation of graph seed {seed} failed: {prep.get('status')}")
        if prep["routing_sha"] != des["routing_sha"][str(seed)] or not prep["verify_ok"]:
            raise RuntimeError(f"graph seed {seed}: routing {prep['routing_sha']} is not the source run's "
                               f"{des['routing_sha'][str(seed)]} or fails verification")
        for m in prep["matrices"]:
            log.info("seed %d draw %d: %s r_count %.5f, arc floor %d of %d, hop bound %.5f, %d adjacent, %d "
                     "without common neighbour", seed, m["index"], m["traffic_sha"], m["r_count"], m["arc_floor"],
                     prep["arc_units"], m["hop_bound"]["r_lb"], m["adjacent_pairs"], m["no_common_neighbour_pairs"])
        log.info("seed %d: hop-count adversary bound %.5f (%.0f s)", seed, prep["hop_adversary"]["r_lb"],
                 prep["wall_s"])

    stop = threading.Event()
    reasons: list[str] = []
    t0 = time.perf_counter()
    bits = config["certificate"]["scale_bits"]

    def solve_one(spec: dict, tag: str) -> dict:
        """LP, then its certificate, in one worker slot, under the early-stop rules."""
        if stop.is_set():
            return {"spec": spec, "lp": None, "cert": None, "duals": None, "not_run": reasons[0]}
        waited = 0.0
        while mem_available_gb() < config["min_free_gb"]:
            if waited >= config["memory_wait_s"]:
                stop.set()
                reasons.append(f"MemAvailable below {config['min_free_gb']} GB for {waited:.0f} s before {tag}")
                return {"spec": spec, "lp": None, "cert": None, "duals": None, "not_run": reasons[-1]}
            time.sleep(60)
            waited += 60
        identity = {"code": code, "spec": spec, "lp": config["lp"], "budget": budget}
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        duals = lp_dir / f"{key}.duals.npy"
        lp = _reuse(resume_from, key, identity, duals)
        if lp is None:
            log.info("start LP %s (MemAvailable %.1f GB)", tag, mem_available_gb())
            lp = _stage("lp", {"spec": spec, "lp": config["lp"], "budget": budget, "duals": str(duals),
                               "started": time.monotonic()}, limit)
            lp = {**spec, **lp}
        (lp_dir / f"{key}.json").write_text(json.dumps({"identity": identity, "record": lp}))
        log.info("[%.0f s] LP %s: %s r_feasible %s r_split %s r_dual %s ECMP %s (solve %s s, wall %.0f s)",
                 time.perf_counter() - t0, tag, lp["status"], _f(lp.get("r_feasible")), _f(lp.get("r_split")),
                 _f(lp.get("r_dual")), _f(lp.get("ecmp_r")), _f(lp.get("solve_s"), 0), lp["wall_s"])
        if lp["status"].startswith(TIMEOUT):
            if not stop.is_set():
                reasons.append(f"LP {tag} reached the time limit ({lp['status']})")
            stop.set()
        cert = None
        if duals.is_file():
            cert = _stage("certify", {"spec": spec, "duals": str(duals), "scale_bits": bits,
                                      "adversary": config.get("dual_adversary", True)}, limit)
            c, adv = cert.get("certificate"), cert.get("adversary")
            log.info("certificate %s: %s; dual adversary %s", tag,
                     f"r >= {c['r_lb']:.5f} ({c['num']}/{c['den']})" if c else cert.get("status", "none"),
                     f"r >= {adv['r_lb']:.5f}, {adv['pairs_shared_with_matrix']} pairs shared" if adv else "none")
        return {"spec": spec, "lp": lp, "cert": cert, "duals": str(duals) if duals.is_file() else None}

    with ThreadPoolExecutor(config["workers"]) as pool:
        done = list(pool.map(lambda s: solve_one(s, f"seed {s['seed']} draw {s['index']}"), jobs))

    def chain(seed: int) -> list[dict]:
        """Secondary search on one graph seed: LP the best response to the latest LP's lengths while it is
        new, else to the mean of every LP's lengths so far (fictitious play), up to search.rounds LPs."""
        mine = [d for d in done if d["spec"]["seed"] == seed]
        if any(classify(d["lp"], (d["cert"] or {}).get("certificate"), tol) == "proven_overload" for d in mine):
            return []
        solved = {m["sigma"] for m in by_seed[seed]["matrices"]}
        certified = [d for d in mine if d["duals"] and (d["cert"] or {}).get("certificate")]
        duals = [(d["duals"], d["cert"]["certificate"]["sign"]) for d in certified]
        responses = [d["cert"]["adversary"] for d in certified if d["cert"].get("adversary")]
        latest = max(responses, key=lambda a: Fraction(a["num"], a["den"]))["sigma"] if responses else None
        rows = []
        for j in range(config["search"]["rounds"]):
            if stop.is_set() or not duals:
                break
            proposal = None
            if latest is not None and latest not in solved:
                candidate, source = latest, "best_response"
            else:
                proposal = _stage("mixture", {"spec": base | {"seed": seed, "index": 0}, "duals": duals,
                                              "scale_bits": bits}, limit)
                if "sigma" not in proposal:
                    rows.append({"seed": seed, "round": j, "source": "mixture", "proposal": proposal})
                    break
                log.info("seed %d search %d: mixture of %d LPs gives r >= %.5f, %s", seed, j, len(duals),
                         proposal["r_lb"], "repeat" if proposal["sigma"] in solved else "new")
                if proposal["sigma"] in solved:
                    rows.append({"seed": seed, "round": j, "source": "mixture", "proposal": proposal, "repeat": True})
                    break
                candidate, source = proposal["sigma"], "mixture"
            spec = base | {"kind": "search", "seed": seed, "index": 100 + j, "sigma": candidate}
            res = solve_one(spec, f"seed {seed} search {j}")
            solved.add(candidate)
            rows.append({"seed": seed, "round": j, "source": source, "proposal": proposal, **res})
            c = (res["cert"] or {}).get("certificate")
            latest = (res["cert"] or {}).get("adversary", {}).get("sigma") if c else None
            if res["duals"] and c:
                duals.append((res["duals"], c["sign"]))
            if classify(res["lp"], c, tol) == "proven_overload":
                break
        return rows

    by_seed = {p["seed"]: p for p in prepared}
    search = []
    if config.get("search", {}).get("rounds"):
        with ThreadPoolExecutor(config["workers"]) as pool:
            search = [row for rows in pool.map(chain, config["seeds"]) for row in rows]
    return summarize(config, des, prepared, done, search, reasons, log)


def _reuse(source: Path | None, key: str, identity: dict, duals: Path) -> dict | None:
    """A finished Optimal, verified LP of an earlier run with the same identity, and its duals."""
    if source is None or not (source / "lp" / f"{key}.json").is_file():
        return None
    saved = json.loads((source / "lp" / f"{key}.json").read_text())
    old = source / "lp" / f"{key}.duals.npy"
    row = saved["record"]
    if saved["identity"] != identity or row.get("status") != "Optimal" or row.get("verify_ok") is not True \
            or not old.is_file():
        return None
    shutil.copyfile(old, duals)
    return {**row, "reused_from": source.name}


def _f(value, digits: int = 5) -> str:
    return "None" if value is None else f"{value:.{digits}f}"


def _row(item: dict, tol: float) -> dict:
    """One matrix's record: class, LP (without the repeated permutation), certificate, adversary."""
    lp, cert = item["lp"], item["cert"] or {}
    certificate = cert.get("certificate")
    return {"class": classify(lp, certificate, tol), "lp": {k: v for k, v in lp.items() if k != "sigma"} if lp else None,
            "certificate": certificate, "adversary": cert.get("adversary"), "lengths": cert.get("lengths"),
            "certify_status": cert.get("status"), "not_run": item.get("not_run"),
            "exceeds_line_rate_proven": bool(certificate) and above(certificate["num"], certificate["den"], 0)}


def summarize(config: dict, des: dict, prepared: list[dict], done: list[dict], search: list[dict],
              reasons: list[str], log) -> dict:
    tol = config["pass_tolerance"]
    prep = {p["seed"]: p for p in prepared}
    rows = []
    for item in done:
        spec = item["spec"]
        before = prep[spec["seed"]]["matrices"][spec["index"]]
        row = {"seed": spec["seed"], "index": spec["index"], "prepared": before, **_row(item, tol)}
        if row["lp"] and row["lp"].get("traffic_sha") and row["lp"]["traffic_sha"] != before["traffic_sha"]:
            raise RuntimeError(f"seed {spec['seed']} draw {spec['index']}: the LP solved another matrix")
        rows.append(row)
        log.info("seed %d draw %d: %s", spec["seed"], spec["index"], row["class"])
    found = []
    for item in search:
        row = {"seed": item["seed"], "round": item["round"], "source": item["source"],
               "sigma": item["spec"]["sigma"] if "spec" in item else None, "proposal": item.get("proposal"),
               "repeat": item.get("repeat", False)}
        if "spec" in item:
            row |= _row(item, tol)
            log.info("seed %d search %d (%s): %s", item["seed"], item["round"], item["source"], row["class"])
        found.append(row)
    classes = [r["class"] for r in rows]

    def stats(group, get) -> dict | None:
        values = [v for r in group if (v := get(r)) is not None]
        return spread(values) | {"count": len(values)} if values else None

    def optimal(key):
        return lambda r: r["lp"][key] if r.get("lp") and r["lp"].get("status") == "Optimal" else None

    summary = {
        "classes": {c: classes.count(c) for c in dict.fromkeys(classes)},
        "r_feasible": stats(rows, optimal("r_feasible")), "r_split": stats(rows, optimal("r_split")),
        "r_lb": stats(rows, lambda r: r["certificate"] and r["certificate"]["r_lb"]),
        "r_count": stats(rows, lambda r: r["prepared"]["r_count"]),
        "hop_bound": stats(rows, lambda r: r["prepared"]["hop_bound"]["r_lb"]),
        "ecmp_r": stats(rows, lambda r: r["lp"] and r["lp"].get("ecmp_r")),
        "solve_s": stats(rows, lambda r: r["lp"] and r["lp"].get("solve_s")),
        "adversary_r_lb": stats(rows, lambda r: r["adversary"] and r["adversary"]["r_lb"]),
    }
    solved = [r for r in found if "class" in r]
    bounds = [b for r in rows + solved for b in (r["certificate"], r["adversary"]) if b] + \
        [r["proposal"] for r in found if r["proposal"] and "num" in r["proposal"]]
    secondary = {
        "search_lps": len(solved), "search_classes": {c: [r["class"] for r in solved].count(c)
                                                      for c in dict.fromkeys(r["class"] for r in solved)},
        "search_r_feasible": stats(solved, optimal("r_feasible")), "search_r_split": stats(solved, optimal("r_split")),
        "search_r_lb": stats(solved, lambda r: r["certificate"] and r["certificate"]["r_lb"]),
        "certified_counterexamples": sum(above(b["num"], b["den"], tol) for b in bounds),
        "above_line_rate": sum(above(b["num"], b["den"], 0) for b in bounds),
        "max_certified_r_lb": max((Fraction(b["num"], b["den"]) for b in bounds if b["den"]), default=None),
    }
    if secondary["max_certified_r_lb"] is not None:
        top = secondary["max_certified_r_lb"]
        secondary["max_certified_r_lb"] = {"num": top.numerator, "den": top.denominator, "value": float(top)}
    out = {"design": des, "prepared": [{k: v for k, v in p.items() if k != "matrices"} for p in prepared],
           "matrices": rows, "search": found, "early_stop": reasons,
           "summary": summary, "verdict": verdict(classes), "secondary": secondary,
           "counterexample_proven": "proven_overload" in classes or secondary["certified_counterexamples"] > 0}
    log.info("verdict %s over %d matrices %s; secondary %s; early stop: %s", out["verdict"], len(rows),
             summary["classes"], secondary, reasons or "none")
    return out


if __name__ == "__main__":
    # "started" is the parent's time.monotonic() at launch: CLOCK_MONOTONIC is shared by every process.
    print(json.dumps(STAGES[sys.argv[1]](json.load(sys.stdin)),
                     default=lambda v: v.item() if isinstance(v, np.generic) else v))
