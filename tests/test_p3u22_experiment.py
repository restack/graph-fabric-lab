from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import first_hop as exp

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "experiments/p3u22-first-hop.yaml").read_bytes())


@pytest.fixture(scope="module")
def sample():
    return exp.groups(CFG)


def test_unchanged_h_and_packet_cohorts(sample):
    assert len(sample) == 18
    rows = [d.identity for group in sample for d in group]
    assert Counter(r["gpus"] for r in rows) == {20480: 69, 81920: 66}
    assert Counter(r["kind"] for r in rows) == {
        "counting": 54, "search": 36, "reassigned": 18, "u8_counting": 18, "a_plant": 6, "a_template": 3}
    assert len({(r["fabric_sha256"], r["traffic_sha"]) for r in rows}) == 135
    primary = {(r["gpus"], r["seed"]): (r["fabric_sha256"], r["traffic_sha"])
               for r in rows if r["primary"]}
    assert len(primary) == 6 and primary == exp.packet_inputs(CFG)


def test_recover_all_kinds_on_one_plant(sample):
    for draw in sample[0]:
        model, _, tr = exp.reconstruct(draw)
        assert model.graph.n == 147
        assert len(tr.dst) == 147 and np.all(tr.rate == 1)


@pytest.mark.parametrize("key,value", [("even_r", 0.), ("fabric_sha256", ""), ("traffic_sha", "")])
def test_mismatch(sample, key, value):
    d = sample[0][0]
    with pytest.raises(ValueError, match="differs"):
        exp.reconstruct(replace(d, identity={**d.identity, key: value}))


def test_duplicate_control_rejected():
    with pytest.raises(ValueError, match="duplicate U21"):
        exp.packet_inputs({**CFG, "packet_sources": CFG["packet_sources"][:1] * 2})


@pytest.mark.parametrize("key", ["source", "packet_sources"])
def test_pin_archive_bytes(key):
    if key == "source":
        bad = {**CFG[key], "sha256": "0" * 64}
    else:
        bad = [{**CFG[key][0], "sha256": "0" * 64}]
    with pytest.raises(ValueError, match="digest"):
        exp.groups({**CFG, key: bad})


def test_solver_stop_has_no_verdict(sample, monkeypatch):
    def stopped(*args, **kwargs):
        return "Unknown", None, None, None

    monkeypatch.setattr(exp.fh, "optimize", stopped)
    r = exp.solve(sample[0][0], CFG)
    assert r["verdict"] == "unresolved"
    assert all(r[k] is None for k in ["flow", "prices", "upper", "lower", "lp_r"])


def test_timeout_aborts(sample, monkeypatch):
    def stop(*args, **kwargs):
        raise TimeoutError("exhausted")

    monkeypatch.setattr(exp.fh, "optimize", stop)
    with pytest.raises(TimeoutError, match="exhausted"):
        exp.solve(sample[0][0], CFG)
