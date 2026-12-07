"""P2-U2 failure units: each unit fails the links its definition says, no more and no fewer."""

import numpy as np
import pytest

from rnglab import fattree, shufflebox
from rnglab.experiments.failure_units import draw, pair_min_cuts, route
from rnglab.failures import fail


@pytest.fixture(scope="module")
def plant_graph():
    return shufflebox.generate(96, 16, 3, rooms=4, keep_parallel=True)


def lost(base, failure):
    return int(base.arc_capacity.sum() - fail(base, links=failure.links, nodes=failure.nodes).arc_capacity.sum()) // 2


@pytest.mark.parametrize("model", ["tor", "box", "trunk", "panel", "room"])
def test_shufflebox_units_fail_what_their_fiber_paths_carry(plant_graph, model):
    for size in (1, 2):
        failure = draw(plant_graph, "rng", model, size, np.random.default_rng([size, 7]))
        assert failure.units.size == size == np.unique(failure.units).size
        assert lost(plant_graph, failure) == failure.expected_links > 0


def test_a_trunk_is_32_links_and_a_panel_cuts_its_room_off(plant_graph):
    trunks = draw(plant_graph, "rng", "trunk", 3, np.random.default_rng(1))
    assert lost(plant_graph, trunks) == 3 * shufflebox.F_C

    plant = plant_graph.meta["plant"]
    panel = draw(plant_graph, "rng", "panel", 1, np.random.default_rng(2))
    room = np.flatnonzero(plant.router_room == panel.units[0])
    down = fail(plant_graph, links=panel.links)
    assert np.all(down.link_degree[room] == 0) and down.endpoint[room].all()

    whole = draw(plant_graph, "rng", "room", 1, np.random.default_rng(2))
    assert np.array_equal(np.sort(whole.nodes), room)  # same draw, same room
    assert lost(plant_graph, whole) == lost(plant_graph, panel)  # the routers' links are the panel's


def test_fat_tree_units_lose_every_link_at_their_switches():
    tree = fattree.topology(16, 3, 16, tors_per_pod=6)  # 8-port halves, 4 aggs per pod, 2 links per ToR-agg pair
    for model, per_unit in (("agg", 16), ("spine", 16), ("pod", 6 * 8 + 4 * 4)):
        failure = draw(tree, "fat_tree", model, 2, np.random.default_rng(5))
        assert lost(tree, failure) == failure.expected_links == 2 * per_unit
    pod = draw(tree, "fat_tree", "pod", 1, np.random.default_rng(5))
    down = fail(tree, nodes=pod.nodes)
    assert down.endpoint[:96].sum() == 90


def test_min_cut_counts_stranded_pairs_as_zero_and_skips_dead_ones(plant_graph):
    config = {"rng": {"p": 4, "h": 2}}
    plant = plant_graph.meta["plant"]
    room0, room1 = (np.flatnonzero(plant.router_room == r) for r in (0, 1))
    s = np.array([room0[0], room1[0], room1[1]])
    t = np.array([room1[2], room0[1], room1[3]])
    panel = fail(plant_graph, links=shufflebox.lost_links(plant_graph, panels=[0]))
    out = pair_min_cuts(panel, route(config, "rng", panel, 3), s, t)
    assert out["dead_pairs"] == 0 and out["values"][:2] == [0, 0] and out["values"][2] > 0

    room = fail(plant_graph, links=shufflebox.lost_links(plant_graph, panels=[0]), nodes=room0)
    out = pair_min_cuts(room, route(config, "rng", room, 3), s, t)
    assert out["dead_pairs"] == 2 and out["values"][:2] == [-1, -1] and out["values"][2] > 0
