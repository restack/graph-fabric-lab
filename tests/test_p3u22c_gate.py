from importlib.util import module_from_spec, spec_from_file_location
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import first_hop as fh
from rnglab import spraypoint, topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import equal_slots as study
from rnglab.experiments import first_hop as exp
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22c-equal-slots.yaml").read_bytes())


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u22", ROOT / "scripts/gate_units/p3u22.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def toy(monkeypatch):
    g = topology.from_edges(4, list(combinations(range(4), 2)), capacity=np.full(4, 2))
    r = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.array([1, 2, 3, 0])
    tr = pc.full_permutation(g, sigma)
    _, x, cm, idx, _, _ = aa.solve(g, r, tr, solver="simplex", time_limit=30)
    proof = witness.primal(g, r, tr, cm, x, idx, 1)
    draw = exp.Draw({"gpus": 64, "seed": 1, "kind": "reassigned", "index": 0,
                     "primary": True, "fabric_sha256": "test", "traffic_sha": "test"}, None, {}, sigma)
    monkeypatch.setattr(exp, "reconstruct", lambda _: (fh.build(g, r, sigma), r, tr))
    return draw, proof, 1


def test_slot_replay_and_log(gate, toy, monkeypatch):
    monkeypatch.setattr(study, "sample", lambda _: [toy])
    lines = []
    logger = type("Log", (), {"info": lines.append})()
    out = study.run(CFG, logger)
    row, = out["records"]
    assert lines == [study.logline(row)]
    assert row["source"] == 0 and row["demand"] == 2
    assert row["verdict"] == "exact" and row["missing"] == 0
    gate.slot_row(row, toy, CFG)


@pytest.mark.parametrize(("key", "value"), [
    ("source", False), ("source", None), ("demand", 2.), ("variable_rejected", 3),
    ("steps", -1), ("width", 0), ("counts", "-"), ("counts", None), ("missing", 1),
    ("histogram", [1]), ("verdict", "lower_only"), ("primary", 1), ("traffic_sha", "other"),
])
def test_reject_changed_fields_even_with_matching_log(gate, toy, key, value):
    row = study.solve(toy, CFG)
    changed = {**row, key: value}
    assert study.logline(row) != study.logline(changed)
    with pytest.raises(ValueError):
        gate.slot_row(changed, toy, CFG)


@pytest.mark.parametrize("record", [None, {}, {"experiment": "other"}, ""])
def test_withhold_on_invalid_record(gate, record):
    calls, notes = [], []
    gate.check_slots(lambda *args: calls.append(args), lambda _: record, notes)
    assert len(calls) == 1 and calls[0][2] is False and not notes


def test_construction_and_bound_are_independent():
    assert study.verdict({"source": None}, 1) == "unresolved"
    assert study.verdict({"source": None}, 0) == "upper_only"
    assert study.verdict({"source": 0}, 1) == "lower_only"
    assert study.verdict({"source": 0}, 0) == "exact"


def test_require_the_pinned_parent():
    with pytest.raises(ValueError, match="digest"):
        study.sample({**CFG, "source": {**CFG["source"], "sha256": "0" * 64}})
    with pytest.raises(ValueError, match="seeds"):
        study.sample({**CFG, "seeds": CFG["seeds"][1:]})
    with pytest.raises(ValueError, match="case"):
        study.sample({**CFG, "cases": [{**CFG["cases"][0], "tors": 149}, CFG["cases"][1]]})
