import csv
import sys
from fractions import Fraction
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22_rounding as rounding


def test_combine_whole_rows():
    spray = ("spray", 1, 0)
    point = ("point", 1, 2)
    a = {spray: {1: 2, 2: 3}, point: {1: 4}}
    b = {spray: {2: 1}, point: {1: 2, 3: 1}}
    assert rounding.combine(a, b) == {spray: a[spray], point: b[point]}
    assert rounding.combine(b, a) == {spray: b[spray], point: a[point]}
    with pytest.raises(ValueError, match="row sets"):
        rounding.combine(a, {point: b[point]})
    bad = {("unknown", 1, 0): {1: 2}}
    with pytest.raises(ValueError, match="unknown"):
        rounding.combine(bad, bad)


def test_all_mixed_tables_and_controls():
    with rounding.TABLE.open() as stream:
        records = list(csv.DictReader(stream, delimiter="\t"))
    rows = {(r["unit"], r["gpus"], r["seed"], r["spray"], r["point"]): r for r in records}
    assert len(records) == len(rows) == 36
    for unit in ("u22f", "u22g"):
        with (rounding.NOTES / (unit + "-weights.tsv")).open() as stream:
            baseline = list(csv.DictReader(stream, delimiter="\t"))
        for item in baseline:
            group = unit, item["gpus"], item["seed"]
            method = item["variant"].removeprefix("sparse_")
            assert rows[*group, method, method]["exact_peak"] == item["peak"]
            for first, later in product(("scale", "max"), repeat=2):
                row = rows[*group, first, later]
                peak = Fraction(row["exact_peak"])
                assert (peak <= 1) == (row["fits"] == "1") == (first == "max")
                assert f"{float(peak):.10f}" == row["r"]
