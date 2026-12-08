"""The P3-U1 smallest-1:1-RNG search: candidate loads, the 1:1 test matrix, the search order, a small run."""

import logging
from concurrent.futures import ThreadPoolExecutor
from itertools import product

import numpy as np
import pytest

from rnglab import aifabric, attachment, collectives
from rnglab.experiments import nonblocking_search as ns

TREE = {"switches": 40, "fabric_links": 128, "nic_links": 64, "links": 192, "ports_used": 320}


def ai_case(gpus, ports, placement, hs=(2, 4)):
    return ns.Case(f"{ports}p-{gpus}-{placement}", placement, gpus, ports, hs, TREE)


@pytest.mark.parametrize("case, n, want", [
    # 2048 servers over 127 rail groups: 16 groups of 17, 111 of 16; d = 64 - 17
    (ai_case(16384, 64, "rail"), 1016, ns.Candidate(1016, 47, 16, 17, 128)),
    # 2048 servers on 1040 ToRs: 1008 hold two servers (16 NICs), 32 hold one
    (ai_case(16384, 64, "per_rack"), 1040, ns.Candidate(1040, 48, 8, 16, 1008)),
    (ai_case(16384, 64, "rail"), 1020, "n not in whole rail groups"),
    (ai_case(1024, 64, "per_rack"), 20, "d < endpoints per ToR"),  # 6-7 servers, 56 NICs, d = 8
    (ns.Case("f14", "figure14", 8192, 32, (2,), TREE), 1171, "n*d odd"),  # section 7.4's n, d = 25
    (ns.Case("f14", "figure14", 8192, 32, (2,), TREE), 1172, ns.Candidate(1172, 25, 6, 7, 1160)),
    (ns.Case("f14", "figure14", 8192, 32, (2,), TREE), 8191, "a load class of one switch"),
])
def test_candidate_splits_servers_evenly(case, n, want):
    got = ns.candidate(case, n)
    assert got == want
    if isinstance(got, ns.Candidate):
        assert got.capacity().sum() == case.endpoints


@pytest.mark.parametrize("placement", ["per_rack", "rail"])
def test_attachment_realizes_uneven_loads(placement):
    case = ai_case(1024, 64, placement)
    cand = ns.candidate(case, 48)  # 128 servers: rail 21-22 NICs per switch, per_rack 2-3 servers per ToR
    att = ns.attachment_for(case, cand)  # raises when its switch capacities differ from the candidate's
    assert cand.c_hi - cand.c_lo == (1 if placement == "rail" else 8)
    if placement == "rail":
        assert np.array_equal(att.switch % 8, att.rail)  # NIC i on rail switch i of its group
    else:
        assert all(np.unique(att.switch[att.server == s]).size == 1 for s in range(att.servers))


def test_permutation_by_load_class():
    capacity = np.array([16.0] * 6 + [8.0] * 4)
    tr = ns.switch_permutation(capacity, (1, 1))
    assert sorted(tr.src) == sorted(tr.dst) == list(range(10))
    assert np.all(tr.src != tr.dst)
    assert np.array_equal(capacity[tr.src], capacity[tr.dst])  # every switch receives what it sends
    assert np.all(tr.rate == 1)


def test_one_load_class_is_the_p3u0_switch_permutation():
    topo, att = aifabric.rng(1024, 64, 16, placement="rail", seed=1)
    want = attachment.switch_traffic(att, collectives.switch_permutation(att, 1.0, (1, 1)))
    got = ns.switch_permutation(topo.capacity, ns.traffic_seed(1, 0))
    for field in ("src", "dst", "rate"):
        assert np.array_equal(getattr(got, field), getattr(want, field))


def test_counts_match_aifabric():
    case = ai_case(4096, 64, "rail")
    cand = ns.candidate(case, 256)
    want = aifabric.counts(*aifabric.rng(4096, 64, 16, placement="rail", seed=1))
    assert ns.counts(case, cand) == {k: want[k] for k in ns.counts(case, cand)}


def test_capacity_bound_prunes_what_no_routing_can_carry():
    case = ai_case(1024, 64, "rail")
    tight = ns.candidate(case, 40)  # 25-26 NICs, d = 38: 2 * 1024 - 40 > 40 * 38
    assert ns.prune(case, tight, 1.1) == "capacity bound"
    assert ns.prune(case, ns.candidate(case, 48), 1.1) is None  # 2048 - 48 <= 48 * 42


@pytest.mark.parametrize("size, threshold, start",
                         [(z, t, s) for z, t, s in product([1, 2, 9], range(10), range(9)) if s < z and t <= z])
def test_first_pass_finds_the_threshold_from_any_start(size, threshold, start):
    calls = []

    def passes(i):
        calls.append(i)
        return i >= threshold

    found, below = ns.first_pass(passes, size, start)
    assert len(calls) <= 2 * size.bit_length() + 1
    if threshold >= size:
        assert found is None
    else:
        assert (found, below) == (threshold, threshold - 1)


def test_small_search_finds_a_confirmed_one_to_one_rng():
    # 64 servers on 8-port ToRs: a server takes one port. Fat tree (s/P)(3 + 2) = 40 switches.
    case = ns.Case("8p-64srv", "figure14", 64, 8, (2, 4), TREE)
    config = {"seeds": [1, 2], "matrices": 2, "prune_model_above": 1.1, "search_cap": 1, "pass_tolerance": 1e-4}
    log = logging.getLogger("test_p3u1")
    with ThreadPoolExecutor(1) as pool:
        out = ns.Search(case, config, ns.Jobs(pool, {}, log), log).run()

    found = out["found"]
    assert found is not None
    assert found["routing"]["lps"] == 4 and found["routing"]["r_feasible"]["max"] <= 1 + 1e-4
    below = found["below"]
    if below["by"] == "screen":
        assert min(r["r_feasible"] for r in below["screen"]) > 1 + 1e-4
    elif below["by"] == "confirm":
        assert below["confirm"] and all(c["r_feasible"]["max"] > 1 + 1e-4 for c in below["confirm"])
    final = out["trimmed"] or found
    assert out["saving"]["switches"] == pytest.approx(1 - final["n"] / 40)
    assert final["n"] * final["d"] >= 2 * 64 - final["n"]  # the capacity bound holds at the answer


def test_check_only_runs_the_section_7_4_design_and_no_search():
    case = ns.Case("8p-64srv", "figure14", 64, 8, (2,), TREE, start_n=35, check_only=True)
    config = {"seeds": [1, 2], "matrices": 1, "prune_model_above": 1.1, "search_cap": 1, "pass_tolerance": 1e-4}
    log = logging.getLogger("test_p3u1")
    with ThreadPoolExecutor(1) as pool:
        out = ns.Search(case, config, ns.Jobs(pool, {}, log), log).run()

    check = out["check"]
    assert out["found"] is None and out["trail"] == []
    assert check["n"] == 35 and all(r["lps"] == 2 for r in check["routings"])
    assert check["one_to_one"] == any(r["r_feasible"]["max"] <= 1 + 1e-4 for r in check["routings"])
