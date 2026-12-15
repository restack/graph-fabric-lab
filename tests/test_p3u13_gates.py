"""Pin the clean run and reject changes to the plan, packet observations or cycle witnesses."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u13", ROOT / "scripts/gate_units/p3u13.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


@pytest.fixture
def record():
    return json.loads((ROOT / "results" / gate.NAME / "20261215T173729Z-65f9ec3/result.json").read_text())


EXPECTED_COUNTS = {"rng": [(215, 7), (48, 0), (4, 0)], "fat_tree": [(0, 0)] * 3}


def test_recorded_observations(record):
    later = json.loads((ROOT / "results" / gate.LATER / "20261215T174036Z-e073bfe/result.json").read_text())
    outcomes = []
    gate.check(lambda unit, label, ok, *rest: outcomes.append((label, ok)), lambda name: record if name == gate.NAME else later, [])
    assert len(outcomes) == 6 and all(ok for _, ok in outcomes), outcomes
    assert [(r["stalled"], r["persistent"]["cyclic_channels"])
            for r in later["result"]["records"]] == [(308, 7), (91, 6), (32, 0)]
    for fabric, expected in EXPECTED_COUNTS.items():
        rows = [r for r in record["result"]["records"] if r["fabric"] == fabric]
        assert [(r["stalled"], r["persistent"]["cyclic_channels"]) for r in rows] == expected


@pytest.mark.parametrize("rng,tree,expected", [
    ([1, 1, 1], [0, 0, 0], "supported_in_sample"),
    ([1, 1, 0], [0, 0, 0], "mixed"),
    ([0, 0, 0], [0, 0, 0], "unsupported_in_sample"),
    ([1, 1, 1], [0, 1, 0], "control_cycle"),
])
def test_static_rule(rng, tree, expected):
    assert gate.judge({"rng": rng, "fat_tree": tree}) == expected


@pytest.mark.parametrize("what", ["dirty", "wrong_design", "one_seed", "duplicate"])
def test_reject_incomplete_or_unregistered_run(record, what):
    if what == "dirty":
        record["git"]["dirty"] = True
    elif what == "wrong_design":
        record["config"]["design"]["p"] = 3
    elif what == "one_seed":
        record["config"]["seeds"] = [1]
        record["seeds"] = [1]
        record["result"]["records"] = record["result"]["records"][:2]
    elif what == "duplicate":
        record["result"]["records"][-1] = record["result"]["records"][0]
    outcomes = []
    gate.check(lambda unit, label, ok, *rest: outcomes.append(ok), lambda name: record, [])
    assert outcomes == [False]


@pytest.mark.parametrize("path", [("stalled",), ("mean_rate",), ("forwarding", "illegal"),
                                  ("observation", "low_bytes"), ("sim", "events")])
def test_reject_replay_mismatch(record, path):
    r = record["result"]["records"][0]
    raw = json.loads((ROOT / "results" / gate.audit.BASELINE).read_text())
    old, = [x for x in raw["result"]["records"] if x["mode"] == "roce-pfc"
            and (x["seed"], x["fabric"]) == (r["seed"], r["fabric"])]
    item = r if len(path) == 1 else r[path[0]]
    item[path[-1]] += 1
    assert not gate.matches(r, old)
