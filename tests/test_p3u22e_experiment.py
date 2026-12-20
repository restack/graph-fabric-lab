from fractions import Fraction
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22e-pointing-rows.yaml").read_bytes())


def test_join_controls():
    sample = study.sample(CFG)
    assert [(draw.identity["gpus"], draw.identity["seed"]) for draw, _, _ in sample] == [
        (size, seed) for size in (20480, 81920) for seed in (1, 2, 3)]
    assert all(draw.identity["primary"] and draw.identity["kind"] == "reassigned" for draw, _, _ in sample)
    for draw, _, proof in sample:
        assert str(Fraction(proof["num"], proof["den"])) == draw.identity["full_upper"]


@pytest.mark.parametrize("field", ["gpus", "seeds", "source"])
def test_wrong_cohort(field):
    cfg = CFG.copy()
    cfg[field] = {**cfg[field], "sha256": "0" * 64} if field == "source" else cfg[field][:-1]
    with pytest.raises(ValueError):
        study.sample(cfg)


def test_select_actual_assignment():
    initial = {"h_changed": [50, 5, 12], "original_price_bound": [6, 2, 2]}
    rounds = [{"changed": [20, 4, 9], "necessary": [7, 2, 2], "peak": "1"},
              {"changed": [21, 3, 7], "necessary": [5, 3, 3], "peak": "9/10"},
              {"changed": [12, 3, 4], "necessary": [4, 1, 4], "peak": "1000001/1000000"}]
    assert study.summary(initial, rounds) == {"necessary": [7, 3, 4], "selected": 1, "achieved": [20, 4, 9]}
    rounds[1]["changed"] = [20, 5, 6]
    assert study.summary(initial, rounds)["selected"] == 2
    rounds[1]["changed"] = [20, 3, 9]
    assert study.summary(initial, rounds)["selected"] == 2
    rounds[1]["changed"] = [20, 4, 9]
    assert study.summary(initial, rounds)["selected"] == 1
    for r in rounds:
        r["peak"] = "1000001/1000000"
    assert study.summary(initial, rounds) == {"necessary": [7, 3, 4], "selected": None, "achieved": None}


@pytest.mark.parametrize("bound", [[20, 1, 1], [1, 4, 1], [1, 1, 5]])
def test_no_price_can_exclude_an_existing_witness(bound):
    initial = {"h_changed": [32, 8, 9], "original_price_bound": bound}
    rounds = [{"changed": [12, 3, 4], "necessary": [1, 1, 1], "peak": "1"}]
    with pytest.raises(ValueError, match="exceeds feasible"):
        study.summary(initial, rounds)
