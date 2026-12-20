from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

from rnglab import spraypoint, topology

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("p3u22_ports", ROOT / "scripts/p3u22_ports.py")
ports = module_from_spec(SPEC)
SPEC.loader.exec_module(ports)


def test_minimal_equal_cost_slots_account_for_common_factors():
    g = topology.from_edges(3, [(0, 1)] * 2 + [(0, 2)] * 4 + [(1, 2)], capacity=np.full(3, 8))
    metrics = ports.wiring(g, 2)
    assert metrics["nic"].tolist() == [2, 2, 2]
    assert metrics["active_lanes"].tolist() == [6, 3, 5]
    assert metrics["neighbors"].tolist() == [2, 2, 2]
    assert metrics["equal_slots"].tolist() == [3, 3, 5]
    with pytest.raises(ValueError, match="capacity"):
        ports.wiring(g, 1)


def test_positive_choice_count_excludes_default_and_zero_weight():
    g = topology.from_edges(4, [(0, 1)] * 3 + [(1, 2), (2, 3), (3, 0)], capacity=np.full(4, 4))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    tab = {("spray", 2, 0): {1: 7, 3: 0}, ("point", 2, 0): {1: 5, 3: 2}}
    rows = list(ports.written_rows(g, route, tab))
    assert [(kind, a.tolist(), b.tolist()) for kind, a, b in rows] == [
        ("spray", [1], [3]), ("point", [2], [4])]
    assert all(not len(x) for _, x, _ in ports.written_rows(g, route, {}))


def test_local_budget_keeps_switches_apart_and_coalesces_ratios():
    g = topology.from_edges(4, [(0, 1)] * 3 + [(1, 2), (2, 3), (3, 0)], capacity=np.full(4, 4))
    tab = {
        ("spray", 2, 0): {1: 6, 3: 2},    # 4 lanes
        ("point", 2, 0): {3: 1, 1: 3},    # same local mass, different role and scale
        ("spray", 1, 0): {1: 2, 3: 3},    # same support, different shares
        ("spray", 3, 0): {1: 1, 3: 0},    # single neighbor, three lanes
        ("point", 3, 2): {3: 10},         # single lane, no group needed with sharing
        ("spray", 2, 1): {0: 2, 2: 3},    # cannot share state on switch 0
    }
    data = ports.local_counts(g, tab)
    assert data["groups"].tolist() == [4, 1, 1, 0]
    assert data["neighbors"].tolist() == [7, 2, 1, 0]
    assert data["lanes"].tolist() == [15, 4, 1, 0]
    assert data["shared_lanes"].tolist() == [11, 4, 0, 0]
    assert all(not counts.any() for counts in ports.local_counts(g, {}).values())


@pytest.mark.parametrize("invalid", [{1: 0}, {1: -1}, {2: 3}])
def test_local_budget_rejects_invalid_choices(invalid):
    g = topology.from_edges(3, [(0, 1), (1, 2)])
    with pytest.raises(ValueError, match="invalid choice"):
        ports.local_counts(g, {("spray", 2, 0): invalid})
