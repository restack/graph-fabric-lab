"""F uses the strongest archived E2 input on each plant, without resizing."""

import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow
from rnglab.experiments import physical_witness as pw

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings():
    return yaml.safe_load((ROOT/"experiments/p3u20-reassigned-load.yaml").read_text())


def test_frozen_assignment_is_a_valid_full_demand_on_each_plant(settings):
    trials = follow.inventory(settings)
    assert len(trials) == 36
    for case in settings["cases"]:
        c = pc.candidate(case, case["n"])
        for seed in settings["seeds"]:
            graph = pc.plant(c, seed, settings["plant"])
            winner = trials[case["gpus"], seed]
            tr = pc.full_permutation(graph, winner["sigma"])
            assert np.all(tr.rate == 1)
            assert tr.dst.tolist() == winner["sigma"]
            price = pc.aa.unpack(winner["prices"], "<u1")
            r = follow.sl.exact(graph, tr.dst, price)
            assert r == Fraction(winner["num"], winner["den"])


@pytest.mark.parametrize("change", ["sha", "seeds", "degree", "size"])
def test_source_cannot_silently_change(settings, change):
    if change == "sha":
        settings["source"]["sha256"] = "0" * 64
    if change == "seeds":
        settings["seeds"].pop()
    if change == "degree":
        settings["cases"][0]["d"] = 44
    if change == "size":
        settings["cases"][1]["n"] = 299
    with pytest.raises(ValueError):
        follow.inventory(settings)


@pytest.mark.parametrize("sigma", [[1, 2, 1, 0], [1, 0], [1, 0, 2, 3], [3, 2, 1, 0], [1., 0., 3., 2.]])
def test_reject_malformed_or_cross_class_permutation(sigma):
    plant = type("Graph", (), {"n": 4, "capacity": np.array([1, 1, 2, 2])})
    with pytest.raises(ValueError):
        pc.full_permutation(plant, sigma)


def test_explicit_input_matches_a_generated_demand(settings):
    settings["plant"]["rooms"] = 2
    cand = pc.ns.Candidate(16, 12, 1, 1, 0)
    graph, route, a, via, _ = pc.fabric(cand, 2, settings)
    traffic = pc.matrix(graph, a, via, 2, "counting", 0)
    sigma = pc.aa.sigma_of(traffic)
    _, generated = pc.solve(cand, settings, 2, "counting", 0)
    _, fixed = pc.solve(cand, settings, 2, "reassigned", 0, sigma=sigma)
    for field in ("fabric_sha256", "traffic_sha", "status", "r_feasible", "r_split", "ecmp_r", "upper"):
        assert fixed[field] == generated[field]
    upper = fixed["upper"]
    assert pw.check_flow(graph, route, traffic, upper["flow"], upper["scale"]) <= 1
    with pytest.raises(ValueError, match="reserved"):
        pc.solve(cand, settings, 2, "counting", 0, sigma=sigma)


def test_trial_list_is_pinned_to_the_source_run(settings):
    source = settings["source"]
    path = ROOT / "results" / source["experiment"] / source["run"] / "result.json"
    data = json.loads(path.read_text())
    assert source["run"] == data["run"] and settings["seeds"] == data["seeds"]
    blocks = [b for b in data["result"]["blocks"] if b.get("stress")]
    assert {(b["n"], b["seed"]) for b in blocks} == {(n, i) for n in (160, 300) for i in range(1, 19)}

def test_f_and_boundary_subset_remain_distinct(settings):
    tight = yaml.safe_load((ROOT / "experiments/p3u20-reassigned-tight.yaml").read_text())
    initial = follow._read(tight["refine"])
    assert initial["config"] == settings
    assert follow.focus(initial) == [(81920, 7), (81920, 18)]
    assert [b["summary"]["counts"] for b in initial["result"]["cases"]] == [
        {"pass": 18}, {"pass": 12, "proven_overload": 5, "fail_unproven": 1}]
    trials = follow.inventory(settings)
    assert follow.inventory(tight) == {key: trials[key] for key in follow.focus(initial)}
    assert settings["pass_tolerance"] == tight["pass_tolerance"] == .0001
    assert all(settings[k] == tight[k] for k in ("plant", "spraypoint", "source"))
    assert tight["lp"] == dict(settings["lp"], tolerance=1e-8)
    tight["seeds"] = [7, 17]
    with pytest.raises(ValueError, match="boundary cases"):
        follow.inventory(tight)

def test_tight_pass_at_seed_18_is_only_a_pass_with_tolerance():
    path = ROOT / "results/p3u20-reassigned-tight/20261219T035304Z-bc57a51/result.json"
    tight = json.loads(path.read_text())
    original = follow._read(tight["config"]["refine"])
    initial = {r["seed"]: r for r in original["result"]["cases"][1]["records"]}
    rows = tight["result"]["cases"][0]["records"]
    assert [r["seed"] for r in rows] == [7, 18]
    for row in rows:
        prior = initial[row["seed"]]
        for key in ("fabric_sha256", "traffic_sha", "kind", "index", "plant", "unrestricted_lower"):
            assert row[key] == prior[key]
        assert row["status"] == "Optimal" and row["verdict"] == "pass"
    seven, eighteen = [Fraction(r["upper"]["num"], r["upper"]["den"]) for r in rows]
    assert initial[7]["upper"]["num"] > initial[7]["upper"]["den"]
    assert seven == Fraction(65517, 65536) < 1
    assert initial[18]["verdict"] == "fail_unproven"
    prices = initial[18]["lower"]
    lower = Fraction(prices["num"], prices["den"])
    assert 1 < lower <= eighteen == Fraction(8389429, 8388608) < Fraction(10001, 10000)
