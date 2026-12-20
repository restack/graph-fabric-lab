"""Independent check of row bounds on every usable first-hop mask of a small fabric."""
from collections import Counter
from fractions import Fraction
from itertools import combinations_with_replacement, product

import numpy as np
import pytest

from rnglab import first_hop, sparse_pointing, spraypoint, topology
from rnglab.experiments import first_hop_rows


def options(arcs, lanes, source, target, demand):
    """One direct path or a detour through the other neighbor and either final relay."""
    side = source ^ 1
    middle = target ^ 1
    total = lanes[middle, source] + lanes[middle, side]
    # Each unit can travel directly, split evenly per lane, return via
    # the source, or take the detour that avoids the direct arc.
    for split in combinations_with_replacement("DURS", demand):
        x = split.count("D")
        y = split.count("R") + Fraction(split.count("U") * lanes[middle, source], total)
        z = demand - x - y
        load = Counter()
        load[source, target] += x + y
        load[source, middle] += y + z
        load[middle, source] += y
        load[middle, side] += z
        load[side, target] += z
        mask = (1 << arcs.index((source, target)) if x else 0) | (1 << arcs.index((source, middle)) if y + z else 0)
        change = y * lanes[middle, side] != z * lanes[middle, source]
        yield tuple(load[e] for e in arcs), mask, change


def enumerate_witnesses(arcs, lanes, demand):
    choices = [list(options(arcs, lanes, s, s ^ 2, demand)) for s in range(4)]
    out = {}
    for (a, ma, ca), (b, mb, cb), (c, mc, cc), (d, md, cd) in product(*choices):
        if any(x + y + z + w > lanes[e] for e, x, y, z, w in zip(arcs, a, b, c, d, strict=True)):
            continue
        mask = ma | mb | mc | md
        # Distinct alternate first hops for this permutation.
        n = ca + cb + cc + cd
        out[mask] = min(n, out.get(mask, 5))
    return out


@pytest.mark.parametrize(("counts", "masks_expected", "positive", "attained"),
                         [((1, 4, 4, 4), 36, 137, 56), ((1, 2, 3, 4), 22, 114, 0)])
def test_prices_against_enumerated_witnesses(counts, masks_expected, positive, attained):
    # These feasible witnesses provide upper bounds. The search does not
    # assume that a continuous optimizer would use this discrete grid.
    demand = 2
    edges = [(i, j) for (i, j), c in zip(product(range(2), (2, 3)), counts, strict=True) for _ in range(c)]
    lanes = Counter(edges + [(j, i) for i, j in edges])
    arcs = sorted(lanes)
    feasible = enumerate_witnesses(arcs, lanes, demand)
    g = topology.from_edges(4, edges, capacity=np.full(4, demand))
    rt = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    ds = np.array([2, 3, 0, 1])
    model = sparse_pointing.columns(first_hop.build(g, rt, ds), rt, ds)
    checks = nonzero = tight = masks = 0
    for mask in range(256):
        best = min((n for used, n in feasible.items() if used & mask == used), default=None)
        if best is None:
            continue
        masks += 1
        restricted = model.restrict(np.array([bool((mask >> i) & 1) for i in range(8)]))
        for p in range(1, 256):
            price = np.array([(p >> i) & 1 for i in range(8)], dtype=np.int64)
            bound = sparse_pointing.necessity(restricted, price, 256)
            if mask == 255:
                _, gap, discounts = first_hop_rows.price_rows(g, rt, ds, price, 256)
                old = first_hop_rows.required(g, gap, discounts)
                assert all(x <= y for x, y in zip(old, bound, strict=True))
            checks += 1
            nonzero += bound[0] > 0
            tight += bound[0] == best > 0
            assert bound[0] <= best and bound[1] <= best and bound[2] <= (best > 0)
    assert masks == masks_expected and checks == 255 * masks
    assert (nonzero, tight) == (positive, attained)


@pytest.mark.parametrize(("k", "demand", "other"), [(2, 3, 2), (3, 5, 3), (4, 8, 1), (6, 7, 3)])
@pytest.mark.parametrize("scale", [1, 256])
def test_several_mandatory_changes_at_one_relay(k, demand, other, scale):
    """A saturated source and a shared relay certify all three restricted minima."""
    m = k + 1
    relay = 2 * m - 1
    width = np.ones((m, m), dtype=int)
    for i in range(k):
        width[i, i] = demand - 1
        width[(i + 1) % k, i] = demand
    width[k, k] = other + k
    edges = [(i, j + m) for i, j in np.ndindex(width.shape) for _ in range(width[i, j])]
    amounts = [demand] * k + [other]
    g = topology.from_edges(2 * m, edges, capacity=np.array(amounts * 2))
    sigma = np.array([*range(m, 2 * m), *range(1, k), 0, k])
    rt = spraypoint.build(g, spraypoint.SpraypointConfig(p=m, h=m, seed=1))
    model = sparse_pointing.columns(first_hop.build(g, rt, sigma), rt, sigma)
    arc = {pair: i for i, pair in enumerate(zip(g.arc_src, g.nbr, strict=True))}
    mask = sigma[g.arc_src] == g.nbr
    mask[(g.arc_src < k) & (g.nbr == relay)] = True
    restricted = model.restrict(mask)
    ticks = np.zeros(len(restricted.owner), dtype=np.int64)
    prices = np.zeros(len(arc), dtype=np.int64)
    paths = {tuple(p): j for j, p in enumerate(restricted.arcs, restricted.split)}
    for s, t in enumerate(sigma):
        ticks[arc[s, t]] = amounts[s % m]
    for i in range(k):
        direct = arc[i, m + i]
        detour = arc[i, relay]
        # Exactly one unit must take the detour. A uniform relay would
        # return 1/(2k + other) of it to i, overloading the direct arc.
        hops = rt.next_hop[rt.dst_index[m + i], relay]
        assert sorted(hops[hops >= 0]) == list(range(m))
        ticks[direct] -= 1
        ticks[paths[detour, arc[relay, k], arc[k, m + i]]] = 1
        prices[direct] = 2 * k + other
        prices[detour] = prices[direct] - 1
    assert sparse_pointing.check_flow(restricted, ticks, 1) == (Fraction(1), (k, 1, k))
    assert sparse_pointing.necessity(restricted, prices, scale) == (k, 1, k)
    assert sparse_pointing.necessity(model, prices, scale) == (0, 0, 0)
