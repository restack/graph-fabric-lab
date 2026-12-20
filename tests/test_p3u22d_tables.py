import copy
from collections import Counter
from itertools import combinations
from types import SimpleNamespace

import numpy as np
import pytest

from rnglab import equal_slots as slots
from rnglab import slot_tables as files
from rnglab import spraypoint, topology, weight_precision
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc


def small():
    g = topology.from_edges(4, list(combinations(range(4), 2)), capacity=np.full(4, 2))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.array([1, 2, 3, 0])
    tr = pc.full_permutation(g, sigma)
    table = slots.paths(g, route, sigma)
    u = g.nbr[table.arcs[:, 0]]
    s = g.arc_src[table.arcs[:, 0]]
    counts = ((u == tr.dst[s]) | (u == (s - 1) % g.n)).astype(int)
    scene = SimpleNamespace(topo=g, route=route, demand=tr, inputs={"plant_sha256": "H", "h_traffic_sha": "T"})
    row = {"width": 1, "demand": 2, "fabric_sha256": "H", "traffic_sha": "T", "counts": aa.pack(counts, "u1")}
    return scene, row


@pytest.mark.parametrize(("variant", "load"), [("slots_full", 1), ("slots_narrow", 2)])
def test_slot_table_has_the_certified_load(tmp_path, variant, load):
    scene, row = small()
    info = files.write(tmp_path / "w", scene, variant, row, flow_scale=1, weight_scale=65536)
    assert info["quantized_r"] == load and info["spray"] == 4
    assert info["point"] > 0


@pytest.mark.parametrize("field", ["fabric_sha256", "traffic_sha"])
def test_reject_wrong_input(tmp_path, field):
    scene, row = small()
    with pytest.raises(ValueError, match="wiring"):
        files.write(tmp_path / "w", scene, "slots_full", {**row, field: "other"}, flow_scale=1, weight_scale=65536)


def test_lane_weights_encode_probabilities_not_slot_multiplicity(tmp_path):
    g = topology.from_edges(3, [(0, 1)] * 2 + [(0, 2)] * 3 + [(1, 2)], capacity=np.ones(3))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    tr = pc.full_permutation(g, np.array([1, 2, 0]))
    key = ("spray", 2, 0)
    groups = {key: Counter({1: 1, 2: 2})}
    tab = files.encode_slots(g, groups)
    assert tab[key] == {1: 3, 2: 4}
    path = tmp_path / "lanes"
    weight_precision.write_table(path, tab, g.n, "check")
    files.check_file(path, g, route, tr, groups=groups)
    broken = copy.deepcopy(tab)
    broken[key][2] += 1
    weight_precision.write_table(path, broken, g.n, "wrong")
    with pytest.raises(ValueError, match="proportions"):
        files.check_file(path, g, route, tr, groups=groups)
    with pytest.raises(ValueError, match="wrong slot groups"):
        files.check_file(path, g, route, tr, groups={})
    with pytest.raises(ValueError, match="missing lane"):
        files.encode_slots(g, {key: Counter({0: 2})})


def test_no_second_stage_change_in_first_only(tmp_path):
    scene, row = small()
    g, tr = scene.topo, scene.demand
    send = 2 * (g.nbr == tr.dst[g.arc_src]).astype(int)
    row["flow"] = aa.pack(send, "<u4")
    info = files.write(tmp_path / "w", scene, "first_only", row, flow_scale=1, weight_scale=65536)
    assert info["quantized_r"] == 2 and info["point"] == 0
    row["flow"] = aa.pack(send * 0, "<u4")
    with pytest.raises(ValueError, match="incomplete first-hop"):
        files.write(tmp_path / "w", scene, "first_only", row, flow_scale=1, weight_scale=65536)


def test_refuse_partial_counts_and_wrong_widths():
    scene, row = small()
    args = (scene.topo, scene.route, scene.demand)
    for bad in (0, 3):
        with pytest.raises(ValueError, match="width"):
            files.group_slots(*args, row, bad)
    row["counts"] = aa.pack(aa.unpack(row["counts"], "u1") * 0, "u1")
    with pytest.raises(ValueError, match="packing"):
        files.group_slots(*args, row, 2)
