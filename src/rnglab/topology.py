"""Topology: an immutable undirected switch graph stored as directed arcs in CSR form.

Arc a goes from the node u with indptr[u] <= a < indptr[u+1] to nbr[a]; rev[a] is
the arc back. Neighbour slices are sorted by node id, and one arc stands for every parallel
link between its two nodes: arc_capacity[a] counts them, at least 1, the same both ways.
A simple graph has every arc_capacity 1.
"""

from dataclasses import dataclass
from functools import cached_property

import networkx as nx
import numpy as np
import scipy.sparse
import scipy.sparse.csgraph


@dataclass(frozen=True, eq=False)
class Topology:
    n: int
    indptr: np.ndarray  # int32[n+1]
    nbr: np.ndarray  # int32[A], A = 2 * edges
    rev: np.ndarray  # int32[A]
    arc_capacity: np.ndarray  # int32[A], parallel links on the arc's edge, >= 1
    endpoint: np.ndarray  # bool[n], nodes that send and receive traffic (ToRs)
    capacity: np.ndarray  # float64[n], endpoint send rate in link units; an RNG ToR sends d
    meta: dict  # generator name, arguments, seed

    @cached_property
    def degree(self) -> np.ndarray:
        return np.diff(self.indptr)

    @cached_property
    def link_degree(self) -> np.ndarray:
        """int64[n], links at each node with parallel links counted; degree on a simple graph."""
        return np.bincount(self.arc_src, weights=self.arc_capacity, minlength=self.n).astype(np.int64)

    @cached_property
    def arc_src(self) -> np.ndarray:
        """int32[A], the tail node of each arc."""
        return np.repeat(np.arange(self.n, dtype=np.int32), self.degree)

    def neighbors(self, u: int) -> np.ndarray:
        return self.nbr[self.indptr[u] : self.indptr[u + 1]]


def from_edges(n: int, edges, *, endpoint=None, capacity=None, meta: dict | None = None) -> Topology:
    """Build a Topology from undirected links (u, v). A repeated link is a parallel link and adds
    1 to the capacity of both arcs; self-loops are rejected. capacity defaults to each node's
    link count."""
    edges = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    u, v = edges[:, 0], edges[:, 1]
    if edges.size and (edges.min() < 0 or edges.max() >= n):
        raise ValueError("edge endpoint outside 0..n-1")
    if np.any(u == v):
        raise ValueError("self-loop")
    keys, links = np.unique(np.concatenate([u * n + v, v * n + u]), return_counts=True)
    src, dst = np.divmod(keys, n)
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(np.bincount(src, minlength=n), out=indptr[1:])
    rev = np.searchsorted(keys, dst * n + src)
    endpoint = np.ones(n, dtype=bool) if endpoint is None else np.asarray(endpoint, dtype=bool)
    if capacity is None:
        capacity = np.bincount(src, weights=links, minlength=n)
    return Topology(
        n=n,
        indptr=_frozen(indptr, np.int32),
        nbr=_frozen(dst, np.int32),
        rev=_frozen(rev, np.int32),
        arc_capacity=_frozen(links, np.int32),
        endpoint=_frozen(endpoint, bool),
        capacity=_frozen(capacity, np.float64),
        meta=dict(meta or {}),
    )


def random_regular(n: int, d: int, seed: int) -> Topology:
    """A random simple d-regular graph, every node a ToR endpoint with capacity d.

    networkx's generator is asymptotically uniform only for d = O(n^(1/3 - eps));
    n=1000, d=64 is outside that range (phase0/ext-spraypoint-flow-bypass.md section 7).
    """
    graph = nx.random_regular_graph(d, n, seed=seed)
    meta = {"generator": "networkx.random_regular_graph", "n": n, "d": d, "seed": seed}
    return from_edges(n, list(graph.edges()), meta=meta)


def configuration_model(n: int, d: int, seed: int) -> Topology:
    """A configuration-model pairing of d stubs per node, self-loops dropped and parallel
    edges merged, so degrees fall a little below d (about 62 at n=1000, d=64).

    The paper models its graphs as configuration-model graphs (appendix D, p.19). This is
    one way a simulator can build them at d=64, where rejecting non-simple pairings never
    succeeds. Whether the paper merged parallel edges is unknown.
    """
    graph = nx.Graph(nx.configuration_model([d] * n, seed=seed))
    graph.remove_edges_from(nx.selfloop_edges(graph))
    meta = {"generator": "networkx.configuration_model, loops dropped, multi-edges merged", "n": n, "d": d, "seed": seed}
    return from_edges(n, list(graph.edges()), meta=meta)


def is_simple(topo: Topology) -> bool:
    """No self arcs, no repeated arcs, no parallel links, and every arc's rev is its reverse."""
    src = topo.arc_src
    sorted_slices = np.all((np.diff(topo.nbr) > 0) | (np.diff(src) != 0))
    return bool(
        not np.any(topo.nbr == src)
        and np.all(topo.arc_capacity == 1)
        and sorted_slices
        and np.array_equal(topo.nbr[topo.rev], src)
        and np.array_equal(topo.rev[topo.rev], np.arange(topo.nbr.size))
    )


def arc_index(topo: Topology, tails, heads) -> np.ndarray:
    """int64, the broadcast shape of tails and heads: the arc from each tail to each head. A
    pair that is not an arc maps to an arbitrary arc; callers mask it."""
    keys = topo.arc_src.astype(np.int64) * topo.n + topo.nbr
    query = np.asarray(tails, dtype=np.int64) * topo.n + np.asarray(heads, dtype=np.int64)
    return np.minimum(np.searchsorted(keys, query), keys.size - 1)


def adjacency(topo: Topology) -> scipy.sparse.csr_array:
    """The multigraph adjacency matrix: entry (u, v) counts the links between u and v."""
    data = topo.arc_capacity.astype(np.float64)
    return scipy.sparse.csr_array((data, topo.nbr, topo.indptr), shape=(topo.n, topo.n))


def distance_profile(topo: Topology) -> dict:
    """Hop distances over ordered node pairs s != t.

    histogram[k] counts pairs at k hops (histogram[0] is 0). diameter and mean are
    None when the graph is disconnected.
    """
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True)
    off_diagonal = ~np.eye(topo.n, dtype=bool)
    finite = np.isfinite(dist) & off_diagonal
    hops = dist[finite].astype(np.int64)
    histogram = np.bincount(hops, minlength=1)
    pairs = topo.n * (topo.n - 1)
    connected = bool(finite.sum() == pairs)
    return {
        "connected": connected,
        "diameter": int(hops.max()) if connected and pairs else None,
        "mean": float(hops.mean()) if connected and pairs else None,
        "histogram": histogram.tolist(),
        "fraction": (histogram / pairs).tolist(),
    }


def spectral_gap(topo: Topology) -> dict:
    """Adjacency spectrum summary. gap = lambda1 - max(|lambda2|, |lambda_min|).

    ramanujan_bound is 2*sqrt(d-1) with d the mean link degree; a random d-regular graph
    has lambda close to it (Friedman 2008, paper reference [12]).
    """
    eig = np.linalg.eigvalsh(adjacency(topo).toarray())
    lam = max(abs(eig[-2]), abs(eig[0]))
    return {
        "lambda1": float(eig[-1]),
        "lambda2": float(eig[-2]),
        "lambda_min": float(eig[0]),
        "lambda": float(lam),
        "gap": float(eig[-1] - lam),
        "ramanujan_bound": float(2 * np.sqrt(topo.link_degree.mean() - 1)),
    }


def _frozen(values, dtype) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array
