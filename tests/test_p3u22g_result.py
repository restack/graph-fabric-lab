import json
import sys
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import pytest

from rnglab.experiments import sparse_pointing as study

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22e_verify as verify
from gate_units import p3u22e, p3u22g


@pytest.fixture(scope="module")
def record():
    return json.loads(max((ROOT / "results" / p3u22g.NAME).glob("*/result.json")).read_bytes())


def test_all_rounds_on_fixed_neighbors(record):
    rows = p3u22g.validate(record)
    assert [r["seed"] for r in rows] == [1, 2, 3]
    assert verify.report(record) == verify.TABLE.with_name("u22g-rows.tsv").read_text()
    for row in rows:
        assert row["necessary"][0] <= row["achieved"][0] < row["cap_changed"][0]
        assert row["necessary"][1] >= 89
        assert Fraction(row["rounds"][row["selected"] - 1]["peak"]) <= 1


@pytest.mark.parametrize("field", ["first_hops_sha256", "cap_changed", "necessary", "original_price_bound",
                                    "achieved", "selected"])
def test_both_checks_reject_different_controls(record, field):
    row = deepcopy(record["result"]["records"][0])
    cfg = record["config"]
    item = study.sample(cfg)[0]
    if field == "first_hops_sha256":
        row[field] = "0" * 64
    elif field == "selected":
        row[field] = None
    else:
        row[field][0] += 1
    with pytest.raises(ValueError):
        verify.verify(item, row, cfg)
    with pytest.raises(ValueError):
        p3u22e.check_row(row, item, cfg, record["elapsed_s"])
