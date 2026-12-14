import math

import pytest

from rnglab import aifabric
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import tier_crossover as tc


@pytest.mark.parametrize(("endpoints", "ports", "tiers", "layers"), [
    (64, 64, 1, [1]),
    (128, 64, 2, [4, 2]),  # one rail of 1K GPUs: 4 leaves of 32 NICs, 2 spines
    (2048, 64, 2, [64, 32]),  # P^2/2, the last 2-tier rail
    (2080, 64, 3, [65, 65, 33]),
    (4096, 64, 3, [128, 128, 64]),
    (65536, 64, 3, [2048, 2048, 1024]),  # P^3/4
    (65568, 64, 4, [2049, 2049, 2049, 1025]),
    (8192, 128, 2, [128, 64]),
    (16384, 128, 3, [256, 256, 128]),
])
def test_clos_hand_counts(endpoints, ports, tiers, layers):
    got = tc.clos(endpoints, ports)
    assert got["tiers"] == tiers and got["layers"] == layers and got["switches"] == sum(layers)
    assert got["links"] == tiers * endpoints and got["ports_used"] == (2 * tiers - 1) * endpoints


@pytest.mark.parametrize(("endpoints", "ports"), [(128, 64), (512, 64), (2048, 64), (4096, 64), (16384, 64),
                                                   (1024, 128), (8192, 128), (16384, 128)])
def test_clos_matches_the_tree_builder(endpoints, ports):
    tree = aifabric.counts(*aifabric.rail_fat_tree(endpoints, ports, gpus_per_server=1))
    got = tc.clos(endpoints, ports)
    assert got["switches"] == tree["switches"] and list(tree["tiers"].values()) == got["layers"]
    assert got["links"] == tree["links"] and got["ports_used"] == tree["ports_used"]


def test_per_rail_clos_is_eight_rails_and_tiers_at_p_squared_over_2():
    # 64 ports: 16K GPUs is 2,048 NICs a rail, 2 tiers; 32K needs 3. 128 ports: 64K, then 3 tiers.
    assert tc.fabrics(16384, 64, (2, 4))["per_rail_clos"]["switches"] == 8 * 96 == 3 * 16384 // 64
    assert tc.fabrics(32768, 64, (2, 4))["per_rail_clos"]["switches"] == 8 * 320 == 5 * 32768 // 64
    assert tc.fabrics(65536, 128, (2, 4))["per_rail_clos"]["tiers"] == 2
    assert tc.fabrics(131072, 128, (2, 4))["per_rail_clos"]["switches"] == 5 * 131072 // 128
    # The all-rail tree goes to 3 tiers at P^2/2 GPUs and to 4 at P^3/4 (64 ports: 65,536).
    assert tc.fabrics(131072, 64, (2, 4))["all_rail_tree"]["switches"] == 7 * 131072 // 64


def test_bound_is_p3u1s():
    """phase3/notes/u1.md section 4, last column: n >= 757 (64 ports, 16K) and 96 (128 ports, 4K)."""
    assert math.ceil(tc.bound(16384, 64)["switches"]) == 757
    assert math.ceil(tc.bound(4096, 128)["switches"]) == 96


def test_model_is_p3u1s_search_start():
    """P3-U1's start: the first unpruned candidate whose Model 7.3 ratio at p = d is at most 1 for some h."""
    for endpoints, ports in ((4096, 64), (16384, 64), (16384, 128)):
        got = tc.model(endpoints, ports, "all_rail", (2, 4))
        c = tc.case(endpoints, ports, "all_rail", (2, 4))
        search = ns.Search(ns.Case(c.name, c.placement, endpoints, ports, (2, 4), {"switches": 4 * endpoints}),
                           {"seeds": [1], "prune_model_above": 1.1, "search_cap": 1}, None, None)
        start = next(x for x in search.cands if min(ns.model_ratio(x, x.d, h) for h in (2, 4)) <= 1)
        assert (got["n"], got["d"]) == (start.n, start.d)
        assert got["n"] % 8 == 0 and got["n"] >= tc.bound(endpoints, ports)["switches"]


@pytest.mark.parametrize(("endpoints", "ports", "n"), [(32768, 64, 2048), (32768, 64, 2176), (81920, 128, 2640),
                                                       (4096, 64, 232)])
def test_rail_and_per_rail_candidates_are_one_problem(endpoints, ports, n):
    """At n = 8m the all-rail (rail placement) and per-rail candidates have the same loads and d."""
    rail = ns.candidate(tc.case(endpoints, ports, "all_rail", (4,)), n)
    per_rail = ns.candidate(tc.case(endpoints, ports, "per_rail", (4,)), n)
    assert rail == per_rail
    assert (rail.capacity() == per_rail.capacity()).all()


def test_curve_grid_is_whole_rails():
    gpus = tc.curve_gpus({"lo": 1024, "hi": 262144, "per_octave": 4}, 64)
    assert gpus[0] == 1024 and gpus[-1] == 262144 and all(g % (8 * 64) == 0 for g in gpus)


def test_capacity_prune_proves_the_two_tier_losses():
    # Every candidate under the 2-tier Clos count fails 2E - n <= n d (16K GPUs on 64 ports: 96 a rail).
    assert tc.proved_loss(2048, 64, "per_rail", 96)
    assert tc.proved_loss(8192, 128, "per_rail", 192)
    assert tc.proved_loss(32768, 128, "all_rail", 768)
    # Above the tier boundary the 3-tier count leaves room: 2,560 NICs a rail need not 200 switches.
    assert not tc.proved_loss(2560, 64, "per_rail", 200)


def _row(gpus, ports):
    return tc.fabrics(gpus, ports, (2, 4))


def test_verdicts_and_crossover_from_hand_made_lp_designs():
    table = [_row(g, 64) for g in (8192, 16384, 20480, 32768)]
    u1 = [{"case": {"placement": "rail", "hs": [2, 4], "ports": 64, "endpoints": 1024}, "found": {"n": 56}},
          {"case": {"placement": "rail", "hs": [2, 4], "ports": 64, "endpoints": 4096}, "found": {"n": 232}}]
    checks = [{"endpoints": 2560, "ports": 64, "rng": "per_rail", "found": {"n": 150}, "tried": [{}]},
              {"endpoints": 32768, "ports": 64, "rng": "all_rail", "found": {"n": 2600}, "tried": [{}]}]
    calls = {(c["gpus"], c["rng"]): c["call"] for c in tc.verdicts(table, checks, u1)}
    assert calls[8192, "per_rail"] == "LP loss"  # P3-U1's smallest, 8 x 56 = 448 > 384
    assert calls[16384, "per_rail"] == "proved loss"
    assert calls[20480, "per_rail"] == "LP win"  # 8 x 150 < 1,600
    assert calls[32768, "per_rail"] == "LP win"  # 8 x 232 < 2,560
    assert calls[32768, "all_rail"] == "model win"  # 2,600 is not under 2,560, and not P3-U1's smallest
    assert calls[20480, "all_rail"] == "model win"
    got = tc.crossovers(tc.verdicts(table, checks, u1))
    assert got["64p per_rail"]["lp_first_win"] == 20480 and got["64p per_rail"]["last_loss_below"] == 16384
    assert got["64p all_rail"]["lp_first_win"] is None and got["64p all_rail"]["model_first_win"] == 20480


def test_an_exhausted_check_is_an_lp_loss_and_a_stopped_one_decides_nothing():
    table = [_row(32768, 64)]
    base = {"endpoints": 32768, "ports": 64, "rng": "all_rail", "found": None, "tried": [{}],
            "clos": tc.clos(32768, 64)}
    calls = {c["rng"]: c["call"] for c in tc.verdicts(table, [base], [])}
    assert calls == {"all_rail": "LP loss", "per_rail": "model win"}  # per-rail 32K is E = 4,096, unchecked
    calls = {c["rng"]: c["call"] for c in tc.verdicts(table, [{**base, "error": "LP Time limit"}], [])}
    assert calls["all_rail"] == "model win"


@pytest.mark.parametrize(("gpus", "ports", "spines", "full_shift"), [
    (20480, 64, 43, 13 / 12), (81920, 128, 82, 26 / 25)])
def test_crossover_clos_balances_every_spine_across_pods(gpus, ports, spines, full_shift):
    import numpy as np
    from rnglab.experiments.crossover_audit import clos_reference

    ref = clos_reference(gpus // 8, ports, [1, 2, 3])
    assert ref["full_shift_r"] == pytest.approx(full_shift)
    assert ref["wired_shift_r"] == pytest.approx(1)
    assert ref["wired_random_r"] == pytest.approx([1, 1, 1])
    assert ref["ideal"] == 5 * gpus // ports
    assert ref["wired"] == 4 * gpus // ports + 8 * spines
    topo, _ = aifabric.per_rail_clos(gpus, ports)
    assert topo.n == ref["wired"]
    assert (topo.link_degree + topo.capacity).max() <= ports
    # Identical aggregation-to-spine wiring in every pod gives the same fan-in
    # at each spine, including spines where some ports are unused.
    leaves = ref["plane"]["tiers"]["leaf"]
    k = ref["leaves_per_pod"]
    upstream = [topo.neighbors(i)[topo.neighbors(i) >= 2 * leaves] for i in range(leaves, 2 * leaves)]
    assert all(len(s) == ports // 2 and np.array_equal(s, upstream[i % k]) for i, s in enumerate(upstream))
