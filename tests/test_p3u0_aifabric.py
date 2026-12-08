"""Rail-optimized fat trees and non-blocking RNGs sized by GPU count, on cases counted by hand."""

import numpy as np
import pytest

from rnglab import aifabric, attachment, collectives, oversub, shortest
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify


def switch_permutation_r(topo, att, routing, seed=1):
    tr = attachment.switch_traffic(att, collectives.switch_permutation(att, 1.0, seed))
    return oversub.lp(topo, routing, tr).r, oversub.ecmp(topo, routing, tr).r


def test_two_tier_rail_tree_by_hand():
    # 8 ports, 2 GPUs per server: a rail group is 2 leaves x 4 servers. 16 GPUs make 4 leaves of 4 NICs
    # and 4 uplinks; 4 leaves x c <= 8 spine ports gives c = 2 links per leaf-spine pair, 4/2 = 2 spines.
    topo, att = aifabric.rail_fat_tree(16, 8, gpus_per_server=2)

    assert aifabric.counts(topo, att) == {"gpus": 16, "switches": 6, "tiers": {"leaf": 4, "spine": 2},
                                          "fabric_links": 16, "nic_links": 16, "links": 32, "ports_used": 48,
                                          "ports": 48}
    assert topo.meta["leaf_spine_links"] == 2
    assert topo.endpoint.tolist() == [True] * 4 + [False] * 2
    assert topo.capacity.tolist() == [4, 4, 4, 4, 0, 0]
    assert att.switch.tolist() == [0, 1] * 4 + [2, 3] * 4  # servers 0-3 on leaves 0-1, servers 4-7 on 2-3

    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    assert switch_permutation_r(topo, att, routing) == pytest.approx((1.0, 1.0), rel=1e-6)


def test_three_tier_rail_tree_by_hand():
    # 64 GPUs need 16 leaves > 8 spine ports, so three tiers: 4 pods of 4 leaves (2 rail groups each),
    # 4 aggregation switches per pod with one link to each leaf, 16 x 4 / 8 = 8 spines.
    topo, att = aifabric.rail_fat_tree(64, 8, gpus_per_server=2)
    c = aifabric.counts(topo, att)

    assert c["tiers"] == {"leaf": 16, "aggregation": 16, "spine": 8}
    assert (c["switches"], c["fabric_links"], c["nic_links"]) == (40, 128, 64)
    assert topo.meta["spine_pod_links"] == [2, 2]
    assert np.all(topo.link_degree + topo.capacity == 8)  # every port holds a fabric link or a NIC
    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    for seed in (1, 2):
        assert switch_permutation_r(topo, att, routing, seed) == pytest.approx((1.0, 1.0), rel=1e-6)


@pytest.mark.parametrize("gpus, ports, tiers", [(1024, 64, {"leaf": 32, "spine": 16}),
                                                 (4096, 64, {"leaf": 128, "aggregation": 128, "spine": 64}),
                                                 (4096, 128, {"leaf": 64, "spine": 32}),
                                                 (16384, 128, {"leaf": 256, "aggregation": 256, "spine": 128})])
def test_rail_tree_counts_match_the_closed_form(gpus, ports, tiers):
    topo, att = aifabric.rail_fat_tree(gpus, ports)
    c = aifabric.counts(topo, att)
    assert c["tiers"] == tiers
    assert c["fabric_links"] == gpus * (len(tiers) - 1)  # every tier boundary carries one link per GPU
    assert c["ports_used"] == c["ports"]


def test_rail_tree_rejects_partial_rail_groups_and_forced_two_tiers():
    with pytest.raises(ValueError):
        aifabric.rail_fat_tree(1000, 64)
    with pytest.raises(ValueError):
        aifabric.rail_fat_tree(4096, 64, tiers=2)


def test_rng_placements_share_one_graph():
    # 32 GPUs, 2 per server, 8-port ToRs with 2 NICs and d = 6: 16 ToRs.
    racks, att_racks = aifabric.rng(32, 8, 2, placement="per_rack", seed=4, gpus_per_server=2)
    rails, att_rails = aifabric.rng(32, 8, 2, placement="rail", seed=4, gpus_per_server=2)

    assert racks.n == 16 and np.all(racks.degree == 6) and np.all(racks.capacity == 2) and racks.endpoint.all()
    assert np.array_equal(racks.nbr, rails.nbr)
    assert att_racks.switch[:4].tolist() == [0, 0, 1, 1]  # server 0 on ToR 0, server 1 on ToR 1
    assert att_rails.switch[:4].tolist() == [0, 1, 0, 1]  # NIC i of servers 0 and 1 on ToR i of group 0
    routing = build(racks, SpraypointConfig(p=2, h=2, seed=4))
    assert verify(racks, routing).ok


def test_dense_rng_is_the_complement_of_a_sparse_one():
    # 8 ToRs with d = 6: the complement of a random perfect matching.
    topo, _ = aifabric.rng(16, 8, 2, placement="per_rack", seed=1, gpus_per_server=2)
    assert topo.n == 8 and np.all(topo.degree == 6)
    assert topo.meta["graph"]["generator"].startswith("complement")


def test_rng_rejects_sizes_without_a_simple_graph():
    with pytest.raises(ValueError):
        aifabric.rng(1024, 64, 32, placement="rail", seed=1)  # 32 ToRs cannot have 32 neighbours
    with pytest.raises(ValueError):
        aifabric.rng(1024, 64, 12, placement="rail", seed=1)  # not whole servers


def test_rng_size_takes_the_fewest_tors_with_a_model_feasible_p():
    sizes = aifabric.rng_sizes(4096, 64)
    assert [(s.nics, s.tors, s.d) for s in sizes] == [(32, 128, 32), (16, 256, 48), (8, 512, 56)]
    assert sizes[0].p_feasible == ()  # 32/32 times a mesh ratio above 1
    pick = aifabric.rng_size(4096, 64)
    assert (pick.nics, pick.tors, pick.d) == (16, 256, 48)
    assert pick.model_ratio(pick.p_feasible[0]) <= 1 < pick.model_ratio(pick.p_feasible[0] - 1)
