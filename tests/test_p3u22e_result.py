import json
import sys
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22e_verify as verify
from gate_units import p3u22e as gate


@pytest.fixture(scope="module")
def record():
    return json.loads(max((ROOT / "results" / gate.NAME).glob("*/result.json")).read_bytes())


def test_replay_all_rounds(record):
    assert len(gate.validate(record)) == 6
    assert verify.report(record) == verify.TABLE.read_text()


@pytest.mark.parametrize("mutation", ["claim", "unselected", "collected", "reranked", "price"])
def test_check_raw_evidence(record, mutation):
    row = deepcopy(record["result"]["records"][0])
    cfg = yaml.safe_load((ROOT / "experiments" / (gate.NAME + ".yaml")).read_text())
    item = study.sample(cfg)[0]
    if mutation == "claim":
        row["necessary"][0] -= 1
    if mutation == "unselected":
        row["rounds"][0]["peak"] = "1"
    if mutation == "collected":
        row["h_changed"][1] -= 1
    if mutation == "reranked":
        row["selected"] = 1
    if mutation == "price":
        row["rounds"][1]["necessary"][1] += 1
    with pytest.raises(ValueError):
        verify.verify(item, row, cfg)
    with pytest.raises(ValueError):
        gate.check_row(row, item, cfg, record["elapsed_s"])


def test_archive_choices(record):
    for row in record["result"]["records"]:
        assert all(Fraction(r["peak"]) <= 1 for r in row["rounds"])
        assert row["selected"] == 3
        assert row["necessary"][0] <= row["achieved"][0] < row["h_changed"][0]
