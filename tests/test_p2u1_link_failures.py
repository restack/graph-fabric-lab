"""P2-U1 link_failures on 12-ToR fabrics: what the failure draws and the three "ideal" candidates mean."""

import logging

import numpy as np
import pytest

from rnglab import fattree, graphs
from rnglab.experiments import link_failures
from rnglab.failures import physical_links

PANEL = {"f": 1.0, "fat_tree": {"fat_tree": {"ports": 8, "oversub": 3, "pods": 2, "tors_per_pod": 6}},
         "rng": {"rng": {"n": 12, "d": 6, "p": 2, "h": 2, "graph": "random_regular"}}}
CONFIG = {"seeds": [1], "workers": 1, "trials": 2, "fractions": [0, 0.1, 0.3],
          "lp": {"solver": "ipm", "tolerance": 1e-7, "threads": 1},
          "panels": {"clique_hubs": {"pattern": "clique", **PANEL}, "matchings": {"pattern": "matchings", **PANEL}}}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    config = CONFIG | {"figure": str(tmp_path_factory.mktemp("fig") / "f.svg")}
    return link_failures.run(config, logging.getLogger("test"))


@pytest.mark.parametrize("base", [fattree.topology(8, 3, 2, tors_per_pod=6), graphs.make("random_regular", 12, 6, 1)])
def test_a_trial_fails_round_x_links_and_its_sets_nest(base):
    total = physical_links(base).size
    draws = {x: link_failures.failed_links(base, 1, "clique", "rng", x, 0) for x in (0.1, 0.2, 0.3)}
    assert [d.size for d in draws.values()] == [round(x * total) for x in draws]
    assert np.array_equal(draws[0.3][: draws[0.1].size], draws[0.1])
    assert not np.array_equal(draws[0.3], link_failures.failed_links(base, 1, "clique", "rng", 0.3, 1))


def test_every_state_routes_all_demand_and_verifies(result):
    assert result["checks"] == {"verify_ok_all": True, "lost_demand_max": 0.0, "unreachable_endpoint_pairs_max": 0}
    assert result["lp"]["status"] == ["Optimal"]


def test_candidates_a_and_c_divide_by_r0_and_its_proportional_growth(result):
    r0 = {(s["panel"], s["fabric"]): s for s in result["states"] if s["x"] == 0}
    for s in result["states"]:
        x = s["failed_links"] / s["links"]
        base = r0[(s["panel"], s["fabric"])]
        for method, r, r_base in (("lp", s["lp"]["r"], base["lp"]["r"]), ("ecmp", s["ecmp_r"], base["ecmp_r"])):
            norm = s["norm"][method]
            assert norm["c"] == pytest.approx(r / r_base)
            assert norm["a"] == pytest.approx(r * (1 - x) / r_base)
            if s["fabric"] == "fat_tree":
                assert norm["b"] == pytest.approx(norm["a"])
        if s["x"] == 0:
            assert s["norm"]["lp"] == pytest.approx({"a": 1, "b": 1, "c": 1})


def test_candidate_b_for_rng_is_the_thinner_regular_graph_at_the_same_demand(result):
    """d = 6: the regular graphs are d' = 5 and 4, lost fractions 1/6 and 1/3, demand 6 per ToR."""
    regular = {(r["panel"], r["degree"]): r["lp"]["r"] * 6 / r["degree"] for r in result["regular_graphs"]}
    assert sorted(regular) == [(p, d) for p in ("clique_hubs", "matchings") for d in (4, 5)]
    r0 = {s["panel"]: s["lp"]["r"] for s in result["states"] if s["x"] == 0 and s["fabric"] == "rng"}
    for s in (s for s in result["states"] if s["fabric"] == "rng" and s["x"] > 0):
        x = s["failed_links"] / s["links"]
        ideal = np.interp(x, [0, 1 / 6, 1 / 3], [r0[s["panel"]], regular[(s["panel"], 5)], regular[(s["panel"], 4)]])
        assert s["norm"]["lp"]["b"] == pytest.approx(s["lp"]["r"] / ideal)


def test_choice_is_the_candidate_closest_to_the_slide_at_the_last_fraction(result):
    choice = result["choice"]
    for c, gaps in choice["ours_minus_slide"].items():
        for key, gap in gaps.items():
            panel, fabric = key.split("/")
            point = next(p for p in result["curves"][panel][fabric] if p["x"] == 0.3)
            assert gap == pytest.approx(point["lp"][c]["mean"] - link_failures.SLIDE[panel][fabric][-1])
        assert choice["distance"][c] == pytest.approx(max(abs(g) for g in gaps.values()))
    assert choice["distance"][choice["normalization"]] == pytest.approx(min(choice["distance"].values()))


def test_a_fat_tree_gap_that_sets_the_distance_ties_a_and_b_and_a_wins():
    """Fat-tree a and b are one ideal; one ulp of float noise must not decide the choice."""
    def point(a, b, c):
        return [{"x": 0.3, "lp": {"a": {"mean": a}, "b": {"mean": b}, "c": {"mean": c}}}]

    slide = link_failures.SLIDE
    ft = {p: slide[p]["fat_tree"][-1] - 0.09 for p in slide}
    curves = {p: {"fat_tree": point(ft[p], np.nextafter(ft[p], 2), 1.5), "rng": point(1.06, 1.01, 1.5)}
              for p in slide}
    choice = link_failures.choose(curves, 0.3)
    assert choice["normalization"] == "a"
    assert choice["distance"]["a"] == pytest.approx(choice["distance"]["b"])
