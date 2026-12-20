"""A spray mask must not remove usable downstream arcs or change an H control."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import spraypoint, topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import neighbor_cap as cap
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22b-neighbor-cap.yaml").read_bytes())


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u22", ROOT / "scripts/gate_units/p3u22.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def graph():
    edges = [(s, u) for s in range(4) for u in range(s)] * 2
    g = topology.from_edges(4, edges, capacity=np.ones(4))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    tr = pc.full_permutation(g, np.array([2, 3, 0, 1]))
    return g, route, tr


def run_mask(g, route, tr, mask):
    result, x, cm, idx, dual, _ = aa.solve(g, route, tr, solver="simplex", threads=1,
                                         time_limit=10, allowed_spray=mask)
    proof = witness.primal(g, route, tr, cm, x, idx, 1)
    p = aa.lengths_from_duals(np.abs(dual), 1, 32)
    lo = cap.price_bound(g, route, tr, mask, p)
    assert result.status == "Optimal" and proof["num"] / proof["den"] == result.r == lo
    return proof


def test_mask_only_constrains_spraying():
    g, route, tr = graph()
    # On a complete graph, even sources spray clockwise and odd sources counterclockwise.
    # Every second arc is forbidden to spray. Unit demand fills half of each double link.
    offset = np.where(g.arc_src % 2, -1, 1)
    mask = (g.arc_src + offset) % 4 == g.nbr
    proof = run_mask(g, route, tr, mask)
    assert (proof["num"], proof["den"]) == (1, 2)
    assert (cap.spray(g, route, tr, proof) > 0).tolist() == mask.tolist()


def test_mask_support_and_low_id_ties():
    g, _, _ = graph()
    allowed = cap.choose(g, np.ones_like(g.nbr), 2)
    assert g.nbr[allowed].tolist() == [1, 2, 0, 2, 0, 1, 0, 1]
    with pytest.raises(ValueError, match="limit"):
        cap.choose(g, np.ones_like(g.nbr), 4)


@pytest.mark.parametrize("invalid", [np.ones(12, dtype=int), np.ones(4, dtype=bool)])
def test_invalid_mask(invalid):
    with pytest.raises(ValueError, match="mask"):
        aa.solve(*graph(), allowed_spray=invalid)


def test_unchanged_unmasked_problem():
    g, route, tr = graph()
    a = aa.solve(g, route, tr, solver="simplex", threads=1)
    b = aa.solve(g, route, tr, solver="simplex", threads=1, allowed_spray=np.ones(g.nbr.size, dtype=bool))
    assert np.array_equal(a[1], b[1]) and np.array_equal(a[4], b[4])


@pytest.fixture
def trial(monkeypatch):
    g, route, tr = graph()
    direct = (g.arc_src + 2) % 4 == g.nbr
    proof = run_mask(g, route, tr, direct)
    monkeypatch.setattr(pc, "fabric", lambda *_: (g, route, None, None, {"sha256": "plant"}))
    ref = {"seed": 1, "fabric_sha256": "plant", "traffic_sha": aa.traffic_sha(tr, g.capacity),
           "upper": proof}
    item = (None, {}, aa.sigma_of(tr), ref)
    cfg = {**CFG, "limit": 1}
    return cap.solve(item, cfg), item, cfg


def test_tiny_record(gate, trial):
    row, item, cfg = trial
    gate.cap_row(row, item, cfg)
    assert row["verdict"] == "fits" and row["width"] == 1


@pytest.mark.parametrize("field,changed", [
    ("seed", True), ("traffic_sha", "changed"), ("fabric_sha256", "changed"), ("old_width", 9),
    ("width", True), ("mask_sha256", "changed"), ("peak", "2"), ("status", "Unknown"),
    ("verdict", "overload"), ("lower", "1"), ("lp_r", float("nan")), ("elapsed_s", 3600.),
    ("digest", "changed"), ("prices", None), ("lp_r", 1.), ("extra", True),
])
def test_mutations(gate, trial, field, changed):
    row, item, cfg = trial
    with pytest.raises(ValueError):
        gate.cap_row({**row, field: changed}, item, cfg)


def test_valid_flow_on_wrong_neighbors(gate, trial):
    row, item, cfg = trial
    g, route, tr = graph()
    proof = run_mask(g, route, tr, (g.arc_src + 1) % 4 == g.nbr)
    bad = {**row, "upper": proof}
    bad["digest"] = cap.digest(bad)
    with pytest.raises(ValueError, match="selected neighbors"):
        gate.cap_row(bad, item, cfg)


def test_registered_population():
    cases = cap.sample(CFG)
    assert [item[-1]["seed"] for item in cases] == [1, 2, 3, 25, 26, 27, 28, 29, 30]
    assert all(item[0].n == 291 for item in cases)
    with pytest.raises(ValueError, match="mismatch"):
        cap.sample({**CFG, "seeds": [1, 2, 3]})


def test_all_units_fail_closed_without_records(gate):
    checks, notes = [], []
    gate.check(lambda *args: checks.append(args), lambda _: None, notes)
    assert [(unit, passed) for unit, _, passed, *_ in checks] == [
        ("P3-U22", False), ("P3-U22b", False), ("P3-U22c", False)]
    assert not notes


@pytest.mark.parametrize("bad", [None, "invalid", -1, 1.0, True])
def test_corrupt_witness_scale(gate, trial, bad):
    row, item, cfg = trial
    with pytest.raises(ValueError):
        gate.cap_row({**row, "upper": {**row["upper"], "scale": bad}}, item, cfg)
