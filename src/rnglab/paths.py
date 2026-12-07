"""Path length distributions, per-pair min cuts and forwarding entry counts over a Routing,
and the k-shortest-paths comparison (paper §3, §9.2, appendix F).

Path length weighting: every ordered endpoint pair (s, t), s != t, counts once. Within a pair
the first hop is uniform over the neighbours of s (first_hop="all_neighbors") or
over next_hop[t, s] ("next_hop"), and every later hop is uniform over the node's
next hops. Path length counts every hop, the spray hop included.
"""

import itertools

import networkx as nx
import numpy as np
import scipy.sparse
import scipy.sparse.csgraph

from rnglab.routing import Routing
from rnglab.topology import Topology, adjacency

WEIGHTING = (
    "each ordered endpoint pair (s, t), s != t, weight 1; first hop uniform over the "
    "neighbours of s (all_neighbors) or over next_hop[t, s] (next_hop); each later hop "
    "uniform over the node's next hops"
)


def pointing_hop_pmf(routing: Routing) -> np.ndarray:
    """float64[n_dst, n, H+1]: probability that a packet at node u reaches the
    destination of row r in exactly k pointing hops. Mass that never arrives (a dead
    end, or a cycle cut off after n hops) is missing from the sum."""
    rows, n, _ = routing.next_hop.shape
    valid = routing.next_hop >= 0
    targets = np.where(valid, routing.next_hop, n)
    share = np.divide(1.0, valid.sum(axis=2), out=np.zeros((rows, n)), where=valid.any(axis=2))
    row_index = np.arange(rows)[:, None, None]
    current = np.zeros((rows, n + 1))
    current[np.arange(rows), routing.destinations] = 1.0
    steps = [current[:, :n].copy()]
    for _ in range(n):
        current[:, :n] = current[row_index, targets].sum(axis=2) * share
        if not current.any():
            break
        steps.append(current[:, :n].copy())
    return np.stack(steps, axis=2)


def path_length_pmf(topo: Topology, routing: Routing) -> np.ndarray:
    """float64[L+1]: fraction of paths of each hop count, per the module's weighting.
    Sums to 1 unless some paths never arrive."""
    pmf = pointing_hop_pmf(routing)
    rows = routing.destinations.size
    endpoint = topo.endpoint.astype(np.float64)
    if routing.first_hop == "all_neighbors":
        # reach[x] = sum over endpoint sources s next to x of 1/deg(s); then drop s = t.
        reach = adjacency(topo) @ (endpoint / topo.degree)
        totals = np.einsum("x,rxk->rk", reach, pmf)
        own = np.stack([pmf[r, topo.neighbors(t)].mean(axis=0) for r, t in enumerate(routing.destinations)])
        totals = np.concatenate([np.zeros((rows, 1)), totals - own], axis=1)
    else:
        totals = np.einsum("x,rxk->rk", endpoint, pmf)
        totals[:, 0] -= 1.0  # the pair s = t
    pairs = rows * (endpoint.sum() - 1)
    return totals.sum(axis=0) / pairs


def min_cut(topo: Topology, routing: Routing, sources, targets) -> np.ndarray:
    """int64[m]: the s-t min cut of each pair's routing graph, the number of arc-disjoint
    paths the routing offers from s to t (paper §9.2; Definition F.2 for Spraypoint).

    The graph is the union of s's first-hop arcs (every neighbour under "all_neighbors",
    else next_hop[t, s]) and every node's next-hop arcs toward t, each distinct directed
    arc with capacity 1. Arcs the source cannot reach add nothing. Every t must be a
    destination of the routing, and s != t.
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
            out[i] = _max_flow(topo.n, np.concatenate([tails, np.full(first.size, s)]),
                               np.concatenate([heads, first]), s, t)
    return out


def k_shortest(topo: Topology, sources, targets, ks) -> dict[int, dict[str, np.ndarray]]:
    """Yen's k shortest loopless paths per pair (networkx shortest_simple_paths, fewest
    hops first, equal lengths in networkx's order); each k in ks takes the first k paths.

    Returns {k: {"min_cut", "routers", "paths"}}, int64[m] each: the s-t max flow over the
    union of the paths' directed arcs (capacity 1 per arc), the routers summed over the
    paths (a path of L hops traverses L + 1 routers), and the number of paths found, which
    is below k only when fewer loopless paths exist.
    """
    ks = sorted(set(ks))
    graph = nx.Graph()
    graph.add_nodes_from(range(topo.n))
    graph.add_edges_from(zip(topo.arc_src.tolist(), topo.nbr.tolist()))
    sources = np.asarray(sources, dtype=np.int64)
    targets = np.asarray(targets, dtype=np.int64)
    out = {k: {key: np.empty(sources.size, dtype=np.int64) for key in ("min_cut", "routers", "paths")} for k in ks}
    for i, (s, t) in enumerate(zip(sources.tolist(), targets.tolist())):
        paths = list(itertools.islice(nx.shortest_simple_paths(graph, s, t), ks[-1]))
        for k in ks:
            chosen = paths[:k]
            tails = np.concatenate([p[:-1] for p in chosen])
            heads = np.concatenate([p[1:] for p in chosen])
            out[k]["min_cut"][i] = _max_flow(topo.n, tails, heads, s, t)
            out[k]["routers"][i] = sum(len(p) for p in chosen)
            out[k]["paths"][i] = len(chosen)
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


def _max_flow(n: int, tails: np.ndarray, heads: np.ndarray, s: int, t: int) -> int:
    """s-t max flow with capacity 1 on each distinct arc (repeated arcs count once)."""
    keys = np.unique(np.asarray(tails, dtype=np.int64) * n + heads)
    graph = scipy.sparse.csr_array((np.ones(keys.size, dtype=np.int32), (keys // n, keys % n)), shape=(n, n))
    return int(scipy.sparse.csgraph.maximum_flow(graph, s, t).flow_value)
