"""Oversubscription ratio r of one traffic matrix over a Routing (paper section 9.1, appendix G).

r = 1 / lambda, with lambda the largest multiplier such that lambda * demand fits in
the arc capacities (one unit per link, `Topology.arc_capacity` per arc): the maximum
concurrent flow. Two ways to split each pair's traffic over the routing's paths
(phase0/paper-unknowns.md 2.3):

lp(): interpretation B. The split is free; HiGHS maximises lambda. Per destination t the
  flow runs on t's next-hop DAG, pruned to the nodes reachable from where traffic enters
  it. A source s whose routing sprays (first_hop "all_neighbors") gets one spray variable
  per arc (s, v) and pair (s, t), so spraying happens at the source only; traffic that
  later passes through s follows next_hop[t, s]. With first_hop "next_hop" the source
  injects into t's DAG at s itself. Rows: flow conservation per (t, node), one spray sum
  per pair (spraying only), and one capacity row per arc.

ecmp(): interpretation C, not an LP. Every split is even over links: a source sprays
  1/link_degree(s) of its demand on every link (or injects at s for "next_hop"), and each
  node splits what it forwards over the links to its next hops, so a next hop behind c
  parallel links gets c shares. r = the largest arc utilization (load / capacity) at full
  demand, never below the LP r. On a simple graph every split is even over arcs.

Both accept any Routing (Spraypoint, shortest-path ECMP, fat-tree up-down).

A Split is a per-hop split a switch can apply: shares per (source, destination) over the source's
arcs for the spray, and per (destination, node) over the node's next hops. even_split() is ECMP's,
lp_split() the LP optimum's (each destination's flow is one single-sink flow on its DAG, so splitting
every node's through-traffic in proportion to the LP's arc flows reproduces those arc flows), and
split_load() carries a traffic matrix through any Split, the fluid load a weighted switch realizes.
"""

import resource
import time
from dataclasses import dataclass
from pathlib import Path

import highspy
import numpy as np
import scipy.sparse

from rnglab.routing import Routing
from rnglab.topology import Topology, arc_index
from rnglab.traffic import Traffic, demand


@dataclass(frozen=True, eq=False)
class LPResult:
    r: float  # 1 / lam
    lam: float  # largest multiplier on the demand
    dual_bound: float  # HiGHS dual objective: lam is at most this, up to solver tolerance
    arc_load: np.ndarray  # float64[A], the optimal flow at lam
    utilization: np.ndarray  # float64[A], arc_load / arc capacity, at most 1 up to solver tolerance
    status: str  # HiGHS model status
    size: dict  # columns, rows, nonzeros and their parts
    timing: dict  # build_s, solve_s, peak_rss_mb, solver iterations

    @property
    def r_feasible(self) -> float:
        """r of the returned flow scaled down until no arc exceeds its capacity: achievable even
        when the solver stopped at a loose feasibility tolerance."""
        return self.r * max(1.0, float(self.utilization.max(initial=0.0)))


@dataclass(frozen=True, eq=False)
class Split:
    """Shares per hop. A pair's spray share on an arc covers its parallel links; so does a next hop's."""

    spray: np.ndarray  # float64[n, n_dst, max degree]: pair (s, row t) on s's j-th arc (indptr order); empty
    # (shape (0, 0, 0)) when the routing does not spray
    point: np.ndarray  # float64[n_dst, n, k]: row t's traffic at u on next_hop[t, u, j]; 0 on -1 padding
    meta: dict  # source: even, lp; for lp the traffic, r and which rows the LP set


@dataclass(frozen=True, eq=False)
class EcmpLoad:
    arc_load: np.ndarray  # float64[A] at full demand; spray_load included
    utilization: np.ndarray  # float64[A], arc_load / arc capacity
    spray_load: np.ndarray  # float64[A], what each source puts on its own arcs
    through: np.ndarray  # float64[n_dst, n], traffic for row t entering node u by pointing or injection

    @property
    def r(self) -> float:
        return float(self.utilization.max())


def lp(topo: Topology, routing: Routing, traffic: Traffic, *, solver: str = "ipm", tolerance: float = 1e-7,
       threads: int = 1, time_limit: float = float("inf")) -> LPResult:
    """tolerance sets HiGHS's KKT (feasibility and optimality) tolerances. Interior point
    (IPX) is fastest up to about 20K columns; above that its basis factorizations dominate
    and PDLP at tolerance 1e-5 is faster (phase1/notes/u4.md)."""
    return _solve(topo, routing, traffic, solver=solver, tolerance=tolerance, threads=threads,
                  time_limit=time_limit)[0]


def lp_split(topo: Topology, routing: Routing, traffic: Traffic, **options) -> tuple[LPResult, Split]:
    """lp() and the split of its optimal flow. A pair's spray shares are its spray flows over their
    sum; a node's point shares toward t are row t's arc flows out of it over their sum. Pairs and
    nodes the LP sends nothing through keep the even split. split_load(traffic, split) then gives the
    LP's arc flows at full demand (arc_load / lam), up to the solver's tolerance."""
    result, x, c, (r, u, j) = _solve(topo, routing, traffic, **options)
    x = np.maximum(x, 0.0)
    even = even_split(topo, routing)
    flow = np.zeros_like(even.point)
    flow[r, u, j] = x[1 : 1 + r.size]
    total = flow.sum(axis=2, keepdims=True)
    routed = total[..., 0] > 0
    point = np.where(total > 0, flow / np.where(total > 0, total, 1.0), even.point)
    spray = even.spray.copy()
    pairs = 0
    if c.spraying:
        s_flow = np.zeros((c.pair_row.size, even.spray.shape[2]))
        pair_src = c.pair_src[c.spray_pair]
        np.add.at(s_flow, (c.spray_pair, c.spray_arc - topo.indptr[pair_src]), x[1 + r.size :])
        by_key = np.zeros_like(spray)
        np.add.at(by_key, (c.pair_src, c.pair_row), s_flow)
        sums = by_key.sum(axis=2, keepdims=True)
        spray = np.where(sums > 0, by_key / np.where(sums > 0, sums, 1.0), spray)
        pairs = int((sums > 0).sum())
    meta = {"source": "lp", "traffic": dict(traffic.meta), "r": result.r, "status": result.status,
            "point_rows": int(routed.sum()), "spray_pairs": pairs}
    return result, Split(spray=spray, point=point, meta=meta)


def even_split(topo: Topology, routing: Routing) -> Split:
    """ECMP's split: a source sprays per link over all its links, a node per link over its next hops."""
    tails = np.broadcast_to(np.arange(topo.n)[None, :, None], routing.next_hop.shape)
    links = _hop_links(topo, tails, routing.next_hop)
    point = links / np.maximum(links.sum(axis=2, keepdims=True), 1.0)
    if routing.first_hop != "all_neighbors":
        return Split(spray=np.zeros((0, 0, 0)), point=point, meta={"source": "even"})
    width = int(topo.degree.max())
    slot = np.arange(width)
    arcs = topo.indptr[:-1, None] + slot
    per_arc = np.where(slot < topo.degree[:, None], topo.arc_capacity[np.minimum(arcs, topo.nbr.size - 1)], 0)
    share = per_arc / topo.link_degree[:, None].clip(min=1)
    spray = np.broadcast_to(share[:, None, :], (topo.n, routing.destinations.size, width)).copy()
    return Split(spray=spray, point=point, meta={"source": "even"})


def split_load(topo: Topology, routing: Routing, traffic: Traffic, split: Split) -> EcmpLoad:
    """oversub.ecmp with the shares of `split`: the fluid load of a switch that splits by them."""
    c = _Commodities(topo, routing, traffic)
    rows, n = c.valid.shape[:2]
    if c.spraying:
        j = c.spray_arc - topo.indptr[c.pair_src[c.spray_pair]]
        amount = c.pair_amount[c.spray_pair] * split.spray[c.pair_src[c.spray_pair], c.pair_row[c.spray_pair], j]
        entry_row, entry_node = c.entry_row, c.entry_node
    else:
        amount, entry_row, entry_node = c.entry_amount, c.entry_row, c.entry_node
    current = np.zeros(rows * n)
    np.add.at(current, entry_row * n + entry_node, amount)
    through = current.copy()
    share_of = np.flatnonzero(c.valid.reshape(rows * n, -1).any(axis=1))
    tail = np.repeat(np.arange(rows * n), c.valid.reshape(rows * n, -1).sum(axis=1))
    head = (np.arange(rows)[:, None, None] * n + c.next_hop)[c.valid]
    share = split.point[c.valid]
    for _ in range(n + 1):
        if not current[share_of].any():
            break
        current = np.bincount(head, weights=current[tail] * share, minlength=rows * n)
        through += current
    else:
        raise ValueError("pointing graph has a cycle")
    through = through.reshape(rows, n)
    pointing = np.bincount(c.nh_arc[c.valid], weights=through[c.valid.nonzero()[:2]] * share, minlength=topo.nbr.size)
    spray = np.bincount(c.spray_arc, weights=amount, minlength=topo.nbr.size) if c.spraying else np.zeros(topo.nbr.size)
    load = pointing + spray
    return EcmpLoad(arc_load=load, utilization=load / topo.arc_capacity, spray_load=spray, through=through)


def _solve(topo: Topology, routing: Routing, traffic: Traffic, *, solver: str = "ipm", tolerance: float = 1e-7,
           threads: int = 1, time_limit: float = float("inf")):
    """(LPResult, column values, commodities, (row, node, slot) of each pointing column)."""
    _reset_peak_rss()
    t0 = time.perf_counter()
    c = _Commodities(topo, routing, traffic)
    matrix, row_upper, var_arc, size, point_index = _lp_matrix(topo, c)
    t1 = time.perf_counter()

    model = highspy.HighsLp()
    model.num_col_, model.num_row_ = matrix.shape[1], matrix.shape[0]
    model.col_cost_ = np.eye(1, matrix.shape[1]).ravel()
    model.col_lower_ = np.zeros(matrix.shape[1])
    model.col_upper_ = np.full(matrix.shape[1], highspy.kHighsInf)
    model.row_lower_ = np.where(row_upper == 0, 0.0, -highspy.kHighsInf)
    model.row_upper_ = row_upper
    model.sense_ = highspy.ObjSense.kMaximize
    model.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    model.a_matrix_.start_ = matrix.indptr
    model.a_matrix_.index_ = matrix.indices
    model.a_matrix_.value_ = matrix.data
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
    h.run()
    t2 = time.perf_counter()

    status = h.modelStatusToString(h.getModelStatus())
    solution = h.getSolution()
    x = np.asarray(solution.col_value)
    lam = float(x[0]) if x.size else 0.0
    arc_load = np.bincount(var_arc, weights=x[1:], minlength=topo.nbr.size)
    utilization = arc_load / topo.arc_capacity
    duals = np.asarray(solution.row_dual)
    info = h.getInfo()
    timing = {
        "build_s": t1 - t0,
        "solve_s": t2 - t1,
        "peak_rss_mb": _peak_rss_mb(),
        "ipm_iterations": int(info.ipm_iteration_count),
        "simplex_iterations": int(info.simplex_iteration_count),
    }
    result = LPResult(r=1 / lam if lam > 0 else float("inf"), lam=lam,
                      dual_bound=float(abs(duals @ row_upper)) if duals.size else float("nan"),
                      arc_load=arc_load, utilization=utilization, status=status, size=size, timing=timing)
    return result, x, c, point_index


def ecmp(topo: Topology, routing: Routing, traffic: Traffic) -> EcmpLoad:
    c = _Commodities(topo, routing, traffic)
    rows, n = c.valid.shape[:2]
    current = np.zeros(rows * n)
    np.add.at(current, c.entry_row * n + c.entry_node, c.entry_amount)
    through = current.copy()
    share_of = np.flatnonzero(c.valid.reshape(rows * n, -1).any(axis=1))
    tail = np.repeat(np.arange(rows * n), c.valid.reshape(rows * n, -1).sum(axis=1))
    head = (np.arange(rows)[:, None, None] * n + c.next_hop)[c.valid]
    links = c.hop_links[c.valid]
    for _ in range(n + 1):
        if not current[share_of].any():
            break
        current = np.bincount(head, weights=(current / c.links_safe.ravel())[tail] * links, minlength=rows * n)
        through += current
    else:
        raise ValueError("pointing graph has a cycle")
    through = through.reshape(rows, n)
    pointing = np.bincount(c.nh_arc[c.valid], weights=(through / c.links_safe)[c.valid.nonzero()[:2]] * links,
                           minlength=topo.nbr.size)
    spray = np.bincount(c.spray_arc, weights=c.spray_amount, minlength=topo.nbr.size)
    load = pointing + spray
    return EcmpLoad(arc_load=load, utilization=load / topo.arc_capacity, spray_load=spray, through=through)


def routable(topo: Topology, routing: Routing, traffic: Traffic) -> np.ndarray:
    """bool[m]: pairs whose every routing path ends at the destination.

    A pair fails when its destination has no routing row (not an endpoint, or a failed node),
    when its source has no link, or when a first hop or a later next hop reaches a node with no
    next hop, which is how a routing rebuilt after a failure leaves nodes that cannot reach t
    (rnglab.failures). lp() and ecmp() accept routable traffic only; drop the rest and count
    its demand as lost.
    """
    rows = routing.dst_index[traffic.dst]
    ok = (rows >= 0) & (topo.link_degree[traffic.src] > 0)
    used, pos = np.unique(rows[ok], return_inverse=True)
    good = _delivers(routing, used)
    src = traffic.src[ok]
    if routing.first_hop == "all_neighbors":
        deg = topo.degree[src]
        pair = np.repeat(np.arange(src.size), deg)
        arc = topo.indptr[src][pair] + np.arange(pair.size) - np.repeat(np.cumsum(deg) - deg, deg)
        bad = np.bincount(pair, weights=~good[pos[pair], topo.nbr[arc]], minlength=src.size)
        ok[ok] = bad == 0
    else:
        ok[ok] = good[pos, src]
    return ok


def _delivers(routing: Routing, rows: np.ndarray) -> np.ndarray:
    """bool[len(rows), n]: nodes from which every pointing path reaches the row's destination."""
    hops = routing.next_hop[rows]
    count, n = rows.size, hops.shape[1]
    valid = hops >= 0
    targets = np.where(valid, hops, n)  # column n stands in for "no hop here" and is always good
    has_any = valid.any(axis=2)
    index = np.arange(count)
    good = np.zeros((count, n + 1), dtype=bool)
    good[:, n] = True
    good[index, routing.destinations[rows]] = True
    for _ in range(n):
        fresh = has_any & good[index[:, None, None], targets].all(axis=2)
        fresh[index, routing.destinations[rows]] = True
        if np.array_equal(fresh, good[:, :n]):
            break
        good[:, :n] = fresh
    return good[:, :n]


def ecmp_report(topo: Topology, routing: Routing, traffic: Traffic, *, top: int = 5) -> dict:
    """ECMP load split by source-destination adjacency, and what loads the hottest arc.

    Loads are in links at full demand; the hottest arc is the most utilized one (load over
    its parallel links). "last hop" is traffic for destination t on an
    arc (u, t) in t's DAG. "return to source" is, for an adjacent pair (s, t), the traffic
    for t that the DAG brings back to s, which then leaves on (s, t); it is that pair's own
    traffic when t has one sender (a permutation).
    """
    full = ecmp(topo, routing, traffic)
    adjacent = _adjacent(topo, traffic.src, traffic.dst)
    parts = {name: _subset(traffic, mask) for name, mask in (("adjacent", adjacent), ("non_adjacent", ~adjacent))}
    loads = {name: ecmp(topo, routing, part) if part.src.size else None for name, part in parts.items()}

    hot = int(np.argmax(full.utilization))
    u, w = int(topo.arc_src[hot]), int(topo.nbr[hot])
    per_row = _pointing_on_arc(topo, routing, full.through, u, w)
    order = np.argsort(per_row)[::-1][:top]
    contributors = [{
        "destination": int(routing.destinations[r]),
        "load": float(per_row[r]),
        "last_hop": bool(routing.destinations[r] == w),
        "levels": [int(routing.level[r, u]), int(routing.level[r, w])],
    } for r in order if per_row[r] > 0]

    last_hop = _last_hop_load(topo, routing, full.through)
    k = max(1, full.arc_load.size // 100)
    hottest_1pct = np.argsort(full.utilization)[::-1][:k]
    report = {
        "r": full.r,
        "mean_arc_load": float(full.arc_load.mean()),
        "p99_arc_load": float(np.quantile(full.arc_load, 0.99)),
        "last_hop_share_of_hottest_1pct": float(last_hop[hottest_1pct].sum() / full.arc_load[hottest_1pct].sum()),
        "hottest": {
            "arc": [u, w],
            "load": float(full.arc_load[hot]),
            "spray": float(full.spray_load[hot]),
            "pointing": float(full.arc_load[hot] - full.spray_load[hot]),
            "last_hop": float(last_hop[hot]),
            "destinations": int((per_row > 0).sum()),
            "top": contributors,
        },
    }
    for name, part in parts.items():
        load = loads[name]
        entry = {"pairs": int(part.src.size), "demand": float(demand(part, topo.capacity).sum())}
        if load is not None:
            entry["r_alone"] = load.r
            entry["on_hottest"] = float(load.arc_load[hot])
            into = _max_last_hop_per_row(topo, routing, load.through)
            rows = np.unique(routing.dst_index[part.dst])
            entry["max_last_hop_per_destination"] = _stats(into[rows])
        report[name] = entry
    if loads["adjacent"] is not None:
        rows = routing.dst_index[parts["adjacent"].dst]
        back = loads["adjacent"].through[rows, parts["adjacent"].src]
        report["adjacent"]["return_to_source"] = _stats(back)
    return report


class _Commodities:
    """Per destination row, where traffic enters the DAG and the arcs of the DAG.

    entry_*: one record per (row, node, amount) injection at full demand. spray_*: one
    record per (pair, arc) for spraying routings, with the uniform 1/deg(s) share.
    """

    def __init__(self, topo: Topology, routing: Routing, traffic: Traffic):
        rows = routing.dst_index[traffic.dst]
        if np.any(traffic.src == traffic.dst):
            raise ValueError("traffic from a node to itself")
        lost = ~routable(topo, routing, traffic)
        if lost.any():
            raise ValueError(f"{lost.sum()} pairs are not routable, e.g. {traffic.src[lost][0]} -> "
                             f"{traffic.dst[lost][0]}; drop them with oversub.routable first")
        amount = demand(traffic, topo.capacity)
        n = topo.n
        self.destinations = routing.destinations
        self.next_hop = routing.next_hop
        self.valid = routing.next_hop >= 0
        keys = topo.arc_src.astype(np.int64) * n + topo.nbr
        tails = np.broadcast_to(np.arange(n)[None, :, None], self.next_hop.shape)
        query = tails.astype(np.int64) * n + self.next_hop
        arc = np.searchsorted(keys, np.where(self.valid, query, 0))
        arc = np.minimum(arc, keys.size - 1)
        if np.any(self.valid & (keys[arc] != query)):
            raise ValueError("a next hop is not a neighbour")
        self.nh_arc = np.where(self.valid, arc, -1)
        # ECMP shares: each next hop weighs its parallel links; a node with none divides by 1.
        self.hop_links = np.where(self.valid, topo.arc_capacity[arc], 0).astype(np.float64)
        self.links_safe = np.maximum(self.hop_links.sum(axis=2), 1.0)

        self.pair_row, self.pair_src, self.pair_amount = rows, traffic.src, amount
        self.spraying = routing.first_hop == "all_neighbors"
        if self.spraying:
            deg = topo.degree[traffic.src]
            self.spray_pair = np.repeat(np.arange(traffic.src.size), deg)
            offset = np.arange(self.spray_pair.size) - np.repeat(np.cumsum(deg) - deg, deg)
            self.spray_arc = topo.indptr[traffic.src][self.spray_pair] + offset
            links = topo.arc_capacity[self.spray_arc]
            self.spray_amount = (amount / topo.link_degree[traffic.src])[self.spray_pair] * links
            self.entry_row = rows[self.spray_pair]
            self.entry_node = topo.nbr[self.spray_arc]
            self.entry_amount = self.spray_amount
        else:
            self.spray_pair = self.spray_arc = np.empty(0, dtype=np.int64)
            self.spray_amount = np.empty(0)
            self.entry_row, self.entry_node, self.entry_amount = rows, traffic.src, amount

    def reachable(self) -> np.ndarray:
        """bool[n_dst, n]: nodes of each row's DAG that traffic can reach."""
        rows, n = self.valid.shape[:2]
        reach = np.zeros((rows, n), dtype=bool)
        reach[self.entry_row, self.entry_node] = True
        frontier = reach.copy()
        while frontier.any():
            r, u, j = np.nonzero(frontier[:, :, None] & self.valid)
            heads = self.next_hop[r, u, j]
            fresh = ~reach[r, heads]
            frontier = np.zeros_like(reach)
            frontier[r[fresh], heads[fresh]] = True
            reach |= frontier
        return reach


def _lp_matrix(topo: Topology, c: _Commodities):
    """Columns: lambda, pointing arcs, spray arcs. Rows: conservation, spray sums, capacity."""
    rows, n = c.valid.shape[:2]
    reach = c.reachable()
    sink = np.zeros((rows, n), dtype=bool)
    sink[np.arange(rows), c.destinations] = True
    conserve = reach & ~sink
    cons_id = np.full((rows, n), -1, dtype=np.int64)
    cons_id[conserve] = np.arange(conserve.sum())
    n_cons = int(conserve.sum())
    n_pairs = c.pair_row.size if c.spraying else 0
    cap0 = n_cons + n_pairs
    n_arcs = topo.nbr.size

    r, u, j = np.nonzero(reach[:, :, None] & c.valid)
    heads = c.next_hop[r, u, j]
    p_arc = c.nh_arc[r, u, j]
    p_col = 1 + np.arange(r.size)
    s_col = 1 + r.size + np.arange(c.spray_arc.size)
    head_row = cons_id[r, heads]
    spray_head = cons_id[c.entry_row, c.entry_node] if c.spraying else np.empty(0, dtype=np.int64)

    parts = [
        (cons_id[r, u], p_col, -1.0),  # out of the tail
        (head_row[head_row >= 0], p_col[head_row >= 0], 1.0),  # into the head unless it is t
        (cap0 + p_arc, p_col, 1.0),
    ]
    if c.spraying:
        parts += [
            (n_cons + c.spray_pair, s_col, 1.0),
            (spray_head[spray_head >= 0], s_col[spray_head >= 0], 1.0),
            (cap0 + c.spray_arc, s_col, 1.0),
            (n_cons + np.arange(n_pairs), np.zeros(n_pairs, dtype=np.int64), -c.pair_amount),
        ]
    else:
        parts.append((cons_id[c.pair_row, c.pair_src], np.zeros(c.pair_row.size, dtype=np.int64), c.pair_amount))
    row_idx = np.concatenate([p[0] for p in parts])
    col_idx = np.concatenate([p[1] for p in parts])
    vals = np.concatenate([np.broadcast_to(p[2], p[0].shape) for p in parts])
    shape = (cap0 + n_arcs, 1 + r.size + c.spray_arc.size)
    matrix = scipy.sparse.csc_array((vals, (row_idx, col_idx)), shape=shape)
    matrix.sum_duplicates()
    row_upper = np.concatenate([np.zeros(cap0), topo.arc_capacity.astype(np.float64)])
    var_arc = np.concatenate([p_arc, c.spray_arc]).astype(np.int64)
    size = {"columns": shape[1], "rows": shape[0], "nonzeros": int(matrix.nnz), "pointing_columns": int(r.size),
            "spray_columns": int(c.spray_arc.size), "conservation_rows": n_cons, "spray_rows": n_pairs,
            "capacity_rows": n_arcs}
    return matrix, row_upper, var_arc, size, (r, u, j)


def _adjacent(topo: Topology, src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    keys = topo.arc_src.astype(np.int64) * topo.n + topo.nbr
    query = src.astype(np.int64) * topo.n + dst
    pos = np.minimum(np.searchsorted(keys, query), keys.size - 1)
    return keys[pos] == query


def _subset(traffic: Traffic, mask: np.ndarray) -> Traffic:
    return Traffic(src=traffic.src[mask], dst=traffic.dst[mask], rate=traffic.rate[mask], meta=traffic.meta)


def _hop_links(topo: Topology, tails: np.ndarray, hops: np.ndarray) -> np.ndarray:
    """float64 like hops: parallel links from each tail to each next hop, 0 for -1 padding."""
    return np.where(hops >= 0, topo.arc_capacity[arc_index(topo, tails, hops)], 0).astype(np.float64)


def _pointing_on_arc(topo: Topology, routing: Routing, through: np.ndarray, u: int, w: int) -> np.ndarray:
    """float64[n_dst]: each row's pointing traffic on arc (u, w)."""
    hops = routing.next_hop[:, u, :]
    links = _hop_links(topo, u, hops)
    total = np.maximum(links.sum(axis=1), 1.0)
    return np.where(hops == w, through[:, u, None] / total[:, None] * links, 0.0).sum(axis=1)


def _last_hop_load(topo: Topology, routing: Routing, through: np.ndarray) -> np.ndarray:
    """float64[A]: on each arc (u, w), the traffic for destination w that u forwards to w."""
    rows = routing.dst_index[topo.nbr]
    ok = rows >= 0
    r, u, w = rows[ok], topo.arc_src[ok], topo.nbr[ok]
    hops = routing.next_hop[r, u, :]
    links = _hop_links(topo, u[:, None], hops)
    total = np.maximum(links.sum(axis=1), 1.0)
    out = np.zeros(topo.nbr.size)
    out[ok] = np.where(hops == w[:, None], through[r, u, None] / total[:, None] * links, 0.0).sum(axis=1)
    return out


def _max_last_hop_per_row(topo: Topology, routing: Routing, through: np.ndarray) -> np.ndarray:
    """float64[n_dst]: the most loaded arc into each destination, counting that destination's traffic."""
    last = _last_hop_load(topo, routing, through)
    rows = routing.dst_index[topo.nbr]
    out = np.zeros(routing.destinations.size)
    ok = rows >= 0
    np.maximum.at(out, rows[ok], last[ok])
    return out


def _stats(values: np.ndarray) -> dict:
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return {"count": 0}
    return {"count": int(values.size), "mean": float(values.mean()), "p99": float(np.quantile(values, 0.99)),
            "max": float(values.max())}


def _reset_peak_rss() -> None:
    """Restart the kernel's peak-RSS counter (VmHWM) so each LP reports its own peak."""
    try:
        Path("/proc/self/clear_refs").write_text("5")
    except OSError:
        pass


def _peak_rss_mb() -> float:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
