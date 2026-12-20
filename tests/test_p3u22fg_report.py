"""Protect both the seed pairing and the physical meaning of the U22f and U22g tables."""

import csv
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22d_report as report


@pytest.fixture(scope="module")
def data():
    entries = {}
    for unit in ("u22d", "u22f", "u22g"):
        with (report.NOTES / f"{unit}-times.tsv").open() as stream:
            entries[unit] = [
                dict(r, gpus=int(r["gpus"]), seed=int(r["seed"]), T_ps=int(r["T_ps"]))
                for r in csv.DictReader(stream, delimiter="\t")
            ]
    return entries


@pytest.mark.parametrize(
    ("unit", "gate", "designs", "jobs"),
    [
        ("u22f", report.p3u22f, report.SPARSE, 12),
        ("u22g", report.p3u22g_packets, report.JOINT, 3),
    ],
)
def test_sparse_times_from_all_validated_seeds(unit, gate, designs, jobs):
    rows, _, comparisons = report.read_evidence(unit, gate, designs)
    assert report.table(rows) == (report.NOTES / f"{unit}-times.tsv").read_text()
    assert len(comparisons) * 3 == jobs
    trials = [r for r in rows if r["variant"] != "u21"]
    assert len(trials) == jobs
    for result in trials:
        assert (result["fluid_r"] <= 1) == (result["variant"] == "sparse_max")
        (control,) = (
            r
            for r in rows
            if r["variant"] == "u21"
            and (r["gpus"], r["seed"]) == (result["gpus"], result["seed"])
        )
        assert result["point_rows"] < control["point_rows"]
        assert result["H_LP_ps"] == control["T_ps"]
        assert result["p99_ps"] <= result["T_ps"]


def test_actual_secondary_comparisons(data, capsys):
    report.joint_comparisons(data["u22g"], [data["u22d"], data["u22f"]])
    assert capsys.readouterr().out.splitlines() == [
        "81920 joint / neighbors 1.012298 [0.991195, 1.047391]",
        "81920 joint / sparse_max 0.987221 [0.974913, 1.003015]",
    ]


@pytest.mark.parametrize("unit", ["u22d", "u22f", "u22g"])
def test_reject_misaligned_comparison(data, unit):
    rows = deepcopy(data)
    control = next(
        r for r in rows[unit] if r["gpus"] == 81920 and r["variant"] == "u21"
    )
    control["T_ps"] += 1
    with pytest.raises(ValueError, match="unpaired U21"):
        report.joint_comparisons(rows["u22g"], [rows["u22d"], rows["u22f"]])


@pytest.mark.parametrize("duplicate", [True, False])
def test_reject_wrong_variant_inventory(data, duplicate):
    rows = data["u22f"].copy()
    trial = next(r for r in rows if r["gpus"] == 81920 and r["variant"] == "sparse_max")
    if duplicate:
        rows.append(trial)
    else:
        rows.remove(trial)
    with pytest.raises(ValueError, match="one time per seed"):
        report.joint_comparisons(data["u22g"], [data["u22d"], rows])
