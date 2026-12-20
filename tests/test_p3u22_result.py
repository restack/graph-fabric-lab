"""Pin the U22 study separately from later re-runs checked by the newest-result gate."""

import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import first_hop as exp

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261220T021831Z-f6d730f"
CFG = yaml.safe_load((ROOT / "experiments/p3u22-first-hop.yaml").read_bytes())


@pytest.fixture(scope="module")
def rows():
    record = json.loads((ROOT / "results/p3u22-first-hop" / RUN / "result.json").read_bytes())
    assert record["git"]["dirty"] is False and record["git"]["commit"].startswith("f6d730f")
    assert record["run"] == RUN and record["config"] == CFG
    return record["result"]["records"]


def test_all_h_demands_including_six_packet_controls(rows):
    assert Counter(r["gpus"] for r in rows) == {20480: 69, 81920: 66}
    assert len({(r["fabric_sha256"], r["traffic_sha"]) for r in rows}) == 135
    primary = {(r["gpus"], r["seed"]): (r["fabric_sha256"], r["traffic_sha"]) for r in rows if r["primary"]}
    assert len(primary) == 6 and primary == exp.packet_inputs(CFG)
    assert sum(r["kind"] == "reassigned" for r in rows) == 18


@pytest.mark.parametrize("size,expected", [
    (20480, [1.103024, 1.088011, 1.101844]), (81920, [1.085517, 1.087783, 1.087818]),
])
def test_primary_bounds(rows, size, expected):
    primary = sorted((r for r in rows if r["gpus"] == size and r["primary"]), key=lambda r: r["seed"])
    for r, value in zip(primary, expected, strict=True):
        assert r["lp_r"] == pytest.approx(value, abs=5e-7)
        assert 1.08 < Fraction(r["lower"]) <= Fraction(r["upper"]) < 1.11
        assert Fraction(r["full_upper"]) < 0.975


def test_every_first_hop_interval_is_above_one_and_full_witnesses_fit(rows):
    assert all(r["status"] == "Optimal" and r["verdict"] == "overload" for r in rows)
    for row in rows:
        low, high = Fraction(row["lower"]), Fraction(row["upper"])
        assert Fraction(row["full_upper"]) < 1 < low <= row["lp_r"] <= high
        assert high - low < Fraction(11, 100_000)
    assert min(Fraction(r["lower"]) for r in rows) == Fraction(996355815065159, 991671624577216)
    assert max(Fraction(r["upper"]) for r in rows) == Fraction(594973605, 536870912)
