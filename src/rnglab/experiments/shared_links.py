"""P3-U20 E: all-routing lower bounds from one- and two-hop path conflicts.

Every arc has length at least two. Direct demand arcs and paths of two arcs
must cost >= 6. Longer paths then need no check. The demand-weighted distance
is at least six times the injected amount. See phase3/notes/u20.md section 6.
"""

import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order, maximum_flow

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import spread

ROOT = Path(__file__).resolve().parents[3]
LIMIT = Fraction(10001, 10000)


def cover(capacity, left, right):
    """Minimum weighted vertex cover in the bipartite double cover.

    Number a directed link's two copies i and i+m. A cut can always drop
    the whole left side for sum(capacity), so never cuts a crossing edge.
    """
    m = len(capacity)
    source, sink = 2*m, 2*m + 1
    high = int(capacity.sum()) + 1
    if high >= 2**31:
        raise ValueError("cut capacities too large")
    nodes = np.arange(m)
    src = np.r_[np.full(m, source), nodes + m, left, right]
    dst = np.r_[nodes, np.full(m, sink), right + m, left + m]
    values = np.r_[capacity, capacity, np.full(2*left.size, high)].astype(np.int32)
    graph = csr_matrix((values, (src, dst)), shape=(2*m + 2, 2*m + 2))
    flow = maximum_flow(graph, source, sink)
    residual = graph - flow.flow
    residual.eliminate_zeros()
    side = np.zeros(2*m + 2, dtype=bool)
    side[breadth_first_order(residual, source, return_predecessors=False)] = True
    extra = (~side[:m]).astype(np.int64) + side[m:2*m]
    if side[sink] or extra @ capacity != flow.flow_value or np.any(extra[left] + extra[right] < 2):
        raise ValueError("invalid minimum cut")
    return extra


def prices(graph, sigma):
    """Integer lengths in CSR arc order. Parallel links get identical prices."""
    src, via = graph.arc_src, graph.nbr
    index = np.full((graph.n, graph.n), -1, dtype=np.int64)
    index[src, via] = np.arange(src.size)
    partner = index[via, sigma[src]]
    left = np.flatnonzero(partner >= 0)
    lengths = np.full(src.size, 2, dtype=np.int64)
    if left.size:
        active, inv = np.unique(np.stack([left, partner[left]]), return_inverse=True)
        u, v = inv.reshape(2, -1)
        lengths[active] += cover(graph.arc_capacity[active], u, v)
    lengths[via == sigma[src]] = 6
    return lengths


def exact(graph, sigma, lengths):
    """Independent check of all length constraints with dense adjacency."""
    n = graph.n
    src = np.arange(n)
    if (sigma.shape != (n,) or sigma.dtype.kind not in "iu"
            or np.any(graph.capacity <= 0) or not np.array_equal(graph.capacity, graph.capacity.astype(np.int64))):
        raise ValueError("integer targets and positive integer demand required")
    aa.check_permutation(src, sigma, graph.capacity)
    if (lengths.shape != graph.nbr.shape or lengths.dtype.kind not in "iu"
            or np.any(lengths < 2) or np.any(lengths > 6)):
        raise ValueError("invalid integer lengths")
    table = np.full((n, n), 6, dtype=np.int64)  # absent links impose no constraint
    table[graph.arc_src, graph.nbr] = lengths
    if np.any(table[src, sigma] < 6) or np.any(table + table[:, sigma].T < 6):
        raise ValueError("short direct or two-hop path")
    return Fraction(6 * int(graph.capacity.sum()), int(lengths @ graph.arc_capacity))


def residual_via(a, sigma, fixed):
    """Heuristic allowance for conflicts. This never enters a proof."""
    src = np.flatnonzero(fixed)
    dst = sigma[src]
    used = np.minimum(a[src], a[:, dst].T)
    remaining = a.copy()
    remaining[src] -= used
    remaining[:, dst] -= used.T
    np.maximum(remaining, 0, out=remaining)
    # The residual network is directed. Count common *capacities*, not walks.
    via = np.zeros_like(a)
    for k in range(1, int(remaining.max()) + 1):
        arcs = (remaining >= k).astype(float)
        via += (arcs @ arcs).astype(np.int64)
    return via


def reassign(a, via, sigma, groups, weight, rng):
    """Hold half the sources fixed within each class. Reassign other targets."""
    fixed = np.zeros(sigma.size, dtype=bool)
    for nodes in groups:
        fixed[rng.permutation(nodes)[:len(nodes)//2]] = True
    # Double the cost to interpolate without fractional tie breakers.
    cost = 4*a + (2-weight)*via + weight*residual_via(a, sigma, fixed)
    np.fill_diagonal(cost, int(cost.max()+1) * (len(sigma)+1))
    other = sigma.copy()
    for nodes in groups:
        src = nodes[~fixed[nodes]]
        dst = sigma[src]
        rows, cols = linear_sum_assignment(cost[np.ix_(src, dst)])
        other[src[rows]] = dst[cols]
    nodes = np.arange(len(other))
    if np.any(other == nodes) or not np.array_equal(np.sort(other), nodes):
        raise ValueError("reassignment is not a derangement")
    return other


def witness(graph, sigma):
    lengths = prices(graph, sigma)
    r = exact(graph, sigma, lengths)
    return {"num": r.numerator, "den": r.denominator, "r": float(r),
            "status": "overload" if r > LIMIT else "inconclusive",
            "prices": aa.pack(lengths, "<u1")}


def stress(graph, a, via, starts, seed, settings):
    """Include all three initial permutations. Keep the earliest maximum."""
    groups = cb.classes(graph.capacity)
    best, peak, seen = {}, Fraction(0), set()
    bounds = []

    def visit(sigma, index, weight, step):
        nonlocal peak, best
        seen.add(sigma.tobytes())
        lengths = prices(graph, sigma)
        r = exact(graph, sigma, lengths)
        bounds.append(int(lengths @ graph.arc_capacity))
        if r > peak:
            peak = r
            best = dict(start=index, weight=weight, step=step, sigma=sigma.tolist(),
                        num=r.numerator, den=r.denominator, r=float(r),
                        status="overload" if r > LIMIT else "inconclusive",
                        prices=aa.pack(lengths, "<u1"))

    for index, initial in enumerate(starts):
        visit(initial, index, 0, 0)
        for weight in settings["weights"]:
            rng = np.random.default_rng([seed, settings["stream"], index, weight])
            sigma = initial
            for step in range(1, settings["rounds"] + 1):
                sigma = reassign(a, via, sigma, groups, weight, rng)
                visit(sigma, index, weight, step)
    return dict(**best, costs=bounds, distinct=len(seen))


def sources(config):
    for original in config["inputs"]:
        path = ROOT / "results" / original["experiment"] / original["run"] / "result.json"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != original["sha256"]:
            raise ValueError("different source record")
        data = json.loads(raw)
        if (data["run"] != original["run"] or data["experiment"] != original["experiment"]
                or data["git"]["dirty"] is not False):
            raise ValueError("wrong input run")
        yield original["label"], data


def batches(config):
    """Yield a batch for each actual plant, including partially screened sizes."""
    for label, data in sources(config):
        cfg = data["config"]
        for sample in data["result"]["cases"]:
            case = sample["case"]
            for block in [*sample["attempts"], sample["holdout"]]:
                if not block or "records" not in block:
                    continue
                cand = pc.candidate(case, block["n"])
                for plant in block["plants"]:
                    seed = plant["seed"]
                    # Rebuild the route only for the C/D input hash. No routing
                    # table enters the length proof or reassignment.
                    graph, _, a, via, rebuilt = pc.fabric(cand, seed, cfg)
                    if plant != rebuilt:
                        raise ValueError("source cabling or route mismatch")
                    pairs = []
                    for row in block["records"]:
                        if row["seed"] != seed:
                            continue
                        tr = pc.matrix(graph, a, via, seed, row["kind"], row["index"])
                        if row["fabric_sha256"] != rebuilt["sha256"]:
                            raise ValueError("wrong plant for original demand")
                        if not np.all(tr.rate == 1):
                            raise ValueError("proof requires full-rate permutations")
                        if aa.traffic_sha(tr, graph.capacity) != row["traffic_sha"]:
                            raise ValueError("source permutation mismatch")
                        pairs.append((row, aa.sigma_of(tr)))
                    meta = dict(source=label, gpus=case["gpus"], n=cand.n, d=cand.d,
                                stage=block["stage"], seed=seed)
                    attack = label == "D" and cand.n == sample["selected"]
                    yield meta, graph, a, via, pairs, attack


def describe(blocks):
    fixed = [row for b in blocks for row in b["original"]]
    failed = [row for row in fixed if row["verdict"] == "proven_overload"]
    summary = {"original": len(fixed), "rejected": len(failed),
               "explained": sum(r["status"] == "overload" for r in failed), "stress": []}
    for gpus in sorted({b["gpus"] for b in blocks}):
        trials = [b["stress"] for b in blocks if b["gpus"] == gpus and "stress" in b]
        if trials:
            summary["stress"].append({"gpus": gpus, "plants": len(trials),
                                      "counts": dict(Counter(t["status"] for t in trials)),
                                      "r": spread([t["r"] for t in trials])})
    return summary


def run(config, log):
    blocks = []
    for meta, graph, a, via, pairs, attack in batches(config):
        original, starts = [], []
        for row, sigma in pairs:
            fixed = {k: row[k] for k in ("kind", "index", "traffic_sha", "verdict")}
            proof = witness(graph, sigma)
            if row["verdict"] == "pass":
                upper = row["upper"]
                if Fraction(proof["num"], proof["den"]) > Fraction(upper["num"], upper["den"]):
                    raise ValueError("conflicting proofs for original permutation")
            original.append(dict(**fixed, **proof))
            if row["kind"] == "counting":
                starts.append(sigma)
        block = dict(**meta, original=original)
        if attack:
            if len(starts) != 3 or meta["seed"] not in config["seeds"]:
                raise ValueError("missing counting start or seed")
            block["stress"] = stress(graph, a, via, starts, meta["seed"], config["stress"])
        blocks.append(block)
        log.info("%s %d n=%d %s seed=%d original=%d overload=%d stress=%s",
                 meta["source"], meta["gpus"], meta["n"], meta["stage"], meta["seed"], len(pairs),
                 sum(r["status"] == "overload" for r in original), block.get("stress", {}).get("r"))
    return dict(blocks=blocks, summary=describe(blocks))
