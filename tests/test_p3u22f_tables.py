from fractions import Fraction
from types import SimpleNamespace

import numpy as np
import pytest

from rnglab import first_hop as fh
from rnglab import slot_tables, spraypoint, topology, weight_precision
from rnglab import sparse_pointing as sp
from rnglab import sparse_tables as files
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc


def example(demand=3):
    # One unit is missing in each direction on the (0,2) edge.
    b = demand
    edges = [(0, 2)] * (b - 1) + [(0, 3), (1, 2)] + [(1, 3)] * (b + 1)
    sigma = np.array([2, 3, 0, 1])
    g = topology.from_edges(4, edges, capacity=np.full(4, b))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    cols = sp.columns(fh.build(g, route, sigma), route, sigma)
    ticks = np.zeros(len(cols.owner), dtype=np.int64)
    ticks[:8] = [b - 1, 0, 0, b, b - 1, 0, 0, b]
    ticks[8:] = [tuple(a) in ((1, 7, 2), (5, 3, 6)) for a in cols.arcs]
    scene = SimpleNamespace(topo=g, route=route, demand=pc.full_permutation(g, sigma),
                            inputs={"plant_sha256": "plant", "h_traffic_sha": "traffic"})
    row = {"fabric_sha256": "plant", "traffic_sha": "traffic", "selected": 1, "achieved": [2, 2, 1],
           "rounds": [{"flow": aa.pack(ticks, "<u4"), "peak": "1"}]}
    return scene, row, cols, sigma


@pytest.mark.parametrize("variant", ["sparse_scale", "sparse_max"])
@pytest.mark.parametrize("demand", [2, 3, 4, 5, 6, 7, 8])
def test_per_lane_equality(tmp_path, demand, variant):
    scene, row, _, _ = example(demand)
    p = tmp_path / "tiny"
    info = files.write(p, scene, variant, row, 1)
    table = weight_precision.parse_weights(p, 4)
    assert info["point"] == info["active_point"] == 2
    assert info["peak"] == "1" and info["quantized_r"] == pytest.approx(1)
    assert table["point", 2, 3] == {1: 1}
    assert table["point", 0, 1] == {3: 1}
    assert ("spray", 2, 0) not in table


@pytest.mark.parametrize("seed", range(8))
def test_exported_exact_table(seed):
    scene, _, cols, sigma = example()
    g = scene.topo
    rng = np.random.default_rng(seed)
    x = sp.round_flows(cols, rng.random(len(cols.owner)), 2**18)
    original, changed = sp.check_flow(cols, x, 2**18)
    table = slot_tables.encode_slots(g, files.groups(cols, x, sigma))
    peak, active, _ = files.replay(g, scene.route, sigma, table)
    assert peak == original and active == changed[0]


def test_round_winner_to_65535():
    assert files.normalize({3: 72, 8: 72}) == {3: 1, 8: 1}
    # Drop 0.5 exactly, round 1.5 and 2.5 to two.
    assert files.normalize({1: 131070, 2: 1, 3: 3, 4: 5}) == {1: 65535, 3: 2, 4: 2}
    assert files.normalize({30: 3, 40: 2}) == {30: 65535, 40: 43690}


def test_quantized_readback_charges_parallel_lanes():
    scene, _, _, sigma = example()
    table = {("spray", 2, 0): {2: 2, 3: 1}, ("spray", 0, 2): {0: 2, 1: 1},
             ("spray", 1, 3): {1: 1}, ("spray", 3, 1): {3: 1},
             ("point", 2, 3): {1: 1}, ("point", 0, 1): {3: 1}}
    # Each of two direct lanes carries 2/5 * 3, the one other path carries 3/5.
    assert files.replay(scene.topo, scene.route, sigma, table) == (Fraction(6, 5), 2, 5)


@pytest.mark.parametrize(("field", "value"), [("selected", None), ("selected", True), ("selected", -1),
                                                ("traffic_sha", "wrong"), ("fabric_sha256", "wrong"),
                                                ("achieved", [10, 2, 1])])
def test_reject_mismatched_sample(tmp_path, field, value):
    scene, row, _, _ = example()
    with pytest.raises(ValueError):
        files.write(tmp_path / "w", scene, "sparse_max", {**row, field: value}, 1)
