"""Per-rail Clos: independent rail planes, counted by hand, carrying rail-aligned traffic at NIC rate."""

import numpy as np
import pytest

from rnglab import aifabric, attachment, oversub, shortest
from rnglab.experiments import rail_clos
from rnglab.verify import verify


def test_two_plane_clos_by_hand():
    # 8 ports, 2 GPUs per server, 32 GPUs: each rail has 16 NICs, so 4 leaves of 4 NICs and 4 uplinks;
    # 4 leaves x c <= 8 spine ports gives c = 2 links per leaf-spine pair and 4/2 = 2 spines. A plane is
    # 6 switches, two planes 12 = 3G/P.
    topo, att = aifabric.per_rail_clos(32, 8, gpus_per_server=2)

    assert aifabric.counts(topo, att) == {"gpus": 32, "switches": 12, "tiers": {"leaf": 8, "spine": 4},
                                          "fabric_links": 32, "nic_links": 32, "links": 64, "ports_used": 96,
                                          "ports": 96}
    assert topo.meta["plane_tiers"] == {"leaf": 4, "spine": 2}
    assert topo.endpoint.tolist() == ([True] * 4 + [False] * 2) * 2
    plane = np.arange(topo.n) // 6
    assert np.array_equal(plane[topo.arc_src], plane[topo.nbr])  # no link between planes
    assert att.switch[:8].tolist() == [0, 6, 0, 6, 0, 6, 0, 6]  # servers 0-3: rail 0 on leaf 0, rail 1 on leaf 6
    assert att.switch[8:10].tolist() == [1, 7]

    routing = shortest.build(topo)
    assert verify(topo, routing).ok
    for seed in (1, 2):
        for flows in (rail_clos.leaf_permutation(topo, att, seed), rail_clos.server_permutation(att, seed)):
            assert np.array_equal(att.rail[flows.src], att.rail[flows.dst])  # rail-aligned
            tr = attachment.switch_traffic(att, flows)
            assert oversub.lp(topo, routing, tr).r <= 1 + 1e-6
            assert oversub.ecmp(topo, routing, tr).r <= 1 + 1e-6
    tr = attachment.switch_traffic(att, rail_clos.leaf_permutation(topo, att, 1))
    assert oversub.lp(topo, routing, tr).r == pytest.approx(1.0, abs=1e-6)  # every uplink full


def test_cross_rail_pair_has_no_path():
    topo, att = aifabric.per_rail_clos(32, 8, gpus_per_server=2)
    cross = attachment.switch_traffic(att, rail_clos._flows([0], [3], {}))  # server 0 rail 0 to server 1 rail 1
    assert not oversub.routable(topo, shortest.build(topo), cross)[0]


def test_three_tier_planes():
    topo, att = aifabric.per_rail_clos(64, 8, gpus_per_server=2, tiers=3)
    c = aifabric.counts(topo, att)
    assert topo.meta["plane_tiers"] == {"leaf": 8, "aggregation": 8, "spine": 4}
    assert c["switches"] == 5 * 64 // 8
    assert c["fabric_links"] == 2 * 64
    routing = shortest.build(topo)
    tr = attachment.switch_traffic(att, rail_clos.leaf_permutation(topo, att, 3))
    assert oversub.lp(topo, routing, tr).r == pytest.approx(1.0, abs=1e-6)


@pytest.mark.parametrize("gpus, ports, plane", [(1024, 64, {"leaf": 4, "spine": 2}),
                                                 (4096, 64, {"leaf": 16, "spine": 8}),
                                                 (16384, 64, {"leaf": 64, "spine": 32}),
                                                 (1024, 128, {"leaf": 2, "spine": 1}),
                                                 (4096, 128, {"leaf": 8, "spine": 4}),
                                                 (16384, 128, {"leaf": 32, "spine": 16})])
def test_counts_match_three_g_over_p(gpus, ports, plane):
    topo, att = aifabric.per_rail_clos(gpus, ports)
    c = aifabric.counts(topo, att)
    assert topo.meta["plane_tiers"] == plane
    assert c["switches"] == 3 * gpus // ports
    assert c["fabric_links"] == gpus
    assert c["ports_used"] == c["ports"]
