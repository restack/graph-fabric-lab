import dataclasses
import importlib.util
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse

from rnglab import fluid, oversub, shortest, spraypoint, traffic
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_validation
from rnglab.topology import from_edges, random_regular

needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")


def sections(text: str) -> dict:
    """Header values and section bodies of a graph file, by keyword."""
    lines = [line for line in text.splitlines() if not line.startswith("#")]
    out, pos = {}, 0
    while pos < len(lines):
        key, value = lines[pos].split(maxsplit=1)
        if key in ("links", "hosts", "routes"):
            count = int(value)
            out[key] = [line.split() for line in lines[pos + 1 : pos + 1 + count]]
            pos += 1 + count
        else:
            out[key] = value
            pos += 1
    return out


def ring_with_parallel_link():
    # 0-1 twice, then 1-2, 2-3, 3-0: node 0 and 1 each have 3 links.
    return from_edges(4, [(0, 1), (0, 1), (1, 2), (2, 3), (3, 0)])


def test_graph_file_lists_each_physical_link_hosts_and_next_hops(tmp_path):
    topo = ring_with_parallel_link()
    routing = shortest.build(topo)
    hosts = hx.hosts_per_switch(topo, 2)
    exported = hx.write_graph(tmp_path / "g.txt", topo, routing, hosts)
    f = sections((tmp_path / "g.txt").read_text())

    assert f["htsim-graph"] == "1" and f["switches"] == "4" and f["first_hop"] == "next_hop"
    assert sorted(tuple(sorted(map(int, link))) for link in f["links"]) == [(0, 1), (0, 1), (0, 3), (1, 2), (2, 3)]
    assert f["hosts"] == [[str(s), "1"] for s in (0, 0, 1, 1, 2, 2, 3, 3)]
    routes = {(int(t), int(u)): sorted(map(int, v)) for t, u, *v in f["routes"]}
    assert routes[(2, 0)] == [1, 3]  # two shortest ways round the ring
    assert routes[(0, 1)] == [0]
    assert len(routes) == 4 * 3  # every node but the destination has a next hop
    # Directed links 2i and 2i+1 are the two arcs of link i; host links follow the fabric.
    assert np.array_equal(topo.rev[exported.arc[0::2]], exported.arc[1::2])
    assert exported.fabric == 10 and exported.capacity.size == 10 + 2 * 8
    assert exported.tail[exported.uplink(3)] == -1 and exported.head[exported.uplink(3)] == 1
    assert exported.host[exported.downlink(3)] == 3


def test_max_switch_hops_adds_the_spray_hop():
    path = shortest.build(from_edges(4, [(0, 1), (1, 2), (2, 3)]))
    assert hx.max_switch_hops(path) == 3
    assert hx.max_switch_hops(dataclasses.replace(path, first_hop="all_neighbors")) == 4


def test_maxmin_by_hand():
    two_links = np.array([1.0, 1.0])
    chain = scipy.sparse.csr_array(np.array([[1, 0], [1, 1], [0, 1.0]]))
    assert np.allclose(fluid.maxmin(chain, two_links), [0.5, 0.5, 0.5])
    # Half of A shares link 0 with all of B: link 0 fills at 2/3 and freezes both.
    split = scipy.sparse.csr_array(np.array([[0.5, 0.5], [1, 0.0]]))
    assert np.allclose(fluid.maxmin(split, two_links), [2 / 3, 2 / 3])
    # A demand cap frees capacity for the others.
    capped = scipy.sparse.csr_array(np.array([[1, 0], [1, 0.0]]))
    assert np.allclose(fluid.maxmin(capped, np.array([1.0, 1.0]), demand=np.array([0.2, 5.0])), [0.2, 0.8])


def test_all_peak_links_are_measured_independently_of_id():
    # Equal demand on two links, different bottlenecks and goodput. A hotter host link is excluded.
    paths = np.array([[1, 0, 1, 1], [1, 0, 0, 1], [0, 1, 0, 1], [0, 1, 0, 1]])
    rates = np.array([0.4, 0.45, 0.49, 0.49])
    util = np.array([0.86, 1.0, 0.99, 1.0])
    for order in ([0, 1, 2, 3], [1, 0, 2, 3]):
        trace = scipy.sparse.csr_array(paths[:, order])
        rows = htsim_validation._hot_links(trace.sum(axis=0), trace, trace, rates, util[order], 3)
        assert {r["link"] for r in rows} == {0, 1}
        assert sorted(r["ratio"] for r in rows) == pytest.approx([0.85, 0.98])
        assert all(r["flows"] == 2 and r["load"] == 2 for r in rows)
        assert rows[order.index(0)]["utilization"] == 0.86
        assert rows[order.index(0)]["min_peak_other_utilization"] == 0


@pytest.fixture(scope="module")
def p3u3():
    path = Path(__file__).resolve().parents[1] / "scripts/gate_units/p3u3.py"
    spec = importlib.util.spec_from_file_location("p3u3_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_v4_checks_all_ties_even_if_first_link_passes(p3u3):
    good = {"ratio": 0.98}
    bad = {"ratio": 0.85}
    assert p3u3._share_errors([{"most_loaded": good}]) == pytest.approx([-0.02])
    for links in ([good, bad], [bad, good]):
        gaps = p3u3._share_errors([{"most_loaded": good, "hot_links": links}])
        assert not p3u3._within(gaps, p3u3.SHARE_TOL)


def test_followup_rejects_missing_or_repeated_seeds_and_wrong_window(p3u3):
    cfg = {"followup": {"holdout_seeds": [4, 5, 6]}}
    rows = [{"seed": s, "fabric": "fat_tree", "mode": p3u3.SPRAY, "forwarding": {"illegal": 0, "peak_load": 2},
             "static": {"ecmp_r": 2}, "hot_links": [{"ratio": 1}], "sim": {"simulated_s": 0.008, "window_s": 0.007}}
            for s in range(1, 7)]

    def passes(sample):
        gates = []
        record = {"seeds": [1, 2, 3], "config": cfg, "result": {"followup": sample}}
        p3u3._followup(lambda *args: gates.append(args[2]), record, [])
        return gates[0]

    assert passes(rows)
    assert not passes(rows[:-1])
    assert not passes(rows[:-1] + [rows[4]])
    rows[3]["sim"]["window_s"] = 0.001
    assert not passes(rows)


@pytest.mark.parametrize("kind", ["spraypoint", "shortest"])
def test_even_split_per_host_flow_adds_up_to_oversub_ecmp(kind):
    topo = random_regular(24, 4, 2)
    routing = (spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=2)) if kind == "spraypoint"
               else shortest.build(topo))
    hosts = hx.hosts_per_switch(topo, 4)  # capacity 4 = 4 hosts of one link each
    exported = hx.links(topo, hosts)
    tr = traffic.permutation(np.arange(24), 5)
    src, dst = htsim_validation._host_pairs(np.arange(24), 4, tr)
    even = fluid.ecmp_fractions(topo, routing, hosts, exported, src, dst)
    per_link = np.asarray(even.sum(axis=0)).ravel()
    per_arc = np.bincount(exported.arc, weights=per_link[: exported.fabric], minlength=topo.nbr.size)

    assert np.allclose(per_arc, oversub.ecmp(topo, routing, tr).arc_load)
    assert np.allclose(per_link[exported.fabric:], 1.0)  # every host sends and receives one flow
    assert np.isclose(fluid.maxmin(even, exported.capacity).min(), 1 / oversub.ecmp(topo, routing, tr).r)


def test_matrix_and_result_round_trip(tmp_path):
    hx.write_matrix(tmp_path / "m.cm", 4, [0, 1], [2, 3], [0, 1000], start_us=[0, 5])
    assert (tmp_path / "m.cm").read_text().splitlines() == [
        "Nodes 4", "Connections 2", "0->2 id 1 start 0 size 0", "1->3 id 2 start 5 size 1000"]
    with pytest.raises(ValueError):
        hx.write_matrix(tmp_path / "bad.cm", 4, [1], [1], 0)

    (tmp_path / "out.txt").write_text("\n".join([
        "htsim-graph-result 1", "transport uec lb single paths 1",
        "linkspeed_bps 100000000000 mtu 4096 bdp_pkt 43 rtt_ps 13996800 queue_bytes 176128",
        "end_ps 2000000000 events 10 wall_s 0.5", "window_ps 1000000000 2000000000",
        "flows 2", "0 0 2 0 0 -1 0 6250000 6250000", "1 1 3 1000 5 1500000 1000 1000 1000",
        "links 3", "7", "8", "9", "trace 1", "0 4 12 11"]) + "\n")
    res = hx.parse(tmp_path / "out.txt")
    assert res.header["linkspeed_bps"] == 100_000_000_000 and res.header["window_ps"] == (10**9, 2 * 10**9)
    assert np.allclose(res.rate(), [0.5, 0.0])  # 50 Mbit in 1 ms on a 100 Gbps link
    assert res.finish_ps.tolist() == [-1, 1500000] and res.link_bytes.tolist() == [7, 8, 9]
    assert res.trace.tolist() == [[0, 4, 12, 11]]


@needs_binary
def test_one_shared_link_is_full_and_shared(tmp_path):
    topo = from_edges(2, [(0, 1)], capacity=np.array([4.0, 4.0]))
    hosts = hx.hosts_per_switch(topo, 4)
    hx.write_graph(tmp_path / "g.txt", topo, shortest.build(topo), hosts)
    hx.write_matrix(tmp_path / "m.cm", 8, np.arange(4), np.arange(4, 8), 0)
    res = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "o.txt", end_us=400)
    rate = res.rate()

    assert rate.sum() == pytest.approx(1.0, abs=0.03)
    assert rate.min() > 0.15  # four flows near 1/4 each
    assert res.utilization(hx.links(topo, hosts))[0] == pytest.approx(1.0, abs=0.03)


@needs_binary
@pytest.mark.parametrize("mode", [{"lb": "single"}, {"lb": "oblivious", "paths": 1024}, {"lb": "flowlet"}])
def test_switches_follow_the_spraypoint_tables(mode):
    spec = {"rng": {"n": 16, "d": 4, "p": 2, "h": 2}, "hosts_per_switch": 4}
    sim = {"end_us": 300, "window_us": [150, 300]}
    record = htsim_validation._one(spec, sim, 1, mode["lb"], mode, "rng")
    fwd = record["forwarding"]

    assert fwd["illegal"] == 0
    if mode["lb"] == "single":
        assert fwd["multipath"] == 0 and fwd["source_links_per_flow"] <= 2
    if mode["lb"] == "oblivious":
        assert fwd["source_links_per_flow"] > 3  # every neighbour of the source, d = 4
    assert 0.8 < record["most_loaded"]["ratio"] < 1.1


@needs_binary
def test_legality_check_catches_the_wrong_routing(tmp_path):
    topo = random_regular(16, 4, 1)
    sp = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1))
    sh = shortest.build(topo)
    hosts = hx.hosts_per_switch(topo, 4)
    exported = hx.write_graph(tmp_path / "g.txt", topo, sp, hosts)
    src, dst = htsim_validation._host_pairs(np.arange(16), 4, traffic.permutation(np.arange(16), 1))
    hx.write_matrix(tmp_path / "m.cm", 64, src, dst, 0)
    res = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "o.txt", lb="oblivious", paths=1024,
                 end_us=100, trace=True)

    assert htsim_validation._illegal(res.trace, exported, sp, hosts, src, dst) == 0
    assert htsim_validation._illegal(res.trace, exported, sh, hosts, src, dst) > 0
