"""Acceptance tests for physical isolation and the background counterfactual."""

import importlib.util
import logging
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import gpu_slice as study
from rnglab.topology import from_edges

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("p3u14", ROOT / "scripts/gate_units/p3u14.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def test_yaml_matches_preregistration():
    assert yaml.safe_load((ROOT / "experiments/p3u14-gpu-slice.yaml").read_text()) == gate.PLAN


def test_disjoint_physical_arms_support_every_small_permutation():
    # One of the six arms passes through an extra transit rack.
    topo = from_edges(6, [(0, 5), (5, 3), (1, 3), (2, 3), (0, 4), (1, 4), (2, 4)])
    plan = {"state": "certified", "centers": [3, 4],
            "arms": [[[0, 5, 3], [1, 3], [2, 3]], [[0, 4], [1, 4], [2, 4]]]}
    assert study.certificate(topo, 3, 2, "outside", plan, 2) == study.edges(topo)
    with pytest.raises(ValueError, match="budget"):
        study.certificate(topo, 3, 2, "outside", plan, 1)
    for perm in permutations(range(3)):
        used = Counter()
        for arms in plan["arms"]:
            for src, dst in enumerate(perm):
                walk = arms[src] + arms[dst][-2::-1]
                used.update(pairwise(walk))
        assert max(used.values()) == 1


def test_undirected_sharing_even_in_reverse_is_rejected():
    topo = from_edges(6, [(0, 4), (4, 5), (5, 2), (1, 2), (0, 3), (1, 5), (4, 3)])
    plan = {"state": "certified", "centers": [2, 3],
            "arms": [[[0, 4, 5, 2], [1, 2]], [[0, 3], [1, 5, 4, 3]]]}
    with pytest.raises(ValueError, match="reused"):
        study.certificate(topo, 2, 2, "outside", plan, 4)


@pytest.mark.parametrize("bad", [[], [[0, 2]], [[0, 1, 2], [1, 2]], [[0, 2], [0, 2]],
                                 [[0, 2], [1, 3]], [[0, 3, 2], [1, 2]]])
def test_invalid_or_missing_arm(bad):
    topo = from_edges(4, [(0, 2), (1, 2), (0, 1)])
    plan = {"state": "certified", "centers": [2], "arms": [bad]}
    with pytest.raises(ValueError):
        study.certificate(topo, 2, 1, "outside", plan, 2)


def test_port_obstruction_is_distinct_from_inconclusive_search():
    topo = from_edges(6, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)])
    config = {"transit_ports": 2, "attempts": 2}
    assert study.reserve(topo, 4, 2, "inside", config, 0)["state"] == "degree_bound"
    disconnected = from_edges(6, [(0, 2), (2, 3), (3, 0), (1, 4), (4, 5), (5, 1)])
    assert study.reserve(disconnected, 2, 1, "inside", config, 0)["state"] == "unresolved"


@pytest.fixture(scope="module")
def tiny():
    cfg = {**gate.PLAN, "seeds": [77], "gpu_racks": [4], "permutations": [1],
           "fabric": {**gate.PLAN["fabric"], "n": 64, "d": 16}}
    return {"experiment": gate.NAME, "kind": cfg["kind"], "seeds": [77], "config": cfg,
            "git": {"commit": "a" * 40, "dirty": False},
            "result": study.run(cfg, logging.getLogger("tiny"))}


def test_costs_use_identical_background_and_only_unreserved_links(tiny):
    cfg = tiny["config"]
    topo = study.fabric(cfg, 77)
    assert gate.audit(tiny, cfg, resolve=True) == {"LP": 3, "certified": 2, "baseline": 1}
    cases = tiny["result"]["cases"]
    assert len({c["rows"][0]["traffic_sha256"] for c in cases}) == 1
    for case, ports in zip(cases, (0, 8, 12), strict=True):
        policy = case["policy"]
        plan, graph, routing = study.prepare(topo, 4, policy, cfg, 77)
        assert plan["gpu_ports"] == [ports] * 4
        assert np.array_equal(routing.destinations, np.arange(4, 64))
        assert np.all(graph.capacity[:4] == 0) and np.all(graph.capacity[4:] == 8)
        cut = study.edges(topo) - study.edges(graph)
        assert len(cut) == plan["links"]
        if ports:
            assert study.certificate(topo, 4, 8, policy, plan, cfg["transit_ports"]) == cut


@pytest.mark.parametrize("bad", ["dirty", "settings", "duplicate", "missing", "arm", "ports",
                                 "routing_sha256", "traffic_sha256", "r_split", "r_ecmp",
                                 "r_dual", "draw", "status", "solve_s"])
def test_gate_rejects_bad_evidence(tiny, bad):
    copy = deepcopy(tiny)
    cases = copy["result"]["cases"]
    plan = cases[1]["plan"]
    if bad == "dirty":
        copy["git"]["dirty"] = True
    elif bad == "settings":
        copy["config"]["fabric"]["d"] += 1
    elif bad == "duplicate":
        cases[1] = cases[0]
    elif bad == "missing":
        cases[0]["rows"].clear()
    elif bad == "arm":
        plan["arms"][0].pop()
    elif bad == "ports":
        plan["gpu_ports"][0] -= 1
    elif bad == "routing_sha256":
        plan[bad] = "wrong"
    else:
        cases[0]["rows"][0][bad] = {"traffic_sha256": "wrong", "status": "Unknown", "solve_s": 3600,
                                    "draw": 2}.get(bad, float("nan"))
    with pytest.raises(ValueError):
        gate.audit(copy, tiny["config"])
