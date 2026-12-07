"""Phase 1 numbers recomputed from code and compared with the stored results the gates read.

Phase 2 changes the shared modules (arc capacities, the shortest-path builder), and the gates
read results/ without rerunning anything. These tests rebuild a few stored cases and compare:
exact for integer and deterministic values, within solver tolerance for LP r.
"""

import json
from pathlib import Path

import numpy as np
import pytest

from rnglab import fattree, graphs, oversub, shortest, traffic
from rnglab.paths import min_cut, path_length_pmf
from rnglab.shufflebox import audit
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import distance_profile, spectral_gap

RESULTS = Path(__file__).resolve().parents[1] / "results"


def stored(experiment: str) -> dict:
    return json.loads(sorted((RESULTS / experiment).glob("*/result.json"))[-1].read_text())


def figure13_record(fabric: str, pattern: str, f: float) -> dict:
    return next(r for r in stored("u6-figure13")["result"]["matrices"]
                if (r["fabric"], r["seed"], r["pattern"], r["f"], r["matrix"]) == (fabric, 1, pattern, f, 0))


def test_u1_distance_profile_seed1():
    hops = stored("u1-topology")["result"]["scales"]["L"]["hop_fraction"]
    profile = distance_profile(graphs.make("random_regular", 1000, 64, 1))
    for k in ("1", "2", "3"):
        assert hops[k]["min"] <= profile["fraction"][int(k)] <= hops[k]["max"]


def test_u2_s2_path_length_seed1():
    seed1 = stored("u2-path-length")["result"]["cases"]["S2-p4"]["variants"]["default"]["per_seed"][0]
    topo = graphs.make("random_regular", 256, 16, 1)
    pmf = path_length_pmf(topo, build(topo, SpraypointConfig(p=4, h=2, seed=1)))
    assert pmf == pytest.approx(seed1["pmf"], abs=1e-12)


def test_u4_s2_lp_and_ecmp_seed1_matrix0():
    matrix = stored("u4-oversub-s2")["result"]["cases"]["S2"]["per_seed"][0]["matrices"][0]
    topo = graphs.make("random_regular", 256, 16, 1)
    routing = build(topo, SpraypointConfig(p=4, h=2, seed=1))
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), (1, 0))

    lp = oversub.lp(topo, routing, tr, solver="ipm", threads=1)
    assert lp.size == matrix["lp"]["size"]
    assert lp.r == pytest.approx(matrix["lp"]["r"], rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == matrix["ecmp"]["r"]


def test_u6_spraypoint_min_cut_histograms_seed1():
    seed1 = stored("u6-min-cut")["result"]["cases"]["figure13-rng"]["spraypoint"]["p10-h2"]["per_seed"][0]
    topo = graphs.make("random_regular", 192, 16, 1)
    routing = build(topo, SpraypointConfig(p=10, h=2, seed=1))
    s, t = np.divmod(np.arange(192 * 192), 192)
    keep = s != t
    s, t = s[keep], t[keep]
    cuts = min_cut(topo, routing, s, t)
    adjacent = np.isin(s * 192 + t, topo.arc_src.astype(np.int64) * 192 + topo.nbr)

    assert np.bincount(cuts[adjacent], minlength=17).tolist() == seed1["hist_adjacent"]
    assert np.bincount(cuts[~adjacent], minlength=17).tolist() == seed1["hist_nonadjacent"]


@pytest.mark.parametrize("f", [0.5, 1.0])
def test_u6_fat_tree_and_rng_lp_seed1(f):
    tree = fattree.topology(32, 3, 8)
    rng = graphs.make("random_regular", 192, 16, 1)
    fabrics = {"fat_tree": (tree, shortest.build(tree)),
               "rng": (rng, build(rng, SpraypointConfig(p=10, h=2, seed=1)))}
    for name, (topo, routing) in fabrics.items():
        record = figure13_record(name, "matchings", f)
        tr = traffic.matchings(np.flatnonzero(topo.endpoint), f, tuple(record["traffic_seed"]))
        lp = oversub.lp(topo, routing, tr, solver="pdlp", tolerance=1e-5, threads=1)
        assert (lp.size["columns"], lp.size["rows"]) == (record["lp"]["columns"], record["lp"]["rows"])
        assert lp.r == pytest.approx(record["lp"]["r"], rel=1e-4)
        assert oversub.ecmp(topo, routing, tr).r == pytest.approx(record["ecmp_r"], rel=1e-12)


def test_u7_s2_shufflebox_seed1():
    seed1 = stored("u7-shufflebox")["result"]["cases"]["S2"]["per_seed"][0]
    topo = graphs.make("shufflebox", 256, 16, 1, rooms=4)
    report = audit(topo)

    assert report["paths"] == seed1["audit"]["paths"]
    assert report["degree"] == seed1["audit"]["degree"]
    assert report["idle_lanes_histogram"] == seed1["audit"]["idle_lanes_histogram"]
    assert not any(report["violations"].values())
    assert spectral_gap(topo)["gap"] == pytest.approx(seed1["shufflebox"]["spectral_gap"], rel=1e-9)
    assert distance_profile(topo)["fraction"] == pytest.approx(seed1["shufflebox"]["hop_fraction"], abs=1e-12)
