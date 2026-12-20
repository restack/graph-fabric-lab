import copy
from collections import Counter
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import slot_packets as sp

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22d-slot-packets.yaml").read_bytes())


@pytest.fixture(scope="module")
def trials():
    return sp.trials(CFG)


def test_original_matrix_and_commands(trials):
    expected = Counter({"repeat": 2, "first_only": 6, "slots_narrow": 6, "slots_full": 6, "neighbors": 3})
    assert Counter(t.variant for t in trials) == expected
    assert len({(t.variant, t.size, t.seed) for t in trials}) == 23
    for t in trials:
        assert t.oracle["args"] == bp.command(t.cfg, t.reference["case"], "oracle")
        assert t.oracle["case"]["seed"] == t.clos["case"]["seed"] == t.seed
        assert t.variant == "repeat" or t.proof["traffic_sha"] == t.reference["inputs"]["h_traffic_sha"]
        assert t.variant != "repeat" or t.seed == 1
        assert t.variant != "neighbors" or t.size == 81920


def test_repeat_with_wall_time_changed(trials):
    oracle = trials[0].oracle
    new = copy.deepcopy(oracle)
    new["header"]["wall_s"] = 1.0
    new["process_s"] = 1.1
    new["output_sha256"] = "other"
    assert sp.same_repeat(new, oracle)


@pytest.mark.parametrize("key", ["args", "trace", "finish_ps", "delivered_bytes", "weight_sha256", "completion"])
def test_repeat_rejects_a_simulated_difference(trials, key):
    oracle = trials[0].oracle
    assert not sp.same_repeat({**oracle, key: None}, oracle)


def test_repeat_validation_without_local_binary(tmp_path, trials):
    trial = next(t for t in trials if t.variant == "repeat" and t.size == 20480)
    scene, st = sp.prepare(trial, tmp_path)
    assert st["inputs"] == scene.inputs == trial.reference["inputs"]
    assert st["weight_sha256"] == trial.digest and st["key"] != trial.reference["key"]
    assert st["quantized_r"] == trial.reference["quantized_r"]
    with pytest.raises(ValueError, match="mismatch"):
        broken = copy.copy(trial)
        broken.digest = "other"
        sp.prepare(broken, tmp_path)


@pytest.mark.parametrize("key", ["seeds", "repeat_seed", "binary_sha256"])
def test_parent_mismatch(key):
    with pytest.raises(ValueError):
        sp.trials({**CFG, key: None})
