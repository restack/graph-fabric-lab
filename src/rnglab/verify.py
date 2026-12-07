"""Check a Routing against its rules, re-deriving them from the Topology.

Every routing: next hops are neighbours, distinct, -1 padded at the tail; the
destination has none and every other node that has a path to it has at least one; each
per-destination pointing graph is a DAG. A node with no path to t at all (a graph that a
failure split) is a fact of the topology, not a routing fault: it is counted in
stats["unreachable_nodes"] and stats["unreachable_endpoint_pairs"] instead.

Shortest path (meta["routing"] == "shortest_path") also: level is the hop distance (-1 if
none) and the next hops are exactly the neighbours one hop closer.

Spraypoint (meta["routing"] == "spraypoint") also: WP0 = N(t); every WP l node has
a WP(l-1) neighbour and |WP l| <= p |WP(l-1)|; IR nodes touch WPl and OR nodes do
not; each node's next hops lie in the candidate set its level allows and number
min(h, candidates); a WP l node is exactly l+1 pointing hops from t, an IR node
l+2 under s2="wp_last".
"""

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse
import scipy.sparse.csgraph

from rnglab.routing import Routing
from rnglab.spraypoint import DEST, IR, OR
from rnglab.topology import Topology, adjacency

MAX_EXAMPLES = 20


@dataclass
class Report:
    violations: dict[str, int] = field(default_factory=dict)  # check -> offending (destination, node) count
    examples: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(self.violations.values())

    def flag(self, check: str, t: int, nodes) -> None:
        nodes = np.atleast_1d(nodes)
        if nodes.size == 0:
            return
        self.violations[check] = self.violations.get(check, 0) + int(nodes.size)
        if len(self.examples) < MAX_EXAMPLES:
            self.examples.append(f"{check}: t={t} nodes {nodes[:5].tolist()}")


def verify(topo: Topology, routing: Routing) -> Report:
    report = Report()
    depths = pointing_depths(routing)
    _check_generic(topo, routing, depths, report)
    if routing.meta.get("routing") == "spraypoint":
        _check_spraypoint(topo, routing, depths, report)
    if routing.meta.get("routing") == "shortest_path":
        _check_shortest_path(topo, routing, report)
    return report


def pointing_depths(routing: Routing) -> tuple[np.ndarray, np.ndarray, bool]:
    """Fewest and most pointing hops from each node to each destination row.

    Returns (shortest, longest, acyclic). A node with no next hop gets 0; the
    destination gets 0. When acyclic is False the depths are not meaningful.
    """
    rows, n, _ = routing.next_hop.shape
    valid = routing.next_hop >= 0
    targets = np.where(valid, routing.next_hop, n)
    has_any = valid.any(axis=2)
    row_index = np.arange(rows)[:, None, None]
    shortest = np.zeros((rows, n + 1), dtype=np.int64)
    longest = np.zeros((rows, n + 1), dtype=np.int64)
    for _ in range(n + 1):
        lo = np.where(valid, shortest[row_index, targets], np.iinfo(np.int64).max).min(axis=2)
        hi = np.where(valid, longest[row_index, targets], -1).max(axis=2)
        new_short = np.where(has_any, lo + 1, 0)
        new_long = np.where(has_any, hi + 1, 0)
        if np.array_equal(new_long, longest[:, :n]) and np.array_equal(new_short, shortest[:, :n]):
            return shortest[:, :n], longest[:, :n], True
        shortest[:, :n], longest[:, :n] = new_short, new_long
    return shortest[:, :n], longest[:, :n], False


def _check_generic(topo: Topology, routing: Routing, depths, report: Report) -> None:
    nh = routing.next_hop
    rows, n, _ = nh.shape
    dsts = routing.destinations
    if n != topo.n or rows != dsts.size or routing.level.shape != (rows, n):
        raise ValueError("Routing shape does not match the Topology")
    if routing.first_hop not in ("all_neighbors", "next_hop"):
        report.flag("first_hop", -1, np.array([0]))
    if not np.array_equal(dsts, np.flatnonzero(topo.endpoint)):
        report.flag("dst_index", -1, np.setxor1d(dsts, np.flatnonzero(topo.endpoint)))

    valid = nh >= 0
    arc_keys = topo.arc_src.astype(np.int64) * n + topo.nbr
    _, component = scipy.sparse.csgraph.connected_components(adjacency(topo), directed=False)
    endpoints = np.flatnonzero(topo.endpoint)
    report.stats["unreachable_nodes"] = int(sum((component != component[t]).sum() for t in dsts))
    report.stats["unreachable_endpoint_pairs"] = int(sum((component[endpoints] != component[t]).sum() for t in dsts))
    for row, t in enumerate(dsts):
        hops, ok = nh[row], valid[row]
        report.flag("padding", t, np.flatnonzero((ok[:, 1:] & ~ok[:, :-1]).any(axis=1)))
        report.flag("out_of_range", t, np.flatnonzero(((hops < -1) | (hops >= n)).any(axis=1)))
        u_idx, j_idx = np.nonzero(ok)
        keys = u_idx.astype(np.int64) * n + hops[u_idx, j_idx]
        pos = np.minimum(np.searchsorted(arc_keys, keys), arc_keys.size - 1)
        report.flag("not_neighbor", t, np.unique(u_idx[arc_keys[pos] != keys]))
        ordered = np.sort(np.where(ok, hops, -1 - np.arange(hops.shape[1])), axis=1)
        report.flag("duplicate", t, np.flatnonzero((ordered[:, 1:] == ordered[:, :-1]).any(axis=1)))
        report.flag("destination_has_next_hop", t, np.array([t])[ok[t].any(keepdims=True)])
        missing = ~ok.any(axis=1) & (component == component[t])
        missing[t] = False
        report.flag("no_next_hop", t, np.flatnonzero(missing))

    _, longest, acyclic = depths
    if not acyclic:
        report.flag("cycle", -1, np.array([0]))
    report.stats["max_pointing_hops"] = int(longest.max()) if acyclic else None


def _check_spraypoint(topo: Topology, routing: Routing, depths, report: Report) -> None:
    meta = routing.meta
    p, h, ell = meta["p"], meta["h"], meta["ell"]
    src, dst = topo.arc_src.astype(np.int64), topo.nbr
    shortest, longest, acyclic = depths
    deep_or = 0
    or_nodes = 0
    for row, t in enumerate(routing.destinations):
        level = routing.level[row].astype(np.int64)
        nbr_t = topo.neighbors(t)
        codes_ok = (level == DEST) == (np.arange(topo.n) == t)
        codes_ok &= (level == IR) | (level == OR) | ((level >= -1) & (level <= ell))
        report.flag("level_code", t, np.flatnonzero(~codes_ok))
        report.flag("wp0", t, np.setxor1d(np.flatnonzero(level == 0), nbr_t))

        lu, lw = level[src], level[dst]
        touches = _any_per_node(topo, (lu >= 1) & (lw == lu - 1))
        report.flag("wp_without_parent", t, np.flatnonzero((level >= 1) & ~touches))
        for l in range(1, ell + 1):
            if (level == l).sum() > p * (level == l - 1).sum():
                report.flag("wp_size", t, np.flatnonzero(level == l))
        touches_last = _any_per_node(topo, lw == ell)
        report.flag("ir_not_touching_wp_last", t, np.flatnonzero((level == IR) & ~touches_last))
        report.flag("or_touching_wp_last", t, np.flatnonzero((level == OR) & touches_last))

        cand = ((lu == 0) & (dst == t)) | ((lu >= 1) & (lw == lu - 1))
        cand |= (lu == IR) & ((lw == ell) if meta["s2"] == "wp_last" else (lw >= 1))
        to_ir = (lu == OR) & (lw == IR)
        has_ir = _any_per_node(topo, to_ir)
        deep = (level == OR) & ~has_ir
        or_nodes += int((level == OR).sum())
        deep_or += int(deep.sum())
        cand |= to_ir
        if meta["s3_fallback"] and deep.any():
            if meta["s3b_bfs_domain"] == "all_nodes":
                domain = np.ones(topo.n, dtype=bool)
            else:
                domain = (level == IR) | (level == OR)
            dist = _distance_to(topo, level == IR, domain)
            cand |= deep[src] & (dist[dst] == dist[src] - 1)

        allowed = src[cand] * topo.n + dst[cand]
        hops = routing.next_hop[row]
        ok = hops >= 0
        u_idx, j_idx = np.nonzero(ok)
        keys = u_idx * topo.n + hops[u_idx, j_idx]
        report.flag("next_hop_rule", t, np.unique(u_idx[~np.isin(keys, allowed)]))
        expected = np.minimum(h, np.bincount(src[cand], minlength=topo.n))
        expected[t] = 0
        report.flag("next_hop_count", t, np.flatnonzero(ok.sum(axis=1) != expected))

        if acyclic:
            wp = level >= 0
            exact = wp & ((shortest[row] != level + 1) | (longest[row] != level + 1))
            report.flag("wp_hops", t, np.flatnonzero(exact))
            if meta["s2"] == "wp_last":
                ir = level == IR
                report.flag("ir_hops", t, np.flatnonzero(ir & ((shortest[row] != ell + 2) | (longest[row] != ell + 2))))
    report.stats["or_nodes"] = or_nodes
    report.stats["or_without_ir_neighbor"] = deep_or


def _check_shortest_path(topo: Topology, routing: Routing, report: Report) -> None:
    dsts = routing.destinations
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True, indices=dsts).reshape(dsts.size, topo.n)
    src, dst = topo.arc_src.astype(np.int64), topo.nbr
    for row, t in enumerate(dsts):
        d = dist[row]
        report.flag("level_not_distance", t, np.flatnonzero(routing.level[row] != np.where(np.isfinite(d), d, -1)))
        closer = np.isfinite(d[src]) & (d[dst] == d[src] - 1)
        hops = routing.next_hop[row]
        u_idx, j_idx = np.nonzero(hops >= 0)
        given = u_idx * topo.n + hops[u_idx, j_idx]
        report.flag("next_hop_not_closer", t, np.unique(u_idx[~np.isin(given, src[closer] * topo.n + dst[closer])]))
        report.flag("closer_neighbour_missing", t,
                    np.flatnonzero((hops >= 0).sum(axis=1) != np.bincount(src[closer], minlength=topo.n)))


def _any_per_node(topo: Topology, arc_mask: np.ndarray) -> np.ndarray:
    out = np.zeros(topo.n, dtype=bool)
    out[topo.arc_src[arc_mask]] = True
    return out


def _distance_to(topo: Topology, sources: np.ndarray, domain: np.ndarray) -> np.ndarray:
    """Hop distance to the source set through domain nodes, via a virtual root; n + 1 if unreached."""
    n = topo.n
    src, dst = topo.arc_src, topo.nbr
    inside = domain[src] & domain[dst]
    rows = np.concatenate([src[inside], np.full(sources.sum(), n)])
    cols = np.concatenate([dst[inside], np.flatnonzero(sources)])
    graph = scipy.sparse.csr_array((np.ones(rows.size), (rows, cols)), shape=(n + 1, n + 1))
    dist = scipy.sparse.csgraph.shortest_path(graph, directed=True, unweighted=True, indices=n)[:n] - 1
    return np.where(np.isfinite(dist), dist, n + 1).astype(np.int64)
