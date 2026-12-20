import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from rnglab import topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import first_hop as exp
from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from gate_units import p3u22g as gate

CFG = yaml.safe_load((ROOT / "experiments" / (gate.NAME + ".yaml")).read_bytes())


def test_h_commodity_order_and_ties():
    g = topology.from_edges(3, [(0, 1), (1, 2), (2, 0)], capacity=np.ones(3))
    tr = SimpleNamespace(src=np.array([2, 0, 1]))
    proof = {"flow": aa.pack(np.array([17, 17, 0, 1, 3, 3, 1, 0]), "<u4")}
    assert gate.selected(g, tr, proof, 1) == {0: {1}, 1: {0}, 2: {1}}
    with pytest.raises(ValueError, match="too few"):
        gate.selected(g, tr, proof, 3)


def test_match_original_neighbors():
    cases = study.sample(CFG)
    assert len(cases) == 3
    for item in cases:
        cols, info = study.prepare(item, CFG)
        fixed, _, tr = exp.reconstruct(item[0])
        allowed = gate.selected(fixed.graph, tr, item[2], 128)
        g = fixed.graph
        manual = [u in allowed[s] for s, u in zip(g.arc_src.tolist(), g.nbr.tolist(), strict=True)]
        assert bi.digest(manual) == info["first_hops_sha256"]
        assert cols.allowed.tolist() == manual
        assert np.count_nonzero(cols.allowed) == 128 * 291
        assert info["cap_changed"][0] < info["h_changed"][0]


def test_no_partial_results():
    rows, notes = [], []
    gate.check(lambda *r: rows.append(r), lambda _: None, notes)
    assert len(rows) == 1 and rows[0][0] == "P3-U22g" and rows[0][2] is False
    assert not notes
