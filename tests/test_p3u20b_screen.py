"""P3-U20 B experiment module: small cases against brute force, exact boundaries and invalid inputs."""

import itertools
import json
import logging
from fractions import Fraction

import numpy as np
import pytest

from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import physical_screen as ps

LOG = logging.getLogger("test_p3u20b")
WIRING = {"rooms": 10, "alpha": 1.0, "spare": 0.0, "wiring": "xor", "max_connectors": 7, "keep_parallel": True}
SCALES = {20480: {"gpus": 20480, "nics": 2560, "ports": 64, "n": [80, 202], "clos_ideal": 200, "clos_wired": 203},
          81920: {"gpus": 81920, "nics": 10240, "ports": 128, "n": [160, 401], "clos_ideal": 400, "clos_wired": 402}}
CONFIG = {"rails": 8, "group": 4, "wiring": WIRING, "counting_stream": [73, 0], "overload": [10001, 10000]}
MINI = {"experiment": "mini", "kind": "physical_screen", "seeds": [1, 2],
        "scales": [{"gpus": 6144, "nics": 768, "ports": 32, "n": [48, 121], "clos_ideal": 120, "clos_wired": 122}],
        **CONFIG}


def random_multigraph(n, top, rng):
    a = np.triu(rng.integers(0, top + 1, size=(n, n)), 1)
    return a + a.T


def brute_f(x, a, b):
    return sum(k * t for k, t in zip((1, 2, 3), (min(x, a), min(max(x - a, 0), b), max(x - a - b, 0))))


# ---------------------------------------------------------------- per-n rules


def test_ranges_grouping_and_the_u8_sizes():
    assert ps.n_range(2560, 64, 203) == (80, 202)
    assert ps.n_range(10240, 128, 402) == (160, 401)
    assert ps.port_group(2560, 64, 147, 4) == 44  # 64 - 18 = 46 is not a whole group of 4
    assert ps.port_group(10240, 128, 291, 4) == 92
    assert ps.loads(10, 4).tolist() == [3, 3, 2, 2]


@pytest.mark.parametrize("gpus", [20480, 81920])
def test_ineligible_n_match_a_direct_class_count(gpus):
    s = SCALES[gpus]
    flagged = {n for n in range(s["n"][0], s["n"][1] + 1) if ps.ineligible(s["nics"], s["ports"], n, 4)}
    singles = {n for n in range(s["n"][0], s["n"][1] + 1) if s["nics"] % n in (1, n - 1)}
    assert flagged == singles == ({197} if gpus == 20480 else {209})


def test_d_below_max_nics_is_a_reason():
    assert ps.ineligible(100, 12, 10, 4) == ["d_below_max_nics"]  # c = 10, d = 4 * floor(2 / 4) = 0
    assert ps.ineligible(101, 64, 10, 4) == ["single_member_class"]


# ---------------------------------------------------------------- matrices and the bound against brute force


@pytest.mark.parametrize("seed", range(5))
def test_two_hop_is_the_sum_of_minima(seed):
    rng = np.random.default_rng(seed)
    a = random_multigraph(7, 3, rng)
    brute = np.array([[sum(min(a[s, v], a[v, t]) for v in range(7)) for t in range(7)] for s in range(7)])
    assert np.array_equal(ps.two_hop(a), brute)


def test_floor_terms_match_arc_floor():
    x, a, b = np.meshgrid(np.arange(6), np.arange(4), np.arange(5), indexing="ij")
    one, two, three = ps.floor_terms(x, a, b)
    assert np.array_equal(one + 2 * two + 3 * three, cb.arc_floor(x, a, b))
    assert np.array_equal(one + two + three, x)


@pytest.mark.parametrize("seed", range(8))
def test_counting_reaches_the_brute_force_maximum(seed):
    rng = np.random.default_rng(100 + seed)
    a = random_multigraph(7, 2, rng)
    a[0, 1] = a[1, 0] = max(a[0, 1], 1)  # some capacity
    c = np.array([3, 3, 3, 2, 2, 2, 2])
    b = ps.two_hop(a)
    best = 0
    groups = [np.flatnonzero(c == v) for v in (3, 2)]
    for p3 in itertools.permutations(groups[0]):
        for p2 in itertools.permutations(groups[1]):
            sigma = dict(zip(groups[0], p3)) | dict(zip(groups[1], p2))
            if any(sigma[i] == i for i in sigma):
                continue
            best = max(best, sum(brute_f(int(c[i]), int(a[i, sigma[i]]), int(b[i, sigma[i]])) for i in range(7)))
    out = ps.counting(a, c, seed, [73, 0], [10001, 10000])
    assert out["R1"] == best
    again = cb.counting_permutation(a, b, c, np.random.default_rng([seed, 73, 0]))
    assert out["sigma_sha"] == ps.digest(again)
    assert out["one"] + out["two"] + out["three"] == c.sum()
    assert out["U"] == a.sum()
    rs = Fraction(out["r_star"])
    assert out["overloaded"] == (Fraction(out["g_lambda"]) > out["U"]) == (rs > Fraction(10001, 10000))


@pytest.mark.parametrize("seed", range(6))
def test_r_star_solves_g_exactly_and_matches_the_float_bisection(seed):
    rng = np.random.default_rng(seed)
    n = 9
    c = rng.integers(1, 6, n)
    a = rng.integers(0, 3, n)
    b = rng.integers(0, 4, n)
    units = int(rng.integers(5, 60))
    rs = ps.r_star(c, a, b, units)
    assert ps.g_exact(1 / rs, c, a, b) == units
    direct = sum(Fraction(brute_f(Fraction(int(ci)) / rs, int(ai), int(bi))) for ci, ai, bi in zip(c, a, b))
    assert direct == units
    adj = np.zeros((n, n), dtype=np.int64)
    cn = np.zeros((n, n), dtype=np.int64)
    src, dst = np.arange(n), (np.arange(n) + 1) % n
    adj[src, dst], cn[src, dst] = a, b
    assert abs(float(rs) - cb.counting_r(src, dst, c, adj, cn, float(units))) < 1e-9


def test_overload_boundary_is_strict_and_exact():
    c, a, b = [10001], [0], [0]  # f(x) = 3x, g(10000/10001) = 30000
    lam = Fraction(10000, 10001)
    assert ps.g_exact(lam, c, a, b) == 30000
    assert ps.r_star(c, a, b, 30000) == Fraction(10001, 10000)  # g = U: not overloaded
    assert ps.r_star(c, a, b, 29999) > Fraction(10001, 10000)  # one unit less: overloaded
    assert float(Fraction(10001, 10000)) == float(ps.r_star(c, a, b, 30000))


def test_invalid_inputs_are_refused():
    with pytest.raises(ValueError):
        ps.r_star([1], [0], [0], 0)
    with pytest.raises(ValueError):
        ps.assignment_max(np.ones((3, 3), dtype=np.int64), [np.array([0]), np.array([1, 2])])


# ---------------------------------------------------------------- points on the real scales


def test_points_on_the_real_scales():
    s20, s81 = SCALES[20480], SCALES[81920]
    failed = ps.point(s20, 80, 1, CONFIG)
    assert failed["status"] == "wiring_failed" and failed["wiring_error"] == "trunks_exceed_cports"
    assert "links" not in failed and "R1" not in failed

    single = ps.point(s20, 197, 1, CONFIG)
    assert single["status"] == "ineligible" and single["reasons"] == "single_member_class"
    assert single["links"] > 0 and "R1" not in single

    for scale, n in ((s20, 147), (s81, 291)):
        p = ps.point(scale, n, 1, CONFIG)
        assert p["links"] + p["self_loops"] + p["too_long"] == p["allocated_links"] == n * p["d"] // 2
        assert p["U"] == 2 * p["links"]
        assert p["unused_ports"] == n * scale["ports"] - scale["nics"] - n * p["d"]
        assert p["switches_total"] == 8 * n
        assert p["status"] == "overloaded" and p["R1"] > p["U"]


def test_physical_refuses_a_matrix_that_is_not_the_wiring():
    topo, err = ps.wire(147, 44, 1, WIRING)
    assert err is None
    a = ps.capacity_matrix(topo)
    c = ps.loads(2560, 147)
    ps.physical(topo, a, c, 44)
    bad = a.copy()
    bad[0, 1] += 1
    bad[1, 0] += 1
    with pytest.raises(RuntimeError):
        ps.physical(topo, bad, c, 44)


# ---------------------------------------------------------------- the run and the export


def test_mini_run_covers_every_status_and_exports(tmp_path):
    res = ps.run(MINI, LOG)
    s = res["scales"][0]
    assert all(s["point_status"][k] > 0 for k in ps.STATUSES)
    assert s["first_not_excluded"] == min(s["not_excluded_n"])
    assert sum(s["point_status"].values()) == len(res["points"]) == 74 * 2
    record = {"result": json.loads(json.dumps(res))}
    path = tmp_path / "result.json"
    path.write_text(json.dumps(record))
    text = ps.tsv(record)
    lines = text.splitlines()
    assert lines[0].split("\t") == list(ps.COLUMNS) and len(lines) == 1 + 148
    assert all(len(line.split("\t")) == len(ps.COLUMNS) for line in lines)
    assert ps.main([]) == 2
    assert ps.main([str(path)]) == 0


@pytest.mark.parametrize("change", [
    {"clos_wired": 121}, {"n": [49, 121]}, {"gpus": 6000},
])
def test_run_refuses_a_scale_off_the_rules(change):
    bad = {**MINI, "scales": [{**MINI["scales"][0], **change}]}
    with pytest.raises(ValueError):
        ps.run(bad, LOG)
