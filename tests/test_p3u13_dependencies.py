"""Independent path enumeration, retention arithmetic, and passive htsim instrumentation."""

from itertools import permutations

import numpy as np
import pytest

from rnglab import htsim_export as hx
from rnglab import shortest, spraypoint, topology
from rnglab.experiments import pfc_dependencies as audit


def test_parallel_links_and_arrival_stop():
    topo = topology.from_edges(3, [(0, 1), (0, 1), (1, 2), (1, 2)])
    routing = shortest.build(topo)
    links = hx.links(topo, hx.hosts_per_switch(topo, 1))
    edges = audit.turns(links, routing, [(0, 2), (1, 1), (2, 1)])
    assert edges == {(a, b): (0, 2) for a in (0, 2) for b in (4, 6)}
    assert audit.describe(links, edges)["cyclic_sccs"] == 0


@pytest.mark.parametrize("spray", [True, False])
def test_reachable_turns_equal_exhaustive_paths(spray):
    topo = topology.random_regular(10, 4, seed=4)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1)) if spray else shortest.build(topo)
    links = hx.links(topo, hx.hosts_per_switch(topo, 1))
    pairs = list(permutations(range(10), 2))
    expected = set()

    def visit(u, t, path):
        if u == t:
            expected.update(zip(path, path[1:]))
            return
        for i in np.flatnonzero(links.tail[:links.fabric] == u):
            if (spray and not path) or links.head[i] in routing.next_hop[t, u]:
                visit(links.head[i], t, path + [i])

    for s, t in pairs:
        visit(s, t, [])
    got = audit.turns(links, routing, pairs)
    assert got.keys() == expected
    if spray:
        # For u != w, spraying u -> v toward w forces v (WP0) to point to w.
        for i in range(links.fabric):
            for j in np.flatnonzero(links.tail[:links.fabric] == links.head[i]):
                if links.tail[i] != links.head[j]:
                    assert (i, j) in got
        assert audit.describe(links, got)["cycle_without_reversals"]
    for edge, pair in got.items():
        expected.clear()
        visit(*pair, [])
        assert edge in expected


def retained(held, paused=(0, 1, 2)):
    topo = topology.from_edges(3, [(0, 1), (1, 2)])
    links = hx.links(topo, hx.hosts_per_switch(topo, 1))
    return audit.persistent(links, {(0, 1), (1, 0), (0, 2), (3, 1)},
                            {"low_bytes": 10, "paused": list(paused), "held": held})


def test_equal_threshold_and_blocked_predecessor():
    r = retained([[0, 1, 10], [1, 0, 15], [3, 1, 13]], paused=[0, 1, 3])
    assert r["retained_channels"] == [0, 1, 3]
    assert r["cyclic_channels"] == 2
    assert not r["cycle_without_reversals"]
    assert r["cycle"] == [[0, 1, 0, 1, 0, 10], [1, 0, 1, 0, 1, 15]]


def test_prune_to_fixed_point():
    # 2 drains, then 0 drops below the threshold, then 1 drains.
    assert retained([[0, 1, 9], [1, 0, 10], [0, 2, 5]])["retained_channels"] == []
    assert retained([], paused=[])["cycle"] == []


@pytest.mark.parametrize("bad", [[[1, 2, 3]], [[0, 1, 0]], [[0, 1, 2]] * 2, [[0, 3, 4]]])
def test_invalid_observations(bad):
    with pytest.raises(ValueError, match="held turn"):
        retained(bad)


@pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
def test_probe_keeps_packet_results(tmp_path):
    topo = topology.random_regular(10, 4, seed=4)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1))
    graph, matrix, obs = (tmp_path / n for n in ("graph", "matrix", "pfc"))
    hx.write_graph(graph, topo, routing, hx.hosts_per_switch(topo, 4))
    hx.write_matrix(matrix, 40, np.arange(40), np.roll(np.arange(40), 4), 0)

    def replay(extra):
        return hx.run(graph, matrix, tmp_path / "out", transport="roce", trace=True,
                      end_us=150, extra=("-pfc_pkts", "2", "5", *extra))

    base = replay(())
    watched = replay(("-pfc_window", str(obs)))
    assert audit.parse_window(obs)["low_bytes"] == 8192
    assert base.header["events"] == watched.header["events"]
    for key in ("link_bytes", "rx_window", "rx_end", "trace"):
        np.testing.assert_array_equal(getattr(base, key), getattr(watched, key))
    with pytest.raises(RuntimeError, match="requires lossless"):
        replay(("-lossy", "-pfc_window", str(obs)))
