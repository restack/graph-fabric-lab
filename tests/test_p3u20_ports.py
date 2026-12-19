"""Check B's integer test on the two original sizes in both port models."""

from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def comparison():
    spec = spec_from_file_location("compare", ROOT / "scripts/p3u20_compare.py")
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    cfg = yaml.safe_load((ROOT / "experiments/p3u20-breakout.yaml").read_text())
    return mod, mod.latest("screen"), cfg


def test_original_designs_change_sides_of_the_counting_test(comparison):
    mod, screen, cfg = comparison
    rows = list(mod.compare_units(screen, cfg))
    assert [(r["n"], r["seed"]) for r in rows] == [(n, s) for n in (147, 291) for s in (1, 2, 3)]
    assert [r["original"] for r in rows] == [589, 591, 587, 114, 223, 172]
    assert [r["scaled"] for r in rows] == [-6390, -6394, -6394, -24832, -24776, -24792]
    for row in rows:
        assert row["lanes"] == (184 if row["n"] == 147 else 368)
        assert Fraction(row["lane_bound"]) < 1
        assert len(row["traffic"]) == 12


def test_counterfactual_uses_the_same_seed_set_and_wiring(comparison):
    mod, screen, cfg = comparison
    for changed in (dict(cfg, historical_seeds=[1]), dict(cfg, plant=dict(cfg["plant"], rooms=3))):
        with pytest.raises(ValueError, match="mismatch"):
            list(mod.compare_units(screen, changed))
