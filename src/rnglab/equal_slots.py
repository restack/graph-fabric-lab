"""P3-U22c. Integer first-hop slot bounds and one-lane path packings for U20 H."""

import random
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from rnglab import first_hop, oversub
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_witness as witness


@dataclass(frozen=True)
class Paths:
    # Each row lists directed arcs, padded on the right by len(g.nbr).
    # Sort by first arc, then by the ordinal in the original point row.
    arcs: np.ndarray
    ordinal: np.ndarray


def paths(g, route, sigma):
    first, slot, second, more, last = first_hop.checked_branches(g, route, sigma)
    direct = np.flatnonzero(g.nbr == sigma[g.arc_src])
    arcs = np.full((direct.size + first.size, 3), g.nbr.size, dtype=np.int64)
    arcs[:direct.size, 0] = direct
    onward = arcs[direct.size:]
    onward[:, 0] = first
    onward[:, 1] = second
    onward[more, 2] = last
    ordinal = np.concatenate([np.zeros(direct.size, dtype=int), slot])
    order = np.argsort(arcs[:, 0], kind="stable")
    return Paths(arcs[order], ordinal[order])


def local_capacity(g, table):
    """Maximum first-hop amount ignoring all competition with other paths.

    Cap the total through each neighbor by the first link and the sum of
    bottlenecks of its allowed continuations. Padding has unlimited capacity
    relative to a first arc. All numbers are in 100G lanes.
    """
    cap = np.append(g.arc_capacity, g.arc_capacity.max()).astype(np.int64)
    first, second, last = table.arcs.T
    total = np.zeros(g.nbr.size, dtype=np.int64)
    np.add.at(total, first, np.minimum(cap[second], cap[last]))
    return np.minimum(total, g.arc_capacity)


def screen(g, table, width):
    """Prove r >= max_demand/width, allowing any group size up to width."""
    b = g.capacity.astype(np.int64)
    limit = int(b.max())
    if type(width) is not int or not 1 <= width <= limit:
        raise ValueError("slot width out of range")
    f = local_capacity(g, table)
    if f.min() < 1 or f.max() > 9:
        raise ValueError("invalid first-hop capacity")
    hist = np.zeros((g.n, 9), dtype=np.int64)
    np.add.at(hist, (g.arc_src, f - 1), 1)
    k = np.arange(1, width + 1)
    products = np.arange(1, 10)[:, None] * k
    # For r STRICTLY below B/width, m*width < k*F. Only a source with b=B
    # can witness this bound. The test must reject every k, not just width.
    strict = hist @ ((products - 1) // width)
    witnesses = np.flatnonzero((b == limit) & (strict < k).all(axis=1))
    first = int(witnesses[0]) if witnesses.size else None
    # At line rate equality is allowed. The bound depends on each source's b.
    at_one = np.zeros_like(strict)
    for demand in np.unique(b):
        at_one[b == demand] = hist[b == demand] @ (products // demand)
    return {"width": width, "demand": limit, "source": first,
            "histogram": hist[first].tolist() if first is not None else None,
            "witnesses": int(witnesses.size), "fixed_rejected": int((at_one[:, -1] < width).sum()),
            "variable_rejected": int((at_one < k).all(axis=1).sum())}


def reference_amounts(g, route, tr, table, proof):
    """Recover H path amounts in ticks without double-counting the final hop.

    Every destination has a single source. Traffic reaching a branching row
    comes only from that source's first arc. A row pointing straight to the
    destination can also carry final legs, so use the spray amount there.
    """
    peak = witness.check_flow(g, route, tr, proof["flow"], proof["scale"])
    if peak != Fraction(proof["num"], proof["den"]) or peak > 1:
        raise ValueError("expected a valid line-rate H witness")
    cm = oversub._Commodities(g, route, tr)
    raw = aa.unpack(proof["flow"], "<u4")
    index = np.nonzero(cm.valid & cm.reachable()[:, :, None])
    point = np.zeros_like(route.next_hop, dtype=np.int64)
    point[index] = raw[:index[0].size]
    spray = np.zeros(g.nbr.size, dtype=np.int64)
    spray[cm.spray_arc] = raw[index[0].size:]
    first = table.arcs[:, 0]
    branch = table.arcs[:, 2] < g.nbr.size
    e = first[branch]
    target = aa.sigma_of(tr)[g.arc_src[e]]
    amount = spray[first]
    amount[branch] = point[route.dst_index[target], g.nbr[e], table.ordinal[branch]]
    recovered = np.zeros_like(spray)
    np.add.at(recovered, first, amount)
    if not np.array_equal(recovered, spray):
        raise ValueError("H path decomposition mismatch")
    return amount


def check_counts(g, table, counts):
    """Check a packing with exact integer arithmetic. Return the unplaced demand."""
    if (counts.shape != (len(table.arcs),) or counts.dtype.kind not in "iu"
            or counts.min() < 0 or counts.max() > 9):
        raise ValueError("invalid path counts")
    sent = np.zeros(g.n, dtype=np.int64)
    np.add.at(sent, g.arc_src[table.arcs[:, 0]], counts)
    load = np.zeros(g.nbr.size + 1, dtype=np.int64)
    for edge in table.arcs.T:
        np.add.at(load, edge, counts)
    if (sent > g.capacity).any() or (load[:-1] > g.arc_capacity).any():
        raise ValueError("packing exceeds source or link capacity")
    return int((g.capacity.astype(np.int64) - sent).sum())


def pack(g, table, amount, scale, *, seed, limit):
    """Round down, add paths by remainder, then displace units to repair gaps.

    The search is a heuristic. Only the returned path counts provide evidence
    of feasibility. A nonempty queue at the step limit proves nothing.
    """
    if type(limit) is not int or limit < 0 or type(scale) is not int or scale <= 0:
        raise ValueError("invalid repair limit or tick scale")
    counts, remainder = np.divmod(amount, scale)
    check_counts(g, table, counts)
    origin = g.arc_src[table.arcs[:, 0]].tolist()
    pad = g.nbr.size
    routes = table.arcs.tolist()
    free = g.arc_capacity.tolist() + [1]  # Padding consumes no capacity.
    users = [[] for _ in range(pad)]
    choices = [[] for _ in range(g.n)]
    unmet = g.capacity.astype(np.int64).tolist()
    packed = [0] * len(routes)

    def update(j, delta):
        unmet[origin[j]] -= delta
        packed[j] += delta
        for a in routes[j]:
            if a != pad:
                free[a] -= delta
                if delta == 1:
                    users[a].append(j)
                else:
                    users[a].remove(j)

    for j, units in enumerate(counts.tolist()):
        choices[origin[j]].append(j)
        for _ in range(units):
            update(j, 1)
    for j in np.argsort(-remainder, kind="stable").tolist():
        a, b, c = routes[j]
        if unmet[origin[j]] and free[a] and free[b] and free[c]:
            update(j, 1)

    queue = [s for s, missing in enumerate(unmet) for _ in range(missing)]
    initial = len(queue)
    rng = random.Random(seed)
    rng.shuffle(queue)
    steps = 0
    while queue and steps < limit:
        steps += 1
        source = queue.pop()
        alternatives = [[], [], [], []]
        for j in choices[source]:
            a, b, c = routes[j]
            alternatives[(free[a] == 0) + (free[b] == 0) + (free[c] == 0)].append(j)
        j = rng.choice(next(group for group in alternatives if group))
        for a in routes[j]:
            if not free[a]:
                displaced = rng.choice(users[a])
                update(displaced, -1)
                queue.append(origin[displaced])
        update(j, 1)

    result = np.asarray(packed, dtype=np.int64)
    if check_counts(g, table, result) != len(queue):
        raise ValueError("inconsistent packing residual")
    return result, initial, steps, len(queue)
