"""fail() on small graphs: links, parallel links, nodes, and the routings rebuilt after them."""

import numpy as np
import pytest

from rnglab import fattree, graphs, oversub, shortest
from rnglab.failures import fail, physical_links
from rnglab.shufflebox import lost_links
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import from_edges
from rnglab.traffic import Traffic
from rnglab.verify import verify


def arc(topo, u, v):
    return int(np.flatnonzero((topo.arc_src == u) & (topo.nbr == v))[0])


def pair(s, t):
    return Traffic(src=np.array([s], dtype=np.int32), dst=np.array([t], dtype=np.int32), rate=np.ones(1), meta={})


def chain():
    # 0 = 1 = 2 with 3 links 0-1 and 2 links 1-2; node 0 sends 3 units to 2.
    return from_edges(3, [(0, 1)] * 3 + [(1, 2)] * 2)


def test_failing_parallel_links_one_at_a_time():
    topo = chain()
    one = fail(topo, links=[arc(topo, 1, 2)])
    same = fail(topo, links=[arc(topo, 2, 1)])  # either arc names the link
    both = fail(topo, links=[arc(topo, 1, 2), arc(topo, 2, 1)])

    assert one.arc_capacity.tolist() == same.arc_capacity.tolist() == [3, 3, 1, 1]
    assert both.neighbors(1).tolist() == [0]  # the arc is gone
    assert one.capacity.tolist() == topo.capacity.tolist()  # servers still send what they sent
    assert one.meta["failed_links"] == 1 and one.meta["base"] is topo.meta
    with pytest.raises(ValueError, match="more links"):
        fail(topo, links=[arc(topo, 1, 2)] * 3)

    # 3 units over the 1-2 links: r = 3/2 intact, 3/1 with one of them down.
    for degraded, r in ((topo, 1.5), (one, 3.0)):
        routing = shortest.build(degraded)
        assert verify(degraded, routing).ok
        assert oversub.lp(degraded, routing, pair(0, 2)).r == pytest.approx(r, rel=1e-6)
        assert oversub.ecmp(degraded, routing, pair(0, 2)).r == pytest.approx(r)


def test_failed_node_stops_sending_and_strands_what_crossed_it():
    topo = chain()
    down = fail(topo, nodes=[1])

    assert down.nbr.size == 0
    assert down.endpoint.tolist() == [True, False, True]
    assert down.capacity.tolist() == [3.0, 0.0, 2.0]
    routing = shortest.build(down)
    report = verify(down, routing)
    assert report.ok
    assert report.stats["unreachable_endpoint_pairs"] == 2  # 0 -> 2 and 2 -> 0
    assert routing.destinations.tolist() == [0, 2]
    assert oversub.routable(down, routing, pair(0, 2)).tolist() == [False]


def test_physical_links_count_parallel_links():
    topo = chain()
    links = physical_links(topo)

    assert links.size == 5
    assert sorted(zip(topo.arc_src[links].tolist(), topo.nbr[links].tolist())) == [(0, 1)] * 3 + [(1, 2)] * 2
    assert fail(topo, links=links).nbr.size == 0


def test_random_link_failure_on_a_random_regular_graph():
    topo = graphs.make("random_regular", 64, 8, 1)
    links = physical_links(topo)
    rng = np.random.default_rng(0)
    down = fail(topo, links=rng.choice(links, size=links.size // 10, replace=False))

    assert down.arc_capacity.sum() // 2 == links.size - links.size // 10
    assert np.array_equal(down.capacity, topo.capacity)
    routing = build(down, SpraypointConfig(p=4, h=2, seed=1))
    assert verify(down, routing).ok


def test_fat_tree_pod_loses_its_aggregation_switches():
    # 8 ports, pods of 3 ToRs with 2 aggregation switches each: failing both of pod 0's
    # aggregation switches cuts ToRs 0-2 off from every other ToR and from each other.
    topo = fattree.topology(8, 3, 4, tors_per_pod=3)
    down = fail(topo, nodes=[12, 13])
    routing = shortest.build(down)
    report = verify(down, routing)

    assert report.ok
    assert np.all(down.link_degree[:3] == 0)
    assert report.stats["unreachable_endpoint_pairs"] == 12 * 11 - 9 * 8  # pairs touching ToRs 0-2
    tr = Traffic(src=np.array([0, 3, 4], dtype=np.int32), dst=np.array([3, 0, 5], dtype=np.int32),
                 rate=np.ones(3), meta={})
    assert oversub.routable(down, routing, tr).tolist() == [False, False, True]


def test_shufflebox_panel_and_room_failures():
    topo = graphs.make("shufflebox", 64, 8, 5, rooms=2)
    room0 = np.flatnonzero(topo.meta["plant"].router_room == 0)

    panel = fail(topo, links=lost_links(topo, panels=[0]))
    # Every path of a router starts in its own room's panel, so room 0's routers lose every link.
    assert np.all(panel.link_degree[room0] == 0)
    assert panel.endpoint[room0].all()
    room = fail(topo, links=lost_links(topo, panels=[0]), nodes=room0)
    assert np.array_equal(room.arc_capacity, panel.arc_capacity)
    assert not room.endpoint[room0].any()

    for degraded in (panel, room):
        report = verify(degraded, build(degraded, SpraypointConfig(p=4, h=2, seed=5)))
        assert report.ok
    assert verify(room, build(room, SpraypointConfig(p=4, h=2, seed=5))).stats["unreachable_endpoint_pairs"] == 0
