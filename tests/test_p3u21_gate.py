"""Check measured times and the paired 400G Clos controls for P3-U21."""

import copy
import importlib.util
import json

import numpy as np
import pytest

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi


@pytest.fixture(scope="module")
def gate():
    spec = importlib.util.spec_from_file_location("p3u21", bi.ROOT / "scripts/gate_units/p3u21.py")
    unit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(unit)
    return unit


@pytest.fixture(scope="module")
def pilot(gate):
    path = max((gate.RESULTS / gate.PILOT).glob("*/result.json"), default=None)
    if path is None:
        pytest.skip("no archived pilot")
    return json.loads(path.read_text())


def test_no_pilot_verdict(gate, pilot):
    assert gate.validate(pilot, gate.PILOT) == {}


def test_decision_is_mean_of_pairs_both_collectives(gate):
    cfg = gate.plan("p3u21-packets-20480")
    rows = []
    for case, modes in bi.cases(cfg):
        for mode in modes:
            t = [1., 1., 10.][case["seed"] - 1]
            if mode == "reps":
                t *= 0.9  # must also change the paired baseline
            if case["fabric"] == "breakout":
                if case["workload"] == "ring":
                    t *= [1., 1., 1.44][case["seed"] - 1]  # ratio of means would fail
                if mode == "oracle" and case["workload"] == "all_to_all":
                    t *= 1.151
                if case["workload"] == "reassigned":
                    t *= 20  # diagnostic only
            rows.append({"case": case, "mode": mode, "completion": {"t_s": t}})
    verdicts = gate.decisions(cfg, rows[::-1])
    assert verdicts["oracle"]["verdict"] == "FAILS"
    assert verdicts["oblivious"]["verdict"] == verdicts["reps"]["verdict"] == "MEETS"


@pytest.mark.parametrize("field,value", [
    ("key", "0" * 64), ("weight_sha256", None), ("args", []), ("commit", "0" * 40),
    ("static_key", "0" * 64), ("case.seed", 3), ("case.workload", "reassigned"),
    ("mode", "reps"), ("output_sha256", ""), ("finish_ps", "eA=="),
    ("trace.illegal", 1), ("trace.untraced", 1), ("trace.unfinished", 1),
    ("trace.downlink_packets", 0), ("trace.multipath", 1), ("trace.malformed.flow_size", 1),
    ("trace.fabric_lanes.mean", 2.), ("trace.fabric_hops", 0.1), ("trace.first_hop.revisit_connections", -1),
    ("header.linkspeed_bps", 400_000_000_000), ("header.nic_bps", 100_000_000_000),
    ("header.nic_bdp_pkt", 35), ("header.rtt_ps", 0), ("header.queue_bytes", 0),
    ("completion.t_s", 0.0), ("completion.t_over_nic", float("nan")),
    ("completion.goodput_gbps", float("inf")), ("rx_mismatch", 1), ("delivered_bytes", -1),
])
def test_single_field_tamper_without_disk_comparison(gate, pilot, field, value):
    data = pilot["result"]
    static = data["statics"][0]
    row = copy.deepcopy(data["records"][1])
    target = row
    *nested, key = field.split(".")
    for k in nested:
        target = target[k]
    assert target[key] != value
    target[key] = value
    with pytest.raises((ValueError, gate.subprocess.CalledProcessError)):
        gate.check_packet(pilot["config"], static, "oracle", row, data["engine"], pilot["git"]["commit"])


@pytest.mark.parametrize("field,value", [
    ("status", "Unknown"), ("key", "c" * 64), ("code", "0" * 64), ("lp_s", 3601),
    ("elapsed_s", float("inf")), ("weight_sha256", None), ("ecmp_r", 0), ("quantized_r", None),
])
def test_reject_bad_lp(gate, pilot, field, value):
    row = pilot["result"]["statics"][0] | {field: value}
    case, modes = next(bi.cases(pilot["config"]))
    with pytest.raises(ValueError):
        gate.check_static(pilot["config"], case, modes, row, pilot["git"]["commit"])


@pytest.fixture(scope="module")
def moe(pilot, tmp_path_factory):
    record = next(x for x in pilot["result"]["records"] if x["case"]["workload"] == "all_to_all")
    scene = bi.export(pilot["config"], record["case"], tmp_path_factory.mktemp("moe"))
    return scene, record


@pytest.mark.parametrize("bad", ["early", "bandwidth", "locality", "link"])
def test_rebuild_packet_schedule(gate, moe, bad):
    scene, valid = moe
    row = copy.deepcopy(valid)
    gate.check_schedule(scene, row)
    s = scene.schedule
    if bad == "locality":
        row["trace"]["first_hop"]["connections"] -= 1
    elif bad == "link":
        row["trace"]["lanes_trace"]["busiest"]["tail"] = -1
    else:
        finish = aa.unpack(row["finish_ps"], "<i8").copy()
        original = finish.max()
        # Use a non-tail group. Its dispatch times put a lower bound on all seven replies.
        b = int(s.after[finish.argmax()] + 1) % s.barriers
        start = finish[s.signals == b].max()
        if bad == "early":
            finish[s.after == b] = start
        else:
            finish[s.after == b] = start + 20 * (62500 + 16 * 64)
        assert original == finish.max()
        row["finish_ps"] = aa.pack(finish, "<i8")
    with pytest.raises(ValueError):
        gate.check_schedule(scene, row)


@pytest.mark.parametrize("resource", ["sender", "receiver", "combine group"])
def test_second_completion_misses_nic_budget_by_one_ps(gate, moe, resource):
    scene, valid = moe
    s = scene.schedule
    finish = aa.unpack(valid["finish_ps"], "<i8").copy()
    originally_last = finish.max()
    if resource == "combine group":
        shared = s.after == s.signals[0]
        release = finish[s.signals == s.signals[0]].max()
    else:
        nic = s.src if resource == "sender" else s.dst
        shared = (s.signals >= 0) & (nic == nic[0])
        release = 0
    transfers = np.flatnonzero(shared)
    assert len(transfers) == 7
    old_group_end = finish[transfers].max()
    first_two = transfers[finish[transfers].argsort()[:2]]
    finish[first_two] = release + 2 * 20 * (62500 + 16 * 64) - 1
    assert finish.max() == originally_last and finish[transfers].max() == old_group_end
    with pytest.raises(ValueError, match=resource + " exceeds 400G"):
        gate.check_schedule(scene, valid | {"finish_ps": aa.pack(finish, "<i8")})
