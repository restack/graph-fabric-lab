"""P3-U18 post-hoc relay construction: exact r = 1 on small graphs, and the gate's audit of it."""

import copy
import importlib.util
import json
from collections import deque
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import mcflow
from rnglab.experiments import relay_exact as study
from rnglab.experiments import unrestricted_flow
from rnglab.topology import from_edges

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u18", ROOT / "scripts/gate_units/p3u18.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
CONFIG = yaml.safe_load((ROOT / "experiments/p3u18-relay-exact.yaml").read_text())


def test_yaml_matches_the_gate_plan():
    assert CONFIG == gate.EXACT_PLAN


def two_relays():
    """Racks 1..6 form K6; relays 0 and 7 each have two links into it and send their full 2."""
    links = list(combinations(range(1, 7), 2)) + [(0, 1), (0, 2), (7, 3), (7, 4)]
    topo = from_edges(8, links)
    # 0 -> 7 is relay to relay; the others form a derangement of 1..6 at demand 2.
    pairs = [(0, 7), (7, 5), (1, 0), (2, 3), (3, 4), (4, 2), (5, 6), (6, 1)]
    src, dst = zip(*pairs)
    return mcflow.from_topology(topo, src, dst, [2] * len(pairs))


def test_relay_links_carry_exactly_their_own_traffic():
    net = two_relays()
    rest, units = study.split(net, {0, 7})
    assert all(0 not in (u, v) and 7 not in (u, v) for u, v in zip(rest.tail.tolist(), rest.head.tolist()))
    relay_to_relay = [u for u in units if u[3] == (0,) and u[4] == (7,)]
    assert sorted((a, b) for a, b, *_ in relay_to_relay) == [(1, 3), (2, 4)]
    row = study.measure(net, {0, 7}, {**CONFIG, "lp": {**CONFIG["lp"], "time_limit": 60}})
    assert row["status"] == "Optimal" and Fraction(row["rho_up"]) < 1
    assert row["r_up"] == "1" and row["r_lo_cut"] == "1" and row["exact_one"]
    loads = gate.link_loads(8, set(net.arcs), list(zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist())),
                            row["certificate"]["paths"])
    assert all(loads[a] == 1 for a in net.arcs if {0, 7} & set(a))


def test_direct_units_skip_the_rest_network():
    # Relay 0's target 1 is its neighbour: that unit uses only the link (0, 1).
    links = list(combinations(range(1, 6), 2)) + [(0, 1), (0, 2)]
    topo = from_edges(6, links)
    pairs = [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)]
    src, dst = zip(*pairs)
    net = mcflow.from_topology(topo, src, dst, [2] * 6)
    rest, units = study.split(net, {0})
    direct = [u for u in units if u[0] == u[1]]
    assert sorted((u[3], u[0], u[4]) for u in direct) == [((), 2, (0,)), ((0,), 1, ())]
    assert rest.src.size == len(units) - 2
    row = study.measure(net, {0}, {**CONFIG, "lp": {**CONFIG["lp"], "time_limit": 60}})
    assert row["exact_one"] and row["direct_units"] == 2


def test_split_refuses_relays_that_do_not_fit():
    links = list(combinations(range(1, 6), 2)) + [(0, 1), (0, 2), (0, 3)]
    topo = from_edges(6, links)
    net = mcflow.from_topology(topo, [0, 1], [1, 0], [2, 2])
    with pytest.raises(ValueError, match="does not fill"):
        study.split(net, {0})
    with pytest.raises(ValueError, match="share a link"):
        study.split(net, {0, 1})


def test_compose_needs_one_path_list_per_routed_unit():
    net = two_relays()
    rest, units = study.split(net, {0, 7})
    paths = ["1@" + ".".join(map(str, (a, b))) for a, b in zip(rest.src.tolist(), rest.dst.tolist())]
    with pytest.raises(StopIteration):
        study.compose(net, units, paths[:-1])
    with pytest.raises(ValueError, match="more rest"):
        study.compose(net, units, paths + ["1@1.2"])


def bfs_paths(net):
    succ = {}
    for u, v in zip(net.tail.tolist(), net.head.tolist()):
        succ.setdefault(u, []).append(v)
    out = []
    for s, t in zip(net.src.tolist(), net.dst.tolist()):
        parent, queue = {s: None}, deque([s])
        while t not in parent:
            u = queue.popleft()
            for v in succ[u]:
                parent.setdefault(v, u)
                queue.append(v)
        path = [t]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])
        out.append(f"1@{'.'.join(map(str, path[::-1]))}")
    return out


@pytest.fixture(scope="module")
def synthetic():
    """Real U14 inputs for seed 1, relay links fixed, the rest on one shortest path each (no LP)."""
    plan = {**gate.EXACT_PLAN, "seeds": [1], "permutations": [1, 2]}
    u14 = gate.source(plan)
    relays = set(next(c for c in u14["result"]["cases"]
                      if (c["seed"], c["racks"], c["policy"]) == (1, 16, "outside"))["plan"]["centers"])
    cases = []
    for case, net, facts in unrestricted_flow.inputs(u14, plan):
        rest, units = study.split(net, relays)
        rest_paths = bfs_paths(rest)
        paths = study.compose(net, units, rest_paths)
        up = mcflow.primal(net, paths)["r_up"]
        cases.append({**case, "relays": sorted(relays), "inputs": facts, "status": "Optimal",
                      "stats": {"solve_s": 1.0, "peak_rss_mb": 1.0}, "rho_up": str(mcflow.primal(rest, rest_paths)["r_up"]),
                      "r_up": str(up), "r_lo_cut": str(mcflow.cut(net)), "exact_one": up == 1,
                      "certificate": {"paths": paths}})
    cases = json.loads(json.dumps(cases))
    record = {"experiment": gate.EXACT, "kind": "relay_exact", "git": {"commit": "b" * 40, "dirty": False},
              "config": plan, "result": {"source_run": u14["run"], "exact_one": 0, "cases": cases}}
    return record, plan


def test_synthetic_relay_record_passes(synthetic):
    record, plan = synthetic
    assert gate.audit_exact(record, plan) == 0
    assert all(Fraction(c["r_up"]) > 1 and c["r_up"] == c["rho_up"] for c in record["result"]["cases"])


@pytest.mark.parametrize("mutate, message", [
    (lambda r: r["git"].__setitem__("dirty", True), "provenance"),
    (lambda r: r["result"]["cases"].pop(), "missing"),
    (lambda r: r["result"]["cases"][0].__setitem__("relays", [1, 2]), "relays"),
    (lambda r: r["result"]["cases"][0].__setitem__("r_up", "1"), "composed loads"),
    (lambda r: r["result"]["cases"][0].__setitem__("rho_up", "1/2"), "composed loads"),
    (lambda r: r["result"]["cases"][0].__setitem__("exact_one", True), "exact flag"),
    (lambda r: r["result"].__setitem__("exact_one", 1), "exact count"),
    (lambda r: r["result"]["cases"][0]["stats"].__setitem__("solve_s", 7200.0), "budget"),
])
def test_damaged_relay_records_fail(synthetic, mutate, message):
    record, plan = synthetic
    record = copy.deepcopy(record)
    mutate(record)
    with pytest.raises(ValueError, match=message):
        gate.audit_exact(record, plan)


def test_a_relay_link_off_one_fails(synthetic):
    record, plan = synthetic
    record = copy.deepcopy(record)
    case = record["result"]["cases"][0]
    relay = case["relays"][0]
    k = next(i for i, text in enumerate(case["certificate"]["paths"]) if text.split("@")[1].startswith(f"{relay}."))
    # Move a sliver of the relay's own traffic from one first link to another: still 8 in total.
    items = case["certificate"]["paths"][k].split(";")
    w0, p0 = items[0].split("@")
    w1, p1 = items[1].split("@")
    assert p0.split(".")[1] != p1.split(".")[1]
    items[0] = f"{Fraction(w0) + Fraction(1, 1000)}@{p0}"
    items[1] = f"{Fraction(w1) - Fraction(1, 1000)}@{p1}"
    case["certificate"]["paths"][k] = ";".join(items)
    with pytest.raises(ValueError, match="composed loads"):
        gate.audit_exact(record, plan)
