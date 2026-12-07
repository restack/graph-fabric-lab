"""Topology: an immutable undirected switch graph stored as directed arcs in CSR form.

Arc a goes from the node u with indptr[u] <= a < indptr[u+1] to nbr[a]; rev[a] is
the arc back. Every arc has capacity 1. Neighbour slices are sorted by node id.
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
    endpoint: np.ndarray  # bool[n], nodes that send and receive traffic (ToRs)
    capacity: np.ndarray  # float64[n], endpoint send rate in arc units; an RNG ToR sends d
    meta: dict  # generator name, arguments, seed

    @cached_property
    def degree(self) -> np.ndarray:
        return np.diff(self.indptr)

    @cached_property
    def arc_src(self) -> np.ndarray:
        """int32[A], the tail node of each arc."""
        return np.repeat(np.arange(self.n, dtype=np.int32), self.degree)

    def neighbors(self, u: int) -> np.ndarray:
        return self.nbr[self.indptr[u] : self.indptr[u + 1]]


def from_edges(n: int, edges, *, endpoint=None, capacity=None, meta: dict | None = None) -> Topology:
    """Build a Topology from undirected edges (u, v). Rejects self-loops and repeated edges."""
    edges = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    u, v = edges[:, 0], edges[:, 1]
    if edges.size and (edges.min() < 0 or edges.max() >= n):
        raise ValueError("edge endpoint outside 0..n-1")
    if np.any(u == v):
        raise ValueError("self-loop")
    src = np.concatenate([u, v])
    dst = np.concatenate([v, u])
    order = np.lexsort((dst, src))
    src, dst = src[order], dst[order]
    keys = src * n + dst
    if np.any(keys[1:] == keys[:-1]):
        raise ValueError("repeated edge")
    indptr = np.zeros(n + 1, dtype=np.int64)
    np.cumsum(np.bincount(src, minlength=n), out=indptr[1:])
    rev = np.searchsorted(keys, dst * n + src)
    degree = np.diff(indptr)
    endpoint = np.ones(n, dtype=bool) if endpoint is None else np.asarray(endpoint, dtype=bool)
    capacity = degree.astype(np.float64) if capacity is None else np.asarray(capacity, dtype=np.float64)
    return Topology(
        n=n,
        indptr=_frozen(indptr, np.int32),
        nbr=_frozen(dst, np.int32),
        rev=_frozen(rev, np.int32),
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
    """No self arcs, no repeated arcs, and every arc's rev is its reverse."""
    src = topo.arc_src
    sorted_slices = np.all((np.diff(topo.nbr) > 0) | (np.diff(src) != 0))
    return bool(
        not np.any(topo.nbr == src)
        and sorted_slices
        and np.array_equal(topo.nbr[topo.rev], src)
        and np.array_equal(topo.rev[topo.rev], np.arange(topo.nbr.size))
    )


def adjacency(topo: Topology) -> scipy.sparse.csr_array:
    data = np.ones(topo.nbr.size, dtype=np.float64)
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

    ramanujan_bound is 2*sqrt(d-1) with d the mean degree; a random d-regular graph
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
        "ramanujan_bound": float(2 * np.sqrt(topo.degree.mean() - 1)),
    }


def _frozen(values, dtype) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array
