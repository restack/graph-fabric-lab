import numpy as np
import pytest

from rnglab import oversub, shortest, spraypoint, traffic
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_weighted_check
from rnglab.experiments.fabric_lp import _fabric
from rnglab.topology import from_edges, random_regular

needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")


def small_rng(seed=1):
    topo = random_regular(16, 4, seed)
    return topo, spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=seed))


def parallel_ring():
    # 0-1 twice, then 1-2, 2-3, 3-0: a next hop behind two links.
    topo = from_edges(4, [(0, 1), (0, 1), (1, 2), (2, 3), (3, 0)])
    return topo, shortest.build(topo)


@pytest.mark.parametrize("build", [small_rng, parallel_ring])
def test_even_split_carries_traffic_like_ecmp(build):
    topo, routing = build()
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), 3)
    even = oversub.split_load(topo, routing, tr, oversub.even_split(topo, routing))
    assert np.allclose(even.arc_load, oversub.ecmp(topo, routing, tr).arc_load, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("build", [small_rng, parallel_ring])
def test_lp_split_puts_the_lp_flow_on_every_arc(build):
    topo, routing = build()
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), 2)
    result, split = oversub.lp_split(topo, routing, tr)
    carried = oversub.split_load(topo, routing, tr, split)
    assert result.r == oversub.lp(topo, routing, tr).r
    assert np.allclose(carried.arc_load, result.arc_load / result.lam, rtol=1e-6, atol=1e-9)
    assert carried.r == pytest.approx(result.r, rel=1e-6)
    assert carried.r <= oversub.ecmp(topo, routing, tr).r + 1e-9


def weight_rows(path):
    rows, kind = {}, None
    for line in path.read_text().splitlines():
        words = line.split()
        if words[0] in ("spray", "point"):
            kind = words[0]
        elif kind and not line.startswith("#"):
            rows[kind, int(words[0]), int(words[1])] = {int(v): int(w) for v, w in (e.split(":") for e in words[2:])}
    return rows


def test_even_rows_are_written_as_weight_one_and_skipped_by_default(tmp_path):
    topo, routing = small_rng()
    even = oversub.even_split(topo, routing)
    assert hx.write_weights(tmp_path / "w.txt", topo, routing, even) == {"spray": 0, "point": 0}
    counts = hx.write_weights(tmp_path / "all.txt", topo, routing, even, every_row=True)
    rows = weight_rows(tmp_path / "all.txt")
    assert counts["spray"] == 16 * 15
    assert all(set(w.values()) == {1} for w in rows.values())
    assert sorted(rows["spray", 5, 0]) == sorted(topo.neighbors(0).tolist())


def test_lp_rows_round_to_the_scale(tmp_path):
    topo, routing = small_rng()
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), 2)
    _, split = oversub.lp_split(topo, routing, tr)
    hx.write_weights(tmp_path / "lp.txt", topo, routing, split)
    written = htsim_weighted_check.read_weights(tmp_path / "lp.txt", topo, routing)
    assert np.abs(written.spray - split.spray).max() < 1e-4
    assert np.abs(written.point - split.point).max() < 1e-4


@needs_binary
def test_weight_one_everywhere_reproduces_the_unweighted_run(tmp_path):
    topo, routing = small_rng()
    hosts = hx.hosts_per_switch(topo, 4)
    hx.write_graph(tmp_path / "g.txt", topo, routing, hosts)
    hx.write_matrix(tmp_path / "m.cm", 64, np.arange(64), (np.arange(64) + 20) % 64, 0)
    hx.write_weights(tmp_path / "ones.txt", topo, routing, oversub.even_split(topo, routing), every_row=True)
    args = {"lb": "oblivious", "paths": 256, "end_us": 200, "trace": True}
    plain = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "a.txt", **args)
    ones = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "b.txt", weights=tmp_path / "ones.txt", **args)
    assert np.array_equal(plain.trace, ones.trace) and np.array_equal(plain.link_bytes, ones.link_bytes)
    assert np.array_equal(plain.rx_end, ones.rx_end) and plain.header["events"] == ones.header["events"]


@needs_binary
def test_a_zero_weight_link_carries_no_spray(tmp_path):
    topo, routing = small_rng()
    hosts = hx.hosts_per_switch(topo, 4)
    exported = hx.write_graph(tmp_path / "g.txt", topo, routing, hosts)
    src, dst = np.arange(4), np.arange(4) + 4 * 9  # switch 0 to switch 9
    hx.write_matrix(tmp_path / "m.cm", 64, src, dst, 0)
    only = int(topo.neighbors(0)[1])
    (tmp_path / "w.txt").write_text(f"htsim-weights 1\nswitches 16\nspray 1\n9 0 {only}:3\npoint 0\n")
    res = hx.run(tmp_path / "g.txt", tmp_path / "m.cm", tmp_path / "o.txt", lb="oblivious", paths=256, end_us=200,
                 trace=True, weights=tmp_path / "w.txt")
    link = res.trace[:, 1]
    out_of_source = (link < exported.fabric) & (exported.tail[link] == 0)
    assert set(exported.head[link[out_of_source]].tolist()) <= {only} | set(routing.next_hop[9, 0][routing.next_hop[9, 0] >= 0].tolist())
    first = res.trace[out_of_source & (exported.head[link] == only), 2].sum()
    assert first >= 0.9 * res.trace[out_of_source, 2].sum()


@needs_binary
def test_lp_weights_put_the_lp_loads_on_the_links():
    config = {"fabrics": {"rng": {"rng": {"n": 32, "d": 8, "p": 4, "h": 2}, "hosts_per_switch": 8}}, "paths": 32768,
              "sim": {"end_us": 1000, "window_us": [500, 1000]}}
    r = htsim_weighted_check._one(config, "rng", 1)
    assert r["illegal"] == 0 and r["ones_equal_none"]
    assert r["realized"]["l1_gap"] < 0.03 and abs(r["realized"]["peak_gap"]) < 0.05
    assert r["written"]["l1_gap"] < 1e-3
    topo, routing = _fabric(config["fabrics"]["rng"], 1)
    assert r["lp_r"] == pytest.approx(oversub.lp(topo, routing, traffic.permutation(np.flatnonzero(topo.endpoint), 1)).r)
