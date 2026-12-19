"""Replay P3-U20 flow and price certificates without the LP's commodity builder.

Use the recorded permutations and the same graph and forwarding generators.
Count the cables at their endpoints, then work on dense integer arrays. This
checks a different implementation of the path constraints, not the generator.
"""

import base64
import hashlib
import json
import zlib
from collections import Counter
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.sparse.csgraph import dijkstra

from rnglab.experiments import physical_breakout as breakout
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow
from rnglab.experiments import shared_links as sl

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unpack(encoded):
    raw = zlib.decompress(base64.b64decode(encoded, validate=True))
    return np.frombuffer(raw, dtype="<u4").astype(np.int64)


def cables(graph, limit):
    """Count every usable pair independently, including parallel paths."""
    plant, paths = graph.meta["plant"], graph.meta["paths"]
    s, t = plant.rport_router[paths.fp // plant.lanes].T
    keep = (s != t) & ((paths.ports >= 0).sum(axis=1) <= limit)
    m = np.zeros((graph.n, graph.n), dtype=np.int64)
    np.add.at(m, (s[keep], t[keep]), 1)
    return m + m.T


def replay(m, hops, sigma, demand, row):
    """One source per destination. First hop can use any active outgoing arc."""
    n = len(sigma)
    nodes = np.arange(n)
    require(np.array_equal(np.sort(sigma), nodes) and not np.any(sigma == nodes)
            and np.array_equal(demand, demand[sigma]), "invalid permutation")
    # The recorded column order is (destination, tail, slot), then (source, head).
    dest, tail, slot = np.nonzero(hops >= 0)
    head = hops[dest, tail, slot]
    require(np.all(m[tail, head] > 0), "pointing over an inactive fiber")
    src, first = np.nonzero(m)
    sink = sigma[src]
    reach = np.zeros_like(m, dtype=bool)
    reach[sink, first] = True
    while True:
        before = reach.sum()
        used = reach[dest, tail]
        reach[dest[used], head[used]] = True
        if before == reach.sum():
            break
    count = int(used.sum())
    require(np.all(m.sum(axis=1) > 0), "disconnected router")
    require(count + len(src) + 1 == row["columns"], "LP dimension")
    require(("upper" in row) == (row["verdict"] == "pass"), "missing or unexpected flow")
    require("lower" in row or row["verdict"] != "proven_overload", "missing price bound")
    if "upper" in row:
        flow = row["upper"]
        data = unpack(flow["flow"])
        require(type(flow["scale"]) is int and 0 < flow["scale"] <= 2**32, "integer scale")
        volume = demand * flow["scale"]
        point, inject = data[:count], data[count:]
        require(len(inject) == len(src), "integer flow dimension")
        # Check exact injection and all destination balances, including sinks.
        require(np.array_equal(np.add.reduceat(inject, np.flatnonzero(np.diff(src, prepend=-1))), volume),
                "injected volume")
        delta = np.diag(-volume)
        np.add.at(delta, (sink, first), inject)
        np.add.at(delta, (dest[used], tail[used]), -point)
        np.add.at(delta, (dest[used], head[used]), point)
        require(not delta.any(), "nonconserved flow")
        load = np.zeros_like(m)
        load[src, first] = inject
        np.add.at(load, (tail[used], head[used]), point)
        peak = max(Fraction(int(load[m == k].max()), int(k) * flow["scale"]) for k in np.unique(m) if k)
        require(peak == Fraction(flow["num"], flow["den"]) <= Fraction(10001, 10000), "integer peak")
    if "lower" in row:
        proof = row["lower"]
        price = np.zeros_like(m)
        values = unpack(proof["prices"])
        require(len(values) == len(src), "integer price dimension")
        price[src, first] = values
        # Bellman-Ford relaxation for the pointing portion. An admissible
        # path costs less than n * 2**32 in these models.
        inf = 1 << 55
        dist = np.full_like(m, inf)
        np.fill_diagonal(dist, 0)
        for _ in range(n):
            old = dist.copy()
            np.minimum.at(dist, (dest, tail), price[tail, head] + old[dest, head])
            if np.array_equal(dist, old):
                break
        best = np.full(n, inf, dtype=np.int64)
        np.minimum.at(best, src, price[src, first] + dist[sink, first])
        require(np.all(best < inf), "unreachable demand")
        num = sum(int(c) * int(d) for c, d in zip(demand, best, strict=True))
        den = int((m * price).sum())
        require(den > 0 and (num, den) == (proof["num"], proof["den"]), "integer price bound")
        require((Fraction(num, den) > Fraction(10001, 10000)) == (row["verdict"] == "proven_overload"),
                "overload classification")
        if "upper" in row:
            require(Fraction(num, den) <= peak, "inconsistent bounds")


def unrestricted(m, sigma, demand, proof):
    """Check E's six-unit bound by taking actual shortest paths on priced cables."""
    n = m.shape[0]
    require(np.array_equal(np.sort(sigma), np.arange(n)) and np.array_equal(demand[sigma], demand),
            "unexpected price input")
    prices = np.frombuffer(zlib.decompress(base64.b64decode(proof["prices"], validate=True)), dtype="u1")
    require(len(prices) == np.count_nonzero(m) and prices.min() > 0, "unexpected price vector")
    cost = np.zeros_like(m)
    cost[m > 0] = prices
    # At these sizes all integer path costs are well below 2**53.
    shortest = dijkstra(cost, directed=True)[np.arange(n), sigma]
    require(np.isfinite(shortest).all() and np.all(shortest >= 6), "unrestricted distance below six")
    r = Fraction(6 * int(demand.sum()), int((cost * m).sum()))
    require((r.numerator, r.denominator) == (proof["num"], proof["den"]), "unrestricted price bound")
    return Counter(prices=1, pairs=n, longer=int((shortest > 6).sum()), overloads=int(r > Fraction(10001, 10000)))


def verify_shared(record):
    counts = Counter()
    for batch, block in zip(sl.batches(record["config"]), record["result"]["blocks"], strict=True):
        meta, graph, _, _, pairs, attack = batch
        m = cables(graph, 7)
        lo, rem = divmod(meta["gpus"] // 8, graph.n)
        demand = lo + (np.arange(graph.n) < rem).astype(np.int64)
        for (_, sigma), proof in zip(pairs, block["original"], strict=True):
            counts.update(unrestricted(m, sigma, demand, proof))
        if attack:
            stress = block["stress"]
            counts.update(unrestricted(m, np.asarray(stress["sigma"]), demand, stress))
    return counts


def instances(record):
    """Yield the original, repeated and refined problems separately."""
    cfg, data = record["config"], record["result"]
    if record["kind"] == "physical_crossover":
        for result in data["cases"]:
            case = result["case"]
            for sample in [*result["attempts"], result["holdout"]]:
                if sample and "records" in sample:
                    for row in sorted(sample["records"], key=lambda r: r["seed"]):
                        yield case, pc.candidate(case, sample["n"]), row, None, None
    elif record["kind"] == "reassigned_load":
        winners = follow.inventory(cfg)
        for sample in data["cases"]:
            case = sample["case"]
            for row in sample["records"]:
                yield case, pc.candidate(case, case["n"]), row, winners[case["gpus"], row["seed"]]["sigma"], None
    else:
        for sample in data["batches"]:
            case = sample["case"]
            if "units" in cfg:
                _, cand = breakout.candidates(case, cfg["units"])
            else:
                cand = pc.candidate(case, case["n"])
            for block in sample["blocks"]:
                for row in block["records"]:
                    stress = block["stress"] if row["kind"] == "reassigned" else None
                    yield case, cand, row, stress["sigma"] if stress is not None else None, stress
            if "controls" in sample:
                old = breakout.history(cfg, follow._read(cfg["source"]), case)
                for row in sample["controls"]:
                    yield case, cand, row, old[row["seed"]][row["kind"], row["index"]][0], None


def verify(record):
    cfg = record["config"]
    factor = 4 if record["kind"] == "physical_breakout" else 1
    counts = Counter()
    for case, cand, row, explicit, stress in instances(record):
        seed = row["seed"]
        graph, route, adj, via, _ = pc.fabric(cand, seed, cfg)
        n = graph.n
        require(route.first_hop == "all_neighbors" and np.array_equal(route.destinations, np.arange(n)),
                "unexpected forwarding model")
        if explicit is None:
            tr = pc.matrix(graph, adj, via, seed, row["kind"], row["index"])
            explicit = tr.dst[np.argsort(tr.src)]
        sigma = np.asarray(explicit)
        lo, rem = divmod(case["gpus"] // 8, n)
        demand = factor * (lo + (np.arange(n) < rem).astype(np.int64))
        payload = np.r_[np.arange(n), sigma].astype("<i8").tobytes() + demand.astype("<f8").tobytes()
        require(hashlib.sha1(payload).hexdigest()[:12] == row["traffic_sha"], "demand or lane units")
        m = cables(graph, cfg["plant"]["max_connectors"])
        if stress is not None:
            counts.update(unrestricted(m, sigma, demand, stress))
        replay(m, route.next_hop, sigma, demand, row)
        counts["LPs"] += 1
        for key in ("upper", "lower"):
            counts[key] += int(key in row)
    return counts


if __name__ == "__main__":
    from p3u20_report import RUNS

    for name, run in RUNS.items():
        if name in ("baseline", "screen"):
            continue
        path = ROOT / "results" / f"p3u20-{name}" / run / "result.json"
        check = verify_shared if name == "shared-links" else verify
        print(name, dict(check(json.loads(path.read_bytes()))), flush=True)
