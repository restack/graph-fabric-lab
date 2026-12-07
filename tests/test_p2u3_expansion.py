"""The appendix A growth procedure on a ShuffleBox plant (rnglab.expansion).

Rooms here are 20 ToRs of d = 64, so 10 boxes of 32 r-ports per panel and 40 c-ports.
"""

import numpy as np
import pytest

from rnglab.expansion import Growth, Stage, beta_star, deploy, model_a1, stages
from rnglab.shufflebox import LINK, TOO_LONG, audit, trace

D = 64


def grown(rooms, *, tors=20, first_phase=None, seed=1, **options):
    """Deploy `rooms` full rooms and return the Growth and every panel patch."""
    patches = []
    for (kind, info), growth in deploy(stages(rooms, tors, D, first_phase=first_phase), D, seed, **options):
        if kind == "panel":
            patches.append(info)
    return growth, patches


def trunk_matrix(growth):
    stage_of = np.repeat(growth.box_stage, growth.lanes)
    k = len(growth.landed)
    counts = np.zeros((k, k), dtype=int)
    ends = np.flatnonzero(growth.cport_peer >= 0)
    np.add.at(counts, (stage_of[ends], stage_of[growth.cport_peer[ends]]), 1)
    return counts


def test_stages_fill_whole_boxes_and_split_the_first_room():
    assert stages(5, 100, 64) == [Stage(room, 50, 100) for room in range(5)]
    split = stages(5, 100, 64, first_phase=0.3)
    assert split[:3] == [Stage(0, 15, 30), Stage(0, 35, 70), Stage(1, 50, 100)]
    with pytest.raises(ValueError):
        stages(2, 101, 64)


@pytest.mark.parametrize("picker", ["port", "lane_pair"])
@pytest.mark.parametrize("wiring", ["xor", "transpose"])
def test_every_step_is_a_valid_plant(picker, wiring):
    for (kind, _), growth in deploy(stages(3, 20, D, first_phase=0.3), D, 2, picker=picker, wiring=wiring):
        if growth.router_stage:
            report = audit(trace(growth.plant(), keep_parallel=True))
            assert all(v == 0 for v in report["violations"].values()), (kind, report["violations"])


def test_trunks_split_each_panel_evenly_among_landed_rooms():
    # 40 c-ports per panel: 20 to the other room of two, round(40/3) = 13 to each of three.
    growth, patches = grown(2)
    assert trunk_matrix(growth).tolist() == [[0, 20], [20, 0]]
    growth, patches = grown(3)
    assert trunk_matrix(growth).tolist() == [[0, 13, 13], [13, 0, 13], [13, 13, 0]]
    assert [p.trunks_broken for p in patches] == [0, 0, 7]
    assert [p.trunks_made for p in patches] == [0, 20, 26]


def test_freed_cports_go_to_the_new_room():
    growth = Growth(stages(3, 20, D), D, 3)
    growth.land_panel(0)
    for _ in range(20):
        growth.land_rack()
    growth.land_panel(1)
    trunked_before = growth.cport_peer.copy()
    for _ in range(20):
        growth.land_rack()
    growth.land_panel(2)
    stage_of = np.repeat(growth.box_stage, growth.lanes)
    was_trunked = np.flatnonzero(trunked_before >= 0)
    moved = was_trunked[growth.cport_peer[was_trunked] != trunked_before[was_trunked]]
    assert moved.size == 2 * 7
    assert np.all(stage_of[growth.cport_peer[moved]] == 2)


def test_lane_pair_trunks_both_cports_of_a_pair_in_a_new_panel():
    growth, _ = grown(2, picker="lane_pair")
    new = np.flatnonzero(np.repeat(growth.box_stage, growth.lanes) == 1).reshape(-1, 2)
    trunked = growth.cport_peer[new] >= 0
    assert np.all(trunked[:, 0] == trunked[:, 1])


def test_racks_take_free_rports_of_their_own_stage():
    growth = Growth(stages(1, 20, D, first_phase=0.5), D, 4)
    growth.land_panel(0)
    ports = [growth.land_rack() for _ in range(10)]
    rport = np.flatnonzero(growth.rport_router >= 0)
    assert np.all(growth.box_stage[rport // growth.r_ports] == 0)
    assert np.all(np.bincount(growth.rport_router[rport]) == D // growth.lanes)
    assert len({int(p) for taken in ports for p in taken}) == 10 * D // growth.lanes
    with pytest.raises(ValueError):
        growth.land_rack()  # router 10 belongs to stage 1, not landed yet


def test_transpose_room_one_matches_only_by_a_direct_bridge():
    # Paper p.15: a room-1 uplink matches only when its c-port ShuffleBack bridges it to an
    # r-port that holds another router. Count those bridges from the plant itself.
    growth = Growth(stages(1, 20, D), D, 5, wiring="transpose")
    growth.land_panel(0)
    for _ in range(9):
        growth.land_rack()
    plant = growth.plant()
    owner = plant.rport_router.reshape(-1, plant.r_ports)
    partner = owner[:, np.arange(plant.r_ports) ^ 1]  # transpose bridges r-ports 2k and 2k+1
    bridged = np.sum((owner >= 0) & (partner >= 0) & (owner != partner)) * plant.lanes
    paths = trace(plant, keep_parallel=True).meta["paths"]
    assert 2 * np.sum(paths.kind == LINK) == bridged


@pytest.mark.parametrize("picker, lost", [("lane_pair", False), ("port", True)])
def test_an_empty_panel_breaks_room_one_links_only_with_single_port_picks(picker, lost):
    growth = Growth(stages(2, 20, D), D, 6, picker=picker, wiring="transpose")
    growth.land_panel(0)
    for _ in range(20):
        growth.land_rack()
    growth.land_panel(1)
    paths = trace(growth.plant(), keep_parallel=True).meta["paths"]
    assert bool(np.any(paths.kind == TOO_LONG)) == lost


def test_model_a1_and_theorem_a1():
    assert model_a1([0.05, 0.1], [0.1, 0.2]).tolist() == pytest.approx([0.5, 1.0])
    # Stage [0.1, 0.2] bottoms out at the geometric mean: 2 sqrt(0.5) - 0.5.
    assert model_a1([np.sqrt(0.02)], [0.1, 0.2])[0] == pytest.approx(2 * np.sqrt(0.5) - 0.5)
    assert beta_star(0.8) == pytest.approx(0.8 * (1 - np.sqrt(0.2)) ** 2)
    first = beta_star(0.8) / 0.8
    t = np.linspace(beta_star(0.8), 1, 20001)
    assert model_a1(t, [first, 1.0]).min() == pytest.approx(0.8, abs=1e-6)
