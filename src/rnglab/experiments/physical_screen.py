"""P3-U20 B: exact integer necessary condition and cost screen of ShuffleBox-wired per-rail RNGs.

Plan: phase3/notes/u20.md sections 2-3 B, fixed in phase3/notes/u20b.md section 1. No LP.

For each scale (E NICs per rail, P ports) every n in the configured range and every seed is one point:

- loads c_i = E // n + [i < E mod n]; a load class is the ToRs with one c.
- port grouping d = group * floor((P - ceil(E/n)) / group): whole groups of `group` lanes per ToR.
- status, first match wins: "ineligible" (d below the largest c, or a class of one member, which has
  no fixed-point-free permutation), "wiring_failed" (the generator raised), "overloaded" (below),
  "not_excluded". An ineligible n is still wired when it can be, for the physical diagnostics.
- A[s, t]: active physical links between s and t on the traced ShuffleBox wiring with parallel paths
  kept (loops and paths over max_connectors are idle). U = sum A. B[s, t] = sum_v min(A[s, v], A[v, t]).
- sigma = capacity_bound.counting_permutation(A, B, c, default_rng([seed, *counting_stream])): within
  each class, the assignment that maximises sum_i f_i(c_i), f(x) = min(x, a) + 2 min((x - a)+, b) +
  3 (x - a - b)+ with a = A[i, sigma i], b = B[i, sigma i]. A unit crosses one arc only on a direct
  link and two arcs only through some v, limited by min(A[s, v], A[v, t]), so carrying x units needs
  f(x) arc-units whatever the routing.
- R1 = g(1), g(lam) = sum_i f_i(lam c_i). overloaded iff g(lam0) > U at lam0 = den/num of `overload`
  (10000/10001), in exact rationals. r_star = 1 / sup{lam : g(lam) <= U}, exact; overloaded iff
  r_star > num/den. Neither passing nor r_star <= 1 shows 1:1.

result["points"] holds one tab-separated line per point under result["columns"]; `python -m
rnglab.experiments.physical_screen <result.json>` prints them as TSV.
"""

import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from rnglab import aifabric, shufflebox
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments.tier_crossover import clos as ideal_clos

STATUSES = ("ineligible", "wiring_failed", "overloaded", "not_excluded")
COLUMNS = (
    "gpus", "nics", "ports", "n", "seed", "d", "d_raw", "c_lo", "c_hi", "count_hi", "count_lo", "status", "reasons",
    "switches_total", "saving_ideal", "saving_wired", "allocated_links", "nic_links", "ports_total", "unused_ports",
    "wiring_error", "boxes", "links", "self_loops", "too_long", "distinct_pairs", "max_multiplicity",
    "degree_min", "degree_max", "short_degree", "a_sha", "U", "R1", "one", "two", "three", "direct_pairs",
    "g_lambda", "r_star", "r_star_float", "sigma_sha",
)


# ---------------------------------------------------------------- per-n quantities


def loads(nics: int, n: int) -> np.ndarray:
    c = np.full(n, nics // n, dtype=np.int64)
    c[: nics % n] += 1
    return c


def port_group(nics: int, ports: int, n: int, group: int) -> int:
    return group * ((ports - -(-nics // n)) // group)


def ineligible(nics: int, ports: int, n: int, group: int) -> list[str]:
    c = loads(nics, n)
    reasons = []
    if port_group(nics, ports, n, group) < int(c.max()):
        reasons.append("d_below_max_nics")
    if any(np.sum(c == v) == 1 for v in np.unique(c)):
        reasons.append("single_member_class")
    return reasons


def n_range(nics: int, ports: int, clos_wired: int) -> tuple[int, int]:
    return -(-2 * nics // ports), clos_wired - 1


# ---------------------------------------------------------------- wiring and capacities


def wire(n: int, d: int, seed: int, spec: dict):
    """(Topology, None) or (None, error code) for one ShuffleBox wiring."""
    try:
        topo = shufflebox.generate(n, d, seed, **spec)
    except ValueError as exc:
        text = str(exc)
        code = "trunks_exceed_cports" if "exceed panel c-ports" in text else "value_error"
        return None, f"{code}: {text}"
    return topo, None


def capacity_matrix(topo) -> np.ndarray:
    """int64[n, n] directed arc capacities, parallel links counted."""
    a = np.zeros((topo.n, topo.n), dtype=np.int64)
    a[topo.arc_src, topo.nbr] = topo.arc_capacity
    return a


def two_hop(a: np.ndarray) -> np.ndarray:
    """B[s, t] = sum_v min(A[s, v], A[v, t]) as sum_k #{v : A[s, v] >= k and A[v, t] >= k}."""
    b = np.zeros_like(a)
    for k in range(1, int(a.max(initial=0)) + 1):
        m = (a >= k).astype(np.int64)
        b += m @ m
    return b


def digest(values) -> str:
    return hashlib.sha256(np.ascontiguousarray(values, dtype="<i8").tobytes()).hexdigest()[:16]


# ---------------------------------------------------------------- exact counting bound


def floor_terms(x, a, b):
    """(one, two, three) arc-unit tiers of carrying integer x units: f = one + 2 two + 3 three."""
    x, a, b = (np.asarray(v, dtype=np.int64) for v in (x, a, b))
    one = np.minimum(x, a)
    two = np.minimum(np.maximum(x - a, 0), b)
    return one, two, np.maximum(x - a - b, 0)


def g_exact(lam: Fraction, c, a, b) -> Fraction:
    """sum_i f_i(lam c_i) as an exact rational: q f(p c / q) = f_q(p c) with a, b scaled by q."""
    p, q = lam.numerator, lam.denominator
    x = [p * int(v) for v in c]
    total = 0
    for xi, ai, bi in zip(x, (q * int(v) for v in a), (q * int(v) for v in b)):
        total += min(xi, ai) + 2 * min(max(xi - ai, 0), bi) + 3 * max(xi - ai - bi, 0)
    return Fraction(total, q)


def r_star(c, a, b, units: int) -> Fraction:
    """1 / sup{lam : g(lam) <= units}; g is piecewise linear, strictly increasing, g(0) = 0."""
    if units <= 0:
        raise ValueError("no capacity")
    c = [int(v) for v in c]
    a = [int(v) for v in a]
    b = [int(v) for v in b]
    points = sorted({Fraction(0)} | {Fraction(ai, ci) for ai, ci in zip(a, c)}
                    | {Fraction(ai + bi, ci) for ai, bi, ci in zip(a, b, c)})
    lo, hi = 0, len(points) - 1  # largest index with g(points[i]) <= units
    if g_exact(points[hi], c, a, b) <= units:
        lo = hi
    else:
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if g_exact(points[mid], c, a, b) <= units:
                lo = mid
            else:
                hi = mid
    base = points[lo]
    slope = 0
    for ci, ai, bi in zip(c, a, b):  # right derivative of f_i(lam c_i) at base
        x = base * ci
        slope += ci * (1 if x < ai else 2 if x < ai + bi else 3)
    lam = base + (units - g_exact(base, c, a, b)) / slope
    return 1 / lam


def assignment_max(weight: np.ndarray, classes) -> int:
    """Largest sum over within-class fixed-point-free permutations of integer weights, by assignment."""
    total = 0
    for nodes in classes:
        w = weight[np.ix_(nodes, nodes)].astype(np.float64)
        np.fill_diagonal(w, -1e12)
        rows, cols = linear_sum_assignment(w, maximize=True)
        if np.any(rows == cols):
            raise ValueError("no fixed-point-free permutation in a class")
        total += int(weight[nodes[rows], nodes[cols]].sum())
    return total


def counting(a_mat: np.ndarray, c: np.ndarray, seed: int, stream, overload) -> dict:
    n = c.size
    b_mat = two_hop(a_mat)
    sigma = cb.counting_permutation(a_mat, b_mat, c, np.random.default_rng([seed, *stream]))
    i = np.arange(n)
    if (not np.array_equal(np.sort(sigma), i) or np.any(sigma == i) or not np.array_equal(c[sigma], c)):
        raise RuntimeError("counting permutation is not a within-class derangement")
    a, b = a_mat[i, sigma], b_mat[i, sigma]
    one, two, three = floor_terms(c, a, b)
    r1 = int((one + 2 * two + 3 * three).sum())
    weight = sum(k * t for k, t in zip((1, 2, 3), floor_terms(c[:, None], a_mat, b_mat)))
    best = assignment_max(weight, cb.classes(c))
    if best != r1:
        raise RuntimeError(f"counting permutation sum {r1} is not the integer maximum {best}")
    units = int(a_mat.sum())
    num, den = overload
    lam = Fraction(den, num)
    g = g_exact(lam, c, a, b)
    rs = r_star(c, a, b, units)
    over = g > units
    if over != (rs > Fraction(num, den)):
        raise RuntimeError("overload verdict and r_star disagree")
    return {"U": units, "R1": r1, "one": int(one.sum()), "two": int(two.sum()), "three": int(three.sum()),
            "direct_pairs": int(np.sum(a > 0)), "g_lambda": f"{g.numerator}/{g.denominator}",
            "r_star": f"{rs.numerator}/{rs.denominator}", "r_star_float": float(rs),
            "sigma_sha": digest(sigma), "overloaded": over}


def physical(topo, a_mat: np.ndarray, c: np.ndarray, d: int) -> dict:
    audit = shufflebox.audit(topo)
    bad = {k: v for k, v in audit["violations"].items() if v}
    if bad:
        raise RuntimeError(f"ShuffleBox audit violations {bad}")
    if not (np.array_equal(a_mat, a_mat.T) and not a_mat.diagonal().any()):
        raise RuntimeError("capacity matrix is not symmetric with an empty diagonal")
    degree = a_mat.sum(axis=1)
    if not np.array_equal(degree, topo.link_degree):
        raise RuntimeError("capacity rows do not match link degrees")
    links = int(a_mat.sum() // 2)
    if links != audit["paths"]["link"] or links + audit["paths"]["self_loop"] + audit["paths"]["too_long"] \
            != topo.n * d // 2 or audit["paths"]["parallel"]:
        raise RuntimeError("fiber path accounting does not close")
    return {"boxes": audit["boxes"], "links": links, "self_loops": audit["paths"]["self_loop"],
            "too_long": audit["paths"]["too_long"], "distinct_pairs": int(np.sum(a_mat > 0) // 2),
            "max_multiplicity": int(a_mat.max(initial=0)), "degree_min": int(degree.min()),
            "degree_max": int(degree.max()), "short_degree": int(np.sum(degree < c)), "a_sha": digest(a_mat)}


# ---------------------------------------------------------------- points and the run


def clos_reference(nics: int, ports: int) -> dict:
    ideal = ideal_clos(nics, ports)
    topo, att = aifabric.rail_fat_tree(nics, ports, gpus_per_server=1)
    wired = aifabric.counts(topo, att)
    return {"ideal": {"switches": ideal["switches"], "layers": ideal["layers"], "fabric_links": ideal["links"] - nics,
                      "nic_links": nics, "ports_used": ideal["ports_used"]},
            "wired": {"switches": wired["switches"], "tiers": wired["tiers"], "fabric_links": wired["fabric_links"],
                      "nic_links": wired["nic_links"], "ports_used": wired["ports_used"], "ports": wired["ports"]}}


def point(scale: dict, n: int, seed: int, config: dict, log=None) -> dict:
    nics, ports, group, rails = scale["nics"], scale["ports"], config["group"], config["rails"]
    c = loads(nics, n)
    d = port_group(nics, ports, n, group)
    reasons = ineligible(nics, ports, n, group)
    row = {"gpus": scale["gpus"], "nics": nics, "ports": ports, "n": n, "seed": seed, "d": d,
           "d_raw": ports - int(c.max()), "c_lo": int(c.min()), "c_hi": int(c.max()),
           "count_hi": int(np.sum(c == c.max())), "count_lo": int(np.sum(c == c.min())) if c.min() != c.max() else 0,
           "reasons": ",".join(reasons), "switches_total": rails * n,
           "saving_ideal": 1 - n / scale["clos_ideal"], "saving_wired": 1 - n / scale["clos_wired"],
           "allocated_links": n * d // 2, "nic_links": nics, "ports_total": n * ports,
           "unused_ports": n * ports - nics - n * d}
    topo, error = wire(n, d, seed, config["wiring"]) if d >= group else (None, "no_fabric_group")
    if error is not None:
        row["wiring_error"] = error.split(":")[0]
        if log:
            log.info("%d GPUs n %d seed %d: wiring failed (%s)", scale["gpus"], n, seed, error)
    else:
        a_mat = capacity_matrix(topo)
        row |= physical(topo, a_mat, c, d)
        if not reasons:
            count = counting(a_mat, c, seed, config["counting_stream"], config["overload"])
            row |= {k: v for k, v in count.items() if k != "overloaded"}
            row["status"] = "overloaded" if count["overloaded"] else "not_excluded"
    row.setdefault("status", "ineligible" if reasons else "wiring_failed")
    return row


def line(row: dict) -> str:
    def cell(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return repr(v)
        return str(v)
    return "\t".join(cell(row.get(k)) for k in COLUMNS)


def summary(rows: list[dict], seeds) -> dict:
    by_n: dict[int, list[dict]] = {}
    for r in rows:
        by_n.setdefault(r["n"], []).append(r)
    status_n = {n: ("not_excluded" if all(r["status"] == "not_excluded" for r in rs) else
                    min((r["status"] for r in rs), key=STATUSES.index)) for n, rs in sorted(by_n.items())}
    ok = [n for n, s in status_n.items() if s == "not_excluded"]
    first = ok[0] if ok else None
    per_seed = {}
    for seed in seeds:
        passed = [r["n"] for r in rows if r["seed"] == seed and r["status"] == "not_excluded"]
        per_seed[str(seed)] = min(passed) if passed else None
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    return {"first_not_excluded": first, "not_excluded_n": ok,
            "excluded_above_first": [n for n, s in status_n.items() if first is not None and n > first
                                     and s != "not_excluded"],
            "mixed_seed_n": [n for n, rs in sorted(by_n.items())
                             if len({r["status"] for r in rs}) > 1],
            "first_not_excluded_per_seed": per_seed, "point_status": counts,
            "n_status": {s: sum(1 for v in status_n.values() if v == s) for s in STATUSES}}


def run(config: dict, log) -> dict:
    seeds = config["seeds"]
    scales, points = [], []
    for scale in config["scales"]:
        nics, ports = scale["nics"], scale["ports"]
        if scale["gpus"] != config["rails"] * nics:
            raise ValueError("gpus must be rails x nics")
        ref = clos_reference(nics, ports)
        if (ref["ideal"]["switches"], ref["wired"]["switches"]) != (scale["clos_ideal"], scale["clos_wired"]):
            raise ValueError(f"Clos counts {ref['ideal']['switches']}/{ref['wired']['switches']} differ from config")
        if tuple(scale["n"]) != n_range(nics, ports, scale["clos_wired"]):
            raise ValueError(f"n range {scale['n']} is not ceil(2E/P)..wired Clos - 1")
        rows = []
        for n in range(scale["n"][0], scale["n"][1] + 1):
            for seed in seeds:
                row = point(scale, n, seed, config, log)
                rows.append(row)
                if "R1" in row:
                    log.info("%d GPUs n %d d %d seed %d: %s, links %d of %d, R1 %d vs U %d, r* %.6f",
                             scale["gpus"], n, row["d"], seed, row["status"], row["links"], row["allocated_links"],
                             row["R1"], row["U"], row["r_star_float"])
                else:
                    log.info("%d GPUs n %d d %d seed %d: %s %s", scale["gpus"], n, row["d"], seed, row["status"],
                             row["reasons"] or row.get("wiring_error", ""))
        summ = summary(rows, seeds)
        log.info("%d GPUs: first n not excluded on every seed %s; excluded above it %s; points %s",
                 scale["gpus"], summ["first_not_excluded"], summ["excluded_above_first"], summ["point_status"])
        scales.append({"gpus": scale["gpus"], "nics": nics, "ports": ports, "clos": ref, **summ})
        points += [line(r) for r in rows]
    return {"columns": list(COLUMNS), "points": points, "scales": scales}


# ---------------------------------------------------------------- export


def tsv(record: dict) -> str:
    result = record["result"]
    return "\n".join(["\t".join(result["columns"]), *result["points"]]) + "\n"


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m rnglab.experiments.physical_screen <result.json>", file=sys.stderr)
        return 2
    sys.stdout.write(tsv(json.loads(Path(args[0]).read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
