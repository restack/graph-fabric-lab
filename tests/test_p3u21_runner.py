import subprocess

import numpy as np
import pytest
import yaml

from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab import oversub, spraypoint
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.topology import from_edges


@pytest.fixture
def cfg():
    return yaml.safe_load((bi.ROOT / "experiments/p3u21-pilot.yaml").read_text())


def test_job_key_pins_binary_code_weights_and_inputs(cfg):
    case = {"fabric": "breakout", "workload": "ring", "seed": 1}
    st = {"case": case, "key": "abc", "weight_sha256": "def"}
    engine = {"binary_sha256": "bin", "code": "xyz"}
    key = bp.identity(cfg, st, "oracle", engine)["key"]
    for k in ("key", "weight_sha256"):
        assert key != bp.identity(cfg, st | {k: "other"}, "oracle", engine)["key"]
    for k in engine:
        assert key != bp.identity(cfg, st, "oracle", engine | {k: "other"})["key"]
    assert key != bp.identity(cfg, st, "oblivious", engine)["key"]
    assert "-weights" not in bp.command(cfg, case, "reps")
    for fabric in ("rng", "fat_tree", "breakout"):
        args = bp.command(cfg, case | {"fabric": fabric}, "oblivious")
        assert args[args.index("-linkspeed_gbps") + 1] == ("100" if fabric == "breakout" else "400")


def test_unfinished_has_no_measured_time():
    assert all(v is None for v in bp.times(np.array([6, -1]), {}).values())


@pytest.mark.skipif(not bp.BINARY.exists(), reason="build scripts/p3u21_build.sh")
@pytest.mark.parametrize("mode", ["single", "oblivious", "oracle", "reps"])
def test_packet_measurement_includes_all_connections(cfg, mode, tmp_path):
    # Two directed transfers over four physical lanes per direction.
    topo = from_edges(2, [(0, 1)] * 4)
    route = spraypoint.build(topo, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    hosts = hx.Hosts(np.arange(2), np.full(2, 4.0))
    links = hx.write_graph(tmp_path / "graph.txt", topo, route, hosts)
    payload = np.array([1999999, 2000000])
    s = hc.Schedule(np.arange(2), np.array([1, 0]), payload, np.zeros(2, int), np.arange(2),
                    np.full(2, -1), np.full(2, -1), 0)
    hc.write(tmp_path / "matrix.cm", 2, s)
    if mode == "oracle":
        hx.write_weights(tmp_path / "weights.txt", topo, route, oversub.even_split(topo, route), every_row=True)
    inputs = {"t_nic_s": hc.wire_bytes(payload, 4096).max() * 8 / 400e9, "hosts": 2,
              "payload_bytes": int(payload.sum())}
    scene = bi.Scene(topo, route, hosts, links, s, None, inputs)
    args = bp.command(cfg, {"fabric": "breakout", "seed": 1}, mode)
    subprocess.run([bp.BINARY, *args], cwd=tmp_path, check=True)
    row = bp.measure(scene, tmp_path / "trace.txt")
    assert row["rx_mismatch"] == 0
    assert row["delivered_bytes"] == hc.wire_bytes(payload, 4096).sum()
    assert row["trace"]["illegal"] == row["trace"]["untraced"] == row["trace"]["unfinished"] == 0
    assert row["header"]["nic_bps"] == 4 * row["header"]["linkspeed_bps"] == 400e9
    finish = bp.aa.unpack(row["finish_ps"], "<i8")
    assert finish.size == 2 and min(finish) > 0
    assert bp.times(finish, inputs) == row["completion"]
    assert row["completion"]["goodput_gbps"] <= 400
    if mode == "single":
        assert row["completion"]["t_over_nic"] >= 4
    else:
        assert row["completion"]["t_over_nic"] < 4
