from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import first_hop as fh
from rnglab import spraypoint, topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop as exp
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness
from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22e-pointing-rows.yaml").read_bytes())


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u22e_gate", ROOT / "scripts/gate_units/p3u22e.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def toy(monkeypatch):
    edges = [(0, 2)] + [(0, 3), (1, 2)] * 5 + [(1, 3)] * 4
    g = topology.from_edges(4, edges, capacity=np.full(4, 2))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.array([2, 3, 0, 1])
    traffic = pc.full_permutation(g, sigma)
    fixed = fh.build(g, route, sigma)
    _, r, _, y = fh.optimize(fixed, **CFG["lp"])
    assert r > 1
    prices = aa.pack(aa.lengths_from_duals(y, 1, 32), "<u4")
    _, x, cm, idx, _, _ = aa.solve(g, route, traffic, solver="simplex", time_limit=30)
    proof = witness.primal(g, route, traffic, cm, x, idx, 1)
    draw = exp.Draw({"gpus": 64, "seed": 1, "kind": "reassigned", "primary": True}, None, {}, sigma)
    monkeypatch.setattr(exp, "reconstruct", lambda _: (fixed, route, traffic))
    item = draw, prices, proof
    return item, study.solve(item, CFG)


def test_three_lp_rounds(gate, toy):
    item, row = toy
    gate.check_row(row, item, CFG, 30)
    assert row["achieved"] == [2, 2, 1]
    assert len(row["rounds"]) == 3
    assert row["selected"] == 1
    assert "necessary" in next(gate.describe([row]))


@pytest.mark.parametrize(("field", "wrong"), [
    ("status", "Unknown"), ("elapsed_s", -1.), ("elapsed_s", 3600.), ("elapsed_s", float("nan")),
    ("peak", "1"), ("changed", [2, 2, True]), ("necessary", [0, 0, 0]), ("prices", ""),
    ("flow", "bad"), ("objective", -1.), ("objective", float("nan")), ("objective", 888.),
])
def test_tamper_unselected_round(gate, toy, field, wrong):
    item, row = toy
    row["rounds"][2][field] = wrong
    with pytest.raises(ValueError):
        gate.check_row(row, item, CFG, 30)


@pytest.mark.parametrize("field", ["prices", "flow"])
def test_invalid_vector_even_with_valid_encoding(gate, toy, field):
    item, row = toy
    r = row["rounds"][1]
    values = aa.unpack(r[field], "<u4")
    r[field] = aa.pack(np.zeros_like(values), "<u4")
    with pytest.raises(ValueError):
        gate.check_row(row, item, CFG, 30)


@pytest.mark.parametrize(("field", "wrong"), [
    ("selected", True), ("selected", 2), ("achieved", [1, 1, 1]), ("h_changed", [0, 0, 0]),
    ("original_price_bound", [5, 2, 2]), ("seed", 2), ("rounds", []), ("unexpected", 1),
])
def test_controls_and_summary(gate, toy, field, wrong):
    item, row = toy
    row[field] = wrong
    with pytest.raises(ValueError):
        gate.check_row(row, item, CFG, 30)


def test_fixed_grid_and_log(gate, toy, monkeypatch):
    item, row = toy
    records = [deepcopy(row) for _ in range(6)]
    log = [study.logline(r) for r in records]
    monkeypatch.setattr(gate.p3u22, "provenance", lambda *_: (CFG, log))
    monkeypatch.setattr(study, "sample", lambda _: [item] * 6)
    record = {"result": {"records": records}, "elapsed_s": 60.}
    assert gate.validate(record) == records
    with pytest.raises(ValueError, match="longer than run"):
        gate.validate({**record, "elapsed_s": 0.})
    records[0]["rounds"][1]["elapsed_s"] = .5
    with pytest.raises(ValueError, match="digest"):
        gate.validate(record)
    records.pop()
    with pytest.raises(ValueError, match="coverage"):
        gate.validate(record)


def test_withhold_on_missing(gate):
    rows, notes = [], []
    gate.check(lambda *args: rows.append(args), lambda _: None, notes)
    assert len(rows) == 1 and rows[0][2] is False
    assert not notes
