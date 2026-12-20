import sys
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import sparse_tables, topology
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import slot_packets as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22d_entropy as entropy
import p3u22f_verify as proof
from gate_units import p3u22g_packets as gate

CFG = yaml.safe_load((ROOT / "experiments" / (gate.NAME + ".yaml")).read_bytes())


@pytest.fixture(scope="module")
def trials():
    return sp.trials(CFG)


def test_grid_and_control(trials):
    assert [(t.size, t.seed, t.variant) for t in trials] == [
        (81920, 1, "repeat"), (81920, 1, "sparse_max"), (81920, 2, "sparse_max"), (81920, 3, "sparse_max")]
    assert trials[0].first_hops is None
    for trial in trials[1:]:
        assert trial.first_hops.sum() == 128 * 291
        assert bi.digest(trial.first_hops.tolist()) == trial.proof["first_hops_sha256"]
        assert trial.proof["traffic_sha"] == trial.reference["inputs"]["h_traffic_sha"]
        assert trial.proof["fabric_sha256"] == trial.reference["inputs"]["plant_sha256"]
    assert [(t.seed, t.variant) for t in entropy.cases(CFG)] == [(s, "sparse_max") for s in (1, 2, 3)]


@pytest.mark.parametrize("mutation", ["scale", "source", "extra"])
def test_mismatched_controls(mutation):
    cfg = deepcopy(CFG)
    if mutation == "scale":
        cfg["cases"][0].update(gpus=20480, tors=147)
    if mutation == "source":
        cfg["sources"]["sparse"]["sha256"] = "0" * 64
    if mutation == "extra":
        cfg["cases"].append(cfg["cases"][0])
    with pytest.raises(ValueError):
        sp.trials(cfg)


def test_missing_evidence():
    rows, notes = [], []
    gate.check(lambda *r: rows.append(r), lambda _: None, notes)
    assert len(rows) == 1 and rows[0][:3] == ("P3-U22g", "joint packet comparisons", False)
    assert not notes


def test_missing_row_would_enable_all_neighbors():
    g = topology.from_edges(3, [(0, 1), (1, 2), (2, 0)], capacity=np.ones(3))
    sigma = np.array([1, 2, 0])
    mask = np.array([True, False, True, True, True, True])
    sparse_tables.check_support(g, sigma, {("spray", 1, 0): {1: 1}}, mask)
    for table in ({}, {("spray", 1, 0): {}}, {("spray", 1, 0): {2: 1}}):
        with pytest.raises(ValueError, match="support"):
            sparse_tables.check_support(g, sigma, table, mask)


def test_require_support(tmp_path, trials):
    with pytest.raises(ValueError, match="mask"):
        sp.prepare(replace(trials[1], first_hops=None), tmp_path)


@pytest.mark.parametrize("variant", ["sparse_scale", "sparse_max"])
def test_independent_joint_table(tmp_path, trials, variant):
    t = replace(trials[1], variant=variant)
    row = proof.verify(t, tmp_path)
    assert row[:3] == [81920, 1, variant]
    assert row[5] == t.proof["achieved"][0] < row[-3] == t.proof["cap_changed"][0]
    assert row[7] <= 128 and row[8] == 0
    assert (Fraction(row[11]) <= 1) == bool(row[13])
    assert row[-1] >= row[-2] > 0
