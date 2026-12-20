"""Export a U22e or U22g allocation as U21 per-lane weights and replay the actual file."""

import math
from collections import Counter
from fractions import Fraction

import numpy as np

from rnglab import first_hop as fh
from rnglab import htsim_export as hx
from rnglab import slot_tables
from rnglab import sparse_pointing as sp
from rnglab import weight_precision as wp
from rnglab.experiments import adversarial_audit as aa


def groups(cols, ticks, sigma):
    """Integer masses within each row. The common denominator may differ across rows."""
    g = cols.fixed.graph
    extra = sp.extra_mass(cols, ticks)
    x = ticks[:cols.split]
    first_mass = x + extra
    table = {}
    for s, t in enumerate(sigma.tolist()):
        lo, hi = g.indptr[s:s + 2]
        mass = first_mass[lo:hi]
        width = g.arc_capacity[lo:hi]
        if not np.array_equal(mass * width.sum(), width * mass.sum()):
            table["spray", t, s] = {int(v): int(b) for v, b in zip(g.nbr[lo:hi], mass, strict=True) if b}

    # All the suffix choices for first arc e have denominator divisor[e].
    first, second, _ = cols.arcs.T
    d = cols.fixed.divisor[first]
    c = g.arc_capacity[second]
    y = ticks[cols.split:]
    changed = np.zeros(cols.split, dtype=bool)
    changed[first[d * y != c * extra[first]]] = True
    amounts = x[first] * c + d * y
    for i in np.flatnonzero(changed[first] & (amounts > 0)):
        a = second[i]
        key = ("point", int(sigma[g.arc_src[first[i]]]), int(g.arc_src[a]))
        table.setdefault(key, {})[int(g.nbr[a])] = int(amounts[i])
    return table


def normalize(weights):
    """Keep equal positive weights at 1, otherwise round the largest to 65535."""
    top = max(weights.values())
    if min(weights.values()) == top:
        return dict.fromkeys(weights, 1)
    scaled = {v: round(Fraction(65535 * w, top)) for v, w in weights.items()}
    return {v: w for v, w in scaled.items() if w}


def replay(g, route, sigma, table):
    """Exact forward data load for the U22 Spraypoint permutations. No queue model."""
    cap = dict(zip(zip(g.arc_src.tolist(), g.nbr.tolist(), strict=True), g.arc_capacity.tolist(), strict=True))
    used = Counter()
    active = 0
    largest_sum = 0
    hops = route.next_hop[route.dst_index].tolist()
    for s, t in enumerate(sigma.tolist()):
        spray = table.get(("spray", t, s), dict.fromkeys(g.neighbors(s).tolist(), 1))
        total = sum(w * cap[s, u] for u, w in spray.items())
        largest_sum = max(largest_sum, total)
        for u, w in spray.items():
            first = Fraction(int(g.capacity[s]) * w * cap[s, u], total)
            used[s, u] += first
            if u == t:
                continue
            choices = [v for v in hops[t][u] if v >= 0]
            point = table.get(("point", t, u), dict.fromkeys(choices, 1))
            active += int(len(point) != len(choices) or len(set(point.values())) > 1)
            denom = sum(a * cap[u, v] for v, a in point.items())
            largest_sum = max(largest_sum, denom)
            for v, a in point.items():
                amount = first * (a * cap[u, v]) / denom
                used[u, v] += amount
                if v != t:
                    if [i for i in hops[t][v] if i >= 0] != [t]:
                        raise ValueError("expected a direct last hop")
                    used[v, t] += amount
    return max(load / cap[e] for e, load in used.items()), active, largest_sum


def check_support(g, sigma, table, mask):
    """A missing spray row enables ALL neighbors, including excluded ones."""
    for s, t in enumerate(sigma.tolist()):
        begin, end = g.indptr[s:s + 2]
        permitted = set(g.nbr[begin:end][mask[begin:end]].tolist())
        actual = table.get(("spray", t, s), g.neighbors(s))
        if len(actual) == 0 or not permitted.issuperset(actual):
            raise ValueError("stored table violates first-hop support")


def write(path, scene, variant, row, scale, *, first_hops=None):
    g, route, tr = scene.topo, scene.route, scene.demand
    if (row["fabric_sha256"] != scene.inputs["plant_sha256"] or row["traffic_sha"] != scene.inputs["h_traffic_sha"]
            or type(row["selected"]) is not int or not 1 <= row["selected"] <= len(row["rounds"])):
        raise ValueError("wrong or unresolved U22e or U22g input")
    sigma = aa.sigma_of(tr)
    cols = sp.columns(fh.build(g, route, sigma), route, sigma)
    if (first_hops is not None) != ("first_hops_sha256" in row):
        raise ValueError("missing or unexpected first-hop mask")
    if first_hops is not None:
        cols = cols.restrict(first_hops)
    origin = "U22e" if first_hops is None else "U22g"
    proof = row["rounds"][row["selected"] - 1]
    ticks = aa.unpack(proof["flow"], "<u4")
    peak, changed = sp.check_flow(cols, ticks, scale)
    if peak > 1 or str(peak) != proof["peak"] or list(changed) != row["achieved"]:
        raise ValueError("invalid U22e or U22g assignment")
    # Clear per-lane denominators before either encoding. These exact ratios
    # are intermediate values, not subject to the simulator's uint32 maximum.
    exact = slot_tables.encode_slots(g, groups(cols, ticks, sigma))
    if variant == "sparse_scale":
        split = wp.replay_split(exact, g, route)
        split.meta.update(source="p3" + origin.lower())
        hx.write_weights(path, g, route, split, scale=65536)
    elif variant == "sparse_max":
        wp.write_table(path, {k: normalize(v) for k, v in exact.items()}, g.n, f"{origin} max weight 65535")
    else:
        raise ValueError("unknown sparse table")
    info = slot_tables.check_file(path, g, route, tr)
    table = wp.parse_weights(path, g.n)
    if first_hops is not None:
        check_support(g, sigma, table, first_hops)
    if table.keys() != exact.keys() or info["point"] != changed[0]:
        raise ValueError("different set of overrides")
    load, active, total = replay(g, route, sigma, table)
    if not math.isclose(float(load), info["quantized_r"], rel_tol=0, abs_tol=1e-11):
        raise ValueError("inconsistent per-lane loads")
    maximum = max((max(values.values()) for values in table.values()), default=0)
    return {**info, "peak": str(load), "active_point": active, "max_weight": maximum, "max_sum": total}
