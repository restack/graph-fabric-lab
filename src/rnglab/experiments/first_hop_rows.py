"""Post hoc P3-U22. Price suffixes directly and bound nonuniform pointing rows.

These are logical (intermediate, destination) pairs for a single permutation.
They need not correspond one-to-one to entries in a hardware table.
"""

from fractions import Fraction

import numpy as np

from rnglab import oversub
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_witness as witness


def price_rows(g, route, sigma, prices, scale):
    """Replay L without the visit matrix. Bound potential discounts at unit capacity.

    Requires the H dimensions and the at-most-three-hop check in first_hop.build.
    The costs of all continuations (including their final arc) are integers.
    """
    if (prices.dtype != np.int64 or prices.shape != g.nbr.shape or prices.min() < 0
            or not 0 < prices.max() < 2**32 or type(scale) is not int or not 1 <= scale <= 256):
        raise ValueError("invalid price witness")
    if (sigma.shape != (g.n,) or not np.array_equal(np.sort(sigma), np.arange(g.n))
            or (sigma == np.arange(g.n)).any()):
        raise ValueError("point rows require a permutation")
    p = np.zeros((g.n, g.n), dtype=np.int64)
    c = np.zeros_like(p)
    s, u = g.arc_src, g.nbr
    p[s, u], c[s, u] = prices, g.arc_capacity
    t = sigma[s]
    choices = route.next_hop[route.dst_index[t], u]
    v = np.maximum(choices, 0)
    width = np.where(choices >= 0, c[u[:, None], v], 0)
    total = width.sum(axis=1)
    if not np.array_equal(total > 0, u != t):
        raise ValueError("missing continuation")
    suffix = p[u[:, None], v] + p[v, t[:, None]]
    cost = scale * prices + scale * (width * suffix).sum(axis=1) // np.maximum(total, 1)
    minimum = np.minimum.reduceat(cost, g.indptr[:-1])
    bill = int(g.capacity.astype(np.int64) @ minimum)
    budget = scale * int(g.arc_capacity @ prices)

    # One first arc leads to each mutable (u,t), because sigma is bijective.
    # On branch v, use at most the capacity of each following arc. For any
    # one row, also limit its total discount to the best rate times c[s,u].
    saving = np.maximum(minimum[s, None] - scale * (prices[:, None] + suffix), 0)
    caps = np.where(v == t[:, None], width, np.minimum(width, c[v, t[:, None]]))
    per_path = (saving * caps).sum(axis=1)
    per_entry = np.where(width > 0, saving, 0).max(axis=1) * g.arc_capacity
    discount = np.minimum(per_entry, per_path)
    return Fraction(bill, budget), bill - budget, discount


def required(g, deficit, discount):
    """Lower bounds on total changed rows, switches and peak rows at a switch."""
    if deficit <= 0:
        return 0, 0, 0

    def needed(credits):
        savings = np.cumsum(np.sort(credits)[::-1])
        if savings[-1] < deficit:
            raise ValueError("not enough credit for any feasible full split")
        return int(np.searchsorted(savings, deficit)) + 1

    # Rows are indexed by source here, a relabeling of the permutation's destinations.
    at = np.zeros((g.n, g.n), dtype=np.int64)
    at[g.nbr, g.arc_src] = discount
    ranked = np.sort(at, axis=1)
    return needed(discount), needed(at.sum(axis=1)), needed(ranked.sum(axis=0))


def feasible(g, route, traffic, upper):
    """Upper bounds from an H integer flow. Use exact cross products per lane."""
    peak = witness.check_flow(g, route, traffic, upper["flow"], upper["scale"])
    if peak != Fraction(upper["num"], upper["den"]) or peak > 1:
        raise ValueError("need a verified H control at line rate")
    cm = oversub._Commodities(g, route, traffic)
    index = np.nonzero(cm.valid & cm.reachable()[:, :, None])
    flow = np.zeros_like(route.next_hop, dtype=np.int64)
    flow[index] = aa.unpack(upper["flow"], "<u4")[:index[0].size]
    lanes = cm.hop_links.astype(np.int64)
    changed = (flow * lanes.sum(axis=2, keepdims=True)
               != lanes * flow.sum(axis=2, keepdims=True)).any(axis=2)
    rows = changed.sum(axis=0)
    return int(rows.sum()), int(np.count_nonzero(rows)), int(rows.max())
