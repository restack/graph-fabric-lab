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

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22-first-hop.yaml").read_bytes())


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u22", ROOT / "scripts/gate_units/p3u22.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample(monkeypatch):
    g = topology.from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)], capacity=np.full(4, 2))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    sigma = np.array([2, 3, 0, 1])
    model = fh.build(g, route, sigma)
    draw = exp.Draw({"gpus": 64, "seed": 1, "kind": "reassigned", "index": 0, "primary": True,
                     "fabric_sha256": "test", "traffic_sha": "test", "even_r": 2.0}, None, {}, sigma)
    monkeypatch.setattr(exp, "reconstruct", lambda _: (model, route, pc.full_permutation(g, sigma)))
    return draw, exp.solve(draw, CFG)


def test_overload_is_valid_evidence(gate, sample):
    draw, row = sample
    assert row["verdict"] == "overload"
    gate.check_row(row, draw, CFG, True)


@pytest.mark.parametrize("field,value", [
    ("gpus", 128), ("seed", True), ("primary", 1), ("kind", "search"), ("index", 1),
    ("fabric_sha256", "changed"), ("traffic_sha", "changed"), ("even_r", 1.0),
    ("verdict", "fits"), ("lower", "1"), ("upper", "3"), ("elapsed_s", -1.),
    ("elapsed_s", float("inf")), ("elapsed_s", 3600.), ("lp_r", None), ("lp_r", 1.),
    ("lp_r", float("nan")), ("status", "Unknown"), ("digest", "changed"), ("flow", "changed"),
])
def test_reject_altered_metrics(gate, sample, field, value):
    draw, row = sample
    with pytest.raises(ValueError):
        gate.check_row({**row, field: value}, draw, CFG, False)


@pytest.mark.parametrize("field,value", [
    ("flow", np.zeros(8)), ("flow", np.ones(7)), ("prices", np.ones(9)),
    ("prices", np.zeros(8)), ("prices", np.zeros(100_000)),
])
def test_recheck_integers_even_with_updated_digest(gate, sample, field, value):
    draw, row = sample
    row[field] = aa.pack(value, "<u4")
    row["digest"] = exp.proof_digest(row["flow"], row["prices"])
    with pytest.raises(ValueError):
        gate.check_row(row, draw, CFG, False)


@pytest.mark.parametrize("status", ["Unknown", "Iteration limit reached", "Time limit reached", "bogus"])
def test_only_expected_stops_can_be_unresolved(gate, sample, status):
    draw, row = sample
    row.update(status=status, lp_r=None, verdict="unresolved", flow=None, prices=None,
               digest=exp.proof_digest(None, None), lower=None, upper=None)
    if status in ("Unknown", "Iteration limit reached"):
        gate.check_row(row, draw, CFG, False)
    else:
        with pytest.raises(ValueError, match="solver stop"):
            gate.check_row(row, draw, CFG, False)


@pytest.mark.parametrize("value", [None, {}, "bad", {"experiment": "p3u20-breakout"}])
def test_withhold_malformed_record(gate, value):
    calls, notes = [], []
    gate.check_first(lambda *args: calls.append(args), lambda _: value, notes)
    assert len(calls) == 1 and calls[0][2] is False and not notes
