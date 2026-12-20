"""P3-U22e and U22g. Combine uniform pointing with explicit three-hop paths.

A rack permutation gives a single source for each destination. Only the
second hop can branch. The LP finds candidates. Integer replay determines
capacity, the actual number of changed rows and the independent price bound.
"""

import math
from dataclasses import dataclass, replace
from fractions import Fraction

import highspy
import numpy as np
from scipy import sparse

from rnglab import first_hop as fh
from rnglab.experiments import first_hop_rows as audit


@dataclass(frozen=True)
class Columns:
    fixed: fh.FixedPointing
    # Each row of arcs is one explicit three-hop path (first, second, last).
    arcs: np.ndarray
    owner: np.ndarray  # the source switch for every uniform and explicit column

    allowed: np.ndarray | None = None  # first hops only

    def restrict(self, mask):
        g = self.fixed.graph
        if mask.shape != g.nbr.shape or mask.dtype != bool or not np.logical_or.reduceat(mask, g.indptr[:-1]).all():
            raise ValueError("need at least one permitted first hop per source")
        return replace(self, allowed=mask.copy())

    def keep(self):
        if self.allowed is None:
            return slice(None)
        return np.r_[self.allowed, self.allowed[self.arcs[:, 0]]]

    @property
    def split(self):
        return self.fixed.divisor.size


def columns(fixed, route, sigma):
    g = fixed.graph
    first, _, second, more, last = fh.checked_branches(g, route, sigma)
    if np.intersect1d(first[more], first[~more]).size:
        raise ValueError("mixed direct and branching point choices")
    arcs = np.column_stack([first[more], second[more], last])
    owner = np.concatenate([g.arc_src, g.arc_src[arcs[:, 0]]])
    return Columns(fixed, arcs, owner)


def matrix(cols):
    """One source balance and one physical capacity constraint per directed arc."""
    g = cols.fixed.graph
    m, n = cols.split, len(cols.owner)
    source = sparse.csc_matrix((np.ones(n), cols.owner, np.arange(n + 1)), shape=(g.n, n))
    paths = sparse.csc_matrix((np.ones(cols.arcs.size), cols.arcs.ravel(), np.arange(0, cols.arcs.size + 1, 3)),
                              shape=(m, len(cols.arcs)))
    uniform = cols.fixed.visits.multiply(1.0 / cols.fixed.divisor)
    return sparse.vstack((source, sparse.hstack((uniform, paths))), format="csc")


def extra_mass(cols, ticks):
    extra = np.zeros(cols.split, dtype=np.int64)
    np.add.at(extra, cols.arcs[:, 0], ticks[cols.split:])
    return extra


def costs(cols, offset_denominator, scale, previous=None):
    """The first cost is reciprocal link width. Reweight from the archived integer candidate."""
    first = cols.arcs[:, 0]
    width = cols.fixed.graph.arc_capacity[first]
    if previous is not None:
        width = width / offset_denominator + extra_mass(cols, previous)[first] / scale
    return np.r_[np.zeros(cols.split), 1. / width]


def solve(cols, constraints, cost, margin_denominator, *, threads, solver, time_limit, tolerance):
    """Reserve capacity only while searching. Prices will be charged against the full budget."""
    g = cols.fixed.graph
    keep = cols.keep()
    if cols.allowed is not None:
        # Only the variable columns shrink. All directed arc constraints
        # remain, since a forbidden first arc is still legal later.
        constraints = constraints[:, keep]
        cost = cost[keep]
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = constraints.shape[::-1]
    lp.col_cost_ = cost
    lp.col_lower_ = np.zeros(lp.num_col_)
    lp.col_upper_ = np.full(lp.num_col_, highspy.kHighsInf)
    lp.row_lower_ = np.r_[g.capacity, np.full(cols.split, -highspy.kHighsInf)]
    lp.row_upper_ = np.r_[g.capacity, g.arc_capacity * (1 - 1 / margin_denominator)]
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = constraints.indptr
    lp.a_matrix_.index_ = constraints.indices
    lp.a_matrix_.value_ = constraints.data
    h = highspy.Highs()
    for key, value in (("solver", solver), ("threads", threads), ("time_limit", time_limit),
                       ("output_flag", False), ("pdlp_optimality_tolerance", tolerance)):
        if h.setOptionValue(key, value) != highspy.HighsStatus.kOk:
            raise ValueError(f"invalid solver setting {key}")
    if h.passModel(lp) != highspy.HighsStatus.kOk or h.run() == highspy.HighsStatus.kError:
        raise RuntimeError("sparse pointing LP failed")
    status = h.modelStatusToString(h.getModelStatus())
    solution = h.getSolution()
    if status == "Time limit reached":
        raise TimeoutError("sparse pointing LP time budget exhausted")
    if status != "Optimal" or not solution.value_valid or not solution.dual_valid:
        raise RuntimeError(f"no optimal solution with prices ({status})")
    primal = np.zeros(len(cols.owner))
    primal[keep] = solution.col_value
    prices = np.asarray(solution.row_dual)[g.n:]
    if not np.isfinite(primal).all() or not np.isfinite(prices).all():
        raise ValueError("non-finite LP solution")
    return primal, prices, float(h.getObjectiveValue())


def round_flows(cols, values, scale):
    """Round cumulative amounts within each source. Preserve even columns as totals."""
    order = np.argsort(cols.owner, kind="stable")
    start = np.r_[0, np.cumsum(np.bincount(cols.owner))]
    ticks = np.empty(len(order), dtype=np.int64)
    for s, demand in enumerate(cols.fixed.graph.capacity):
        group = order[start[s]:start[s + 1]]
        cumulative = np.maximum(values[group], 0.).cumsum()
        if cumulative[-1] <= 0 or not np.isfinite(cumulative[-1]):
            raise ValueError("invalid source mass")
        ticks[group] = np.diff(np.rint(cumulative * (int(demand) * scale / cumulative[-1])), prepend=0)
    return ticks


def check_flow(cols, ticks, scale):
    """Charge both kinds of columns on a common denominator, without any tolerance."""
    fixed = cols.fixed
    g = fixed.graph
    if (type(scale) is not int or not 1 <= scale <= 2**18 or ticks.dtype != np.int64
            or ticks.shape != cols.owner.shape or ticks.min() < 0 or ticks.max() >= 2**32):
        raise ValueError("invalid flow certificate")
    if cols.allowed is not None and np.any(ticks[~cols.keep()]):
        raise ValueError("flow uses forbidden first hop")
    supplied = np.zeros(g.n, dtype=np.int64)
    np.add.at(supplied, cols.owner, ticks)
    if not np.array_equal(supplied, g.capacity.astype(np.int64) * scale):
        raise ValueError("wrong source totals")
    common = math.lcm(*np.unique(fixed.divisor).tolist())
    # Every tick visits at most three arcs. Even the sum of all arc
    # numerators fits in int64 at 291 x 144 x 2^18 x lcm(1,...,20) x 3.
    if 3 * int(supplied.sum()) * common > np.iinfo(np.int64).max:
        raise ValueError("unsafe integer load size")
    loads = fixed.visits @ (ticks[:cols.split] * (common // fixed.divisor))
    for step in cols.arcs.T:
        np.add.at(loads, step, ticks[cols.split:] * common)
    width = g.arc_capacity
    peak = max(Fraction(int(loads[width == c].max()), c * scale * common) for c in np.unique(width).tolist())

    # The uniform component cancels. Test whether the explicit part of
    # each branching row also has exactly the same share on every lane.
    first, second, _ = cols.arcs.T
    changed = (ticks[cols.split:] * fixed.divisor[first] != extra_mass(cols, ticks)[first] * width[second])
    rows = np.bincount(g.nbr[np.unique(first[changed])], minlength=g.n)
    return peak, (int(rows.sum()), int(np.count_nonzero(rows)), int(rows.max()))


def joint_cap(first, capacity, values, limits):
    """Take the highest savings first, respecting first and suffix capacities together."""
    order = np.lexsort((-values, first))
    arcs, cap = first[order], limits[order].astype(np.int64)
    total = np.zeros(len(capacity), dtype=np.int64)
    np.add.at(total, arcs, cap)
    before = np.cumsum(cap) - cap - (np.cumsum(total) - total)[arcs]
    take = np.minimum(cap, np.maximum(capacity[arcs] - before, 0))
    credit = np.zeros_like(total)
    np.add.at(credit, arcs, take * values[order])
    return credit


def necessity(cols, prices, scale):
    """Apply U22 §6 with integer prices and joint first/suffix capacities."""
    fixed = cols.fixed
    g = fixed.graph
    if (type(scale) is not int or not 1 <= scale <= 256 or prices.dtype != np.int64
            or prices.shape != g.nbr.shape or prices.min() < 0 or not 0 < prices.max() < 2**32):
        raise ValueError("invalid price certificate")
    cost = (fixed.visits.T @ prices) * scale // fixed.divisor
    if cols.allowed is not None:
        cost[~cols.allowed] = np.iinfo(np.int64).max
    minimum = np.minimum.reduceat(cost, g.indptr[:-1])
    deficit = int(minimum @ g.capacity.astype(np.int64)) - scale * int(prices @ g.arc_capacity)
    first, second, last = cols.arcs.T
    gain = np.maximum(minimum[g.arc_src[first]] - prices[cols.arcs].sum(axis=1) * scale, 0)
    limits = np.minimum(g.arc_capacity[second], g.arc_capacity[last])
    discounts = joint_cap(first, g.arc_capacity, gain, limits)
    if cols.allowed is not None:
        discounts[~cols.allowed] = 0
    return audit.required(g, deficit, discounts)
