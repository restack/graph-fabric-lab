"""P3-U20 A experiment pieces: registered inputs, the routing-free witness bound, classes and the budget.

The witness bound is checked against the unrestricted multicommodity optimum r* (rnglab.mcflow) on small
ShuffleBox plants with parallel links, and the template bound against r* on link subsets within the budget.
"""

import copy
import importlib.util
import json
import logging
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import mcflow, shufflebox
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_baseline as pb
from rnglab.topology import from_edges

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "experiments/p3u20-baseline.yaml").read_text())
SPEC = importlib.util.spec_from_file_location("p3u20a", ROOT / "scripts/gate_units/p3u20a.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
LOG = logging.getLogger("test_p3u20a")


def test_yaml_is_the_gate_plan():
    assert CONFIG == gate.PLAN


def test_source_designs_are_the_u8_enlarged_designs():
    des = pb.designs(CONFIG, pb.source(CONFIG))
    assert [(d["n"], d["d"], d["switches"], d["clos_wired"]) for d in des] == [(147, 46, 1176, 1624),
                                                                               (291, 92, 2328, 3216)]
    assert [len(d["records"]) for d in des] == [15, 15]
    assert [p["d"] for p in pb.plants(CONFIG)] == [44, 48, 92]


@pytest.mark.parametrize("change, message", [
    (lambda c: c["source"].__setitem__("sha256", "0" * 64), "sha256"),
    (lambda c: c["designs"][0].__setitem__("n", 148), "passing design"),
    (lambda c: c["designs"][1].__setitem__("count_hi", 56), "passing design"),
    (lambda c: c["lp"].__setitem__("tolerance", 1e-6), "LP options"),
    (lambda c: c.__setitem__("seeds", [1, 2, 3, 4]), "source records"),
])
def test_source_refuses_other_inputs(change, message):
    config = copy.deepcopy(CONFIG)
    change(config)
    with pytest.raises(ValueError, match=message):
        pb.designs(config, pb.source(config))


@pytest.mark.parametrize("change, message", [
    (lambda c: c["plants"][0].__setitem__("d", 46), "four|d must"),
    (lambda c: c["plants"][2].__setitem__("d", 88), "d must"),
    (lambda c: c["plants"][1].__setitem__("budget_d", 48), "lanes must"),
    (lambda c: c["plants"][1].__setitem__("d", 52), "lanes must"),
    (lambda c: c["plants"][1].__setitem__("gpus", 81920), "template|lanes|match"),
    (lambda c: c["plants"][0].__setitem__("role", "spare"), "role"),
    (lambda c: c["plants"].append(dict(c["plants"][0])), "one plant"),
])
def test_plants_follow_the_cabling_rule(change, message):
    config = copy.deepcopy(CONFIG)
    change(config)
    with pytest.raises(ValueError, match=message):
        pb.plants(config)


def test_two_hop_counts_parallel_links():
    rng = np.random.default_rng(5)
    a = rng.integers(0, 4, size=(9, 9))
    a = np.triu(a, 1)
    a = a + a.T
    brute = np.array([[sum(min(a[s, v], a[v, t]) for v in range(9)) for t in range(9)] for s in range(9)])
    assert np.array_equal(pb.two_hop(a), brute)
    assert np.array_equal(gate.two_hop(a), brute)


def small_plant(seed: int, d: int = 8):
    topo = shufflebox.generate(24, d, seed, rooms=2, keep_parallel=True)
    assert not any(shufflebox.audit(topo)["violations"].values())
    return topo


def unrestricted_r(topo, sigma: np.ndarray, c: np.ndarray) -> float:
    net = mcflow.from_topology(topo, np.arange(c.size), sigma, c)
    sol = mcflow.solve(net, tolerance=1e-9)
    assert sol.status == "Optimal"
    return sol.r


def test_small_plants_have_parallel_links_and_idle_lanes():
    plants = [small_plant(seed) for seed in (1, 2, 3)]
    assert max(int(t.arc_capacity.max()) for t in plants) > 1
    assert min(int(t.link_degree.min()) for t in plants) < 8


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_witness_bound_holds_for_every_routing(seed):
    topo = small_plant(seed)
    c = np.where(np.arange(24) < 10, 3.0, 2.0)
    w = pb.witness(pb.multiplicity(topo), c, seed, CONFIG["counting"], None, 1e-4)
    sigma = aa.unpack(w["sigma"], aa.SIGMA_DTYPE)
    assert Fraction(w["num"], w["den"]) <= Fraction(unrestricted_r(topo, sigma, c.astype(np.int64))) * (1 + 1e-7)
    a = pb.multiplicity(topo)
    s = np.arange(24)
    assert w["direct"] == a[s, sigma].tolist() and w["units"] == a.sum()
    assert w["num"] - w["den"] <= w["excess"]  # the U7 integer floor is never weaker than the linear bound


def test_template_bound_covers_link_subsets_within_the_budget():
    topo = small_plant(4, d=12)
    a = pb.multiplicity(topo)
    c = np.full(24, 3.0)
    budget = 24 * 10
    w = pb.witness(a, c, 4, CONFIG["counting"], budget, 1e-4)
    sigma = aa.unpack(w["sigma"], aa.SIGMA_DTYPE)
    edges = np.array([(u, v) for u in range(24) for v in range(u + 1, 24) for _ in range(a[u, v])])
    rng = np.random.default_rng(0)
    for _ in range(3):
        keep, degree = [], np.zeros(24, dtype=int)
        for e in rng.permutation(edges):  # at most 10 links per switch, so at most the budget in total
            if degree[e[0]] < 10 and degree[e[1]] < 10:
                keep.append(e)
                degree[e] += 1
        sub = from_edges(24, np.array(keep))
        assert int(sub.arc_capacity.sum()) <= budget
        assert Fraction(w["num"], w["den"]) <= Fraction(unrestricted_r(sub, sigma, c.astype(np.int64))) * (1 + 1e-7)


def lp(**changes) -> dict:
    row = {"status": "Optimal", "verify_ok": True, "plant_ok": True, "r_feasible": 0.98, "r_split": 0.99,
           "certificate": {"num": 97, "den": 100}}
    return row | changes


@pytest.mark.parametrize("row, expect", [
    (lp(), "pass"),
    (lp(r_split=1.0001), "pass"),
    (lp(r_split=1.00011), "fail_unproven"),
    (lp(r_split=1.05, certificate={"num": 10002, "den": 10000}), "proven_overload"),
    (lp(certificate={"num": 10002, "den": 10000}), "inconsistent"),
    (lp(certificate={"num": 10001, "den": 10000}), "pass"),
    (lp(plant_ok=False), "unresolved"),
    (lp(plant_ok=None), "pass"),
    (lp(verify_ok=False, r_split=1.2), "unresolved"),
    (lp(status="Time limit reached", certificate={"num": 11, "den": 10}), "proven_overload"),
    (lp(status="Time limit reached"), "unresolved"),
    (lp(r_split=None), "unresolved"),
    (None, "not_run"),
])
def test_classes_follow_the_registered_rule(row, expect):
    assert pb.classify(row, 1e-4) == expect
    if row is not None:
        proven = Fraction(row["certificate"]["num"], row["certificate"]["den"]) > Fraction(10001, 10000)
        assert gate.lp_class(row, row["plant_ok"], row["verify_ok"], proven, Fraction(1, 10**4)) == expect


@pytest.mark.parametrize("classes, expect", [
    (["pass", "pass"], "pass_sample"), (["pass", "not_run"], "unresolved"), (["pass", "fail_unproven"], "fail"),
    (["fail_unproven", "proven_overload"], "proven_fail"), (["proven_overload", "inconsistent"], "inconsistent")])
def test_verdicts(classes, expect):
    assert pb.verdict(classes) == gate.group_verdict(classes) == expect


def subset(gpus: int = 20480, seeds=(1,)) -> dict:
    config = copy.deepcopy(CONFIG)
    config["seeds"] = list(seeds)
    config["designs"] = [d for d in config["designs"] if d["gpus"] == gpus]
    config["plants"] = [p for p in config["plants"] if p["gpus"] == gpus]
    return config


def test_prepare_rebuilds_the_source_demands_and_witnesses():
    config = subset()
    des = pb.designs(config, pb.source(config))[0]
    fabric, demands, wits = pb.prepare(config, des, pb.plants(config), 1, LOG)
    assert [(m["kind"], m["index"], m["traffic_sha"]) for m in demands][:2] == [("counting", 0, "55b70992f463"),
                                                                              ("counting", 1, "12fe2f706090")]
    assert fabric["plant"]["links"] == 3180 and fabric["template"]["links"] == 3447
    assert [(w["role"], w["excess"], Fraction(w["num"], w["den"])) for w in wits] == [
        ("plant", 589, Fraction(7680, 7091)), ("template", 50, Fraction(768, 763))]
    des["records"][0]["traffic_sha"] = "000000000000"
    with pytest.raises(ValueError, match="demand"):
        pb.prepare(config, des, pb.plants(config), 1, LOG)


@pytest.mark.parametrize("change", [
    lambda c: c["lp"].__setitem__("threads", 2),
    lambda c: c["budget"].__setitem__("workers", 4),
    lambda c: c["budget"].__setitem__("process_s", 7200),
])
def test_run_refuses_a_larger_budget(change):
    config = subset()
    change(config)
    with pytest.raises(ValueError, match="budget|LP options"):  # threads also differ from U8's LP options
        pb.run(config, LOG)


def test_time_limit_stops_the_remaining_lps(monkeypatch):
    """After an LP at its time limit nothing else starts; the gate accepts the record and its stop."""
    calls = []

    def fake(stage, args, limit):
        calls.append(args)
        return {"status": pb.TIMEOUT, "wall_s": 3590.0}

    monkeypatch.setattr(pb, "_stage", fake)
    config = subset()
    config["budget"]["workers"] = 1
    out = pb.run(config, LOG)
    assert len(calls) == 1 and len(out["early_stop"]) == 1 and "time budget" in out["early_stop"][0]
    assert out["summary"]["lps"]["classes"] == {"not_run": 6, "unresolved": 1}
    record = {"experiment": gate.NAME, "kind": "physical_baseline", "run": "20261219T000000Z-aaaaaaa", "seeds": [1],
              "git": {"commit": "a" * 40, "dirty": False}, "started_utc": "2026-12-19T00:00:00+00:00",
              "elapsed_s": 3600.0, "config": config, "result": json.loads(json.dumps(out))}
    facts = gate.audit(record, config)
    assert "1 at a time limit" in facts["budget"]
    record["result"]["early_stop"] = []
    with pytest.raises(gate.AuditError, match="stop reason"):
        gate.audit(record, config)
