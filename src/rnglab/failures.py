"""Failures as a pure function from a Topology to a degraded Topology (Phase 2).

A failure removes links. fail(topo, links=, nodes=) returns a new Topology without them:

- links: arc ids, one entry per failed physical link. Either arc of a link names it, and an arc
  that appears c times fails c of its parallel links. `physical_links(topo)` lists every link
  once, so a uniform sample from it is a random link failure.
- nodes: node ids. Every link at a failed node fails, and the node stays in the id space with
  degree 0, no longer an endpoint and with capacity 0, so it neither sends nor receives.

Correlated units map to these two: a ShuffleBox port, box or panel through
`shufflebox.lost_links`, a room as its panel's links plus its routers as nodes, a fat-tree
aggregation switch, spine or pod as nodes.

An arc left with no link is dropped, so arc ids change; index anything per arc by the base
topology. The routing is rebuilt on the result with the same builder (`shortest.build`,
`spraypoint.build`): the state after the link-state protocol converges. A surviving endpoint that
loses its last path to some destination keeps its endpoint flag; `oversub.routable` marks the
pairs it can no longer serve, which the caller drops and counts as lost demand.
"""

import numpy as np

from rnglab.topology import Topology, from_edges


def physical_links(topo: Topology) -> np.ndarray:
    """int64[L]: one entry per physical link, its arc from the lower-numbered end; parallel
    links repeat that arc. L = arc_capacity.sum() / 2."""
    arcs = np.flatnonzero(topo.arc_src < topo.nbr)
    return np.repeat(arcs, topo.arc_capacity[arcs])


def fail(topo: Topology, *, links=(), nodes=()) -> Topology:
    links = np.asarray(links, dtype=np.int64).ravel()
    nodes = np.asarray(nodes, dtype=np.int64).ravel()
    lost = np.bincount(np.minimum(links, topo.rev[links]), minlength=topo.nbr.size)
    lost += lost[topo.rev]
    if np.any(lost > topo.arc_capacity):
        raise ValueError("more links fail on an arc than it has")
    dead = np.zeros(topo.n, dtype=bool)
    dead[nodes] = True
    left = np.where(dead[topo.arc_src] | dead[topo.nbr], 0, topo.arc_capacity - lost)

    lower = topo.arc_src < topo.nbr
    edges = np.repeat(np.stack([topo.arc_src[lower], topo.nbr[lower]], axis=1), left[lower], axis=0)
    meta = {"generator": "fail", "base": topo.meta, "failed_links": int(topo.arc_capacity.sum() - left.sum()) // 2,
            "failed_nodes": np.unique(nodes).tolist()}
    return from_edges(topo.n, edges, endpoint=topo.endpoint & ~dead, capacity=np.where(dead, 0.0, topo.capacity),
                      meta=meta)
