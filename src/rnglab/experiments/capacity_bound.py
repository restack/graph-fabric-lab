"""P3-U7 check 3: arc-count bounds on a 1:1 RNG, checked on every P3-U1 design (review section 5).

Setting: n switches on a simple graph, switch i with c_i NICs and d_i fabric links, c_i + d_i <= P, one link
unit per link direction and per NIC, G = sum c_i. A switch permutation sigma inside NIC-count classes sends
c_i from i to sigma(i); the design is 1:1 for sigma when some routing carries it at r <= 1.

Bound (proof). A unit from i to sigma(i) crosses one arc only on the direct link, which takes one unit, and
two arcs only through a common neighbour v, whose arc (v, sigma(i)) takes one unit. So carrying x units
needs at least f_i(x) = min(x, a_i) + 2 min((x - a_i)+, cn_i) + 3 (x - a_i - cn_i)+ arc-units, a_i = 1 when
i and sigma(i) are adjacent, cn_i their common neighbours, and 1:1 needs sum_i f_i(c_i) <= sum_i d_i. Each
f_i(c_i) is at least 2c_i - a_i. With every a_i = 0 that gives sum d_i >= 2G, and sum d_i <= nP - G turns
it into n >= 3G/P (n d >= 2G on a d-regular graph); allowing a_i = 1 gives P3-U1's n >= 3G/(P + 1).
A sigma with every a_i = 0 exists inside a class K when every member has at most |K|/2 - 1 neighbours in K:
the bipartite graph of within-class non-neighbours then has minimum degree |K|/2 or more, which meets
Hall's condition. `nonadjacent_permutation` finds one by assignment or reports that none exists.

counting_r(sigma) is the r below which no routing carries sigma: 1/lambda for the largest lambda with
sum_i f_i(lambda c_i) <= sum d_i (bisection; f_i is increasing). `counting_permutation` is the adversary
that maximises sum_i f_i(c_i) over within-class permutations by assignment, exact for the r = 1 test.

run(): every P3-U1 answer (AI and Figure 14 cases, both h sets), on each graph seed: whether a
non-adjacent within-class sigma exists and whether the class-degree condition proves it, n against 3G/P
and 3G/(P + 1), n d against 2G, and the counting adversary's r. `scans` walk n upward at fixed GPUs and
ports with P3-U1's loads and report the smallest n whose counting r is at most 1 on every seed.
"""

import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from rnglab import aifabric
from rnglab.experiments import nonblocking_search as ns
from rnglab.topology import Topology, adjacency

FORBIDDEN = 1e9
NONADJACENT, CROSS_CLASS, COUNTING = 71, 72, 73  # rng stream codes per graph seed


def structure(topo: Topology) -> tuple[np.ndarray, np.ndarray]:
    """(bool[n, n] adjacency, int[n, n] common neighbours) of a simple graph."""
    a = adjacency(topo).toarray() > 0
    af = a.astype(np.float64)
    return a, np.rint(af @ af).astype(np.int32)


def classes(capacity: np.ndarray) -> list[np.ndarray]:
    return [np.flatnonzero(capacity == c) for c in np.unique(capacity)]


def nonadjacent_permutation(adj: np.ndarray, nodes: np.ndarray, rng) -> np.ndarray | None:
    """dst[k] for nodes[k]: a permutation of `nodes` that sends no node to itself or a neighbour, drawn
    by random-cost assignment; None when none exists."""
    cost = rng.random((nodes.size, nodes.size))
    bad = adj[np.ix_(nodes, nodes)] | np.eye(nodes.size, dtype=bool)
    cost[bad] = FORBIDDEN
    rows, cols = linear_sum_assignment(cost)
    if cost[rows, cols].max() >= FORBIDDEN:
        return None
    return nodes[cols[np.argsort(rows)]]


def dirac_holds(adj: np.ndarray, nodes: np.ndarray) -> bool:
    """Every node has at most |K|/2 - 1 neighbours inside K, which proves a non-adjacent permutation exists."""
    return bool(adj[np.ix_(nodes, nodes)].sum(axis=1).max() <= nodes.size / 2 - 1)


def arc_floor(x, a, cn):
    """f(x): fewest arc-units that carry x units between a pair with direct links a and cn common neighbours."""
    x, a, cn = (np.asarray(v, dtype=np.float64) for v in (x, a, cn))
    one = np.minimum(x, a)
    two = np.minimum(np.maximum(x - a, 0), cn)
    return one + 2 * two + 3 * np.maximum(x - a - cn, 0)


def counting_permutation(adj: np.ndarray, cn: np.ndarray, capacity: np.ndarray, rng) -> np.ndarray:
    """int[n]: sigma inside each class maximising sum_i f_i(c_i), ties broken by rng."""
    sigma = np.empty(capacity.size, dtype=np.int64)
    for nodes in classes(capacity):
        c = capacity[nodes][0]
        sub = np.ix_(nodes, nodes)
        weight = arc_floor(c, adj[sub], cn[sub]) + 1e-6 * rng.random((nodes.size, nodes.size))
        np.fill_diagonal(weight, -FORBIDDEN)
        rows, cols = linear_sum_assignment(weight, maximize=True)
        sigma[nodes[rows]] = nodes[cols]
    return sigma


def counting_r(src, dst, demand, adj: np.ndarray, cn: np.ndarray, arc_units: float) -> float:
    """Smallest r at which sum over pairs of f(demand / r) fits in arc_units (any routing needs at least it)."""
    a, c = adj[src, dst].astype(np.float64), cn[src, dst].astype(np.float64)
    demand = np.asarray(demand, dtype=np.float64)

    def fits(lam: float) -> bool:
        return float(arc_floor(lam * demand, a, c).sum()) <= arc_units

    lo, hi = 0.0, 1.0
    while fits(hi):
        lo, hi = hi, 2 * hi
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid)
    return 1 / lo


def graph_check(cand: ns.Candidate, seed: int, endpoints: int, ports: int) -> dict:
    topo = aifabric.regular(cand.n, cand.d, seed)
    adj, cn = structure(topo)
    capacity = cand.capacity()
    rng = np.random.default_rng([seed, NONADJACENT, 0])
    exists = all(nonadjacent_permutation(adj, nodes, rng) is not None for nodes in classes(capacity))
    dirac = all(dirac_holds(adj, nodes) for nodes in classes(capacity))
    sigma = counting_permutation(adj, cn, capacity, np.random.default_rng([seed, COUNTING, 0]))
    nodes = np.arange(cand.n)
    arc_units = float(adj.sum())
    r_count = counting_r(nodes, sigma, capacity, adj, cn, arc_units)
    nonadj = ~adj[nodes, sigma]
    apart = ~adj & ~np.eye(cand.n, dtype=bool)
    return {"seed": seed, "nonadjacent_exists": exists, "dirac_holds": dirac, "r_count": r_count,
            "counting_adjacent_pairs": int((~nonadj).sum()),
            "counting_mean_cn": float(cn[nodes, sigma][nonadj].mean()) if nonadj.any() else None,
            "nonadjacent_mean_cn": float(cn[apart].mean()) if apart.any() else None,
            "two_arc_floor_r": 2 * endpoints / arc_units}


def design_row(name: str, cand: ns.Candidate, endpoints: int, ports: int, seeds, extra: dict) -> dict:
    graphs = [graph_check(cand, s, endpoints, ports) for s in seeds]
    nd = cand.n * cand.d
    return {"case": name, "endpoints": endpoints, "ports": ports, **ns._cand_fields(cand), **extra,
            "bound_3g_over_p": 3 * endpoints / ports, "bound_3g_over_p1": 3 * endpoints / (ports + 1),
            "n_ge_3g_over_p": cand.n >= 3 * endpoints / ports, "nd": nd, "nd_ge_2g": nd >= 2 * endpoints,
            "graphs": graphs, "r_count_max": max(g["r_count"] for g in graphs),
            "bound_applies": all(g["nonadjacent_exists"] for g in graphs)}


def run(config: dict, log) -> dict:
    seeds = config["seeds"]
    rows = []
    for path in config["searches"]:
        for case in json.loads(Path(path).read_text())["result"]["cases"]:
            c = case["case"]
            if not case["found"]:
                continue
            final = case.get("trimmed") or case["found"]
            cand = ns.Candidate(final["n"], final["d"], final["c_lo"], final["c_hi"], final["count_hi"])
            row = design_row(c["name"], cand, c["endpoints"], c["ports"], seeds,
                             {"placement": c["placement"], "r_worst_search": final["routing"]["r_feasible"]["max"]})
            rows.append(row)
            log.info("%s: n %d d %d c %d-%d; 3G/P %.1f (n >= it %s), nd %d >= 2G %s; non-adjacent sigma on every "
                     "seed %s (class-degree proof %s); counting r %s", row["case"], row["n"], row["d"], row["c_lo"],
                     row["c_hi"], row["bound_3g_over_p"], row["n_ge_3g_over_p"], row["nd"], row["nd_ge_2g"],
                     row["bound_applies"], all(g["dirac_holds"] for g in row["graphs"]),
                     ", ".join(f"{g['r_count']:.4f}" for g in row["graphs"]))
    scans = []
    for spec in config.get("scans", []):
        case = ns.Case("scan", spec["placement"], spec["gpus"], spec["ports"], (4,), {})
        points = []
        for n in range(spec["n"][0], spec["n"][1] + 1, case.block):
            cand = ns.candidate(case, n)
            if isinstance(cand, str):
                points.append({"n": n, "skip": cand})
                continue
            row = design_row(f"scan n={n}", cand, spec["gpus"], spec["ports"], seeds, {})
            points.append(row)
            log.info("scan %d GPUs x %d ports %s n %d d %d c %d-%d: counting r %s", spec["gpus"], spec["ports"],
                     spec["placement"], n, cand.d, cand.c_lo, cand.c_hi,
                     ", ".join(f"{g['r_count']:.4f}" for g in row["graphs"]))
        ok = [p["n"] for p in points if "r_count_max" in p and p["r_count_max"] <= 1]
        scans.append({**spec, "points": points, "smallest_n_counting_ok": ok[0] if ok else None})
        log.info("scan %s: smallest n with counting r <= 1 on every seed: %s", spec, ok[0] if ok else None)
    return {"designs": rows, "scans": scans}
