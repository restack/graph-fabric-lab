"""Small independent P3-U20 checks. No stored result or production solve needed."""

from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest

from rnglab import shufflebox, spraypoint
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import physical_witness as pw


@pytest.fixture(scope="module")
def example():
    graph = shufflebox.generate(16, 12, 3, rooms=2, keep_parallel=True)
    graph = replace(graph, capacity=np.ones(16))
    route = spraypoint.build(graph, spraypoint.SpraypointConfig(p=3, h=4, seed=3))
    tr = ns.switch_permutation(graph.capacity, ns.traffic_seed(3, 0))
    solved = aa.solve(graph, route, tr)
    res, x, c, idx, dual, _ = solved
    assert graph.arc_capacity.max() >= 2 and res.status == "Optimal"
    cert = pw.primal(graph, route, tr, c, x, idx, Fraction(1))
    prices = aa.pack(aa.lengths_from_duals(abs(dual), 1, 28), "<u4")
    return graph, route, tr, solved, cert, prices


def test_rounding_preserves_zero_slots_and_demand():
    got = pw._allocate(np.array([[4., 0., 3.], [0., 0., 0.]]), np.array([9, 0]))
    assert got.tolist() == [[5, 0, 4], [0, 0, 0]]
    with pytest.raises(ValueError, match="without a next hop"):
        pw._allocate(np.zeros((1, 3)), np.array([1]))


def test_integer_bounds_bracket_concurrent_flow(example):
    graph, route, tr, (res, x, c, idx, _, _), cert, prices = example
    bound = pw.check_prices(graph, route, tr, prices)
    peak = pw.check_flow(graph, route, tr, cert["flow"], cert["scale"])
    assert peak == Fraction(cert["num"], cert["den"])
    assert 0 < bound["r_lb"] <= res.r + 1e-7
    assert res.r - 1e-7 <= float(peak) < res.r + 0.003
    # Independently reuse the repository's fluid application of the split.
    # It only uses ratios, so integral flows can be supplied as column values.
    columns = np.r_[1., aa.unpack(cert["flow"], "<u4")]
    load = aa.realized_load(graph, route, c, columns, idx)
    assert (load/graph.arc_capacity).max() == pytest.approx(float(peak), abs=1e-12)
    # An unused row can receive some rounded traffic, even if its LP flow was zero.
    zero = pw.primal(graph, route, tr, c, np.zeros_like(x), idx, Fraction(10))
    assert pw.check_flow(graph, route, tr, zero["flow"], zero["scale"]) > 0


@pytest.mark.parametrize("site", ["spray", "point", "size", "sink", "scale"])
def test_corrupt_flow_rejected(example, site):
    graph, route, tr, (_, _, c, idx, _, _), cert, _ = example
    values = aa.unpack(cert["flow"], "<u4")
    scale = cert["scale"]
    if site == "spray":
        values[-1] += 1
    if site == "point":
        values[0] += 1
    if site == "size":
        values = values[1:]
    if site == "sink":
        tr = replace(tr, dst=tr.src)
    if site == "scale":
        scale = 0
    with pytest.raises(ValueError):
        pw.check_flow(graph, route, tr, aa.pack(values, "<u4"), scale)


def test_bad_prices_rejected(example):
    graph, route, tr, _, _, _ = example
    for x in (np.ones(2), np.zeros(len(graph.nbr))):
        with pytest.raises(ValueError, match="bad link prices"):
            pw.check_prices(graph, route, tr, aa.pack(x, "<u4"))
