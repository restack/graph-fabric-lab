import csv
import math
import sys
from fractions import Fraction
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from rnglab import topology

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22_members as members


def test_smallest_denominator_of_effective_aggregate_shares():
    widths = {0: 4, 1: 3, 2: 1}
    for x, y, z in product(range(6), repeat=3):
        if x + y + z == 0:
            continue
        weights = {0: x, 1: y, 2: z}
        group = [4 * x, 3 * y, z]
        denominators = [Fraction(mass, sum(group)).denominator for mass in group]
        assert members.equal_slots(weights, widths) == math.lcm(*denominators)


@pytest.mark.parametrize("weights", [{}, {0: 0}, {0: -1, 1: 2}])
def test_invalid_weights(weights):
    with pytest.raises(ValueError):
        members.equal_slots(weights, {0: 3, 1: 5})


def test_distinct_neighbors_slots_and_lanes():
    graph = topology.from_edges(3, [(0, 1)] * 2 + [(1, 2), (2, 0)], capacity=np.ones(3))
    table = {("spray", 1, 0): {1: 128, 2: 1}, ("spray", 2, 1): {0: 1}, ("spray", 0, 2): {0: 3},
             ("point", 2, 0): {1: 3, 2: 2}}
    result = members.measure(graph, table)
    assert result == {"groups": 4, "neighbors": 6, "lanes": 9, "switch_max_groups": 2,
                      "switch_max_neighbors": 4, "switch_max_lanes": 6,
                      "max_spray_slots": 257, "spray_gt128": 1, "max_point_slots": 4, "point_gt128": 0}
    del table["spray", 1, 0]
    with pytest.raises(ValueError, match="spray row"):
        members.measure(graph, table)


def test_pinned_inputs_and_exact_slot_widths():
    with members.OUT.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == 42
    for unit in ("u22d", "u22f", "u22g"):
        files = [r for r in rows if r["unit"] == unit]
        with (members.NOTES / f"{unit}-entropy.tsv").open() as stream:
            assert sorted(r["weight_sha256"] for r in files) == sorted(
                r["weight_sha256"] for r in csv.DictReader(stream, delimiter="\t"))
        for row in files:
            assert int(row["groups"]) == int(row["point"]) + int(row["spray"])
            assert int(row["lanes"]) >= int(row["neighbors"]) >= int(row["groups"])
            if row["variant"].startswith("slots_"):
                k = 72 if row["variant"] == "slots_full" else 64
                assert int(row["max_spray_slots"]) == (2 if row["gpus"] == "81920" else 1) * k


def test_paired_reductions_keep_two_references_separate():
    lines = set(members.reductions(members.OUT.read_text()))
    assert "u22g 81920 sparse_max neighbors 32.24% 2.18% 5.29% 1.10%" in lines
    assert "u22g 81920 sparse_max u21 41.43% 13.40% 14.68% 9.76%" in lines
    assert "u22f 81920 sparse_max u21 52.86% 6.00% 10.27% 9.88%" in lines
