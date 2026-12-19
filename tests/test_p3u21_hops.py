"""Check P3-U21's separate replay of GraphSwitch text inputs."""

import importlib.util

import numpy as np
import pytest

from rnglab.experiments import breakout_inputs as bi


@pytest.fixture(scope="module")
def hops():
    spec = importlib.util.spec_from_file_location("p3u21_hops", bi.ROOT / "scripts/p3u21_hops.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def triangle(folder, graph_rate=4):
    # Three parallel 0–1 links, one direct 0–2 link and one 1–2 link.
    path = folder / "graph.txt"
    path.write_text(f"""# triangle
htsim-graph 1
switches 3
first_hop all_neighbors
max_switch_hops 3
links 5
0 1
0 1
0 1
0 2
1 2
hosts 2
0 {graph_rate}
2 4
routes 2
2 1 2
0 1 0
""")
    return path


def weights(folder, line):
    path = folder / "table.weights"
    path.write_text(f"# table\nhtsim-weights 1\nswitches 3\nspray 1\n{line}\npoint 0\n")
    return path


def test_wire_format_expands_parallel_lanes_and_applies_weight_per_link(hops, tmp_path):
    lanes, hosts, point, limit = hops.network(triangle(tmp_path))
    assert hosts == [0, 2] and lanes.sum() == 10
    path = tmp_path / "matrix.cm"
    path.write_text("Nodes 2\nConnections 2\nTriggers 0\n0->1 id 1 size 16\n1->0 id 2 size 16\n")
    offered = hops.demand(path, hosts, 3)
    assert offered[0, 2] == offered[2, 0] == 4
    # Just the forward direction makes the peak on 1–2 unambiguous.
    offered[2, 0] = 0
    spray = np.broadcast_to((lanes > 0).astype(int), point.shape).copy()
    peak, mix = hops.propagate(lanes, offered, spray, point, limit)
    assert peak == 3 and list(mix) == [.25, .75, 0]
    # Each of the three lanes to 1 gets weight 1 and the direct lane gets 3.
    rows = hops.apply_weights(weights(tmp_path, "2 0 1:1 2:3"), spray, point)
    assert rows == dict(spray=1, point=0)
    peak, mix = hops.propagate(lanes, offered, spray, point, limit)
    assert peak == 2 and list(mix) == [.5, .5, 0]
    # Omission inside a row must mean zero. Omitted rows stay uniform.
    hops.apply_weights(weights(tmp_path, "2 0 2:1"), spray, point)
    assert list(spray[2, 0]) == [0, 0, 1]
    assert list(spray[0, 2]) == [1, 1, 0]


def test_hops_including_the_final_pointing_choice(hops):
    lanes = np.ones((4, 4), dtype=int) - np.eye(4, dtype=int)
    offered = np.zeros((4, 4))
    offered[0, 3] = 4
    spray = np.zeros((4, 4, 4), dtype=int)
    spray[3, 0, 1] = 1
    point = np.zeros_like(spray)
    point[3, 1, [2, 3]] = [1, 3]
    point[3, 2, 3] = 1
    peak, mix = hops.propagate(lanes, offered, spray, point, 3)
    assert peak == 4 and list(mix) == [0, .75, .25]
    with pytest.raises(ValueError, match="hop bound"):
        hops.propagate(lanes, offered, spray, point, 2)
    point[3, 2, 3] = 0
    with pytest.raises(ValueError, match="unroutable"):
        hops.propagate(lanes, offered, spray, point, 3)


def test_no_fallback_to_a_different_nic_rate(hops, tmp_path):
    with pytest.raises(ValueError, match="400G NIC"):
        hops.network(triangle(tmp_path, 1))


@pytest.mark.parametrize("bad", ["2 0 1:0", "2 0 1:1 1:2", "2 0 0:1", "2 0 3:1", "2 0 1:65537"])
def test_invalid_weight_choice(hops, tmp_path, bad):
    lanes, _, point, _ = hops.network(triangle(tmp_path))
    spray = np.broadcast_to((lanes > 0).astype(int), point.shape).copy()
    with pytest.raises(ValueError, match="weight"):
        hops.apply_weights(weights(tmp_path, bad), spray, point)


def test_check_both_moe_phases_and_remove_local_pairs(hops, tmp_path):
    path = tmp_path / "matrix.cm"
    phase = "0->1 id 1 size 16\n1->2 id 2 size 16\n2->0 id 3 size 16\n"
    path.write_text("Nodes 3\nConnections 6\nTriggers 3\n" + 2 * phase)
    assert hops.demand(path, [0, 0, 1], 2).tolist() == [[0, 4], [4, 0]]
    path.write_text("Nodes 3\nConnections 6\nTriggers 3\n" + phase + phase.replace("16", "32"))
    with pytest.raises(ValueError, match="MoE phases"):
        hops.demand(path, [0, 1, 2], 3)
