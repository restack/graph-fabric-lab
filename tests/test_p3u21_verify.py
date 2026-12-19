"""The second implementation should find schedule and barrier errors on its own."""

import copy
import importlib.util
import json

import numpy as np
import pytest

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("p3u21_verify", bi.ROOT / "scripts/p3u21_verify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def pilot():
    path = max((bi.ROOT / "results/p3u21-pilot").glob("*/result.json"), default=None)
    if path is None:
        pytest.skip("no local pilot record")
    return json.loads(path.read_bytes())


def test_pilot_from_raw_times(tool, pilot):
    verified = tool.verify(pilot, 20480, pilot=True)
    assert len(verified) == 21
    assert min(x["over_nic"] for x in verified) > 1
    assert all(x["payload_gbps"] < 400 for x in verified)
    assert all(x["serial_ps"] <= x["nic_ps"] for x in verified)
    for x in verified:
        assert x["over_nic"] * x["efficiency"] == pytest.approx(1.)
        assert x["over_serial"] * x["serial_efficiency"] == pytest.approx(1.)
        assert x["rts_packets"] == 0
    moe = next(x for x in verified if x["workload"] == "all_to_all")
    assert moe["serial_ps"] == 14 * 20 * (62500 + 16 * 64)
    assert moe["nic_ps"] == 14 * 20 * 16 * 4096
    assert moe["remote_flows"] is None
    ring = next(x for x in verified if x["workload"] == "ring" and x["fabric"] == "breakout")
    assert 0 < ring["remote_flows"] < 2560
    single = next(x for x in verified if x["mode"] == "single")
    assert single["remote_flows"] == 2560 and single["above_100g"] == 0
    assert single["remote_max"] < 100


def test_same_ids_different_locality(tool, pilot):
    bad = copy.deepcopy(pilot)
    jobs = bad["result"]["records"]
    ring = [x for x in jobs if x["case"]["workload"] == "ring"]
    rng = next(x for x in ring if x["case"]["fabric"] == "breakout")
    tree = next(x for x in ring if x["case"]["fabric"] == "fat_tree")
    assert rng["trace"]["first_hop"]["connections"] == 2560 - 14
    assert tree["trace"]["first_hop"]["connections"] == 2560 - 29
    tree["trace"]["first_hop"]["connections"] = rng["trace"]["first_hop"]["connections"]
    with pytest.raises(ValueError, match="locality"):
        tool.verify(bad, 20480, pilot=True)


def test_only_remote_connections_strictly_above_one_lane(tool):
    # One local transfer, one at the line rate, one faster and one slower.
    rates = tool.lane_rates(np.array([200, 800, 400, 1600]), 10, np.array([False, True, True, True]))
    assert rates == dict(remote_flows=3, above_100g=1, remote_min=50., remote_median=100., remote_max=200.)


def test_rts_timing_distinguishes_barrier_and_job_completion(tool):
    incoming = np.array([0, 1, 1, 0])
    finish = np.array([200, 210, 250, 150, 400, 435, 480, 420])
    assert tool.rts_timing(finish, incoming, 0) == dict(
        phase="dispatch", finish_ps=200, to_job_end_ps=280, expert=0, barrier_ps=200,
        vs_last_peer_ps=50, last_reply_ps=420)
    assert tool.rts_timing(finish, incoming, 3)["vs_last_peer_ps"] == -50
    assert tool.rts_timing(finish, incoming, 6) == dict(
        phase="combine", finish_ps=480, to_job_end_ps=0, expert=1, barrier_ps=250,
        vs_last_peer_ps=45, last_reply_ps=480)
    assert tool.rts_timing(finish, None, 0)["barrier_ps"] is None


def test_rejects_impossible_combine_even_when_last_finish_is_unchanged(tool, pilot):
    broken = copy.deepcopy(pilot)
    row = next(x for x in broken["result"]["records"] if x["case"]["workload"] == "all_to_all")
    previous = aa.unpack(row["finish_ps"], "<i8")
    finish = previous.copy()
    finish[len(finish) // 2] = 20 * (62500 + 16 * 64)
    assert finish.max() == previous.max()
    row["finish_ps"] = aa.pack(finish, "<i8")
    with pytest.raises(ValueError, match="combine precedes"):
        tool.verify(broken, 20480, pilot=True)


@pytest.mark.parametrize("field", ["matrix_sha256", "wire_bytes", "t_nic_s", "plant_sha256"])
def test_recheck_inputs_against_recipe(tool, pilot, field):
    broken = copy.deepcopy(pilot)
    changed = broken["result"]["statics"][0]["inputs"]
    changed[field] = "0" * 64 if "sha" in field else changed[field] * 4
    with pytest.raises(ValueError):
        tool.verify(broken, 20480, pilot=True)


@pytest.mark.parametrize("size", [20480, 81920])
def test_archived_full_grid(tool, size):
    name = f"p3u21-packets-{size}"
    if not any((tool.ROOT / "results" / name).glob("*/result.json")):
        pytest.skip("no local full packet record")
    record = tool.latest(name)
    rows = tool.verify(record, size)
    assert len(rows) == 63
    assert all(np.isfinite(row["over_nic"]) for row in rows)
    for _, result, ratios in tool.verdicts(rows):
        assert result in ("MEETS", "FAILS")
        assert np.asarray(ratios).shape == (2, 3)
