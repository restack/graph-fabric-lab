import json

import numpy as np
import pytest
import scipy.sparse

from rnglab import attachment, collectives, shortest
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_transport
from rnglab.topology import from_edges

needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
MTU, LINK_BPS = 4096, 100e9


def test_split_keeps_every_byte_and_differs_by_at_most_one():
    parts = hc.split([10, 7, 16], 4)
    assert parts.sum(axis=1).tolist() == [10, 7, 16]
    assert (parts.max(axis=1) - parts.min(axis=1)).max() <= 1


def test_ring_keeps_cross_server_edges_with_all_steps_per_qp():
    att = attachment.per_rack(np.arange(4), 1)  # 4 servers of 8 GPUs, one per switch
    flows = collectives.ring_allreduce(np.array([2, 0, 3, 1]), 64e6)
    s = hc.ring(flows, att.server, 4)
    ranks = 32
    per_edge = 2 * (ranks - 1) / ranks * 64e6 / 8
    assert s.src.size == 4 * 8 * 4  # 4 server hops x 8 channels x 4 QPs
    assert np.all(att.server[s.src] != att.server[s.dst]) and np.all(att.rail[s.src] == att.rail[s.dst])
    assert np.allclose(np.bincount(s.pair, s.size)[np.unique(s.pair)], per_edge, atol=1)
    assert s.barriers == 0 and np.all(s.after < 0)


def test_all_to_all_combine_waits_for_every_dispatch_into_its_sender():
    att = attachment.per_rack(np.arange(4), 1)
    groups = np.array([[0, 8, 16, 24], [1, 9, 17, 25]])  # rail 0 and rail 1 of the four servers
    s = hc.all_to_all(collectives.all_to_all(groups, 4e6), att.server, 2)
    dispatch, combine = s.phase == 0, s.phase == 1
    assert dispatch.sum() == combine.sum() == 2 * 4 * 3 * 2
    assert np.all(s.after[dispatch] < 0) and np.all(s.signals[combine] < 0)
    for b in range(s.barriers):
        gpu = s.dst[dispatch & (s.signals == b)]
        assert np.unique(gpu).size == 1  # one barrier per expert GPU
        assert np.all(s.src[combine & (s.after == b)] == gpu[0])
        assert s.counts()[b] == (dispatch & (s.dst == gpu[0])).sum() == 3 * 2
    assert np.array_equal(s.src[combine], s.dst[dispatch]) and np.array_equal(s.size[combine], s.size[dispatch])


def test_matrix_lists_triggers_on_the_waiting_and_signalling_connections(tmp_path):
    s = hc.ring_steps([0, 1], [1, 0], [1000, 2000], 2)
    hc.write(tmp_path / "m.cm", 2, s)
    lines = (tmp_path / "m.cm").read_text().splitlines()
    assert lines[:3] == ["Nodes 2", "Connections 4", "Triggers 1"]
    assert lines[3:] == ["0->1 id 1 start 0 size 1000 send_done_trigger 1",
                         "1->0 id 2 start 0 size 2000 send_done_trigger 1",
                         "0->1 id 3 trigger 1 size 1000", "1->0 id 4 trigger 1 size 2000",
                         "trigger id 1 barrier count 2"]


def test_fluid_shares_a_link_then_starts_what_a_barrier_releases():
    # Connections 0 and 1 share link 0 (capacity 1); 2 waits for 0's send-done and shares link 0 with 1.
    s = hc.Schedule(src=np.array([0, 1, 2]), dst=np.array([3, 3, 3]), size=np.array([1, 3, 1]),
                    phase=np.array([0, 0, 1]), pair=np.arange(3), after=np.array([-1, -1, 0]),
                    signals=np.array([0, -1, -1]), barriers=1)
    paths = scipy.sparse.csr_array(np.ones((3, 1)))
    finish = hc.fluid_finish(s, paths, np.array([1.0]), np.array([1.0, 3.0, 1.0]), rel_step=0.0)
    # 0 and 1 at 1/2 until t=2 (0 done, 1 has 2 left); 1 and 2 at 1/2 until t=4 (2 done, 1 has 1 left); 1 alone.
    assert np.allclose(finish, [2.0, 5.0, 4.0])


def _four_switch_run(tmp_path, schedule, edges):
    topo = from_edges(4, edges)
    hosts = hx.hosts_per_switch(topo, 1)
    hx.write_graph(tmp_path / "g.txt", topo, shortest.build(topo), hosts)
    hc.write(tmp_path / "m.cm", 4, schedule)
    res = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "o.txt", end_us=20000, window_us=(0, 20000))
    assert np.all(res.finish_ps > 0), "a triggered connection never ran"
    serialization = hc.wire_bytes(schedule.size, MTU) * 8 / LINK_BPS
    return res.finish_ps * 1e-12, serialization


@needs_binary
def test_ring_step_k_starts_after_every_step_k_minus_1(tmp_path):
    # 4 GPUs on 4 switches of a complete graph; edge 0 carries 4x the bytes, so the barrier makes the
    # other edges wait for it at every step.
    steps = 3
    s = hc.ring_steps([0, 1, 2, 3], [1, 2, 3, 0], [4_000_000, 1_000_000, 1_000_000, 1_000_000], steps)
    finish, serialization = _four_switch_run(tmp_path, s, [(0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3)])
    finish, serialization = finish.reshape(steps, 4), serialization.reshape(steps, 4)
    for k in range(1, steps):
        assert np.all(finish[k] >= finish[k - 1].max() + serialization[k])
    fast_alone = serialization[:, 1].sum()
    assert finish[-1, 1] > 2.5 * fast_alone  # held back by edge 0, not running ahead


@needs_binary
def test_combine_starts_after_its_sender_has_every_dispatch(tmp_path):
    groups = np.array([[0, 1, 2, 3]])
    s = hc.all_to_all(collectives.all_to_all(groups, 4_000_000), np.arange(4), 1)
    finish, serialization = _four_switch_run(tmp_path, s, [(0, 1), (1, 2), (2, 3), (3, 0)])
    for gpu in range(4):
        into = (s.phase == 0) & (s.dst == gpu)
        out = (s.phase == 1) & (s.src == gpu)
        assert finish[out].min() >= finish[into].max() + serialization[out].sum() * 0.99


@needs_binary
@pytest.mark.parametrize("workload", ["ring", "all_to_all", "permutation"])
def test_job_on_small_fabrics_forwards_legally_and_finishes(tmp_path, workload):
    # 128 GPUs: a 16-port 2-tier rail tree (16 leaves, 8 spines) and an RNG of 16 ToRs, d = 8.
    config = {
        "sim": {"end_us": 20000},
        "designs": {"tiny": {"gpus": 128, "ports": 16, "nics": 8, "p": 2, "h": 2}},
        "workloads": {"ring": {"kind": "ring", "size": 8e6},
                      "all_to_all": {"kind": "all_to_all", "servers_per_group": 4, "size": 2e6},
                      "permutation": {"kind": "permutation", "end_us": 400, "window_us": [200, 400]}},
        "modes": {"single-2": {"lb": "single", "connections": 2}, "oblivious": {"lb": "oblivious", "paths": 4096}},
    }
    for fabric in ("rng", "fat_tree"):
        for mode in config["modes"]:
            job = {"design": "tiny", "fabric": fabric, "workload": workload, "mode": mode, "seed": 1}
            r = htsim_transport._job(config, job, str(tmp_path))
            f, c = r["forwarding"], r["completion"]
            assert (f["illegal"], f["multipath"], f["untraced"]) == (0, 0, 0) and f["fabric_hops"] >= 0
            assert c["unfinished"] == 0
            assert c["t_over_nic"] >= 0.95  # nothing beats its busiest NIC
            assert c["lp_over_nic"] <= c["ecmp_over_nic"] + 1e-9
            # Nothing on these paths beats their busiest link: not the simulation, the fluid, or the coupled ring.
            assert min(c["t_over_nic"], c["fluid_over_nic"]) >= 0.95 * c["paths_over_nic"]
            assert c.get("fluid_coupled_over_nic", np.inf) >= c["paths_over_nic"] - 1e-9
            again = htsim_transport._job(config, job, str(tmp_path))
            assert again["from_checkpoint"] and again["key"] == r["key"]
            json.dumps(again)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_maxmin_without_slack_is_fluid_maxmin_and_slack_stays_close_and_feasible(seed):
    from rnglab import fluid

    rng = np.random.default_rng(seed)
    dense = rng.random((60, 25)) * (rng.random((60, 25)) < 0.2)
    dense[np.arange(60), rng.integers(0, 25, 60)] += 1.0  # every flow crosses some link
    paths = scipy.sparse.csr_array(dense)
    capacity = rng.uniform(1, 3, 25)
    exact = fluid.maxmin(paths, capacity)
    assert np.allclose(hc.maxmin(paths, capacity), exact)
    loose = hc.maxmin(paths, capacity, slack=0.05)
    assert np.all(paths.T @ loose <= capacity * (1 + 1e-9))
    assert np.all(loose >= exact * (1 - 0.05) ** 3 - 1e-9) and loose.sum() >= exact.sum() * 0.95


def test_a_connection_without_packets_keeps_only_its_host_links():
    topo = from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)])
    exported = hx.links(topo, hx.hosts_per_switch(topo, 1))
    s = hc.ring_steps([0, 1, 2, 3], [1, 2, 3, 0], [10] * 4, 1)
    up, down = exported.uplink, exported.downlink
    trace = np.array([[0, up(0), 5, 5], [0, 0, 5, 5], [0, down(1), 5, 5],
                      [2, up(2), 4, 4], [2, 4, 4, 4], [2, down(3), 4, 4]])
    paths, missing = htsim_transport._paths(trace, s, exported, "single")
    assert missing == 2
    used = [sorted(np.flatnonzero(row).tolist()) for row in paths.toarray()]
    assert used == [sorted([0, up(0), down(1)]), sorted([up(1), down(2)]), sorted([4, up(2), down(3)]),
                    sorted([up(3), down(0)])]
