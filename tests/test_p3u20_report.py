"""Check that reported quantities distinguish inputs, releases and a numerical tolerance."""

from copy import deepcopy
from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("u20_report", ROOT / "scripts/p3u20_report.py")
report = module_from_spec(spec)
spec.loader.exec_module(report)


def test_original_failure_and_d_costs_are_separate():
    first, large = report.load("physical-crossover")["cases"]
    assert all(x < 1 for x in report.series(first["holdout"]))
    assert [x > 1 for x in report.series(large["holdout"])] == [False, True, True]
    for case, expected, active in zip(report.load("expanded-sample")["cases"],
                                      [1280, 2400], [544896, 1981192], strict=True):
        assert case["cost"]["switches"] == expected
        blocks = [case["attempts"][-1], case["holdout"]]
        assert sum(p["active_links"]*8 for b in blocks for p in b["plants"]) == active
        assert all(max(report.series(block)) < 1 for block in blocks)


@pytest.fixture(scope="module")
def pair():
    f = report.load("reassigned-load")["cases"][1]["records"]
    tight = report.load("reassigned-tight")["cases"][0]["records"]
    return f, tight


def test_line_rate_not_conflated_with_a_tolerance_pass(pair):
    proofs = list(report.revisits(*pair))
    assert len(proofs) == 18
    assert [s for s, lo, _ in proofs if lo > 1] == [3, 5, 10, 15, 17, 18]
    assert [s for s, lo, _ in proofs if lo > Fraction(10001, 10000)] == [3, 5, 10, 15, 17]
    assert sum(hi is not None and hi <= 1 for _, _, hi in proofs) == 12
    assert 1 < proofs[-1][1] <= proofs[-1][2] < Fraction(10001, 10000)


@pytest.mark.parametrize("bad", ["duplicate", "other_graph", "other_input", "contradiction"])
def test_refinement_must_apply_to_the_same_problem(pair, bad):
    f, tight = deepcopy(pair)
    if bad == "duplicate":
        tight.append(tight[0])
    if bad == "other_graph":
        tight[0]["fabric_sha256"] = tight[1]["fabric_sha256"]
    if bad == "other_input":
        tight[0]["traffic_sha"] = tight[1]["traffic_sha"]
    if bad == "contradiction":
        tight[-1]["upper"]["num"] = 1
    with pytest.raises(ValueError):
        list(report.revisits(f, tight))
