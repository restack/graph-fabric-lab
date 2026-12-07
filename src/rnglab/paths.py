"""Path length distributions over a Routing.

Weighting: every ordered endpoint pair (s, t), s != t, counts once. Within a pair
the first hop is uniform over the neighbours of s (first_hop="all_neighbors") or
over next_hop[t, s] ("next_hop"), and every later hop is uniform over the node's
next hops. Path length counts every hop, the spray hop included.
"""

import numpy as np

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
