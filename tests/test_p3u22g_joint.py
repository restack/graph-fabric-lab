from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import first_hop as fh
from rnglab import sparse_pointing as sp
from rnglab import spraypoint, topology
from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22g-joint-pointing.yaml").read_bytes())


@pytest.fixture
def toy():
    g = topology.from_edges(4, [(0, 2)] + [(0, 3), (1, 2), (1, 3)] * 4, capacity=np.full(4, 2))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.array([2, 3, 0, 1])
    return sp.columns(fh.build(g, route, sigma), route, sigma)


def test_tight_bound_applies_only_to_the_chosen_first_hops(toy):
    # Disable 1 -> 3 as a first hop. Unit prices on both 0 <-> 2 arcs
    # now force one change. One explicit unit via 2 -> 1 -> 3 -> 0 suffices.
    limited = toy.restrict(np.arange(8) != 3)
    price = np.array([1, 0, 0, 0, 1, 0, 0, 0], dtype=np.int64)
    assert sp.necessity(toy, price, 256) == (0, 0, 0)
    assert sp.necessity(limited, price, 256) == (1, 1, 1)
    flow = np.array([0, 2, 2, 0, 0, 1, 0, 2] + [0, 0, 0, 0, 0, 1, 0, 0], dtype=np.int64)
    assert sp.check_flow(limited, flow, 1) == (Fraction(1), (1, 1, 1))
    assert (sp.matrix(limited) @ flow)[4 + 3] > 3  # 1 -> 3 still carries suffix traffic.
    flow[[2, 3]] = 1
    with pytest.raises(ValueError, match="forbidden"):
        sp.check_flow(limited, flow, 1)


@pytest.mark.parametrize("kind", ["uniform", "explicit"])
def test_disable_both_column_types(toy, kind):
    limited = toy.restrict(np.arange(8) != 1)
    flow = np.zeros(len(toy.owner), dtype=np.int64)
    flow[[0, 3, 4, 7]] = 2
    flow[0] -= 1
    column = 1 if kind == "uniform" else 8
    flow[column] += 1
    assert not limited.keep()[column]
    assert sp.check_flow(toy, flow, 1)[0] > 0
    with pytest.raises(ValueError, match="forbidden"):
        sp.check_flow(limited, flow, 1)


@pytest.mark.parametrize("mask", [np.ones(7, dtype=bool), np.arange(8), np.arange(8) > 1])
def test_bad_mask(toy, mask):
    with pytest.raises(ValueError, match="permitted"):
        toy.restrict(mask)


def test_all_rounds_obey_restriction(toy):
    limited = toy.restrict(np.arange(8) != 3)
    matrix = sp.matrix(limited)
    previous = None
    for _ in range(3):
        cost = sp.costs(limited, 10, 2**18, previous)
        values, _, obj = sp.solve(limited, matrix, cost, 1024, **CFG["lp"])
        previous = sp.round_flows(limited, values, 2**18)
        assert (values[~limited.keep()] == 0).all()
        assert sp.check_flow(limited, previous, 2**18)[0] <= 1
        assert abs(cost @ previous / 2**18 - obj) < 1e-4


def test_restricted_price_bound_does_not_exclude_unrestricted_control():
    initial = {"original_price_bound": [2, 1, 1], "h_changed": [0, 0, 0], "cap_changed": [3, 2, 2]}
    candidates = [{"peak": "1", "changed": [2, 1, 2], "necessary": [1, 1, 1]}]
    assert study.summary(initial, candidates)["selected"] == 1
    initial["cap_changed"] = [1, 1, 1]
    with pytest.raises(ValueError, match="exceeds feasible"):
        study.summary(initial, candidates)


@pytest.mark.parametrize(("field", "value"), [("limit", 127), ("gpus", [20480]), ("seeds", [1, 2])])
def test_invalid_join(field, value):
    with pytest.raises(ValueError):
        study.sample({**CFG, field: value})
