import csv
import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

from rnglab.experiments import adversarial_audit as aa

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def verifier(monkeypatch):
    scripts = ROOT / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    spec = spec_from_file_location("p3u22c_verify", scripts / "p3u22c_verify.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def triangle(lanes):
    m = (1 - np.eye(3, dtype=int)) * lanes
    hops = np.full((3, 3, 1), -1, dtype=int)
    t, u = np.nonzero(m)
    hops[t, u, 0] = t
    return m, hops, np.array([1, 2, 0])


def test_full_range_tightness_and_corrupt_counts(verifier):
    m, hops, sigma = triangle(1)
    b = np.ones(3, dtype=int)
    counts = np.array([1, 0, 0, 1, 1, 0])
    units = verifier.unit_paths(m, hops, sigma, b, aa.pack(counts, "u1"))
    verifier.lower_at_rack(m, hops, 0, 1, [2] + [0] * 8, 1, 1)
    assert verifier.all_widths(m, units, b, 1) == 0
    with pytest.raises(ValueError, match="source totals"):
        verifier.unit_paths(m, hops, sigma, b, aa.pack(counts * 0, "u1"))
    with pytest.raises(ValueError, match="malformed path counts"):
        verifier.unit_paths(m, hops, sigma, b, aa.pack(counts[:-1], "u1"))
    with pytest.raises(ValueError, match="different capacities"):
        verifier.lower_at_rack(m, hops, 0, 1, [1] + [0] * 8, 1, 1)


def test_equalities_and_alternative_group_sizes(verifier):
    m, hops, sigma = triangle(2)
    with pytest.raises(ValueError, match="not witnessed"):
        verifier.lower_at_rack(m, hops, 0, 1, [0, 2] + [0] * 7, 3, 4)
    b = np.full(3, 2)
    counts = np.array([2, 0, 0, 2, 2, 0])
    units = verifier.unit_paths(m, hops, sigma, b, aa.pack(counts, "u1"))
    with pytest.raises(ValueError, match="not attained"):
        verifier.all_widths(m, units, b, 1)


def test_shared_link_overload(verifier):
    m, hops, sigma = triangle(1)
    b = np.ones(3, dtype=int)
    # Route every direction via its intermediate. Each reverse arc is used twice.
    counts = np.array([0, 1, 1, 0, 0, 1])
    units = verifier.unit_paths(m, hops, sigma, b, aa.pack(counts, "u1"))
    with pytest.raises(ValueError, match="link over capacity"):
        verifier.all_widths(m, units, b, 1)


def test_archived_widths_and_proofs():
    run = "20261220T031646Z-d0bdf1c"
    record = json.loads((ROOT / "results/p3u22c-equal-slots" / run / "result.json").read_bytes())
    assert record["run"] == run and record["git"]["dirty"] is False
    assert record["git"]["commit"].startswith("d0bdf1c")
    with (ROOT / "phase3/notes/u22c-widths.tsv").open() as stream:
        table = list(csv.DictReader(stream, delimiter="\t"))
    rows = record["result"]["records"]
    assert len(rows) == len(table) == 135
    assert sum(int(r["widths_checked"]) for r in table) == 1743
    assert sum(r["initial_missing"] > 0 for r in rows) == 13
    assert max(r["steps"] for r in rows) == 47
    for entry, row in zip(table, rows, strict=True):
        assert entry["traffic_sha"] == row["traffic_sha"]
        assert int(entry["source"]) == row["source"]
        assert row["verdict"] == "exact" and row["witnesses"] > 0 and row["missing"] == 0
        start, stop = {20480: (64, 72), 81920: (128, 144)}[row["gpus"]]
        assert row["width"] == int(entry["width_min_tested"]) == start
        assert row["demand"] == int(entry["width_for_one"]) == stop
        assert 1 <= int(entry["max_point_slots"]) <= 7
