"""P3-U18 input matching, verdict rules, refine and checkpoints, without the 128-rack LPs."""

import copy
import json
import logging
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import mcflow
from rnglab.experiments import unrestricted_flow as study
from rnglab.topology import from_edges

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "experiments/p3u18-unrestricted-flow.yaml").read_text())
SMALL = {**CONFIG, "lp": {**CONFIG["lp"], "time_limit": 60}}


@pytest.fixture(scope="module")
def record():
    return study.load_source(CONFIG)


def one_seed(record, seed=1):
    return {**CONFIG, "seeds": [seed]}, {**record, "config": {**record["config"], "seeds": [seed]}}


def test_source_bytes_and_selection_are_pinned(record):
    assert record["run"] == "20261216T004522Z-5cf7f75"
    with pytest.raises(ValueError, match="sha256"):
        study.load_source({**CONFIG, "source": {**CONFIG["source"], "sha256": "0" * 64}})
    with pytest.raises(ValueError, match="sample"):
        study.load_source({**CONFIG, "permutations": [1, 2]})
    with pytest.raises(ValueError, match="sample"):
        study.load_source({**CONFIG, "fabric": {**CONFIG["fabric"], "d": 23}})


def test_inputs_rebuild_the_u14_cases(record):
    config, source = one_seed(record)
    cases = list(study.inputs(source, config))
    assert [(c["policy"], c["draw"]) for c, _, _ in cases] == [
        (p, d) for p in ("full", "outside", "inside") for d in (1, 2, 3)]
    stored = {(c["seed"], c["racks"], c["policy"]): c for c in record["result"]["cases"]}
    for case, net, facts in cases:
        plan = stored[(1, 16, case["policy"])]["plan"]
        assert facts["removed_links"] == plan["links"] and facts["links"] == 1536
        assert facts["arcs"] == 2 * (1536 - plan["links"]) == net.tail.size
        assert facts["commodities"] == 112 and set(net.demand.tolist()) == {8}
        assert set(net.src.tolist()) == set(net.dst.tolist()) == set(range(16, 128))
        assert set(net.cap.tolist()) == {1}
        # Every residual link appears in both directions; no reserved link appears in either.
        arcs = net.arcs
        assert all((v, u) in arcs for u, v in arcs)
    graphs = {facts["graph_sha256"] for _, _, facts in cases}
    assert len(graphs) == 1


@pytest.mark.parametrize("damage, message", [
    (lambda case: case["plan"]["arms"][0][0].__setitem__(0, 15), "reservation"),
    (lambda case: case["plan"].__setitem__("routing_sha256", "0" * 64), "reservation"),
    (lambda case: case["rows"][1].__setitem__("traffic_sha256", "0" * 64), "permutation"),
])
def test_inputs_refuse_a_changed_record(record, damage, message):
    config, source = one_seed(record)
    source = copy.deepcopy(source)
    case = next(c for c in source["result"]["cases"] if (c["seed"], c["racks"], c["policy"]) == (1, 16, "outside"))
    damage(case)
    with pytest.raises(ValueError, match=message):
        list(study.inputs(source, config))


def row(up, lo, status="Optimal", errors=()):
    return {"r_up": up, "r_lo": lo, "status": status, "errors": list(errors)}


EPS, GAP = Fraction(1, 10**4), Fraction(1, 10**6)


@pytest.mark.parametrize("values, label", [
    (row(Fraction(1), Fraction(1)), "pass"),
    (row(1 + EPS, Fraction(1)), "pass"),
    (row(1 + 2 * EPS, Fraction(1)), "unresolved"),
    (row(1 + 3 * EPS, 1 + 2 * EPS), "fail"),
    (row(None, 1 + 2 * EPS, "Time limit reached"), "fail"),
    (row(None, Fraction(1), "Time limit reached"), "timeout"),
    (row(1 + 2 * EPS, Fraction(1), "Unknown"), "solver_failure"),
    (row(1 + 2 * EPS, Fraction(1), errors=["dual: x"]), "solver_failure"),
])
def test_verdict_fails_only_on_a_lower_bound_beyond_tolerance(values, label):
    assert study.verdict(values, EPS, GAP)["verdict"] == label


def test_verdict_flags():
    flags = study.verdict(row(Fraction(1), Fraction(1)), EPS, GAP)
    assert flags["exact_le_one"] and not flags["above_one"] and flags["optimal"]
    flags = study.verdict(row(1 + EPS, 1 + EPS - GAP / 2), EPS, GAP)
    assert flags["verdict"] == "pass" and flags["above_one"] and not flags["exact_le_one"] and flags["optimal"]
    assert not study.verdict(row(Fraction(1), Fraction(1, 2)), EPS, GAP)["optimal"]
    with pytest.raises(ValueError, match="above"):
        study.verdict(row(Fraction(1), Fraction(2)), EPS, GAP)


def square():
    topo = from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)])
    return mcflow.from_topology(topo, [0], [2], [2])


def test_measure_certifies_a_tight_cut_exactly():
    result = study.measure(square(), SMALL)
    assert result["verdict"] == "pass" and result["exact_le_one"] and result["optimal"]
    assert result["r_up"] == result["r_lo"] == result["r_lo_cut"] == "1" and result["refine"] is None
    study.recheck(square(), result, SMALL)


def test_refine_replaces_a_straddling_float_certificate(monkeypatch):
    real = mcflow.certify
    calls = []

    def perturbed(net, sol, **options):
        cert = real(net, sol, **options)
        calls.append(sol)
        if len(calls) == 1:  # the min-r answer: drift one weight so r_up lands just above 1
            cert["paths"] = ["1.000000001@0.1.2;0.999999999@0.3.2"]
        return cert

    monkeypatch.setattr(mcflow, "certify", perturbed)
    result = study.measure(square(), SMALL)
    assert len(calls) == 2 and result["refine"]["adopted"] and result["refine"]["status"] == "Optimal"
    assert result["r_up"] == "1" and result["exact_le_one"] and result["verdict"] == "pass"
    study.recheck(square(), result, SMALL)


@pytest.mark.parametrize("key, value", [("r_up", "1/2"), ("verdict", "fail"), ("r_lo", "0")])
def test_recheck_rejects_a_changed_checkpoint(key, value):
    result = study.measure(square(), SMALL)
    with pytest.raises(ValueError, match=key):
        study.recheck(square(), {**result, key: value}, SMALL)


def test_recheck_rejects_a_changed_certificate():
    result = study.measure(square(), SMALL)
    result["certificate"]["paths"] = ["3@0.1.2;1@0.3.2"]
    with pytest.raises(ValueError, match="r_up"):
        study.recheck(square(), result, SMALL)


def test_checkpoint_keys_separate_cases_and_options(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "ROOT", tmp_path)
    store = study.Checkpoints({**CONFIG, "checkpoints": "ck"})
    facts = {"traffic_sha256": "a"}
    base = store.key({"seed": 1, "policy": "outside", "draw": 1}, facts, CONFIG)
    assert base == store.key({"seed": 1, "policy": "outside", "draw": 1}, facts, CONFIG)
    assert base != store.key({"seed": 1, "policy": "outside", "draw": 2}, facts, CONFIG)
    assert base != store.key({"seed": 1, "policy": "outside", "draw": 1}, {"traffic_sha256": "b"}, CONFIG)
    assert base != store.key({"seed": 1, "policy": "outside", "draw": 1}, facts, {**CONFIG, "epsilon": 1e-3})
    store.save(base, {"verdict": "pass"})
    assert store.load(base) == {"verdict": "pass"} and store.load("0" * 64) is None
    assert [p.name for p in (tmp_path / "ck").iterdir()] == [f"{base}.json"]


def test_run_reuses_only_rechecked_checkpoints(tmp_path, monkeypatch, record):
    """A whole run on one seed with the LP replaced by the square's answer, twice."""
    monkeypatch.setattr(study, "ROOT", ROOT)
    config, source = one_seed(record)
    config = {**config, "checkpoints": str(tmp_path / "ck"), "policies": ["full"], "permutations": [1]}
    source["config"] = {**source["config"], "policies": ["full"], "permutations": [1]}
    monkeypatch.setattr(study, "load_source", lambda _: source)
    answers = []

    def fake(net, cfg):
        answers.append(net)
        return {"status": "Optimal", "r_lp": 0.5, "r_up": "1/2", "r_lo": "1/2", "verdict": "pass",
                "exact_le_one": True, "above_one": False, "optimal": True,
                "stats": {"solve_s": 0.0, "peak_rss_mb": 0.0}}

    monkeypatch.setattr(study, "measure", fake)
    monkeypatch.setattr(study, "recheck", lambda net, row, cfg: None)
    log = logging.getLogger("p3u18-test")
    first = study.run(config, log)
    second = study.run(config, log)
    assert len(answers) == 1
    assert [c["origin"] for c in first["cases"]] == ["fresh"] and [c["origin"] for c in second["cases"]] == ["reused"]
    assert first["summary"]["full"]["permutations_passing"] == 1
    assert json.loads(json.dumps(second["cases"][0]["inputs"])) == first["cases"][0]["inputs"]
