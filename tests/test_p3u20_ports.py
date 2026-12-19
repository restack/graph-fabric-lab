"""Check B's integer test on the two original sizes in both port models."""

from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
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


def test_individual_pairs_do_not_guarantee_a_simultaneous_flow(comparison):
    mod, _, _ = comparison
    # Four routers on a cycle. Both length-two routes between an opposite
    # pair have unit capacity. The four opposite pairs would use each arc twice.
    ring = np.array([[0, 1, 0, 1], [1, 0, 1, 0], [0, 1, 0, 1], [1, 0, 1, 0]])
    out = mod.pair_shortfall(ring, np.full(4, 2), np.array([2, 3, 0, 1]))
    assert (out["long_units"], out["demand"]) == (0, 8)
    assert out["needed"] == 2 * out["capacity"] == 16


def test_shortfall_matches_explicit_count_with_parallel_edges(comparison):
    mod, _, _ = comparison
    rng = np.random.default_rng(752)
    for n in range(3, 13):
        lower = np.tril(rng.integers(0, 4, (n, n)), k=-1)
        a = lower + lower.T
        c, sigma = np.full(n, n), np.roll(np.arange(n), 1)
        out = mod.pair_shortfall(a, c, sigma)
        margin = {(i, j): a[i, j] + sum(min(a[i, k], a[k, j]) for k in range(n)) - c[i]
                  for i in range(n) for j in range(n) if i != j}
        assert out["min_margin"] == min(margin.values())
        assert out["short"] == sum(x < 0 for x in margin.values())
        assert out["long_units"] == sum(max(0, -margin[i, sigma[i]]) for i in range(n))


def test_same_six_A_plant_witnesses_change_their_short_path_bound(comparison):
    mod, _, cfg = comparison
    rows = list(mod.paired_witnesses(cfg))
    assert len(rows) == 12
    original, scaled = rows[::2], rows[1::2]
    assert [r["long_units"] for r in original] == [1837, 1839, 1852, 6336, 6410, 6377]
    assert [r["min_margin"] for r in scaled] == [2, 0, 2, 19, 19, 21]
    for a, h in zip(original, scaled, strict=True):
        assert a["input_400g"] == h["input_400g"]
        assert a["needed"] > a["capacity"] and h["needed"] < h["capacity"]
        assert a["pairs"] == h["pairs"] and a["demand"] * 4 == h["demand"]
        assert h["short"] == h["long_units"] == 0
