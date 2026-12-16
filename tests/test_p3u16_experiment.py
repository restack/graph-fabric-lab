"""P3-U16 experiment kind on a small rail design: weights files equal their rule, the replayed
split is what htsim realizes, and a run never picks a zero-weight link (phase3/notes/u16.md)."""

import json
import logging

import numpy as np
import pytest

from rnglab import attachment
from rnglab import htsim_export as hx
from rnglab import oversub
from rnglab import weight_precision as wp
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import weight_precision as ex

DESIGN = {"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "p": 8, "h": 4}


def config(tmp_path, conditions, jobs):
    return {"experiment": "t", "seeds": [1], "checkpoint": str(tmp_path / "ck"), "tmpdir": str(tmp_path / "tmp"),
            "sim": {"end_us": 20000}, "lp": {}, "design": DESIGN,
            "workloads": {"ring": {"kind": "ring", "size": 2.0e6}},
            "transport": {"lb": "oblivious", "paths": 32768}, "conditions": conditions, "jobs": jobs}


CONDITIONS = {"q16": {"interpretation": "exporter", "bits": 16, "packets": True},
              "scale16": {"interpretation": "scale", "bits": 16, "packets": False},
              "scale6": {"interpretation": "scale", "bits": 6, "packets": True},
              "slots6": {"interpretation": "slots", "bits": 6, "packets": "conditional"}}


@pytest.fixture(scope="module")
def small_run(tmp_path_factory):
    if not hx.BINARY.exists():
        pytest.skip("run third_party/uet-htsim/build.sh")
    tmp = tmp_path_factory.mktemp("p3u16")
    cfg = config(tmp, CONDITIONS, [{"workload": "ring", "seed": 1}])
    return cfg, ex.run(cfg, logging.getLogger("test"))


def test_static_files_equal_their_rule_and_the_exporter_is_scale_16(small_run):
    _, out = small_run
    (st,) = out["statics"]
    conds = st["conditions"]
    assert all(c["matches_rule"] for c in conds.values())
    assert conds["q16"]["table_sha256"] == conds["scale16"]["table_sha256"]
    assert conds["q16"]["sha256"] == conds["scale16"]["sha256"]
    assert conds["q16"]["r_hat"] == pytest.approx(st["full_r"], rel=1e-4)
    assert conds["scale6"]["support"]["weights"]["max"] <= 64
    assert st["lp_status"] == "Optimal" and st["split_r"]["scale6"] == conds["scale6"]["r_hat"]


def test_replayed_r_hat_is_the_split_load_of_the_parsed_file(small_run):
    cfg, out = small_run
    (st,) = out["statics"]
    topo, att, routing = hw._fabric(json.dumps(DESIGN, sort_keys=True), "rng", 1)
    phases, _ = hw._workload(att, topo.n, hw._spec(cfg, "ring", 1.0), 1, 1)
    demand = attachment.switch_traffic(att, phases[0])
    for name, c in st["conditions"].items():
        hat = wp.replay_split(wp.parse_weights(c["file"], topo.n), topo, routing)
        assert oversub.split_load(topo, routing, demand, hat).r == c["r_hat"], name


def test_runs_are_clean_and_follow_the_registered_order(small_run):
    _, out = small_run
    names = [r["condition"] for r in out["records"]]
    fired = out["slot_trigger"]["slots6"]["fires"]
    assert names == ["q16", "scale6"] + (["slots6"] if fired else [])
    for r in out["records"]:
        assert r["forwarding"]["illegal"] == 0 and r["forwarding"]["off_support"] == 0
        assert r["forwarding"]["untraced"] == 0 and r["completion"]["unfinished"] == 0
        assert r["inputs"]["weights_sha256"] == out["statics"][0]["conditions"][r["condition"]]["sha256"]
        assert r["completion"]["split_over_nic"] == pytest.approx(
            max(1.0, out["statics"][0]["conditions"][r["condition"]]["r_hat"]))
        assert r["q_gap"]["l1"] < 0.1


def test_a_rerun_reads_every_stage_from_the_checkpoint(small_run):
    cfg, out = small_run
    again = ex.run(cfg, logging.getLogger("test"))
    assert all(st["lp_from_checkpoint"] for st in again["statics"])
    assert all(r["from_checkpoint"] for r in again["records"])
    strip = lambda r: {k: v for k, v in r.items() if k != "from_checkpoint"}  # noqa: E731
    assert [strip(r) for r in again["records"]] == [strip(r) for r in out["records"]]


def test_a_changed_weights_file_stops_the_run(small_run, tmp_path):
    cfg, out = small_run
    st = out["statics"][0]
    path = st["conditions"]["scale6"]["file"]
    original = open(path).read()
    try:
        open(path, "a").write("# appended\n")
        static = dict(st) | {"q_link": {}, "lp_link": [], "ecmp_link": []}
        with pytest.raises(RuntimeError, match="changed after stage 1"):
            ex._job(cfg, {"workload": "ring", "seed": 1, "condition": "scale6"}, static, tmp_path, tmp_path)
    finally:
        open(path, "w").write(original)


def test_off_support_counts_a_hop_on_a_zero_weight_link():
    topo, att, routing = hw._fabric(json.dumps(DESIGN, sort_keys=True), "rng", 1)
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    exported = hx.links(topo, hosts)
    src_host = 0
    s = int(att.switch[src_host])
    dst_host = next(h for h in range(att.gpus) if att.switch[h] not in topo.neighbors(s) and att.switch[h] != s)
    t = int(att.switch[dst_host])
    v = int(topo.neighbors(s)[0])
    link = next(i for i in range(exported.fabric) if exported.tail[i] == s and exported.head[i] == v)
    trace = np.array([[0, link, 5, 5]])
    even = oversub.even_split(topo, routing)
    args = (trace, exported, topo, routing, hosts, np.array([src_host]), np.array([dst_host]))
    assert ex.off_support(*args, even) == 0
    zero = wp.replay_split({("spray", t, s): {int(x): 1 for x in topo.neighbors(s)[1:]}}, topo, routing)
    hops = routing.next_hop[routing.dst_index[t], s]
    assert ex.off_support(*args, zero) == (0 if v in hops else 1)


def test_conditions_are_checked():
    with pytest.raises(ValueError, match="2\\^16"):
        ex._check_conditions({"x": {"interpretation": "exporter", "bits": 7, "packets": True}})
    with pytest.raises(ValueError, match="conditional"):
        ex._check_conditions({"x": {"interpretation": "scale", "bits": 7, "packets": "conditional"}})


def test_slot_trigger_fires_on_the_registered_gap_or_above_one():
    conds = {"scale6": {"interpretation": "scale", "bits": 6, "packets": True},
             "slots6": {"interpretation": "slots", "bits": 6, "packets": "conditional"}}
    def statics(gap, high):
        return {("ring", 1): {"conditions": {"scale6": {"r_hat": 0.8}, "slots6": {"r_hat": 0.8 + gap}}},
                ("ring", 2): {"conditions": {"scale6": {"r_hat": 0.7}, "slots6": {"r_hat": high}}}}
    assert not ex._slot_trigger(conds, statics(0.0199, 0.7))["slots6"]["fires"]
    assert ex._slot_trigger(conds, statics(0.0201, 0.7))["slots6"]["fires"]
    assert ex._slot_trigger(conds, statics(0.0, 1.0001))["slots6"]["fires"]
