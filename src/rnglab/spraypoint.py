"""Spraypoint routing tables (paper section 5, Definition F.1; phase0/paper-unknowns.md 1.2).

Per destination t every node gets a level: WP0 = N(t), WP1..WPl (each WP(l-1) node
picks p unlabelled neighbours), IR = unlabelled neighbours of WPl, OR = the rest.
Level codes in Routing.level: WP l is l >= 0, and DEST, IR, OR below.

Pointing next hops, at most h per node, distinct (S5):
  WP0 -> t; WP l -> WP(l-1) neighbours;
  IR -> WPl neighbours (s2="wp_last", section 5 rule 3) or any WP1..WPl neighbour
        (s2="any_waypoint", Definition F.1);
  OR -> IR neighbours; an OR node with none (S3) takes the neighbours one BFS step
        closer to IR when s3_fallback is set (section 5 rule 4), else none
        (Definition F.1 read literally). The BFS runs over all nodes or only
        through IR and OR nodes (s3b_bfs_domain).

Fixed choices (unknowns.md S1, S4, S6): WP picks are sequential and disjoint, so a
node picked by one parent is not a candidate for the next (S1a); every random pick
ranks candidates by a splitmix64 hash of (seed, purpose, t, u, w) (S4); the d in
the formula for l is the mean degree (S6). parent_order sets the order in which
WP(l-1) nodes pick: hashed ("random") or by node id ("sorted", the external repo).
"""

import math
from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np

from rnglab.routing import Routing, freeze
from rnglab.topology import Topology

DEST, IR, OR = -1, -2, -3
_UNSET = -4
_ORDER, _WAYPOINT, _NEXT_HOP = 1, 2, 3


@dataclass(frozen=True, kw_only=True)
class SpraypointConfig:
    p: int
    h: int
    seed: int
    s2: Literal["wp_last", "any_waypoint"] = "wp_last"
    s3_fallback: bool = True
    s3b_bfs_domain: Literal["all_nodes", "outer_ring_only"] = "all_nodes"
    parent_order: Literal["random", "sorted"] = "random"

    def __post_init__(self):
        if self.p < 1 or self.h < 1:
            raise ValueError("p and h must be at least 1")
        if self.s2 not in ("wp_last", "any_waypoint"):
            raise ValueError(f"unknown s2 {self.s2!r}")
        if self.s3b_bfs_domain not in ("all_nodes", "outer_ring_only"):
            raise ValueError(f"unknown s3b_bfs_domain {self.s3b_bfs_domain!r}")
        if self.parent_order not in ("random", "sorted"):
            raise ValueError(f"unknown parent_order {self.parent_order!r}")


def num_levels(n: int, d: float, p: int) -> int:
    """l = max(1, ceil(log_p(n / 2d^2))), the smallest l >= 1 with p^l >= n / 2d^2."""
    ratio = n / (2 * d * d)
    if ratio <= p:
        return 1
    if p == 1:
        raise ValueError(f"p=1 never reaches n/2d^2 = {ratio:.3g} > 1")
    return math.ceil(math.log(ratio, p) - 1e-12)


def build(topo: Topology, cfg: SpraypointConfig) -> Routing:
    d = float(topo.degree.mean())
    ell = num_levels(topo.n, d, cfg.p)
    dsts = np.flatnonzero(topo.endpoint)
    level = np.empty((dsts.size, topo.n), dtype=np.int8)
    next_hop = np.full((dsts.size, topo.n, cfg.h), -1, dtype=np.int32)
    for row, t in enumerate(dsts):
        level[row] = _levels(topo, int(t), ell, cfg)
        _pointing(topo, int(t), level[row], ell, cfg, out=next_hop[row])
    dst_index = np.full(topo.n, -1, dtype=np.int32)
    dst_index[dsts] = np.arange(dsts.size, dtype=np.int32)
    meta = {
        "routing": "spraypoint",
        **asdict(cfg),
        "ell": ell,
        "d_for_ell": d,
        "s1": "sequential_disjoint",
        "s4": "splitmix64(seed, purpose, t, u, w)",
        "s5": "distinct",
        "s6": "mean_degree",
        "topology": topo.meta,
    }
    return Routing(level=freeze(level), next_hop=freeze(next_hop), first_hop="all_neighbors",
                   dst_index=freeze(dst_index), meta=meta)


def level_sizes(routing: Routing) -> dict[str, np.ndarray]:
    """Node count per level for each destination row: WP0..WPl, IR, OR."""
    ell = routing.meta["ell"]
    codes = {f"WP{l}": l for l in range(ell + 1)} | {"IR": IR, "OR": OR}
    return {name: (routing.level == code).sum(axis=1) for name, code in codes.items()}


def _levels(topo: Topology, t: int, ell: int, cfg: SpraypointConfig) -> np.ndarray:
    level = np.full(topo.n, _UNSET, dtype=np.int8)
    level[t] = DEST
    frontier = topo.neighbors(t)
    level[frontier] = 0
    for l in range(1, ell + 1):
        if cfg.parent_order == "sorted":
            parents = np.sort(frontier)
        else:
            parents = frontier[np.argsort(_hash(cfg.seed, _ORDER, t, frontier))]
        picked = []
        for v in parents:
            nbrs = topo.neighbors(v)
            cand = nbrs[level[nbrs] == _UNSET]
            if cand.size > cfg.p:
                cand = cand[np.argsort(_hash(cfg.seed, _WAYPOINT, t, v, cand))[: cfg.p]]
            level[cand] = l
            picked.append(cand)
        frontier = np.concatenate([np.empty(0, dtype=np.int32), *picked])
    in_last = np.zeros(topo.n, dtype=bool)
    in_last[frontier] = True
    reached = topo.nbr[in_last[topo.arc_src]]
    level[reached[level[reached] == _UNSET]] = IR
    level[level == _UNSET] = OR
    return level


def _pointing(topo: Topology, t: int, level: np.ndarray, ell: int, cfg: SpraypointConfig, out: np.ndarray) -> None:
    src, dst = topo.arc_src, topo.nbr
    lu, lw = level[src], level[dst]
    cand = ((lu == 0) & (dst == t)) | ((lu >= 1) & (lw == lu - 1))
    cand |= (lu == IR) & ((lw == ell) if cfg.s2 == "wp_last" else (lw >= 1))
    to_ir = (lu == OR) & (lw == IR)
    cand |= to_ir
    if cfg.s3_fallback:
        has_ir = np.zeros(topo.n, dtype=bool)
        has_ir[src[to_ir]] = True
        deep = (lu == OR) & ~has_ir[src]
        if deep.any():
            domain = np.ones(topo.n, dtype=bool) if cfg.s3b_bfs_domain == "all_nodes" else (level == IR) | (level == OR)
            dist = _bfs(topo, level == IR, domain)
            cand |= deep & (dist[dst] == dist[src] - 1)

    arcs = np.flatnonzero(cand)
    u = src[arcs]
    order = np.lexsort((_hash(cfg.seed, _NEXT_HOP, t, u, dst[arcs]), u))
    arcs, u = arcs[order], u[order]
    first = np.ones(u.size, dtype=bool)
    first[1:] = u[1:] != u[:-1]
    group_start = np.maximum.accumulate(np.where(first, np.arange(u.size), 0))
    rank = np.arange(u.size) - group_start
    keep = rank < cfg.h
    out[u[keep], rank[keep]] = dst[arcs[keep]]


def _bfs(topo: Topology, sources: np.ndarray, domain: np.ndarray) -> np.ndarray:
    """Hop distance from the source set, moving only through domain nodes; n + 1 if unreached."""
    dist = np.full(topo.n, topo.n + 1, dtype=np.int64)
    dist[sources] = 0
    frontier = sources.copy()
    step = 0
    while frontier.any():
        step += 1
        reached = topo.nbr[frontier[topo.arc_src]]
        reached = reached[(dist[reached] > step) & domain[reached]]
        dist[reached] = step
        frontier = np.zeros(topo.n, dtype=bool)
        frontier[reached] = True
    return dist


_GOLDEN = np.uint64(0x9E3779B97F4A7C15)
_MIX1 = np.uint64(0xBF58476D1CE4E5B9)
_MIX2 = np.uint64(0x94D049BB133111EB)


def _hash(*parts) -> np.ndarray:
    """splitmix64 chained over the parts; arrays broadcast."""
    h = np.uint64(0)
    with np.errstate(over="ignore"):
        for part in parts:
            x = h ^ np.asarray(part).astype(np.uint64)
            x = x + _GOLDEN
            x = (x ^ (x >> np.uint64(30))) * _MIX1
            x = (x ^ (x >> np.uint64(27))) * _MIX2
            h = x ^ (x >> np.uint64(31))
    return h
