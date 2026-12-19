"""The second implementation should find schedule and barrier errors on its own."""

import copy
import importlib.util
import json

import numpy as np
import pytest

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("p3u21_verify", bi.ROOT / "scripts/p3u21_verify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def pilot():
    path = max((bi.ROOT / "results/p3u21-pilot").glob("*/result.json"), default=None)
    if path is None:
        pytest.skip("no local pilot record")
    return json.loads(path.read_bytes())


def test_pilot_from_raw_times(tool, pilot):
    verified = tool.verify(pilot, 20480, pilot=True)
    assert len(verified) == 21
    assert min(x["over_nic"] for x in verified) > 1
    assert all(x["payload_gbps"] < 400 for x in verified)
    assert all(x["serial_ps"] <= x["nic_ps"] for x in verified)
    for x in verified:
        assert x["over_nic"] * x["efficiency"] == pytest.approx(1.)
        assert x["over_serial"] * x["serial_efficiency"] == pytest.approx(1.)
        assert x["rts_packets"] == 0
    moe = next(x for x in verified if x["workload"] == "all_to_all")
    assert moe["serial_ps"] == 14 * 20 * (62500 + 16 * 64)
    assert moe["nic_ps"] == 14 * 20 * 16 * 4096


def test_rejects_impossible_combine_even_when_last_finish_is_unchanged(tool, pilot):
    broken = copy.deepcopy(pilot)
    row = next(x for x in broken["result"]["records"] if x["case"]["workload"] == "all_to_all")
    previous = aa.unpack(row["finish_ps"], "<i8")
    finish = previous.copy()
    finish[len(finish) // 2] = 20 * (62500 + 16 * 64)
    assert finish.max() == previous.max()
    row["finish_ps"] = aa.pack(finish, "<i8")
    with pytest.raises(ValueError, match="combine precedes"):
        tool.verify(broken, 20480, pilot=True)


@pytest.mark.parametrize("field", ["matrix_sha256", "wire_bytes", "t_nic_s", "plant_sha256"])
def test_recheck_inputs_against_recipe(tool, pilot, field):
    broken = copy.deepcopy(pilot)
    changed = broken["result"]["statics"][0]["inputs"]
    changed[field] = "0" * 64 if "sha" in field else changed[field] * 4
    with pytest.raises(ValueError):
        tool.verify(broken, 20480, pilot=True)


@pytest.mark.parametrize("size", [20480, 81920])
def test_archived_full_grid(tool, size):
    name = f"p3u21-packets-{size}"
    if not any((tool.ROOT / "results" / name).glob("*/result.json")):
        pytest.skip("no local full packet record")
    record = tool.latest(name)
    rows = tool.verify(record, size)
    assert len(rows) == 63
    assert all(np.isfinite(row["over_nic"]) for row in rows)
    for _, result, ratios in tool.verdicts(rows):
        assert result in ("MEETS", "FAILS")
        assert np.asarray(ratios).shape == (2, 3)
