"""P3-U20 C uses the same sizing rule for every n, even near a bundle boundary."""

import logging
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as pw


@pytest.fixture
def cfg():
    return yaml.safe_load(Path("experiments/p3u20-physical-crossover.yaml").read_text())


@pytest.mark.parametrize("i,start,ideal,wired,d", [(0, 80, 200, 203, 44), (1, 160, 400, 402, 92)])
def test_plane_counts_and_grouped_ports(cfg, i, start, ideal, wired, d):
    case = cfg["cases"][i]
    b = pc.baseline(case)
    assert (b["start"], b["ideal"], b["wired"]) == (start, ideal, wired)
    assert b["fabric_links"] == 2 * b["endpoints"]
    cand = pc.candidate(case, case["u8_tors"])
    assert cand.d == d
    assert sum(cand.capacity())*8 == case["gpus"]
    assert 0 <= case["ports"] - cand.c_hi - d < 4
    blocked = pc.screen(cand, cfg)
    assert blocked["needed"] > blocked["budget"]
    assert blocked["scale"] == 10001


def test_minimum_of_parallel_capacities(cfg):
    cfg["plant"]["rooms"] = 2
    g = pc.plant(pc.ns.Candidate(16, 12, 1, 1, 0), 3, cfg["plant"])
    a, via = pc.structure(g)
    assert a.max() > 1
    exact = np.minimum(a[:, None, :], a[None, :, :]).sum(axis=2)
    assert np.array_equal(exact, via)
    assert not np.array_equal(via, a @ a)


@pytest.mark.parametrize("load,verdict", [(1, "pass"), (6, "proven_overload")])
def test_smoke_certificates_on_actual_plant(cfg, load, verdict):
    cfg["plant"]["rooms"] = 2
    cand = pc.ns.Candidate(16, 12, load, load, 0)
    facts, row = pc.solve(cand, cfg, 1, "counting", 0)
    assert row["verdict"] == verdict
    g, rt, a, via, _ = pc.fabric(cand, 1, cfg)
    tr = pc.matrix(g, a, via, 1, "counting", 0)
    assert facts["active_links"] + facts["too_long"] + facts["self_loops"] == 96
    if verdict == "pass":
        proof = row["upper"]
        peak = pw.check_flow(g, rt, tr, proof["flow"], proof["scale"])
        assert peak < 1
    else:
        proof = pw.check_prices(g, rt, tr, row["lower"]["prices"])
        assert proof["num"] > proof["den"]


def test_scaled_capacity_bound_uses_short_paths_only_to_demand():
    cand = pc.ns.Candidate(3, 4, 2, 2, 0)
    from rnglab.topology import from_edges
    g = from_edges(3, [(0, 1)]*3 + [(0, 2), (1, 2)], capacity=cand.capacity())
    tr = pc.ns.switch_permutation(g.capacity, (1, 1))
    a, via = pc.structure(g)
    result = pc.capacity_test(tr, g, a, via, Fraction(10001, 10000))
    # One pair can use a direct link only. Two have one direct and one two-hop path.
    assert result == {"scale": 10001, "needed": 20000 + 2*(10001+2*9999), "budget": 100010}


def test_holdout_is_frozen_even_on_failure(cfg, monkeypatch):
    # Reject the first candidate on geometry, the next by a counting bound,
    # then on a dual witness. Holdout failure must not restart the search.
    log = logging.getLogger("test")
    monkeypatch.setattr(pc, "baseline", lambda _: {"start": 147, "wired": 203, "ideal": 200, "fabric_links": 5120})
    calls = []

    def screen(cand, config):
        if cand.n == 147:
            raise ValueError("trunk counts exceed available ports")
        return {"seed": 2} if cand.n == 148 else None

    def evaluate(pool, cand, config, stage, log):
        calls.append((stage, cand.n))
        return {"n": cand.n, "verdict": "pass_sample" if cand.n == 150 and stage == "search" else "proven_fail"}

    monkeypatch.setattr(pc, "screen", screen)
    monkeypatch.setattr(pc, "evaluate", evaluate)
    got = pc.search(None, cfg["cases"][0], cfg, log)
    assert got["selected"] == 150
    assert calls == [("search", 149), ("search", 150), ("holdout", 150)]
    assert got["holdout"]["verdict"] == "proven_fail"
    assert got["attempts"][0]["verdict"] == "unbuildable"


def test_reusing_search_seed_is_invalid(cfg):
    cfg["holdout_seeds"][0] = 1
    cfg["seeds"][3] = 1
    with pytest.raises(ValueError, match="partition"):
        pc.run(cfg, None)


def test_extension_does_not_reuse_any_prior_plant_for_validation(cfg):
    extension = yaml.safe_load(Path("experiments/p3u20-expanded-sample.yaml").read_text())
    for key in ("kind", "plant", "spraypoint", "draws", "lp", "pass_tolerance"):
        assert cfg[key] == extension[key]
    assert set(cfg["seeds"]) <= set(extension["search_seeds"])
    assert set(extension["holdout_seeds"]).isdisjoint(extension["search_seeds"])
    assert [case["first_n"] for case in extension["cases"]] == [160, 300]
    for group, sizes in (("search_seeds", [12, 24, 24]), ("holdout_seeds", [6, 12, 12])):
        assert list(map(len, pc.waves(extension[group], extension["draws"]))) == sizes


def test_inadmissible_start_size_rejected(cfg):
    with pytest.raises(ValueError, match="outside"):
        pc.search(None, dict(cfg["cases"][0], first_n=203), cfg, logging.getLogger("test"))
