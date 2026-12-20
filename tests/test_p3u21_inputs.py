"""P3-U21. Pin the speed conversion and cross-fabric workload identity."""

import json

import numpy as np
import pytest
import yaml

from rnglab import htsim_collectives as hc
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_static as bs


def config(suffix):
    return yaml.safe_load((bi.ROOT / "experiments" / f"p3u21-{suffix}.yaml").read_text())


@pytest.mark.parametrize("suffix,total", [("pilot", 1), ("packets-20480", 3), ("packets-81920", 3)])
def test_grid(suffix, total):
    cfg = config(suffix)
    cases = list(bi.cases(cfg))
    assert len(set(bi.label(c) for c, _ in cases)) == 8 * total
    assert sum(len(modes) for _, modes in cases) == 21 * total
    assert sum("single" in modes for _, modes in cases) == total
    assert sum("oracle" in modes for _, modes in cases) == 5 * total


@pytest.mark.parametrize("gpus,links", [(20480, 46), (81920, 92)])
def test_reference(gpus, links):
    cfg = config(f"packets-{gpus}")
    for seed in cfg["seeds"]:
        settings, design, block = bi.reference(cfg, seed)
        ports, lanes = bi.pb.candidates(design, settings["units"])
        assert (ports.d, lanes.d) == (links, 4 * links)
        assert np.array_equal(ports.capacity() * 4, lanes.capacity())
        assert int(ports.capacity().sum()) == gpus // 8
        assert block["plant"]["active_links"] > block["plant"]["distinct_pairs"]
        sigma = np.array(block["stress"]["sigma"])
        src, dst = bi.nic_permutation(ports.capacity().astype(int), sigma)
        rack = np.repeat(np.arange(ports.n), ports.capacity().astype(int))
        assert np.array_equal(np.sort(dst), src)
        assert np.array_equal(rack[dst], sigma[rack])
        assert (src != dst).all()


@pytest.mark.parametrize("key", ["source", "tors", "lane_gbps", "h", "seed"])
def test_reject_wrong_plant(key):
    cfg = config("pilot")
    if key == "source":
        cfg["source"]["sha256"] = "0" * 64
    elif key == "lane_gbps":
        cfg["units"][key] = 400
    elif key != "seed":
        cfg["design"][key] -= 1
    with pytest.raises(ValueError):
        bi.reference(cfg, 30 if key == "seed" else 1)


def test_pilot_pairs_and_nic_bound(tmp_path):
    cfg = config("pilot")
    same = {}
    for case, _ in bi.cases(cfg):
        scene = bi.export(cfg, case, tmp_path)
        x = scene.inputs
        w = case["workload"]
        breakout = case["fabric"] == "breakout"
        ratio = 4 if breakout else 1
        assert x["hosts"] == 2560
        assert x["lane_bps"] * ratio == x["nic_bps"] == 400_000_000_000
        assert (scene.hosts.speed == ratio).all()
        assert (scene.links.capacity[:scene.links.fabric] == 1).all()
        assert (scene.links.capacity[scene.links.fabric:] == ratio).all()
        assert scene.links.fabric == 2 * x["fabric_links"]
        assert scene.topo.capacity.sum() == ratio * 2560
        assert (x["plant_sha256"] is not None) == breakout
        pair = (x["matrix_sha256"], x["t_nic_s"], x["connections"])
        assert same.setdefault(w, pair) == pair
        assert x["connections"] == (14 if w == "all_to_all" else 1) * 2560
        assert x["t_nic_s"] == pytest.approx(x["wire_bytes"] * 8 / 2560 / 400e9)
        if w == "ring":
            assert x["payload_bytes"] == 2560 * round(2 * 20479 / 20480 * 100e6 / 8 / 32)
        if w == "reassigned" and breakout:
            assert x["h_traffic_sha"] == "06b3a792e073"
            assert (scene.demand.rate == 1).all()
            assert x["t_nic_s"] == pytest.approx(hc.wire_bytes(500000, 4096) * 8 / 400e9)


def test_checkpoint_binds_config_inputs_code_and_record(tmp_path):
    cfg = config("pilot")
    c, _ = next(bi.cases(cfg))
    inputs = {"matrix": 1}
    key = bs.lp_key(cfg, c, inputs, "code")
    assert key != bs.lp_key(cfg | {"size_scale": 1.0}, c, inputs, "code")
    assert key != bs.lp_key(cfg, c, inputs, "unrelated")
    assert key != bs.lp_key(cfg, c, {"matrix": 2}, "code")
    path = tmp_path / "job.lp"
    row = {"key": key, "status": "Optimal"}
    bs.save(path, row)
    assert bs.load(path, key) == row
    with pytest.raises(ValueError):
        bs.load(path, "0" * 64)
    blob = json.loads(path.read_text())
    blob["record"]["status"] = "Unknown"
    path.write_text(json.dumps(blob))
    with pytest.raises(ValueError):
        bs.load(path, key)


def test_weights_must_match(tmp_path):
    f = tmp_path / "x.weights"
    f.write_text("abc")
    row = {"key": "x", "weight_sha256": bi.sha(f)}
    assert bs.check_weight(tmp_path, row) == f
    f.write_text("xyz")
    with pytest.raises(ValueError):
        bs.check_weight(tmp_path, row)
