"""P3-U14. Embed unit-capacity stars on a fixed RNG and price their removal.

Each GPU rack sends 1/k of every demand via each of k stars. An arm then
carries at most one unit each way for *any* matrix with row/column sums <= k.
The other racks use Spraypoint on the complement of the reserved links.
"""

from collections import Counter, deque
from hashlib import sha256
from itertools import pairwise

import highspy
import numpy as np

from rnglab import aifabric, oversub, spraypoint, traffic, verify
from rnglab.topology import Topology, from_edges, is_simple


def edges(topo: Topology) -> set[tuple[int, int]]:
    return {(int(u), int(v)) for u, v in zip(topo.arc_src, topo.nbr) if u < v}


def centers(topo, m, k, policy):
    if policy == "inside":
        return [i % m for i in range(k)]
    if policy != "outside":
        raise ValueError(f"unknown reservation policy {policy}")
    order = sorted(range(m, topo.n), key=lambda u: (-int((topo.neighbors(u) < m).sum()), u))
    chosen = []
    for u in order:
        if all(v not in topo.neighbors(u) for v in chosen):
            chosen.append(u)
            if len(chosen) == k:
                break
    return chosen


def _path(adj, start, end, blocked, used, limit):
    """Shortest unused arm, excluding terminals, centers and saturated transit racks."""
    queue = deque([start])
    parent = {start: None}
    while queue:
        u = queue.popleft()
        if end in adj[u]:
            path = [end]
            while u is not None:
                path.append(u)
                u = parent[u]
            return path[::-1]
        for v in sorted(adj[u], key=lambda v: (used[v], v)):
            if v not in parent and v not in blocked and used[v] + 2 <= limit:
                parent[v] = u
                queue.append(v)
    return None


def reserve(topo, m, k, policy, config, seed):
    if not 2 <= m <= topo.n - 2 or k < 1 or not is_simple(topo):
        raise ValueError("need a simple graph and at least two racks per class")
    if policy == "full":
        return {"state": "baseline", "centers": [], "arms": []}
    roots = centers(topo, m, k, policy)
    if len(roots) != k:
        return {"state": "unresolved", "centers": roots}
    pairs = [(i, u) for i, v in enumerate(roots) for u in range(m) if u != v]
    ports = Counter(u for _, u in pairs)
    ports.update(roots[i] for i, _ in pairs)
    if any(count > topo.degree[u] for u, count in ports.items()):
        return {"state": "degree_bound", "centers": roots, "required": max(ports.values())}

    blocked = set(roots) | set(range(m))
    rng = np.random.default_rng([seed, m, 14])
    for attempt in range(config["attempts"]):
        adj = [set(map(int, topo.neighbors(u))) for u in range(topo.n)]
        used = [0] * topo.n
        arms = [[] for _ in roots]
        if attempt:
            rng.shuffle(pairs)
        # Stable sort retains the seeded order for equally direct requests.
        for i, u in sorted(pairs, key=lambda pair: roots[pair[0]] not in adj[pair[1]]):
            path = _path(adj, u, roots[i], blocked, used, config["transit_ports"])
            if path is None:
                break
            for a, b in pairwise(path):
                adj[a].remove(b)
                adj[b].remove(a)
                used[a] += 1
                used[b] += 1
            arms[i].append(path)
        else:
            return {"state": "certified", "centers": roots, "arms": arms, "attempt": attempt + 1}
    return {"state": "unresolved", "centers": roots}


def certificate(topo, m, k, policy, plan, limit):
    """Check a stored witness without relying on the search, and return its physical links."""
    if (policy not in ("inside", "outside") or plan["state"] != "certified"
            or len(plan["arms"]) != k or len(plan["centers"]) != k or k < 1):
        raise ValueError("wrong number of complete stars")
    roots = plan["centers"]
    gpu = set(range(m))
    if policy == "outside" and (len(set(roots)) != k or gpu.intersection(roots)):
        raise ValueError("outside centers must be distinct background racks")
    if policy == "inside" and not set(roots) <= gpu:
        raise ValueError("inside centers must be GPU racks")
    unused = edges(topo)
    reserved = set()
    transit = Counter()
    for root, arms in zip(roots, plan["arms"], strict=True):
        need = gpu - {root}
        for path in arms:
            if (len(path) < 2 or path[0] not in need or path[-1] != root
                    or len(set(path)) != len(path) or (gpu | set(roots)).intersection(path[1:-1])):
                raise ValueError("invalid arm")
            need.remove(path[0])
            transit.update(path[1:-1])
            for a, b in pairwise(path):
                link = (min(a, b), max(a, b))
                if link not in unused:
                    raise ValueError("absent or reused physical link")
                unused.remove(link)
                reserved.add(link)
        if need:
            raise ValueError("missing arm")
    if any(2 * count > limit for count in transit.values()):
        raise ValueError("transit port budget exceeded")
    return reserved


def fabric(config, seed):
    f = config["fabric"]
    return aifabric.rng(f["n"] * f["nics"], f["d"] + f["nics"], f["nics"],
                        seed=seed, placement="per_rack")[0]


def digest(*arrays):
    h = sha256()
    for a in arrays:
        h.update(np.asarray(a, dtype="<i4").tobytes())
    return h.hexdigest()


def prepare(topo, m, policy, config, seed):
    """Materialize the counterfactual graph on the *same* background endpoints."""
    f = config["fabric"]
    k = f["nics"]
    plan = reserve(topo, m, k, policy, config, seed)
    if plan["state"] not in ("baseline", "certified"):
        return plan, None, None
    reserved = (certificate(topo, m, k, policy, plan, config["transit_ports"])
                if policy != "full" else set())
    background = np.arange(topo.n) >= m
    residual = from_edges(topo.n, sorted(edges(topo) - reserved), endpoint=background,
                          capacity=np.where(background, k, 0))
    cfg = spraypoint.SpraypointConfig(p=f["p"], h=f["h"], seed=seed)
    routing = spraypoint.build(residual, cfg)
    report = verify.verify(residual, routing)
    if not report.ok or report.stats["unreachable_endpoint_pairs"]:
        raise ValueError(f"invalid background routes: {report}")
    ports = topo.degree - residual.degree
    plan.update(links=len(reserved), gpu_ports=ports[:m].tolist(),
                peak_background_ports=int(ports[m:].max()),
                routing_sha256=digest(residual.indptr, residual.nbr, routing.destinations, routing.next_hop))
    return plan, residual, routing


def background(topo, seed, m, draw):
    return traffic.permutation(range(m, topo.n), [seed, m, draw, 1400])


def measure(topo, routing, matrix, options):
    lp, split = oversub.lp_split(topo, routing, matrix, **options)
    if lp.status != "Optimal" or lp.timing["solve_s"] >= options["time_limit"]:
        raise RuntimeError(f"background LP {lp.status}, {lp.timing}")
    replay = oversub.split_load(topo, routing, matrix, split)
    return {"traffic_sha256": digest(matrix.src, matrix.dst), "status": lp.status,
            "solve_s": lp.timing["solve_s"], "r": lp.r, "r_feasible": lp.r_feasible,
            "r_dual": 1 / lp.dual_bound, "r_split": replay.r,
            "r_ecmp": oversub.ecmp(topo, routing, matrix).r}


def run(config, log):
    cases = []
    for seed in config["seeds"]:
        topo = fabric(config, seed)
        for m in config["gpu_racks"]:
            for policy in config["policies"]:
                plan, graph, routing = prepare(topo, m, policy, config, seed)
                rows = []
                if graph is not None:
                    for draw in config["permutations"]:
                        matrix = background(topo, seed, m, draw)
                        rows.append({"draw": draw, **measure(graph, routing, matrix, config["lp"])})
                log.info("seed %d, racks %d, %s: %s, links %s, r %s", seed, m, policy,
                         plan["state"], plan.get("links"), [round(x["r_split"], 5) for x in rows])
                cases.append({"seed": seed, "racks": m, "policy": policy, "plan": plan, "rows": rows})
    return {"highs": highspy.Highs().version(), "cases": cases}
