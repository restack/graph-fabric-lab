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


def test_existing_traffic_is_counted_once_within_the_breakout_sample():
    rows = [{"kind": kind} for kind in ["counting"] * 3 + ["search"] * 2 + ["reassigned"]]
    controls = [{"kind": kind} for kind in ["u8_counting"] * 3 + ["a_plant", "a_template"]]
    block = {"records": rows}
    batch = {"blocks": [block], "stage": "historical", "controls": controls}
    groups = report.groups(batch)
    assert list(map(len, groups.values())) == [5, 2, 4]
    assert sorted(id(x) for g in groups.values() for x in g) == sorted(id(x) for x in rows + controls)
    batch["stage"] = "holdout"
    with pytest.raises(ValueError):
        report.groups(batch)
    del batch["controls"]
    assert report.groups(batch) == {"six draws": rows}


def test_flow_above_one_needs_a_lower_bound_for_strict_rejection():
    one = {"num": 1, "den": 1}
    outside = {"num": 10001, "den": 10000}
    rows = [{"upper": one}, {"upper": outside}, {"upper": outside, "lower": one},
            {"upper": outside, "lower": outside}, {}, {"lower": outside}]
    assert report.fixed_evidence(rows) == (1, 2, 3)
    with pytest.raises(ValueError):
        report.fixed_evidence([{"lower": outside, "upper": one}])


@pytest.mark.parametrize("change", ["another_seed", "another_demand", "missing_load", "duplicate", "omitted"])
def test_matched_comparison_refuses_unpaired_or_missing_inputs(change):
    baseline = [r for r in report.load("baseline")["lps"] if r["gpus"] == 20480 and r["group"] == "replay"]
    rows, controls = [], []
    for r in baseline:
        entry = {k: r[k] for k in ("seed", "kind", "index", "r_split")}
        if r["kind"] == "search":
            rows.append(entry)
        else:
            controls.append(dict(entry, kind="u8_counting", original_sha=r["traffic_sha"]))
    batch = {"case": {"gpus": 20480}, "stage": "historical", "blocks": [{"records": rows}],
             "controls": controls}
    assert report.matched_loads(baseline, batch).shape == (15, 3)
    if change == "another_seed":
        rows[0]["seed"] += 10
    if change == "another_demand":
        controls[0]["original_sha"] = "changed"
    if change == "missing_load":
        rows[0]["r_split"] = None
    if change == "duplicate":
        baseline.append(baseline[0])
    if change == "omitted":
        rows.pop()
    with pytest.raises(ValueError):
        report.matched_loads(baseline, batch)


@pytest.fixture(scope="module")
def breakout():
    return report.load("breakout")["batches"]


def test_breakout_preserves_port_budget_and_separates_held_out_traffic(breakout):
    assert [(b["case"]["n"], b["stage"]) for b in breakout] == [
        (147, "historical"), (147, "holdout"), (291, "historical"), (291, "holdout")]
    totals = []
    for b in breakout:
        small = b["case"]["n"] == 147
        historical = b["stage"] == "historical"
        cost = b["cost"]
        assert cost["switches"] == (1176 if small else 2328)
        assert cost["allocated_400g_pairs"] == (27048 if small else 107088)
        assert cost["allocated_100g_pairs"] == 4 * cost["allocated_400g_pairs"]
        seeds = [block["plant"]["seed"] for block in b["blocks"]]
        assert seeds == ([1, 2, 3] if historical else list(range(25, 31)))
        assert all(block["stress"]["distinct"] == 75 for block in b["blocks"])
        counts = list(map(len, report.groups(b).values()))
        expected = [15, 6 if small else 3, 12] if historical else [36]
        assert counts == expected
        totals.append(sum(counts))
    assert totals == [33, 36, 30, 36]


def test_all_breakout_instances_have_strict_flows_while_even_splits_overload(breakout):
    expected = [Fraction(997, 1024), Fraction(3989, 4096), Fraction(31, 32), Fraction(991, 1024)]
    observed = set()
    for b, peak in zip(breakout, expected, strict=True):
        rows = [r for group in report.groups(b).values() for r in group]
        assert all(r["status"] == "Optimal" and r["verdict"] == "pass" for r in rows)
        assert all(r["upper"]["scale"] == 4096 and r["ecmp_r"] > 1 for r in rows)
        assert max(report.bound(r["upper"]) for r in rows) == peak < 1
        assert report.fixed_evidence(rows) == (len(rows), 0, 0)
        observed.update((r["fabric_sha256"], r["traffic_sha"]) for r in rows)
    assert len(observed) == 135


def test_matched_traffic_uses_only_the_thirty_original_u8_draws(breakout):
    old = report.load("baseline")["lps"]
    for batch, better in zip(breakout[::2], [12, 15], strict=True):
        comparison = report.matched_loads(old, batch)
        assert comparison.shape == (15, 3)
        assert (comparison[:, 2] < comparison[:, 1]).all()
        assert (comparison[:, 2] < comparison[:, 0]).sum() == better


def test_unrestricted_bound_is_compared_to_the_same_attack(breakout):
    batch = deepcopy(breakout[0])
    for _, unrestricted, restricted, upper in report.path_bounds(batch):
        assert unrestricted <= upper <= 1 and restricted is None
    stress = batch["blocks"][0]["stress"]
    stress["num"] = 2 * stress["den"]
    with pytest.raises(ValueError, match="contradicts"):
        list(report.path_bounds(batch))
    row = batch["blocks"][0]["records"][-1]
    row["fabric_sha256"] = "other graph"
    with pytest.raises(ValueError, match="moved between plants"):
        list(report.path_bounds(batch))


@pytest.fixture(scope="module")
def fixed():
    return report.load("fixed-confirmation")["batches"]


def test_fixed_designs_keep_the_last_six_seeds_separate(fixed):
    assert [(b["case"]["n"], b["stage"]) for b in fixed] == [
        (160, "holdout"), (301, "historical"), (301, "holdout")]
    for batch, distinct in zip(fixed, [426, 1349, 448], strict=True):
        seeds = range(1, 19) if batch["stage"] == "historical" else range(19, 25)
        assert [b["plant"]["seed"] for b in batch["blocks"]] == list(seeds)
        assert all(len(b["stress"]["costs"]) == 75 for b in batch["blocks"])
        assert sum(b["stress"]["distinct"] for b in batch["blocks"]) == distinct
        rows = report.groups(batch)["six draws"]
        assert len(rows) == len({(r["fabric_sha256"], r["traffic_sha"]) for r in rows}) == 6 * len(seeds)
        assert all(r["status"] == "Optimal" and r["ecmp_r"] > 1 for r in rows)
        assert all(r["verdict"] == "pass" for r in rows if r["kind"] != "reassigned")


def test_fixed_confirmation_has_no_tolerance_only_pass(fixed):
    for batch, expected, peak in zip(fixed, [(36, 0, 0), (105, 3, 0), (36, 0, 0)],
                                     [Fraction(3853, 4096), 1, Fraction(4095, 4096)], strict=True):
        rows = report.groups(batch)["six draws"]
        assert report.fixed_evidence(rows) == expected
        upper = [report.bound(r["upper"]) for r in rows if r["verdict"] == "pass"]
        assert len(upper) == expected[0] and max(upper) == peak
        assert upper.count(Fraction(1)) == (7 if batch["stage"] == "historical" else 0)


def test_301_tor_overloads_have_different_proof_scopes(fixed):
    prices = list(report.path_bounds(fixed[1]))
    threshold = Fraction(10001, 10000)
    assert [s for s, _, lo, _ in prices if lo is not None and lo > threshold] == [2, 3, 11]
    assert [(s, p) for s, p, _, _ in prices if p > 1] == [(3, Fraction(30720, 30703))]
    assert all(p <= u <= 1 for _, p, _, u in prices if u is not None)
    for batch in (fixed[0], fixed[2]):
        assert all(p <= u <= 1 for _, p, _, u in report.path_bounds(batch))


def test_each_fixed_size_has_24_distinct_plants_and_six_demands_per_plant(fixed):
    """Count the 160-ToR replays in D only once, and keep the new seeds separate."""
    d = report.load("expanded-sample")["cases"][0]
    f = report.load("reassigned-load")["cases"][0]
    assert d["selected"] == f["case"]["n"] == 160
    small = (d["attempts"][-1]["records"] + d["holdout"]["records"] + f["records"]
             + report.groups(fixed[0])["six draws"])
    large = report.groups(fixed[1])["six draws"] + report.groups(fixed[2])["six draws"]
    for rows, passed in ((small, 144), (large, 141)):
        assert len(rows) == len({(r["fabric_sha256"], r["traffic_sha"]) for r in rows}) == 144
        assert len({r["fabric_sha256"] for r in rows}) == 24
        for seed in range(1, 25):
            on_plant = [r for r in rows if r["seed"] == seed]
            assert len({r["fabric_sha256"] for r in on_plant}) == 1
            assert sorted(r["kind"] for r in on_plant) == ["counting"] * 3 + ["reassigned"] + ["search"] * 2
        assert report.fixed_evidence(rows) == (passed, 144 - passed, 0)
        assert report.fixed_evidence([r for r in rows if r["seed"] >= 19]) == (36, 0, 0)
    assert max(report.bound(r["upper"]) for r in small) == Fraction(3873, 4096)
