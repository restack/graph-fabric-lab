"""Small exact references for the U22 post hoc finite-divider diagnostic."""

import csv
import sys
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22_modulo as mod


def test_interval_counts_match_literal_weight_replication():
    for weights in product(range(4), repeat=4):
        if not any(weights):
            continue
        copies = [i for i, count in enumerate(weights) for _ in range(count)]
        hits = Counter(copies[x % len(copies)] for x in range(16))
        assert mod.outcomes(weights, 16) == [hits[i] for i in range(4)]


@pytest.mark.parametrize("weights", [[], [0], [-1, 2], [9, 7], [16, 1]])
def test_invalid_table(weights):
    with pytest.raises(ValueError, match="invalid cumulative table"):
        mod.outcomes(weights, 16)


@pytest.mark.parametrize("words", [8, 16, 32, 256])
def test_source_revisit_with_partial_and_complete_periods(words):
    back = {1: words // 2, 2: words - 1}
    for m in (1, 2, 3, 4, 5):
        for weights in product(range(3), repeat=4):
            if not 0 < sum(weights) < words:
                continue
            first = list(zip([1, 2, 3, 1], weights, strict=True))
            copies = [v for v, n in first for _ in range(n)]
            expected = [0] * m
            for x in range(words):
                expected[x % m] += back.get(copies[x % len(copies)], 0)
            assert mod.revisit_counts(first, back, m, words) == expected


def tiny():
    # Host traffic at 0 uses lanes 0/1 to 1 and 2/3/4 to 2. A packet at 1
    # can visit 0 again, in which case it now selects from 2/3/4 only.
    net = SimpleNamespace(
        destination={0: 2}, demand=[2], paths={(1, 2): [0, 3], (0, 2): [2], (3, 2): [2]}
    )
    outgoing = {0: [0, 1, 2, 3, 4]}
    toward = {(0, 2): [2, 3, 4], (1, 0): [5], (1, 3): [6], (3, 2): [7]}
    heads = [1, 1, 2, 2, 2, 0, 3, 2]
    return net, outgoing, toward, heads


@pytest.mark.parametrize("first_weight", [1, 2])
def test_two_forwarding_rules_by_exhausting_every_three_word_packet(first_weight):
    weights = {("spray", 2, 0): {1: first_weight, 2: 1}, ("point", 2, 1): {0: 2, 3: 1}}
    original, shared, largest, revisits = mod.replay(*tiny(), weights, words=8)
    choices = [0] * first_weight + [1] * first_weight + [2, 3, 4]
    assert (largest, revisits) == (len(choices), 1)
    assert original != shared
    for same, result in [(False, original), (True, shared)]:
        hits = [0] * 8
        for x, y, z in product(range(8), repeat=3):
            lane = choices[x % len(choices)]
            hits[lane] += 2
            if lane < 2:
                if y % 3 < 2:
                    hits[5] += 2
                    hits[2 + (x if same else z) % 3] += 2
                else:
                    hits[6] += 2
                    hits[7] += 2
        assert hits == result


def test_reject_unsupported_revisit_rules():
    with pytest.raises(ValueError, match="directly"):
        mod.replay(*tiny(), {("point", 2, 0): {2: 2}}, words=8)
    with pytest.raises(ValueError, match="permutation"):
        net, *graph = tiny()
        net.destination = {0: 0}
        mod.replay(net, *graph, {})


def test_reject_a_route_without_host_spray(monkeypatch, tmp_path):
    scene = SimpleNamespace(route=SimpleNamespace(first_hop="shortest"))
    monkeypatch.setattr(mod.sp, "prepare", lambda *_: (scene, {}))
    with pytest.raises(ValueError, match="Spraypoint"):
        mod.measure(None, tmp_path, {})


def test_archived_peaks_and_exact_decisions():
    with mod.OUT.open() as stream:
        records = list(csv.DictReader(stream, delimiter="\t"))
    keys = ("unit", "gpus", "seed", "variant")
    assert len(records) == len({tuple(r[k] for k in keys) for r in records}) == 36
    expected = {}
    for unit in ("u22d", "u22f", "u22g"):
        with (mod.NOTES / f"{unit}-times.tsv").open() as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                if row["variant"] != "u21":
                    expected[unit, row["gpus"], row["seed"], row["variant"]] = row
    for row in records:
        ref = expected.pop(tuple(row[k] for k in keys))
        assert row["weight_sha256"] == ref["weight_sha256"]
        assert row["file_r"] == ref["fluid_r"]
        peak = Fraction(row["word_peak"])
        assert peak == Fraction(row["switch_peak"])
        assert f"{float(peak):.9f}" == row["word_r"] == row["switch_r"]
        assert row["peak_lane"] == row["switch_peak_lane"]
        assert row["lanes_over_one"] == row["switch_over_one"]
        assert (peak <= 1) == (row["variant"] in {"sparse_max", "neighbors"})
        assert (peak > 1) == (int(row["lanes_over_one"]) > 0)
        assert str(int(peak <= 1)) == row["fits"] == row["switch_fits"]
        if row["variant"] == "slots_full":
            assert row["file_r"] == "1.000000000"
            assert 0 < peak - 1 < Fraction(5, 10**6)
        if row["variant"] == "sparse_max":
            assert Fraction(row["file_r"]) < peak < 1
        assert (Fraction(row["max_lane_change"]) > 0) == (int(row["changed_lanes"]) > 0)
    assert not expected


def test_reported_three_seed_means_and_extrema():
    groups = {}
    with mod.OUT.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["unit"], row["variant"], int(row["gpus"])
            groups.setdefault(key, []).append(row)
    assert len(groups) == 12
    summary = (mod.NOTES / "u22-modulo.md").read_text().splitlines()
    excess = []
    for (unit, variant, size), rows in groups.items():
        label = {
            "first_only": "첫 홉만",
            "slots_full": "최대 72슬롯" if size == 20480 else "최대 144슬롯",
            "slots_narrow": "처음 64개 경로" if size == 20480 else "처음 128개 경로",
            "neighbors": "이웃 최대 128개",
            "sparse_scale": "고정 배율",
            "sparse_max": "두 제약" if unit == "u22g" else "행별 최댓값",
        }[variant]
        assert sorted(r["seed"] for r in rows) == ["1", "2", "3"]
        original = sum(Fraction(r["file_r"]) for r in rows) / 3
        peaks = [Fraction(r["switch_peak"]) for r in rows]
        if variant == "slots_full":
            excess.extend(float(x - 1) * 10**6 for x in peaks)
        end = (
            f"| {float(original):.9f} | {float(sum(peaks) / 3):.9f} "
            f"[{float(min(peaks)):.9f}, {float(max(peaks)):.9f}] |"
        )
        assert summary.count(f"| {size:,} | {unit.capitalize()} {label} {end}") == 1
    assert f"{min(excess):.3f}~{max(excess):.3f} ppm" in summary[2]
