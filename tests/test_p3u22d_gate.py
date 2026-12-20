import copy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import slot_packets as sp

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22d-slot-packets.yaml").read_bytes())


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u22d", ROOT / "scripts/gate_units/p3u22d.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    trial = next(t for t in sp.trials(CFG) if t.variant == "repeat" and t.size == 20480)
    scene, st = sp.prepare(trial, tmp_path_factory.mktemp("weights"))
    engine = {"code": "test"}
    packet = {**trial.oracle, **bp.identity(trial.cfg, st, "oracle", engine)}
    return trial, {"packet": packet, "static": st}, scene, st, engine, packet["commit"]


def test_control_replay(gate, sample, monkeypatch):
    monkeypatch.setattr(gate.p3u21, "producer", lambda *args: "test")
    a, b, c = gate.check_item(*sample)
    assert a == b and a > c > 0


@pytest.mark.parametrize(("target", "key", "bad"), [
    ("static", "gpus", 81920), ("static", "quantized_r", 0.0), ("static", "point", 0),
    ("packet", "args", []), ("packet", "weight_sha256", "wrong"), ("packet", "finish_ps", ""),
    ("packet", "rx_mismatch", 1), ("packet", "delivered_bytes", 0), ("packet", "static_key", "other"),
    ("header", "rtt_ps", 42), ("trace", "illegal", 1), ("trace", "untraced", 1),
    ("completion", "t_s", 0.000001), ("header", "events", 10_000_000_000),
])
def test_reject_broken_control(gate, sample, monkeypatch, target, key, bad):
    monkeypatch.setattr(gate.p3u21, "producer", lambda *args: "test")
    trial, old, *rest = sample
    item = copy.deepcopy(old)
    section = item[target] if target in item else item["packet"][target]
    section[key] = bad
    with pytest.raises(ValueError):
        gate.check_item(trial, item, *rest)


@pytest.mark.parametrize(("values", "expected"), [
    ([105, 105, 105], "within"), ([90, 90, 100], "within"),
    ([106, 106, 106], "slower"), ([90, 105, 106], "mixed"),
])
def test_compare_in_picoseconds_before_rounding(gate, values, expected):
    verdict, ratios = gate.paired(values, [100] * 3, 1.05)
    assert verdict == expected
    assert ratios == tuple(x / 100 for x in values)


def test_no_reduced_seed_set(gate):
    with pytest.raises(ValueError):
        gate.paired([1, 2], [1, 2], 1.05)


@pytest.mark.parametrize("bad", [None, {}, [], "malformed"])
def test_no_notes_for_incomplete_records(gate, bad):
    calls, notes = [], []
    gate.check(lambda *a: calls.append(a), lambda _: bad, notes)
    assert len(calls) == 1 and calls[0][2] is False and not notes
