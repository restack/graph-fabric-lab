"""ShuffleBox plants traced by hand.

Hand layouts use a small box: 4 r-ports of 2 lanes, 2 c-ports of 4 slots, port ids
box*6 + i for r-port i and box*6 + 4 + j for c-port j. Global r-port b*4 + i, c-port b*2 + j.
Transpose wiring puts r-port s in slot s of both c-ports; xor puts r-ports 0,2,1,3 in the
slots of c-port 1, so its ShuffleBack pairs (0,2) and (1,3) instead of (0,1) and (2,3).
"""

import numpy as np
import pytest

from rnglab import graphs
from rnglab.shufflebox import (
    LINK,
    PARALLEL,
    SELF_LOOP,
    TOO_LONG,
    Plant,
    audit,
    box_wiring,
    build_plant,
    lost_links,
    trace,
)


def small_plant(*, rport_router, cport_peer, box_room, router_room, d=2, wiring="transpose"):
    return Plant(d=d, r_ports=4, lanes=2, router_room=np.array(router_room), box_room=np.array(box_room),
                 rport_router=np.array(rport_router), cport_peer=np.array(cport_peer),
                 slot_rport=box_wiring(wiring, 4, 2))


def edges(topo):
    return {(int(u), int(v)) for u, v in zip(topo.arc_src, topo.nbr) if u < v}


def visited(ports):
    return [int(p) for p in ports if p >= 0]


def pairs_of(topo, links):
    """The (u, v), u < v, of each lost link, sorted; a pair repeats once per link."""
    return sorted((int(topo.arc_src[a]), int(topo.nbr[a])) for a in links)


def one_box(wiring):
    # Routers 0-3 on r-ports 0-3 of one box, both c-ports ShuffleBacked (Figure 6a).
    return small_plant(rport_router=[0, 1, 2, 3], cport_peer=[-1, -1], box_room=[0], router_room=[0] * 4,
                       wiring=wiring)


def two_rooms():
    # Room 0: routers 0, 1 on r-ports 0, 1 of box 0. Room 1: routers 2, 3 on r-ports 0, 1 of box 1.
    # One trunk joins c-port 0 of both boxes; both c-ports 1 are ShuffleBacked.
    return small_plant(rport_router=[0, 1, -1, -1, 2, 3, -1, -1], cport_peer=[2, -1, 0, -1],
                       box_room=[0, 1], router_room=[0, 0, 1, 1])


def three_rooms():
    # Router 0 on box 0, router 1 on box 2, box 1 empty (all r-ports ShuffleBacked).
    # Trunks: c-port 0 of box 0 to c-port 0 of box 1, c-port 1 of box 1 to c-port 0 of box 2.
    return small_plant(rport_router=[0, -1, -1, -1, -1, -1, -1, -1, 1, -1, -1, -1],
                       cport_peer=[2, -1, 0, 4, 3, -1], box_room=[0, 1, 2], router_room=[0, 2])


def test_transpose_shuffleback_bridges_the_same_pair_on_every_cport():
    # Lane j of r-port 0 meets r-port 1 through c-port j, for j = 0 and 1: two paths, one link.
    topo = trace(one_box("transpose"))
    paths = topo.meta["paths"]

    assert edges(topo) == {(0, 1), (2, 3)}
    assert topo.degree.tolist() == [1, 1, 1, 1]
    assert sorted(paths.kind.tolist()) == [LINK, LINK, PARALLEL, PARALLEL]
    assert paths.connectors.tolist() == [3, 3, 3, 3]  # r-port, ShuffleBacked c-port, r-port


def test_xor_shuffleback_pairs_differ_per_cport():
    # c-port 0 pairs (0,1), (2,3); c-port 1 pairs (0,2), (1,3): a 4-cycle, every lane used.
    topo = trace(one_box("xor"))

    assert edges(topo) == {(0, 1), (2, 3), (0, 2), (1, 3)}
    assert topo.degree.tolist() == [2, 2, 2, 2]


def test_paths_through_a_trunk_and_through_a_shuffleback():
    # 0 lane 0 -> c-port 0 slot 0 -> trunk -> r-port 0 of box 1 = router 2 (Figure 6b, 4 ports).
    # 0 lane 1 -> c-port 1 slot 0 -> ShuffleBack -> slot 1 -> router 1 (Figure 6a, 3 ports).
    # Likewise 1-3 through the trunk and 2-3 through box 1's ShuffleBack.
    topo = trace(two_rooms())
    paths = topo.meta["paths"]

    assert edges(topo) == {(0, 2), (0, 1), (1, 3), (2, 3)}
    assert topo.degree.tolist() == [2, 2, 2, 2]
    by_pair = {tuple(sorted((int(topo.arc_src[a]), int(topo.nbr[a])))): visited(ports)
               for a, ports in zip(paths.arc, paths.ports)}
    assert by_pair[(0, 2)] == [0, 4, 10, 6]  # r-port 0, c-port 0 of box 0, c-port 0 of box 1, r-port 0 of box 1
    assert by_pair[(0, 1)] == [0, 5, 1]


def test_seven_connectors_pass_and_eleven_are_disabled():
    # Lane 0 of router 0 crosses box 1 through its r-port 0 ShuffleBack (Figure 6c):
    # r0 c0 | c0 r0(SB) c1 | c0 r0 of boxes 0, 1, 2 = 7 ports. Lane 1 also turns at r-port 1
    # ShuffleBacks in boxes 0, 1 and 2 and at c-port 1 of box 2: 11 ports.
    topo = trace(three_rooms())
    paths = topo.meta["paths"]

    assert sorted(zip(paths.connectors.tolist(), paths.kind.tolist())) == [(7, LINK), (11, TOO_LONG)]
    assert visited(paths.ports[paths.kind == LINK][0]) == [0, 4, 10, 6, 11, 16, 12]
    assert edges(topo) == {(0, 1)}
    assert topo.degree.tolist() == [1, 1]

    looser = trace(three_rooms(), max_connectors=11)
    assert sorted(looser.meta["paths"].kind.tolist()) == [LINK, PARALLEL]


def test_two_rports_of_one_router_bridged_in_a_box_make_a_self_loop():
    # Footnote 6: router 0 holds r-ports 0 and 1, which both c-port ShuffleBacks bridge.
    plant = small_plant(rport_router=[0, 0, -1, -1], cport_peer=[-1, -1], box_room=[0], router_room=[0], d=4)
    topo = trace(plant)

    assert topo.meta["paths"].kind.tolist() == [SELF_LOOP, SELF_LOOP]
    assert topo.degree.tolist() == [0]
    assert audit(topo)["idle_lanes_histogram"] == [0, 0, 0, 0, 1]


def test_lost_links_by_port_box_and_panel():
    topo = trace(two_rooms())

    assert pairs_of(topo, lost_links(topo, boxes=[1])) == [(0, 2), (1, 3), (2, 3)]
    assert pairs_of(topo, lost_links(topo, ports=[4])) == [(0, 2), (1, 3)]  # the trunk's c-port
    assert pairs_of(topo, lost_links(topo, panels=[0])) == [(0, 1), (0, 2), (1, 3)]
    assert lost_links(topo).size == 0


def test_merged_link_survives_while_one_parallel_path_does():
    topo = trace(one_box("transpose"))  # 0-1 runs through c-port 0 (port 4) and c-port 1 (port 5)

    assert lost_links(topo, ports=[4]).size == 0
    assert pairs_of(topo, lost_links(topo, ports=[4, 5])) == [(0, 1), (2, 3)]
    assert pairs_of(topo, lost_links(topo, ports=[0])) == [(0, 1)]  # router 0's r-port


def test_kept_parallel_paths_are_links_and_fail_one_by_one():
    merged, kept = trace(one_box("transpose")), trace(one_box("transpose"), keep_parallel=True)

    assert edges(kept) == edges(merged) == {(0, 1), (2, 3)}
    assert kept.arc_capacity.tolist() == [2, 2, 2, 2]
    assert kept.meta["paths"].kind.tolist() == [LINK] * 4
    assert kept.link_degree.tolist() == [2, 2, 2, 2]
    assert not any(audit(kept)["violations"].values())
    assert audit(kept)["idle_lanes_histogram"] == [4]
    # Each c-port carries one path of each pair: losing it costs one of two links.
    assert pairs_of(kept, lost_links(kept, ports=[4])) == [(0, 1), (2, 3)]
    assert pairs_of(kept, lost_links(kept, ports=[4, 5])) == [(0, 1), (0, 1), (2, 3), (2, 3)]


def test_build_plant_counts_small_panels():
    # 2 rooms x 8 routers x 2 r-ports = 16 r-ports per room = 4 boxes, 8 c-ports per panel.
    # Trunks per room pair: 8 * 8 / 16 = 4, so each panel ShuffleBacks the other 4 c-ports.
    plant = build_plant(16, 4, seed=3, rooms=2, r_ports=4, lanes=2)
    peer = plant.cport_peer
    cport_room = np.repeat(plant.box_room, 2)

    assert plant.box_room.tolist() == [0] * 4 + [1] * 4
    assert np.bincount(plant.rport_router[plant.rport_router >= 0]).tolist() == [2] * 16
    rport_room = np.repeat(plant.box_room, 4)
    on = plant.rport_router >= 0
    assert np.array_equal(plant.router_room[plant.rport_router[on]], rport_room[on])
    assert np.sum(peer >= 0) == 8
    assert np.all(peer[peer[peer >= 0]] == np.flatnonzero(peer >= 0))
    assert np.all(cport_room[peer >= 0] != cport_room[peer[peer >= 0]])

    assert np.sum(build_plant(16, 4, seed=3, rooms=2, alpha=0.5, r_ports=4, lanes=2).cport_peer >= 0) == 4
    assert build_plant(16, 4, seed=3, rooms=2, spare=0.5, r_ports=4, lanes=2).box_room.size == 12


def test_build_plant_rejects_more_trunks_than_cports():
    # S2 in 10 rooms: 16 c-ports per panel, round(16 * 16 / 160) = 2 trunks to each of 9 rooms.
    with pytest.raises(ValueError, match="exceed panel c-ports"):
        build_plant(256, 16, seed=1, rooms=10)
    with pytest.raises(ValueError, match="multiple"):
        build_plant(64, 6, seed=1)


def test_xor_wiring_gives_every_cport_its_own_pairs():
    wiring = box_wiring("xor")
    pairs = [frozenset(p) for row in wiring for p in row.reshape(-1, 2).tolist()]

    assert all(sorted(row.tolist()) == list(range(32)) for row in wiring)
    assert len(pairs) == len(set(pairs)) == 4 * 16


def test_generate_through_the_registry_is_seeded_and_passes_audit():
    topo = graphs.make("shufflebox", 64, 8, 5, rooms=2)
    report = audit(topo)

    assert topo.meta["generator"] == "shufflebox"
    assert report["geometry"] == {"d_r": 32, "f_r": 4, "d_c": 4, "f_c": 32}
    assert report["boxes"] == 4  # 32 routers x 2 r-ports per room = 2 boxes
    assert report["trunks_per_room_pair"] == [4, 4]  # 8 c-ports per panel, 8 * 8 / 16
    assert not any(report["violations"].values())
    assert topo.degree.max() <= 8
    assert np.array_equal(topo.nbr, graphs.make("shufflebox", 64, 8, 5, rooms=2).nbr)
    assert not np.array_equal(topo.nbr, graphs.make("shufflebox", 64, 8, 6, rooms=2).nbr)


def test_audit_flags_a_trunk_inside_a_room_and_a_router_short_of_rports():
    plant = small_plant(rport_router=[0, 1, -1, -1, 2, -1, -1, -1], cport_peer=[2, -1, 0, -1],
                        box_room=[0, 0], router_room=[0, 0, 0, 0])
    violations = audit(trace(plant))["violations"]

    assert violations["trunk_inside_one_room"] == 2
    assert violations["router_rport_count"] == 1  # router 3 has no r-port
