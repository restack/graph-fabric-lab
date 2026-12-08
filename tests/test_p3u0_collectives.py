"""Collective byte totals against their algorithm definitions, and what reaches the fabric."""

import numpy as np
import pytest

from rnglab import attachment, collectives


def matrix(flows, n):
    m = np.zeros((n, n))
    np.add.at(m, (flows.src, flows.dst), flows.bytes)
    return m


def test_two_server_ring_allreduce_moves_2_n_minus_1_buffers():
    # 16 ranks, 64 bytes each: the ring moves 2 * 15 * 64 bytes. 8 channels of 8 bytes, each
    # rank sends 2 * 15 / 16 * 8 = 15 bytes per channel to its successor.
    flows = collectives.ring_allreduce([0, 1], 64)
    m = matrix(flows, 16)

    assert flows.bytes.sum() == pytest.approx(2 * 15 * 64)
    assert flows.meta["steps"] == 30
    # Between servers only NIC c to NIC c: GPU c of server 0 to GPU 8 + c and back, 15 bytes each.
    cross = m[:8, 8:]
    assert np.allclose(cross, np.diag([15.0] * 8))
    assert np.allclose(m[8:, :8], np.diag([15.0] * 8))
    # Every GPU sends 8 channels x 15 bytes (NVLink and network together) and receives as much.
    assert np.allclose(m.sum(axis=1), 120) and np.allclose(m.sum(axis=0), 120)


def test_one_server_ring_stays_on_nvlink():
    flows = collectives.ring_allreduce([3], 8, gpus_per_server=4)
    assert flows.bytes.sum() == pytest.approx(2 * 3 * 8)
    assert set(flows.src.tolist()) | set(flows.dst.tolist()) == {12, 13, 14, 15}


def test_ring_reaches_the_fabric_only_between_switches():
    flows = collectives.ring_allreduce([0, 1], 64)

    # One server per ToR: each ToR sends its 8 NICs' worth to the other, rate 1 of 8 NICs.
    racks = attachment.switch_traffic(attachment.per_rack([0, 1], 1), flows)
    assert sorted(zip(racks.src.tolist(), racks.dst.tolist())) == [(0, 1), (1, 0)]
    assert racks.rate.tolist() == pytest.approx([1.0, 1.0])
    assert racks.meta["peak_nic_bytes"] == pytest.approx(15)
    assert racks.meta["bytes"]["fabric"] == pytest.approx(2 * 8 * 15)

    # Both servers in one rail group: NIC c of either server is on leaf c, nothing crosses a leaf.
    rails = attachment.switch_traffic(attachment.rail(np.arange(8), 2), flows)
    assert rails.src.size == 0
    assert rails.meta["bytes"]["switch_local"] == pytest.approx(2 * 8 * 15)


@pytest.mark.parametrize("skew", [0.0, 1.0, 2.0])
def test_all_to_all_moves_e_minus_1_buffers_per_group(skew):
    groups = np.arange(12).reshape(3, 4)
    flows = collectives.all_to_all(groups, 40, skew=skew, seed=5)
    m = matrix(flows, 12)

    assert flows.bytes.sum() == pytest.approx(3 * 3 * 40)
    assert np.trace(m) == 0
    assert m[:4, 4:].sum() == 0 and m[4:8, 8:].sum() == 0  # groups never talk to each other
    if skew == 0:
        assert np.allclose(m[:4, :4][~np.eye(4, dtype=bool)], 10)
    else:
        received = m.sum(axis=0)
        assert received.max() > 2 * received.min()


def test_skewed_all_to_all_is_seeded():
    groups = np.arange(8).reshape(1, 8)
    a = collectives.all_to_all(groups, 1, skew=1.0, seed=1)
    b = collectives.all_to_all(groups, 1, skew=1.0, seed=1)
    c = collectives.all_to_all(groups, 1, skew=1.0, seed=2)
    assert np.array_equal(a.bytes, b.bytes) and not np.array_equal(a.bytes, c.bytes)


def test_parameter_server_pushes_and_pulls_one_model_per_worker():
    flows = collectives.parameter_server([0, 1, 2], [5, 6], 10)
    m = matrix(flows, 7)

    assert flows.bytes.sum() == pytest.approx(2 * 3 * 10)
    assert np.allclose(m[:3, 5:], 5) and np.allclose(m[5:, :3], 5)
    with pytest.raises(ValueError):
        collectives.parameter_server([0, 1], [1, 2], 10)


def test_switch_permutation_is_a_switch_level_matching_under_both_placements():
    for att in (attachment.per_rack(np.arange(6), 2, gpus_per_server=2),
                attachment.rail(np.arange(6), 4, gpus_per_server=2)):  # rail: 3 groups of 2 leaves
        flows = collectives.switch_permutation(att, 1.0, seed=3)
        tr = attachment.switch_traffic(att, flows)

        assert np.all(att.server[flows.src] != att.server[flows.dst])
        assert sorted(tr.src.tolist()) == list(range(6))
        assert sorted(tr.dst.tolist()) == list(range(6))
        assert np.all(tr.src != tr.dst)
        assert tr.rate.tolist() == pytest.approx([1.0] * 6)


def test_gpu_permutation_is_a_derangement():
    flows = collectives.permutation(np.arange(10, 30), 2.0, seed=4)
    assert sorted(flows.dst.tolist()) == list(range(10, 30))
    assert np.all(flows.src != flows.dst) and flows.bytes.sum() == 40


def test_place_job_takes_whole_servers():
    assert collectives.place_job(10, 0.3, "contiguous").tolist() == [0, 1, 2]
    picked = collectives.place_job(100, 0.25, "random", seed=7)
    assert picked.size == 25 and np.all(np.diff(picked) > 0)
    assert np.array_equal(picked, collectives.place_job(100, 0.25, "random", seed=7))
    assert collectives.job_gpus([2, 5], 4).tolist() == [8, 9, 10, 11, 20, 21, 22, 23]
