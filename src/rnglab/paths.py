"""Path length distributions, per-pair min cuts and forwarding entry counts over a Routing,
and the k-shortest-paths comparison (paper §3, §9.2, appendix F).

Path length weighting: every ordered endpoint pair (s, t), s != t, counts once. Within a pair
the first hop is uniform over the links of s (first_hop="all_neighbors") or over the links to
next_hop[t, s] ("next_hop"), and every later hop is uniform over the links to the node's next
hops; a neighbour behind c parallel links counts c times. On a simple graph links and
neighbours are the same. Path length counts every hop, the spray hop included.
"""

import itertools

import networkx as nx
import numpy as np
import scipy.sparse
import scipy.sparse.csgraph

from rnglab.routing import Routing
from rnglab.topology import Topology, adjacency, arc_index

WEIGHTING = (
    "each ordered endpoint pair (s, t), s != t, weight 1; first hop uniform over the "
    "links of s (all_neighbors) or over the links to next_hop[t, s] (next_hop); each later hop "
    "uniform over the links to the node's next hops"
)


def pointing_hop_pmf(topo: Topology, routing: Routing) -> np.ndarray:
    """float64[n_dst, n, H+1]: probability that a packet at node u reaches the
    destination of row r in exactly k pointing hops. Mass that never arrives (a dead
    end, or a cycle cut off after n hops) is missing from the sum."""
    rows, n, _ = routing.next_hop.shape
    valid = routing.next_hop >= 0
    targets = np.where(valid, routing.next_hop, n)
    links = np.where(valid, topo.arc_capacity[arc_index(topo, np.arange(n)[None, :, None], targets)], 0)
    share = np.divide(links, links.sum(axis=2, keepdims=True), out=np.zeros(links.shape),
                      where=valid.any(axis=2, keepdims=True))
    row_index = np.arange(rows)[:, None, None]
    current = np.zeros((rows, n + 1))
    current[np.arange(rows), routing.destinations] = 1.0
    steps = [current[:, :n].copy()]
    for _ in range(n):
        current[:, :n] = (current[row_index, targets] * share).sum(axis=2)
        if not current.any():
            break
        steps.append(current[:, :n].copy())
    return np.stack(steps, axis=2)


def path_length_pmf(topo: Topology, routing: Routing) -> np.ndarray:
    """float64[L+1]: fraction of paths of each hop count, per the module's weighting.
    Sums to 1 unless some paths never arrive."""
    pmf = pointing_hop_pmf(topo, routing)
    rows = routing.destinations.size
    endpoint = topo.endpoint.astype(np.float64)
    if routing.first_hop == "all_neighbors":
        # reach[x] = sum over endpoint sources s next to x of links(s, x) / link_degree(s); then drop s = t.
        spray = np.divide(1.0, topo.link_degree, out=np.zeros(topo.n), where=topo.link_degree > 0)
        reach = adjacency(topo) @ (endpoint * spray)
        totals = np.einsum("x,rxk->rk", reach, pmf)
        own = np.stack([spray[t] * topo.arc_capacity[topo.indptr[t]:topo.indptr[t + 1]] @ pmf[r, topo.neighbors(t)]
                        for r, t in enumerate(routing.destinations)])
        totals = np.concatenate([np.zeros((rows, 1)), totals - own], axis=1)
    else:
        totals = np.einsum("x,rxk->rk", endpoint, pmf)
        totals[:, 0] -= 1.0  # the pair s = t
    pairs = rows * (endpoint.sum() - 1)
    return totals.sum(axis=0) / pairs


def min_cut(topo: Topology, routing: Routing, sources, targets) -> np.ndarray:
    """int64[m]: the s-t min cut of each pair's routing graph, the number of link-disjoint
    paths the routing offers from s to t (paper §9.2; Definition F.2 for Spraypoint).

    The graph is the union of s's first-hop arcs (every neighbour under "all_neighbors",
    else next_hop[t, s]) and every node's next-hop arcs toward t, each distinct directed
    arc with its capacity, the parallel links it stands for (1 on a simple graph). Arcs the
    source cannot reach add nothing. Every t must be a destination of the routing, and s != t.
    """
    sources = np.asarray(sources, dtype=np.int64)
    targets = np.asarray(targets, dtype=np.int64)
    out = np.empty(sources.size, dtype=np.int64)
    order = np.argsort(targets, kind="stable")
    bounds = np.flatnonzero(np.diff(targets[order])) + 1
    for group in np.split(order, bounds) if order.size else []:
        t = int(targets[group[0]])
        row = routing.dst_index[t]
        if row < 0:
            raise ValueError(f"node {t} is not a destination of the routing")
        hops = routing.next_hop[row]
        tails, slot = np.nonzero(hops >= 0)
        heads = hops[tails, slot]
        for i in group:
            s = int(sources[i])
            first = topo.neighbors(s) if routing.first_hop == "all_neighbors" else hops[s][hops[s] >= 0]
            out[i] = _max_flow(topo, np.concatenate([tails, np.full(first.size, s)]),
                               np.concatenate([heads, first]), s, t)
    return out


def k_shortest(topo: Topology, sources, targets, ks, ties: str = "yen", seed: int = 0) -> dict[int, dict[str, np.ndarray]]:
    """The k shortest loopless paths per pair, fewest hops first, for each k in ks.

    `ties` picks among paths of equal length, which the paper leaves open:
      "yen": Yen's algorithm in networkx's order (shortest_simple_paths); every k takes
             a prefix of the largest k's paths.
      "uniform": every path shorter than the k-th shortest, plus a uniform random subset
             of the paths of that length, drawn from (seed, s, t).

    Returns {k: {"min_cut", "routers", "paths"}}, int64[m] each: the s-t max flow over the
    union of the paths' directed arcs (each with its parallel links), the routers summed over the
    paths (a path of L hops traverses L + 1 routers), and the number of paths found, which
    is below k only when fewer loopless paths exist.
    """
    if ties not in ("yen", "uniform"):
        raise ValueError(f"unknown ties {ties!r}")
    ks = sorted(set(ks))
    graph = nx.Graph()
    graph.add_nodes_from(range(topo.n))
    graph.add_edges_from(zip(topo.arc_src.tolist(), topo.nbr.tolist()))
    sources = np.asarray(sources, dtype=np.int64)
    targets = np.asarray(targets, dtype=np.int64)
    out = {k: {key: np.empty(sources.size, dtype=np.int64) for key in ("min_cut", "routers", "paths")} for k in ks}
    for i, (s, t) in enumerate(zip(sources.tolist(), targets.tolist())):
        if ties == "yen":
            paths = list(itertools.islice(nx.shortest_simple_paths(graph, s, t), ks[-1]))
            chosen_by_k = {k: paths[:k] for k in ks}
        else:
            chosen_by_k = _uniform_ties(topo, s, t, ks, np.random.default_rng([seed, s, t]))
        for k, chosen in chosen_by_k.items():
            tails = np.concatenate([p[:-1] for p in chosen])
            heads = np.concatenate([p[1:] for p in chosen])
            out[k]["min_cut"][i] = _max_flow(topo, tails, heads, s, t)
            out[k]["routers"][i] = sum(len(p) for p in chosen)
            out[k]["paths"][i] = len(chosen)
    return out


def _uniform_ties(topo: Topology, s: int, t: int, ks: list[int], rng) -> dict[int, list[list[int]]]:
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True, indices=t)
    if not np.isfinite(dist[s]):
        raise ValueError(f"no path from {s} to {t}")
    layers, found, length = [], 0, int(dist[s])
    while found < ks[-1] and length < topo.n:
        layers.append(_paths_of_length(topo, dist, s, t, length))
        found += len(layers[-1])
        length += 1
    chosen_by_k = {}
    for k in ks:
        chosen = []
        for layer in layers:
            need = k - len(chosen)
            if need <= 0:
                break
            if len(layer) > need:
                layer = [layer[j] for j in np.sort(rng.choice(len(layer), size=need, replace=False))]
            chosen += layer
        chosen_by_k[k] = chosen
    return chosen_by_k


def _paths_of_length(topo: Topology, dist: np.ndarray, s: int, t: int, length: int) -> list[list[int]]:
    """Every simple s-t path of exactly `length` hops; dist[v] is v's hop distance to t."""
    out, path = [], [s]
    on_path = {s}

    def extend(u: int, left: int) -> None:
        if left == 0:
            out.append(list(path))
            return
        for v in topo.neighbors(u).tolist():
            if v in on_path or dist[v] > left - 1 or (v == t) != (left == 1):
                continue
            path.append(v)
            on_path.add(v)
            extend(v, left - 1)
            on_path.discard(v)
            path.pop()

    extend(s, length)
    return out


def k_shortest_entries(n: int, routers) -> float:
    """Mean forwarding entries per router under k-shortest-paths routing, counted as in
    the paper's §3 (4kn^2 entries over n routers): each of the k paths of every ordered
    pair puts one entry in every router it traverses. `routers` is k_shortest's per-pair
    router sum over a uniform sample of ordered pairs, so the total is n(n-1) times its
    mean and the per-router mean is (n-1) times it."""
    return (n - 1) * float(np.mean(routers))


def next_hop_entries(routing: Routing) -> np.ndarray:
    """int64[n_dst]: next-hop entries all routers hold toward each destination row, one
    per (router, next hop); the destination holds none. The mean over every destination
    is the mean per router, and a uniform sample of destinations estimates it."""
    return (routing.next_hop >= 0).sum(axis=(1, 2))


def _max_flow(topo: Topology, tails: np.ndarray, heads: np.ndarray, s: int, t: int) -> int:
    """s-t max flow over the distinct arcs (tails, heads), each with its capacity (repeated arcs count once)."""
    n = topo.n
    keys = np.unique(np.asarray(tails, dtype=np.int64) * n + heads)
    tail, head = np.divmod(keys, n)
    capacity = topo.arc_capacity[arc_index(topo, tail, head)]
    graph = scipy.sparse.csr_array((capacity, (tail, head)), shape=(n, n))
    return int(scipy.sparse.csgraph.maximum_flow(graph, s, t).flow_value)
