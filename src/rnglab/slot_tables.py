"""Encode the U22 first-hop, restricted-neighbor and equal-slot constructions for U21."""

import math
from collections import Counter, defaultdict

import numpy as np

from rnglab import equal_slots as slots
from rnglab import htsim_export as hx
from rnglab import oversub, weight_precision
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_witness as witness


def first_split(g, route, tr, row, scale):
    """Keep all later hops lane-uniform, as in the first-hop LP."""
    ticks = aa.unpack(row["flow"], "<u4")
    if ticks.shape != g.nbr.shape or not np.array_equal(np.add.reduceat(ticks, g.indptr[:-1]), scale * g.capacity):
        raise ValueError("incomplete first-hop allocation")
    split = oversub.even_split(g, route)
    s = g.arc_src
    t = aa.sigma_of(tr)[s]
    ordinal = np.arange(s.size) - g.indptr[s]
    split.spray[s, route.dst_index[t], ordinal] = ticks / (scale * g.capacity[s])
    split.meta.update(source="p3u22")
    return split


def neighbor_split(g, route, tr, row):
    """Rebuild the U22b file from its integer flow. The SHA is pinned in the U22b TSV."""
    upper = row["upper"]
    if witness.check_flow(g, route, tr, upper["flow"], upper["scale"]) > 1:
        raise ValueError("invalid restricted flow")
    flow = aa.unpack(upper["flow"], "<u4")
    split = oversub.even_split(g, route)
    cm = oversub._Commodities(g, route, tr)
    valid = cm.valid & cm.reachable()[:, :, None]
    point = np.zeros_like(split.point)
    point[valid] = flow[:-cm.spray_arc.size]
    totals = point.sum(axis=2, keepdims=True)
    np.divide(point, totals, out=split.point, where=totals > 0)
    s = g.arc_src[cm.spray_arc]
    split.spray[s, cm.entry_row, cm.spray_arc - g.indptr[s]] = (
        flow[-s.size:] / (upper["scale"] * g.capacity[s]))
    split.meta.update(source="p3u22b")
    return split


def group_slots(g, route, tr, row, width):
    """Trim each source's packing in the order used by p3u22c_verify.py."""
    sigma = aa.sigma_of(tr)
    table = slots.paths(g, route, sigma)
    counts = aa.unpack(row["counts"], "u1")
    if slots.check_counts(g, table, counts) or not row["width"] <= width <= row["demand"]:
        raise ValueError("incomplete packing or invalid width")
    groups = defaultdict(Counter)
    remaining = np.minimum(g.capacity.astype(int), width).tolist()
    tails, heads = g.arc_src.tolist(), g.nbr.tolist()
    for (a, b, c), n in zip(table.arcs.tolist(), counts.tolist(), strict=True):
        s = tails[a]
        use = min(remaining[s], n)
        if not use:
            continue
        t = int(sigma[s])
        groups["spray", t, s][heads[a]] += use
        for e in (b, c):
            if e < len(heads):
                groups["point", t, tails[e]][heads[e]] += use
        remaining[s] -= use
    if any(remaining) or max(group.total() for group in groups.values()) > width:
        raise ValueError("bad group size")
    return groups


def encode_slots(g, groups):
    """One slot per path, with uniform splitting inside each neighbor.

    GraphSwitch multiplies the file weight by the number of parallel lanes.
    Clear the denominators of slots/lanes, then reduce by the common factor.
    """
    lanes = np.zeros((g.n, g.n), dtype=np.int64)
    lanes[g.arc_src, g.nbr] = g.arc_capacity
    table = {}
    for key, counts in groups.items():
        u = key[2]
        c = {v: int(lanes[u, v]) for v in sorted(counts)}
        if not c or min(c.values()) <= 0 or min(counts.values()) <= 0:
            raise ValueError("slot on a missing lane or nonpositive allocation")
        common = math.lcm(*c.values())
        weights = {v: int(counts[v]) * (common // n) for v, n in c.items()}
        divisor = math.gcd(*weights.values())
        table[key] = {v: w // divisor for v, w in weights.items()}
    return table


def check_file(path, g, route, tr, *, groups=None):
    """Decode the actual simulator file. Check slot odds by integer cross products."""
    tab = weight_precision.parse_weights(path, g.n)
    weight_precision.validate(tab, g, route)
    if groups is not None:
        if groups.keys() != tab.keys():
            raise ValueError("wrong slot groups")
        m = np.zeros((g.n, g.n), dtype=np.int64)
        m[g.arc_src, g.nbr] = g.arc_capacity
        for key, counts in groups.items():
            mass = {v: w * int(m[key[2], v]) for v, w in tab[key].items()}
            total = sum(mass.values())
            if counts.keys() != mass.keys() or any(
                    mass[v] * sum(counts.values()) != total * count for v, count in counts.items()):
                raise ValueError("wrong slot proportions")
    split = weight_precision.replay_split(tab, g, route)
    load = float(oversub.split_load(g, route, tr, split).r)
    return {"weight_sha256": weight_precision.file_digest(path), "quantized_r": load,
            "spray": sum(k[0] == "spray" for k in tab), "point": sum(k[0] == "point" for k in tab)}


def write(path, scene, variant, row, *, flow_scale, weight_scale):
    g, route, tr = scene.topo, scene.route, scene.demand
    if not (row["fabric_sha256"] == scene.inputs["plant_sha256"]
            and row["traffic_sha"] == scene.inputs["h_traffic_sha"]):
        raise ValueError("different wiring or permutation")
    groups = None
    if variant in ("slots_full", "slots_narrow"):
        width = row["demand" if variant == "slots_full" else "width"]
        groups = group_slots(g, route, tr, row, width)
        weights = encode_slots(g, groups)
        weight_precision.write_table(path, weights, g.n, f"U22c {width} slots")
    elif variant == "first_only":
        split = first_split(g, route, tr, row, flow_scale)
        hx.write_weights(path, g, route, split, scale=weight_scale)
    elif variant == "neighbors":
        split = neighbor_split(g, route, tr, row)
        hx.write_weights(path, g, route, split, scale=weight_scale)
    else:
        raise ValueError("unknown table variant")
    result = check_file(path, g, route, tr, groups=groups)
    r = result["quantized_r"]
    if groups is not None and not math.isclose(r, row["demand"] / width, rel_tol=0, abs_tol=1e-12):
        raise ValueError("slot allocation missed the certified optimum")
    if variant == "first_only" and (result["point"] or r <= 1):
        raise ValueError("unexpected first-hop replay")
    return result
