"""P3-U22. Optimize first-hop flow for a rack permutation on the U20 H fabrics."""

from dataclasses import dataclass
from fractions import Fraction

import highspy
import numpy as np
from scipy import sparse

from rnglab.routing import Routing
from rnglab.topology import Topology


@dataclass(frozen=True)
class FixedPointing:
    """Column e of visits / divisor gives arc loads per unit sent on first arc e."""

    graph: Topology
    visits: sparse.csc_matrix
    divisor: np.ndarray

    def loads(self, flow):
        return self.visits @ (flow / self.divisor)


def checked_branches(g: Topology, route: Routing, sigma: np.ndarray):
    """Return first arc, choice index, second arc, continuation mask and final arcs.

    First arcs ending at the destination have no continuation and are absent here.
    The last array has one element per true entry in the continuation mask.
    """
    if (route.first_hop != "all_neighbors" or np.any(route.dst_index < 0)
            or sigma.dtype.kind not in "iu" or sigma.shape != (g.n,)
            or not np.array_equal(np.sort(sigma), np.arange(g.n)) or np.any(sigma == np.arange(g.n))
            or not np.array_equal(g.capacity[sigma], g.capacity)):
        raise ValueError("expected a Spraypoint permutation within rack size classes")
    if (g.n > 291 or not (0 < g.capacity.min() <= g.capacity.max() <= 144)
            or not np.array_equal(g.capacity, np.rint(g.capacity)) or g.degree.min() < 1
            or not (1 <= g.arc_capacity.min() <= g.arc_capacity.max() <= 9)):
        raise ValueError("outside the verified U20 H dimensions")

    arc = np.arange(g.nbr.size)
    lookup = np.full((g.n, g.n), -1, dtype=np.int64)
    lookup[g.arc_src, g.nbr] = arc
    target = sigma[g.arc_src]
    row = route.dst_index[target]
    hops = route.next_hop[row, g.nbr]
    if (np.any((hops < -1) | (hops >= g.n))
            or not np.array_equal((hops >= 0).any(axis=1), target != g.nbr)):
        raise ValueError("missing or unexpected second hop")
    ordered = np.sort(hops, axis=1)
    if np.any((ordered[:, 1:] == ordered[:, :-1]) & (ordered[:, 1:] >= 0)):
        raise ValueError("repeated next hop")
    first, slot = np.nonzero(hops >= 0)
    via = hops[first, slot]
    second = lookup[g.nbr[first], via]
    more = via != target[first]
    onward = route.next_hop[row[first[more]], via[more]]
    last = lookup[via[more], target[first[more]]]
    if (np.any(second < 0) or np.any(last < 0) or np.any(onward[:, 0] != target[first[more]])
            or np.any(onward[:, 1:] != -1)):
        raise ValueError("non-link or pointing needs more than two hops")

    return first, slot, second, more, last


def build(graph: Topology, route: Routing, sigma: np.ndarray) -> FixedPointing:
    """All sources send to one equal-sized partner. At most two hops follow spraying."""
    g = graph
    first, _, second, more, last = checked_branches(g, route, sigma)
    arc = np.arange(g.nbr.size)
    target = sigma[g.arc_src]
    # One branch per eligible *lane*. Its mass also traverses the final arc, if any.
    widths = g.arc_capacity[second]
    d = np.zeros(arc.size, dtype=np.int64)
    np.add.at(d, first, widths)
    d[g.nbr == target] = 1
    if d.min() < 1 or d.max() > 20:
        raise ValueError("downstream lane count outside U20 H")
    visits = sparse.csc_matrix((np.concatenate([d, widths, widths[more]]),
                                (np.concatenate([arc, second, last]),
                                 np.concatenate([arc, first, first[more]]))), shape=(arc.size, arc.size))
    return FixedPointing(g, visits, d)


def optimize(model: FixedPointing, *, solver, threads, time_limit, tolerance):
    """Maximize the demand multiplier. The reciprocal is an estimate, use bounds() for proof."""
    g = model.graph
    arcs = g.nbr.size
    sources = sparse.csr_matrix((np.ones(arcs), (g.arc_src, np.arange(arcs))), shape=(g.n, arcs))
    loads = model.visits.multiply(1.0 / model.divisor)
    matrix = sparse.bmat([[-g.capacity[:, None], sources], [None, loads]], format="csc")
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = arcs + 1, g.n + arcs
    lp.col_cost_ = np.r_[1., np.zeros(arcs)]
    lp.col_lower_ = np.zeros(arcs + 1)
    lp.col_upper_ = np.full(arcs + 1, highspy.kHighsInf)
    lp.row_lower_ = np.r_[np.zeros(g.n), np.full(arcs, -highspy.kHighsInf)]
    lp.row_upper_ = np.r_[np.zeros(g.n), g.arc_capacity]
    lp.sense_ = highspy.ObjSense.kMaximize
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = matrix.indptr
    lp.a_matrix_.index_ = matrix.indices
    lp.a_matrix_.value_ = matrix.data
    h = highspy.Highs()
    for name, value in (("output_flag", False), ("solver", solver), ("threads", threads),
                        ("time_limit", time_limit), ("kkt_tolerance", tolerance),
                        ("pdlp_optimality_tolerance", tolerance)):
        if h.setOptionValue(name, value) != highspy.HighsStatus.kOk:
            raise ValueError(f"invalid HiGHS option {name}")
    if h.passModel(lp) != highspy.HighsStatus.kOk or h.run() == highspy.HighsStatus.kError:
        raise RuntimeError("HiGHS could not solve the first-hop LP")
    status = h.modelStatusToString(h.getModelStatus())
    if status == "Time limit reached":
        raise TimeoutError("first-hop LP time budget exhausted")
    if status != "Optimal":
        return status, None, None, None
    solution = h.getSolution()
    x = np.asarray(solution.col_value)
    duals = np.asarray(solution.row_dual)[g.n:]
    if (not solution.value_valid or not solution.dual_valid or not np.isfinite(x).all()
            or x[0] <= 0 or not np.isfinite(duals).all()):
        raise ValueError("invalid solution or dual weights")
    return status, float(1 / x[0]), x[1:], np.abs(duals)


def integer_flow(g: Topology, flow, scale):
    """Round cumulative shares within each source. The last boundary is its exact demand."""
    ticks = np.empty(g.nbr.size, dtype=np.int64)
    for s, mass in enumerate(g.capacity):
        sl = slice(g.indptr[s], g.indptr[s + 1])
        sums = np.maximum(flow[sl], 0.).cumsum()
        if not np.isfinite(sums[-1]) or sums[-1] <= 0:
            raise ValueError("no usable first-hop flow at source")
        ticks[sl] = np.diff(np.rint((sums / sums[-1]) * (int(mass) * scale)), prepend=0)
    return ticks


def bounds(model: FixedPointing, ticks, prices, *, flow_scale, bound_scale):
    """Check a first-hop flow and arbitrary nonnegative arc prices without floating point."""
    g, m, d = model.graph, model.visits, model.divisor
    for vector in (ticks, prices):
        if (vector.shape != d.shape or vector.dtype != np.int64
                or vector.min() < 0 or vector.max() >= 2**32):
            raise ValueError("expected one unsigned 32-bit value per directed arc")
    # At most 291 * 144 demand units, 291 * 290 arcs, 9 lanes per arc,
    # three visits per unit, and at most 20 downstream lanes per column keep sums within int64.
    if not (1 <= flow_scale <= 2**22 and 1 <= bound_scale <= 256):
        raise ValueError("scale outside the integer replay budget")
    demand = g.capacity.astype(np.int64)
    starts = g.indptr[:-1]
    if not np.array_equal(np.add.reduceat(ticks, starts), demand * flow_scale):
        raise ValueError("first hops do not carry the entire demand")
    cost = int(g.arc_capacity @ prices)
    if not cost:
        raise ValueError("zero price denominator")
    min_cost = np.minimum.reduceat((m.T @ prices * bound_scale) // d, starts)
    lower = Fraction(int(demand @ min_cost), cost * bound_scale)
    load = m @ ((ticks * bound_scale + d - 1) // d)
    upper = max(Fraction(int(load[g.arc_capacity == c].max()), int(c) * bound_scale * flow_scale)
                for c in np.unique(g.arc_capacity))
    if lower > upper:
        raise ValueError("inconsistent first-hop bounds")
    return lower, upper


def classify(lower, upper):
    if lower > upper:
        raise ValueError("inconsistent first-hop bounds")
    if upper <= 1:
        return "fits"
    return "overload" if lower > 1 else "unresolved"
