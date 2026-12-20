import sys
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import slot_packets as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from gate_units import p3u22f as gate

CFG = yaml.safe_load((ROOT / "experiments" / (gate.NAME + ".yaml")).read_bytes())


@pytest.fixture(scope="module")
def trials():
    return sp.trials(CFG)


def test_fixed_matrices(trials):
    assert Counter(t.variant for t in trials) == {"repeat": 2, "sparse_scale": 6, "sparse_max": 6}
    assert len({(t.size, t.seed, t.variant) for t in trials}) == 14
    for trial in trials:
        assert trial.oracle["args"] == bp.command(trial.cfg, trial.reference["case"], "oracle")
        if trial.variant != "repeat":
            assert trial.proof["traffic_sha"] == trial.reference["inputs"]["h_traffic_sha"]
            assert trial.proof["fabric_sha256"] == trial.reference["inputs"]["plant_sha256"]
            assert trial.scale == 2**18


def test_check_both_exports(tmp_path, trials):
    selected = {t.variant: t for t in trials if (t.size, t.seed) == (20480, 1)}
    assert selected["sparse_scale"].proof == selected["sparse_max"].proof
    _, native = sp.prepare(selected["sparse_scale"], tmp_path)
    _, normalized = sp.prepare(selected["sparse_max"], tmp_path)
    assert normalized["inputs"] == native["inputs"] == selected["repeat"].reference["inputs"]
    assert native["weight_sha256"] != normalized["weight_sha256"]
    for info in (native, normalized):
        assert info["point"] == selected["sparse_scale"].proof["achieved"][0]
        assert 0 < info["active_point"] <= info["point"]
        assert float(Fraction(info["peak"])) == pytest.approx(info["quantized_r"], abs=1e-11)
    assert normalized["max_weight"] == 65535
    assert 65535 < normalized["max_sum"] < 2**32


def test_different_input_digests():
    bad = deepcopy(CFG)
    bad["sources"]["sparse"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="source digest"):
        sp.trials(bad)


def test_missing_evidence():
    rows, notes = [], []
    gate.check(lambda *r: rows.append(r), lambda _: None, notes)
    assert len(rows) == 1 and rows[0][:3] == ("P3-U22f", "sparse packet comparisons", False)
    assert not notes
