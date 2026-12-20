"""Integer witnesses for P3-U20's one-rail permutations on parallel links.

Order the columns exactly as in oversub: pointing arcs reachable from the spray,
then spray arcs. A feasible certificate is a flow, not a list of paths. The
verifier needs only the graph, forwarding tables and permutation, not HiGHS.
"""

from fractions import Fraction

import numpy as np

from rnglab import oversub
from rnglab.experiments import adversarial_audit as aa
from rnglab.verify import pointing_depths


def _allocate(weights, volume):
    """Round cumulative amounts, preserving each row sum and zeros."""
    cumulative = np.cumsum(weights, axis=1)
    totals = cumulative[:, -1:]
    if np.any((totals[:, 0] == 0) & (volume > 0)):
        raise ValueError("positive demand without a next hop")
    prefix = np.rint(cumulative / np.where(totals > 0, totals, 1) * volume[:, None])
    return np.diff(prefix.astype(np.int64), axis=1, prepend=0)


def _flow(topo, route, c, x, point_index, scale):
    """Integral spray, then integral forwarding in topological order."""
    r, u, j = point_index
    point = np.zeros_like(c.hop_links)
    point[r, u, j] = np.maximum(x[1:1 + r.size], 0)
    point = np.where(point.sum(axis=2, keepdims=True) > 0, point, c.hop_links)
    spray = np.zeros((len(c.pair_src), int(topo.degree.max())))
    pair = c.spray_pair
    slot = c.spray_arc - topo.indptr[c.pair_src[pair]]
    spray[pair, slot] = np.maximum(x[1 + r.size:], 0)
    empty = spray.sum(axis=1)[pair] == 0
    spray[pair[empty], slot[empty]] = topo.arc_capacity[c.spray_arc[empty]]
    injected = _allocate(spray, c.pair_amount.astype(np.int64) * scale)[pair, slot]

    _, depth, acyclic = pointing_depths(route)
    if not acyclic:
        raise ValueError("cyclic pointing graph")
    balance = np.zeros(depth.shape, dtype=np.int64)
    np.add.at(balance, (c.entry_row, c.entry_node), injected)
    flow = np.zeros_like(point, dtype=np.int64)
    for layer in range(int(depth.max()), 0, -1):
        t, v = np.nonzero((depth == layer) & (balance > 0))
        amounts = _allocate(point[t, v], balance[t, v])
        flow[t, v] = amounts
        i, k = np.nonzero(amounts)
        np.add.at(balance, (t[i], route.next_hop[t[i], v[i], k]), amounts[i, k])
    return np.concatenate([flow[r, u, j], injected])


def check_flow(topo, route, tr, encoded, scale):
    """Check conservation at sources, transits and sinks and return exact peak."""
    if type(scale) is not int or scale not in (4096, 65536, 1048576, 16777216):
        raise ValueError("bad flow denominator")
    aa.check_permutation(tr.src, tr.dst, topo.capacity)
    supply = aa.integer_demand(tr, topo.capacity) * scale
    c = oversub._Commodities(topo, route, tr)
    r, u, j = np.nonzero(c.valid & c.reachable()[:, :, None])
    vector = aa.unpack(encoded, "<u4")
    if vector.size != r.size + c.spray_arc.size or vector.max() > supply.max():
        raise ValueError("bad flow vector")
    point, spray = vector[:len(r)], vector[len(r):]
    sent = np.zeros_like(supply)
    np.add.at(sent, c.spray_pair, spray)
    if not np.array_equal(sent, supply):
        raise ValueError("first hop lost demand")
    residual = np.zeros(c.valid.shape[:2], dtype=np.int64)
    np.add.at(residual, (c.entry_row, c.entry_node), spray)
    np.add.at(residual, (r, u), -point)
    np.add.at(residual, (r, route.next_hop[r, u, j]), point)
    np.add.at(residual, (c.pair_row, tr.dst), -supply)
    if residual.any():
        raise ValueError("flow not conserved")
    load = np.zeros(topo.nbr.size, dtype=np.int64)
    np.add.at(load, c.spray_arc, spray)
    np.add.at(load, c.nh_arc[r, u, j], point)
    # Only one maximum per multiplicity is needed. Keep comparisons exact.
    return max(Fraction(int(load[topo.arc_capacity == k].max()), int(k)*scale)
               for k in np.unique(topo.arc_capacity))


def primal(topo, route, tr, c, x, index, limit):
    """Keep the first integer replay carrying the full test load."""
    for scale in (4096, 65536, 1048576, 16777216):
        vector = _flow(topo, route, c, x, index, scale)
        if vector.min() < 0 or vector.max() >= 2**32:
            raise OverflowError("flow out of range")
        packed = aa.pack(vector, "<u4")
        peak = check_flow(topo, route, tr, packed, scale)
        if peak <= limit:
            break
    return dict(scale=scale, flow=packed, num=peak.numerator, den=peak.denominator)


def check_prices(topo, route, tr, packed):
    """Cheapest allowed path cost divided by the priced capacity."""
    length = aa.unpack(packed, "<u4")
    if length.shape != topo.nbr.shape or not length.any():
        raise ValueError("bad link prices")
    dist = aa.distances(topo, route, length)
    shortest = aa.first_hop_distances(topo, length, dist, tr.src, route.dst_index[tr.dst])
    return aa.bound(aa.integer_demand(tr, topo.capacity), shortest, topo, length)
