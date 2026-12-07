import numpy as np
import pytest

from rnglab.paths import path_length_pmf, pointing_hop_pmf
from rnglab.spraypoint import DEST, IR, SpraypointConfig, build, level_sizes, num_levels
from rnglab.topology import from_edges, random_regular
from rnglab.verify import verify

# Triangular prism: triangles 0-1-2 and 3-4-5 joined by 0-3, 1-4, 2-5.
PRISM = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (0, 3), (1, 4), (2, 5)]

# t = 0 hangs off node 1, which has two symmetric branches 2-4 and 3-5 closed by 4-6-7-5.
# With p=1, node 1 picks one branch head as WP1; the other head is an OR node with no IR
# neighbour but a WP0 neighbour, which is where the S3b BFS domains disagree.
BRANCHES = [(0, 1), (1, 2), (1, 3), (2, 4), (3, 5), (4, 6), (6, 7), (7, 5)]


def expected_hops(topo, routing, row):
    pmf = pointing_hop_pmf(topo, routing)[row]
    return pmf @ np.arange(pmf.shape[1])


def test_prism_levels_and_next_hops_by_hand():
    topo = from_edges(6, PRISM)
    routing = build(topo, SpraypointConfig(p=1, h=2, seed=3))
    row = routing.dst_index[0]

    # WP0 = N(0) = {1, 2, 3}; the only unlabelled nodes 4 and 5 become WP1; no IR, no OR.
    assert routing.level[row].tolist() == [DEST, 0, 0, 0, 1, 1]
    hops = [sorted(int(v) for v in routing.next_hop[row, u] if v >= 0) for u in range(6)]
    assert hops == [[], [0], [0], [0], [1, 3], [2, 3]]
    assert verify(topo, routing).ok


@pytest.mark.parametrize("h", [1, 2])
def test_prism_path_lengths_by_hand_do_not_depend_on_h(h):
    # Per destination 5 sources x 3 spray neighbours = 15 paths: 3 reach t in 1 hop,
    # 6 go through WP0 (2 hops), 6 through WP1 (3 hops). Every destination looks alike.
    topo = from_edges(6, PRISM)

    pmf = path_length_pmf(topo, build(topo, SpraypointConfig(p=1, h=h, seed=3)))

    assert pmf == pytest.approx([0, 3 / 15, 6 / 15, 6 / 15])


def test_num_levels():
    assert num_levels(1000, 64, 4) == 1  # n / 2d^2 = 0.12
    assert num_levels(1000, 8, 2) == 3  # 7.8 -> log2 = 2.97
    assert num_levels(16, 1, 2) == 3  # exactly 2^3
    with pytest.raises(ValueError):
        num_levels(1000, 8, 1)


@pytest.mark.parametrize(
    ("domain", "hops"),
    [
        # all_nodes: the OR head points back through WP0 node 1 (2 hops).
        ("all_nodes", [1, 2, 2, 3, 4, 5, 6]),
        # outer_ring_only: it walks the OR ring to IR and back down (7 hops).
        ("outer_ring_only", [1, 2, 3, 4, 5, 6, 7]),
    ],
)
def test_s3b_bfs_domain_on_branches(domain, hops):
    endpoint = np.arange(8) == 0
    topo = from_edges(8, BRANCHES, endpoint=endpoint)
    routing = build(topo, SpraypointConfig(p=1, h=2, seed=5, s3b_bfs_domain=domain))

    report = verify(topo, routing)
    assert report.ok
    assert report.stats["or_without_ir_neighbor"] == 3
    assert sorted(expected_hops(topo, routing, 0)[1:].round(9).tolist()) == hops


def test_s3_without_fallback_leaves_deep_outer_ring_nodes_unrouted():
    endpoint = np.arange(8) == 0
    topo = from_edges(8, BRANCHES, endpoint=endpoint)

    report = verify(topo, build(topo, SpraypointConfig(p=1, h=2, seed=5, s3_fallback=False)))

    assert report.violations.get("no_next_hop") == 3


def test_s2_any_waypoint_shortens_some_inner_ring_paths():
    topo = random_regular(200, 4, seed=11)  # n / 2d^2 = 6.25, so l = 3 at p = 2
    last = build(topo, SpraypointConfig(p=2, h=2, seed=11, s2="wp_last"))
    anyw = build(topo, SpraypointConfig(p=2, h=2, seed=11, s2="any_waypoint"))
    assert last.meta["ell"] == 3
    assert verify(topo, last).ok and verify(topo, anyw).ok

    ir = last.level == IR
    hops_last = np.stack([expected_hops(topo, last, r) for r in range(200)])
    hops_any = np.stack([expected_hops(topo, anyw, r) for r in range(200)])
    assert np.allclose(hops_last[ir], 3 + 2)
    assert hops_any[ir].max() <= 3 + 2 + 1e-9
    assert hops_any[ir].min() < 3 + 2


@pytest.mark.parametrize("parent_order", ["random", "sorted"])
@pytest.mark.parametrize("s2", ["wp_last", "any_waypoint"])
@pytest.mark.parametrize("domain", ["all_nodes", "outer_ring_only"])
def test_flag_combinations_verify_on_a_random_regular_graph(parent_order, s2, domain):
    topo = random_regular(64, 8, seed=2)
    cfg = SpraypointConfig(p=2, h=2, seed=2, s2=s2, s3b_bfs_domain=domain, parent_order=parent_order)

    routing = build(topo, cfg)

    assert verify(topo, routing).ok
    assert path_length_pmf(topo, routing).sum() == pytest.approx(1)


def test_waypoint_levels_grow_by_p():
    topo = random_regular(1000, 64, seed=1)

    sizes = level_sizes(build(topo, SpraypointConfig(p=4, h=2, seed=1)))

    assert sizes["WP0"].tolist() == [64] * 1000
    assert sizes["WP1"].tolist() == [256] * 1000


def test_build_is_deterministic_in_the_seed():
    topo = random_regular(64, 8, seed=2)
    a = build(topo, SpraypointConfig(p=2, h=2, seed=1))
    b = build(topo, SpraypointConfig(p=2, h=2, seed=1))
    c = build(topo, SpraypointConfig(p=2, h=2, seed=2))

    assert np.array_equal(a.next_hop, b.next_hop) and np.array_equal(a.level, b.level)
    assert not np.array_equal(a.next_hop, c.next_hop)
