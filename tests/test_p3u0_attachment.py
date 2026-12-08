"""Attachment placements and GPU-to-switch demand aggregation, counted by hand."""

import numpy as np
import pytest

from rnglab import attachment
from rnglab.topology import from_edges
from rnglab.traffic import GpuTraffic


def flows(pairs, size):
    pairs = np.asarray(pairs)
    return GpuTraffic(src=pairs[:, 0], dst=pairs[:, 1], bytes=np.asarray(size, dtype=float), meta={"pattern": "test"})


def test_per_rack_puts_a_servers_nics_on_one_switch():
    # Switches 5 and 9, two servers of 4 GPUs each: servers 0-1 (GPUs 0-7) on 5, 2-3 on 9.
    att = attachment.per_rack([5, 9], 2, gpus_per_server=4)

    assert att.gpus == 16 and att.servers == 4 and att.gpus_per_server == 4
    assert att.switch.tolist() == [5] * 8 + [9] * 8
    assert att.server.tolist() == [0] * 4 + [1] * 4 + [2] * 4 + [3] * 4
    assert att.rail.tolist() == [0, 1, 2, 3] * 4
    assert att.switch_capacity(10).tolist() == [0, 0, 0, 0, 0, 8, 0, 0, 0, 8]


def test_rail_puts_nic_i_of_a_group_on_rail_leaf_i():
    # Two groups of 2 rail leaves, 3 servers of 2 GPUs per group.
    att = attachment.rail([0, 1, 2, 3], 3, gpus_per_server=2, nic_capacity=0.5)

    assert att.gpus == 12 and att.servers == 6
    assert att.switch.tolist() == [0, 1, 0, 1, 0, 1, 2, 3, 2, 3, 2, 3]
    assert att.switch_capacity(4).tolist() == [1.5] * 4


def test_attachment_rejects_gpus_not_numbered_server_major():
    with pytest.raises(ValueError):
        attachment.Attachment(gpus=4, server=[0, 1, 0, 1], rail=[0, 0, 1, 1], switch=[0, 0, 1, 1], nic_capacity=1.0,
                              meta={})
    with pytest.raises(ValueError):
        attachment.rail([0, 1, 2], 2, gpus_per_server=2)


def test_attach_makes_nic_switches_the_endpoints():
    # Four leaves and a spine (node 4) that holds no NIC.
    topo = from_edges(5, [(0, 4), (1, 4), (2, 4), (3, 4)])
    att = attachment.rail([0, 1, 2, 3], 3, gpus_per_server=2)
    attached = attachment.attach(topo, att)

    assert attached.endpoint.tolist() == [True, True, True, True, False]
    assert attached.capacity.tolist() == [3, 3, 3, 3, 0]
    assert attached.meta["attachment"]["placement"] == "rail"
    assert np.array_equal(attached.nbr, topo.nbr)


def test_switch_traffic_drops_nvlink_and_same_switch_pairs_and_scales_to_the_busiest_nic():
    # Rail leaves 0-3 as above: GPU 0 = server 0 NIC 0 on leaf 0, GPU 2 = server 1 NIC 0 on leaf 0,
    # GPU 6 = server 3 NIC 0 on leaf 2, GPU 7 on leaf 3, GPU 3 (server 1 NIC 1) on leaf 1, GPU 9 on leaf 3.
    att = attachment.rail([0, 1, 2, 3], 3, gpus_per_server=2)
    tr = attachment.switch_traffic(att, flows([(0, 1), (0, 2), (0, 6), (1, 7), (3, 9)], [100, 4, 4, 4, 2]))

    # 0 -> 1 is NVLink, 0 -> 2 turns at leaf 0. GPU 0's NIC sends 8 bytes, the most of any NIC, so 8
    # bytes are one link unit: leaf 0 -> 2 carries 4/8, leaf 1 -> 3 carries (4 + 2)/8 of 3 NICs.
    got = {(int(s), int(d)): r for s, d, r in zip(tr.src, tr.dst, tr.rate)}
    assert got == pytest.approx({(0, 2): 0.5 / 3, (1, 3): 0.75 / 3})
    assert tr.meta["peak_nic_bytes"] == 8
    assert tr.meta["bytes"] == {"total": 114, "nvlink": 100, "switch_local": 4, "fabric": 10}


def test_receiving_nic_can_be_the_busiest():
    # Two per-rack switches of one 2-GPU server each; GPUs 0 and 1 both send 3 bytes to GPU 2.
    att = attachment.per_rack([0, 1], 1, gpus_per_server=2)
    tr = attachment.switch_traffic(att, flows([(0, 2), (1, 2)], [3, 3]))

    assert tr.meta["peak_nic_bytes"] == 6
    assert (tr.src.tolist(), tr.dst.tolist()) == ([0], [1])
    assert tr.rate.tolist() == pytest.approx([1 / 2])  # 1 link unit out of switch 0's 2 NICs
