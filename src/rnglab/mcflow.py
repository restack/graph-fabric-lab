"""Unrestricted splittable multicommodity flow: the smallest peak directional load r* (P3-U18).

A network is a directed graph, arc a from tail[a] to head[a] with capacity cap[a] > 0. Commodity k sends
demand[k] > 0 from src[k] to dst[k] on any paths, split any way. r* is the smallest r at which every
demand fits with each arc load at most r * cap[a]; 1 / r* is the maximum concurrent flow. solve() builds
the sparse arc-flow LP

    min r  s.t.  out_k(v) - in_k(v) = demand[k] if v = src[k] else 0   (every k and every v != dst[k])
                 sum_k f_k(a) <= r * cap[a]                            (every arc a)
                 f >= 0

with no path restriction: every arc may carry every commodity and every node may forward. The row at
dst[k] is implied by the others and left out.

The solver answer is not trusted. Three certificates bound r* in exact rational arithmetic:
- primal(): paths with positive rational weights per commodity. Scaling commodity k's weights to sum
  to demand[k] gives a flow that conserves exactly, so its largest load over capacity is r_up >= r*.
- dual(): any lengths l >= 0 on the arcs give r* >= sum_k demand[k] dist_l(src[k], dst[k]) /
  sum_a cap[a] l[a] (weak duality; carrying the demand at load r costs at most r sum_a cap[a] l[a]).
- cut(): r* >= what one node sends over its out-capacity, and what it receives over its in-capacity.
certify() turns a solver answer into such paths and lengths, stored as text: an exact rational flow
when the solution rounds to one that conserves exactly, otherwise float paths that primal() rescales
exactly. solve(fixed_r=1) looks for a sparse vertex at r = 1 when the bounds straddle it.
"""

import heapq
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from fractions import Fraction

import highspy
import numpy as np
import scipy.sparse

from rnglab import oversub


@dataclass(frozen=True, eq=False)
class Network:
    n: int
    tail: np.ndarray  # int64[A]
    head: np.ndarray  # int64[A]
    cap: np.ndarray  # int64[A], > 0
    src: np.ndarray  # int64[K]
    dst: np.ndarray  # int64[K], != src
    demand: np.ndarray  # int64[K], > 0

    def __post_init__(self):
        for name in ("tail", "head", "cap", "src", "dst", "demand"):
            value = np.asarray(getattr(self, name))
            if value.ndim != 1 or not np.issubdtype(value.dtype, np.integer):
                raise ValueError(f"{name} must be a 1-d integer array")
        if self.tail.size != self.head.size or self.tail.size != self.cap.size:
            raise ValueError("tail, head and cap differ in length")
        if self.src.size != self.dst.size or self.src.size != self.demand.size:
            raise ValueError("src, dst and demand differ in length")
        nodes = np.concatenate([self.tail, self.head, self.src, self.dst])
        if nodes.size and (nodes.min() < 0 or nodes.max() >= self.n):
            raise ValueError("node outside 0..n-1")
        if np.any(self.tail == self.head) or np.any(self.src == self.dst):
            raise ValueError("self-loop arc or commodity")
        if np.any(self.cap <= 0) or np.any(self.demand <= 0):
            raise ValueError("capacity and demand must be positive")
        if np.unique(self.tail * self.n + self.head).size != self.tail.size:
            raise ValueError("repeated arc; merge parallel links into its capacity")

    @property
    def arcs(self) -> dict[tuple[int, int], int]:
        return {(int(u), int(v)): int(c) for u, v, c in zip(self.tail, self.head, self.cap)}


def from_topology(topo, src, dst, demand) -> Network:
    """Every directed arc of an rnglab Topology at its parallel-link capacity."""
    return Network(n=topo.n, tail=topo.arc_src.astype(np.int64), head=topo.nbr.astype(np.int64),
                   cap=topo.arc_capacity.astype(np.int64), src=np.asarray(src, dtype=np.int64),
                   dst=np.asarray(dst, dtype=np.int64), demand=np.asarray(demand, dtype=np.int64))


@dataclass(frozen=True, eq=False)
class Solution:
    status: str  # HiGHS model status
    r: float  # objective at the returned point
    dual_objective: float  # HiGHS's dual objective, a lower bound only up to solver tolerance
    flow: np.ndarray  # float64[K, A], clipped at 0
    lengths: np.ndarray  # float64[A], minus the capacity-row duals, clipped at 0
    size: dict
    stats: dict  # build_s, solve_s, peak_rss_mb, iterations


def lp_matrix(net: Network) -> tuple[scipy.sparse.csc_array, np.ndarray, np.ndarray]:
    """(matrix, row lower, row upper). Column 0 is r, column 1 + k A + a is f_k(a)."""
    n, k_count, a_count = net.n, net.src.size, net.tail.size
    k = np.repeat(np.arange(k_count), a_count)
    a = np.tile(np.arange(a_count), k_count)
    col = 1 + k * a_count + a
    tail, head = net.tail[a], net.head[a]
    keep = np.ones((k_count, n), dtype=bool)
    keep[np.arange(k_count), net.dst] = False
    cons = np.cumsum(keep.ravel()) - 1  # dense (k, v) -> conservation row, valid where keep
    n_cons = int(keep.sum())
    out_ok, in_ok = keep[k, tail], keep[k, head]
    rows = np.concatenate([cons[k * n + tail][out_ok], cons[k * n + head][in_ok], n_cons + a,
                           n_cons + np.arange(a_count)])
    cols = np.concatenate([col[out_ok], col[in_ok], col, np.zeros(a_count, dtype=np.int64)])
    vals = np.concatenate([np.ones(out_ok.sum()), -np.ones(in_ok.sum()), np.ones(col.size),
                           -net.cap.astype(np.float64)])
    shape = (n_cons + a_count, 1 + k_count * a_count)
    matrix = scipy.sparse.csc_array((vals, (rows, cols)), shape=shape)
    rhs = np.zeros((k_count, n))
    rhs[np.arange(k_count), net.src] = net.demand
    lower = np.concatenate([rhs.ravel()[keep.ravel()], np.full(a_count, -highspy.kHighsInf)])
    upper = np.concatenate([rhs.ravel()[keep.ravel()], np.zeros(a_count)])
    return matrix, lower, upper


def solve(net: Network, *, solver: str = "ipm", crossover: bool = True, tolerance: float = 1e-9,
          threads: int = 1, time_limit: float = 3600.0, fixed_r: float | None = None) -> Solution:
    """min r, or with fixed_r the least total arc flow at r = fixed_r (a sparse feasible point whose
    duals are not lengths for this problem)."""
    oversub._reset_peak_rss()
    t0 = time.perf_counter()
    matrix, lower, upper = lp_matrix(net)
    matrix.sort_indices()
    model = highspy.HighsLp()
    model.num_row_, model.num_col_ = matrix.shape
    cost = np.eye(1, matrix.shape[1]).ravel()
    col_lower = np.zeros(matrix.shape[1])
    col_upper = np.full(matrix.shape[1], highspy.kHighsInf)
    if fixed_r is not None:
        cost = 1.0 - cost
        col_lower[0] = col_upper[0] = fixed_r
    model.col_cost_, model.col_lower_, model.col_upper_ = cost, col_lower, col_upper
    model.row_lower_, model.row_upper_ = lower, upper
    model.sense_ = highspy.ObjSense.kMinimize
    model.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    model.a_matrix_.start_ = matrix.indptr
    model.a_matrix_.index_ = matrix.indices
    model.a_matrix_.value_ = matrix.data
    h = highspy.Highs()
    for option, value in (("output_flag", False), ("solver", solver), ("threads", threads),
                          ("time_limit", float(time_limit)), ("run_crossover", "on" if crossover else "off"),
                          ("primal_feasibility_tolerance", tolerance), ("dual_feasibility_tolerance", tolerance),
                          ("ipm_optimality_tolerance", tolerance)):
        h.setOptionValue(option, value)
    h.passModel(model)
    t1 = time.perf_counter()
    h.run()
    t2 = time.perf_counter()
    solution, info = h.getSolution(), h.getInfo()
    x = np.asarray(solution.col_value)
    y = np.asarray(solution.row_dual)
    k_count, a_count = net.src.size, net.tail.size
    valid = x.size == matrix.shape[1] and y.size == matrix.shape[0]
    flow = np.maximum(x[1:].reshape(k_count, a_count), 0.0) if valid else np.zeros((k_count, a_count))
    lengths = np.maximum(-y[-a_count:], 0.0) if valid else np.zeros(a_count)
    stats = {"build_s": t1 - t0, "solve_s": t2 - t1, "peak_rss_mb": oversub._peak_rss_mb(),
             "ipm_iterations": int(info.ipm_iteration_count),
             "crossover_iterations": int(info.crossover_iteration_count),
             "simplex_iterations": int(info.simplex_iteration_count),
             "primal_infeasibility": float(info.max_primal_infeasibility),
             "dual_infeasibility": float(info.max_dual_infeasibility)}
    size = {"columns": int(matrix.shape[1]), "rows": int(matrix.shape[0]), "nonzeros": int(matrix.nnz),
            "commodities": int(k_count), "arcs": int(a_count)}
    # Every row bound is 0 except the equality rows' demands, so the dual objective is y . lower there.
    finite = np.isfinite(lower)
    dual_objective = float(y[finite] @ lower[finite]) if valid else float("nan")
    return Solution(status=h.modelStatusToString(h.getModelStatus()), r=float(x[0]) if valid else float("nan"),
                    dual_objective=dual_objective, flow=flow, lengths=lengths,
                    size=size, stats=stats)


# Certificates. Stored as text: a commodity's paths are "w@u.v.x;w@u.y.x" and lengths "u>v:q;u>w:q",
# with w and q exact decimals or fractions. Parsing them gives Fractions, so every check is exact.

def encode_paths(paths) -> str:
    return ";".join(f"{w}@{'.'.join(map(str, path))}" for path, w in paths)


def decode_paths(text: str) -> list[tuple[tuple[int, ...], Fraction]]:
    out = []
    for item in filter(None, text.split(";")):
        w, path = item.split("@")
        out.append((tuple(int(v) for v in path.split(".")), Fraction(w)))
    return out


def decode_lengths(text: str) -> dict[tuple[int, int], Fraction]:
    out = {}
    for item in filter(None, text.split(";")):
        arc, q = item.split(":")
        u, v = (int(x) for x in arc.split(">"))
        if (u, v) in out:
            raise ValueError(f"length {arc} given twice")
        out[(u, v)] = Fraction(q)
    return out


def _paths(remaining: dict, src: int, dst: int, zero) -> list[tuple[tuple[int, ...], object]]:
    """Peel shortest src-dst paths off a flow {(u, v): amount}, each at its bottleneck, until dst is
    unreachable over arcs above `zero`. What is left carries no src-dst flow (cycles or rounding)."""
    out = []
    while True:
        succ = defaultdict(list)
        for (u, v), amount in remaining.items():
            if amount > zero:
                succ[u].append(v)
        parent = {src: None}
        queue = deque([src])
        while queue and dst not in parent:
            u = queue.popleft()
            for v in sorted(succ[u]):
                if v not in parent:
                    parent[v] = u
                    queue.append(v)
        if dst not in parent:
            return out
        path = [dst]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])
        path.reverse()
        hops = list(zip(path, path[1:]))
        weight = min(remaining[hop] for hop in hops)
        for hop in hops:
            remaining[hop] -= weight
        out.append((tuple(path), weight))


def _conserves(flow: dict, src: int, dst: int, demand) -> bool:
    balance = defaultdict(Fraction)
    for (u, v), amount in flow.items():
        balance[u] += amount
        balance[v] -= amount
    want = {src: Fraction(demand), dst: -Fraction(demand)}
    return all(balance[v] == want.get(v, 0) for v in set(balance) | set(want))


def certify(net: Network, sol: Solution, *, denominator: int = 10_000, digits: int = 10) -> dict:
    """Encoded paths per commodity and arc lengths from a solver answer. A commodity whose support
    flows round (limit_denominator) to an exactly conserving flow is decomposed exactly; the others
    are decomposed in floats and keep `digits` significant digits per weight."""
    tail, head = net.tail.tolist(), net.head.tolist()
    commodities, exact = [], 0
    for k, (s, t, d) in enumerate(zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist())):
        support = np.flatnonzero(sol.flow[k] > 0)
        rounded = {(tail[a], head[a]): Fraction(float(sol.flow[k, a])).limit_denominator(denominator)
                   for a in support}
        rounded = {arc: q for arc, q in rounded.items() if q > 0}
        if rounded and _conserves(rounded, s, t, d):
            paths = [(p, str(w)) for p, w in _paths(dict(rounded), s, t, Fraction(0))]
            exact += 1
        else:
            floats = {(tail[a], head[a]): float(sol.flow[k, a]) for a in support}
            paths = [(p, format(w, f".{digits}g")) for p, w in _paths(floats, s, t, 1e-12 * d)]
        commodities.append(encode_paths(paths))
    top = float(sol.lengths.max(initial=0.0))
    kept = np.flatnonzero(sol.lengths > 1e-12 * top) if top > 0 else []
    lengths = ";".join(f"{tail[a]}>{head[a]}:{format(float(sol.lengths[a]), f'.{digits}g')}" for a in kept)
    return {"paths": commodities, "lengths": lengths, "exact_commodities": exact}


def primal(net: Network, paths: list[str]) -> dict:
    """Exact check of encoded path weights: every path follows arcs from src[k] to dst[k] with a positive
    weight; scaled to the demand, the per-arc flows conserve exactly. Returns r_up = max load / cap."""
    if len(paths) != net.src.size:
        raise ValueError("one path list per commodity")
    arcs = net.arcs
    load = defaultdict(Fraction)
    scaled = count = 0
    for s, t, d, text in zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist(), paths):
        routes = decode_paths(text)
        if not routes:
            raise ValueError(f"commodity {s}->{t} has no path")
        if min(w for _, w in routes) <= 0:
            raise ValueError("non-positive path weight")
        scale = Fraction(d) / sum(w for _, w in routes)
        scaled += scale != 1
        count += len(routes)
        flow = defaultdict(Fraction)
        for path, w in routes:
            if len(path) < 2 or path[0] != s or path[-1] != t:
                raise ValueError(f"path {path} does not join {s} to {t}")
            for hop in zip(path, path[1:]):
                if hop not in arcs:
                    raise ValueError(f"path {path} uses missing arc {hop}")
                flow[hop] += w * scale
        if not _conserves(flow, s, t, d):
            raise ValueError(f"commodity {s}->{t} does not conserve")
        for hop, amount in flow.items():
            load[hop] += amount
    worst = max(load, key=lambda hop: load[hop] / arcs[hop])
    return {"r_up": load[worst] / arcs[worst], "arc": list(worst), "scaled_commodities": scaled,
            "paths": count, "loaded_arcs": len(load)}


def distances(n: int, arcs, lengths: dict, source: int) -> list:
    """Exact Dijkstra from source over arcs with lengths (0 where absent); None where unreachable."""
    succ = defaultdict(list)
    for (u, v) in arcs:
        succ[u].append((v, lengths.get((u, v), Fraction(0))))
    dist = [None] * n
    dist[source] = Fraction(0)
    heap = [(Fraction(0), source)]
    done = set()
    while heap:
        du, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        for v, w in succ[u]:
            if dist[v] is None or du + w < dist[v]:
                dist[v] = du + w
                heapq.heappush(heap, (dist[v], v))
    return dist


def dual(net: Network, lengths: str) -> Fraction:
    """Weak-duality lower bound sum_k d_k dist(s_k, t_k) / sum_a cap_a l_a from encoded lengths."""
    arcs = net.arcs
    parsed = decode_lengths(lengths)
    for arc, q in parsed.items():
        if arc not in arcs or q < 0:
            raise ValueError(f"length {arc}={q} on a missing arc or negative")
    volume = sum(arcs[arc] * q for arc, q in parsed.items())
    if volume <= 0:
        return Fraction(0)
    total = Fraction(0)
    by_source = defaultdict(list)
    for s, t, d in zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist()):
        by_source[s].append((t, d))
    for s, targets in by_source.items():
        dist = distances(net.n, arcs, parsed, s)
        for t, d in targets:
            if dist[t] is None:
                raise ValueError(f"{t} unreachable from {s}")
            total += d * dist[t]
    return total / volume


def cut(net: Network) -> Fraction:
    """max over nodes of sent / out-capacity and received / in-capacity."""
    out_cap, in_cap = defaultdict(int), defaultdict(int)
    for u, v, c in zip(net.tail.tolist(), net.head.tolist(), net.cap.tolist()):
        out_cap[u] += c
        in_cap[v] += c
    sent, received = defaultdict(int), defaultdict(int)
    for s, t, d in zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist()):
        sent[s] += d
        received[t] += d
    if any(not out_cap[v] for v in sent) or any(not in_cap[v] for v in received):
        raise ValueError("a node with demand has no arc")
    return max([Fraction(x, out_cap[v]) for v, x in sent.items()]
               + [Fraction(x, in_cap[v]) for v, x in received.items()])
