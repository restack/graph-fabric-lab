"""P3-U20 H. Test speed conversion and the full control protocol on a small model."""

import copy
import logging
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import physical_breakout as h
from rnglab.experiments import physical_crossover as pc

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def plan():
    return yaml.safe_load((ROOT / "experiments/p3u20-breakout.yaml").read_text())


@pytest.fixture
def source(plan):
    return h.follow._read(plan["source"])


@pytest.mark.parametrize("i,d,allocated", [(0, 184, 27048), (1, 368, 107088)])
def test_preserve_switch_and_both_bandwidth_budgets(plan, i, d, allocated):
    case = plan["cases"][i]
    ports, lanes = h.candidates(case, plan["units"])
    assert lanes.n == ports.n == case["u8_tors"]
    assert lanes.d == d == 4 * ports.d
    assert np.all(lanes.capacity() == 4 * ports.capacity())
    assert np.all(ports.d + ports.capacity() <= case["ports"])
    assert lanes.capacity().sum() * 8 == case["gpus"] * 4
    cost = h.cost(case, ports, lanes)
    assert cost["allocated_400g_pairs"] == allocated
    assert cost["allocated_100g_pairs"] == 4 * allocated
    assert cost["extra_switches_over_u8"] == 0


@pytest.mark.parametrize("field", ["nic_gbps", "lane_gbps", "port_gbps", "lanes_per_port",
                                   "gpus", "n", "fabric_ports", "ports"])
def test_reject_inconsistent_rates_or_port_counts(plan, field):
    case, units = plan["cases"][0], plan["units"]
    (case if field in case else units)[field] += 1
    with pytest.raises(ValueError):
        h.candidates(case, units)


def test_reconstruct_exactly_39_historical_inputs(plan, source):
    got = [h.history(plan, source, case) for case in plan["cases"]]
    assert [sum(len(draws) for draws in table.values()) for table in got] == [21, 18]
    original = {r["traffic_sha"] for r in source["result"]["lps"]}
    rebuilt = {sha for table in got for draws in table.values() for _, sha in draws.values()}
    assert len(original) == 39 and rebuilt == original


@pytest.mark.parametrize("field", ["replay", "template", "seed", "reference", "wrong_design"])
def test_missing_or_changing_old_inputs_fails(plan, source, field):
    if field == "replay":
        source["result"]["lps"][0]["traffic_sha"] = "no"
    elif field == "template":
        source["result"]["witnesses"] = []
    elif field == "seed":
        source["seeds"].pop()
    elif field == "reference":
        plan["source"]["sha256"] = "0"*64
        with pytest.raises(ValueError):
            h.follow._read(plan["source"])
        return
    else:
        plan["cases"][0]["fabric_ports"] -= 1
    with pytest.raises(ValueError):
        h.history(plan, source, plan["cases"][0])


def tiny(plan):
    plan.update(historical_seeds=[1], holdout_seeds=[2], seeds=[1, 2], workers=1)
    plan["plant"]["rooms"] = 2
    plan["stress"]["rounds"] = 2
    plan["cases"] = [dict(gpus=128, ports=8, u8_tors=16, n=16, fabric_ports=7)]
    des = dict(gpus=128, ports=8, n=16, d=7, c_lo=1, c_hi=1, count_hi=0, p=3, h=4)
    graph, _, a, via = h.baseline.logical(des, 1)
    lps = []
    for kind in ("counting", "search"):
        for i in plan["draws"][kind]:
            tr = pc.matrix(graph, a, via, 1, kind, i)
            lps.append(dict(group="replay", gpus=128, seed=1, kind=kind, index=i,
                            traffic_sha=pc.aa.traffic_sha(tr, graph.capacity)))
    witnesses = []
    for k, role in enumerate(["plant", "template"], 1):
        sigma = np.roll(np.arange(16), k)
        sha = pc.aa.traffic_sha(pc.full_permutation(graph, sigma), graph.capacity)
        witnesses.append(dict(gpus=128, seed=1, sigma=pc.aa.pack(sigma, pc.aa.SIGMA_DTYPE),
                              role=role, traffic_sha=sha))
    source = dict(kind="physical_baseline", seeds=[1], config=dict(wiring=copy.deepcopy(plan["plant"])),
                  result=dict(designs=[des], lps=lps, witnesses=witnesses))
    return source


def test_small_four_lane_run(plan, monkeypatch):
    reference = tiny(plan)
    monkeypatch.setattr(h.follow, "_read", lambda _: reference)
    data = h.run(plan, logging.getLogger("test"))
    old, new = data["batches"]
    assert len(old["controls"]) == 5 and "controls" not in new
    assert old["control_summary"]["strict_flows"] == 5
    assert all(b["summary"]["strict_flows"] == 6 for b in data["batches"])
    assert [r["kind"] for r in old["controls"]] == ["u8_counting"]*3 + ["a_plant", "a_template"]
    assert all(r["traffic_sha"] != r["original_sha"] for r in old["controls"])
