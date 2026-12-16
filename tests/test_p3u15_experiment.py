"""P3-U15 experiment kind: matched settings, leakage guards, checkpoints and the packet path."""

import copy
import importlib.util
import json
import logging
import time
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import htsim_export as hx
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import placement_transfer as pt

REPO = Path(__file__).resolve().parents[1]
needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
SMALL = {"design": {"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "p": 8, "h": 4}, "lp": {},
         "sim": {"end_us": 100000},
         "workloads": {"ring": {"kind": "ring", "size": 1.0e6},
                       "all_to_all": {"kind": "all_to_all", "servers_per_group": 4, "size": 1.0e6}},
         "modes": {"oblivious": {"lb": "oblivious", "paths": 32768},
                   "oracle": {"lb": "oblivious", "paths": 32768, "weights": "oracle", "fabrics": ["rng"]},
                   "agnostic": {"lb": "oblivious", "paths": 32768, "weights": "agnostic", "fabrics": ["rng"]},
                   "transfer": {"lb": "oblivious", "paths": 32768, "weights": "transfer", "fabrics": ["rng"]}},
         "transfer": {"theta": 1e-5, "side_theta": 0.0}}


def registered(name):
    config = yaml.safe_load((REPO / "experiments" / f"{name}.yaml").read_text())
    return config, json.loads((REPO / config["archive"]).read_text())["config"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("p3u15"))
    view = pt.static_view(SMALL)
    hw._agnostic(view, 1, d)
    out = {}
    for w in SMALL["workloads"]:
        static = hw._static(view, "rng", w, 1, d)
        build = pt._build(SMALL, w, 1, 2, d)
        out[w] = static, build, pt._evaluate(SMALL, w, 1, build, static, d)
    return d, out


@pytest.mark.parametrize("name", ["p3u15-fluid", "p3u15-placement-transfer"])
def test_registered_configs_match_p3u5_and_pair_distinct_seeds(name):
    config, archived = registered(name)
    pt.validate(config, archived)
    assert config["source_seeds"] == [2, 3, 1] and config["seeds"] == [1, 2, 3]
    assert {k: config["workloads"][k] for k in ("ring", "all_to_all")} == \
        {k: archived["workloads"][k] for k in ("ring", "all_to_all")}


@pytest.mark.parametrize("change", [
    lambda c: c.update(source_seeds=[1, 3, 2]),                       # seed 1 would train on its target
    lambda c: c.update(source_seeds=[2, 3]),
    lambda c: c["design"].update(h=2),                                # another physical routing
    lambda c: c["lp"].update(tolerance=1e-7),
    lambda c: c["sim"].update(end_us=1000),
    lambda c: c["workloads"]["ring"].update(size=50.0e6),
    lambda c: c["modes"]["oracle"].update(paths=256),
    lambda c: c["modes"]["transfer"].update(paths=256),
    lambda c: c["transfer"].update(theta=0.0),
    lambda c: c["controls"].update(replay=[["ring", "transfer", 1]]),
    lambda c: c.update(stage="all"),
])
def test_validate_rejects_any_unmatched_setting(change):
    config, archived = registered("p3u15-placement-transfer")
    config = copy.deepcopy(config)
    change(config)
    with pytest.raises(ValueError):
        pt.validate(config, archived)


def test_build_never_draws_the_target_placement(tmp_path, monkeypatch):
    real = hw._workload

    def guarded(att, n, spec, conns, seed):
        if seed == 1:  # graph seed 1's target placement
            raise AssertionError("the build drew the target job")
        return real(att, n, spec, conns, seed)

    monkeypatch.setattr(hw, "_workload", guarded)
    build = pt._build(SMALL, "ring", 1, 2, str(tmp_path))
    assert build["source_seed"] == 2 and not build["from_checkpoint"]
    with pytest.raises(ValueError, match="source placement equals"):
        pt._build(SMALL, "ring", 1, 1, str(tmp_path))


def test_build_weights_do_not_depend_on_anything_but_the_source(tmp_path):
    a = pt._build(SMALL, "ring", 1, 2, str(tmp_path / "a"))
    b = pt._build(SMALL, "ring", 1, 2, str(tmp_path / "b"))
    other = pt._build(SMALL, "ring", 1, 3, str(tmp_path / "a"))
    assert a["weights_sha256"] == b["weights_sha256"] and a["key"] == b["key"]
    assert other["weights_sha256"] != a["weights_sha256"] and other["key"] != a["key"]


def test_evaluate_reports_different_matrices_and_passing_checks(built):
    _, out = built
    for w, (static, build, ev) in out.items():
        m = ev["matrices"]
        assert m["source_sha256"] != m["target_sha256"] and m["l1_over_target"] > 0
        assert ev["transfer_weights_sha256"] != ev["oracle_weights_sha256"]
        assert all(ev["checks"].values())
        f = ev["fluid"]
        assert f["lp"] <= f["oracle"] + 1e-6 and abs(f["self"] - f["oracle"]) <= pt.SELF_TOL
        assert 0 <= ev["coverage"]["full_share"] <= ev["coverage"]["demand_share"] <= 1
        assert build["lp"]["status"] == "Optimal"


def test_evaluate_refuses_transfer_weights_equal_to_the_oracle(built, tmp_path):
    d, out = built
    static, build, _ = out["ring"]
    fake = dict(build, weights_sha256=pt._sha(Path(static["weights"]["oracle"])), key="leak")
    with pytest.raises(ValueError, match="leak"):
        pt._evaluate(SMALL, "ring", 1, fake, static, str(tmp_path))


def test_a_tampered_weights_file_is_rebuilt(tmp_path):
    first = pt._build(SMALL, "ring", 1, 2, str(tmp_path))
    path = Path(first["weights"])
    path.write_text(path.read_text().replace("spray", "spray ", 1))
    again = pt._build(SMALL, "ring", 1, 2, str(tmp_path))
    assert not again["from_checkpoint"] and again["weights_sha256"] == first["weights_sha256"]
    assert pt._build(SMALL, "ring", 1, 2, str(tmp_path))["from_checkpoint"]


def test_fluid_words_read_the_bounds():
    ev = {("ring", s): {"fluid": {"oracle": 0.7, "transfer": t, "even": 1.5}} for s, t in ((1, 1.0), (2, 1.05), (3, 1.0))}
    assert pt.fluid_words(ev)["words"]["ring"]["word"] == "TRANSFERS"
    ev = {("ring", s): {"fluid": {"oracle": 0.7, "transfer": 1.6, "even": 1.5}} for s in (1, 2, 3)}
    out = pt.fluid_words(ev)["words"]["ring"]
    assert out["word"] == "NO" and out["harmful"]


def test_diff_skips_volatile_fields_and_sees_list_entries():
    rec = {"seed": 1, "variant": "base", "key": "a", "phases": [{"lp_r": 0.7, "lp_s": 3.0}],
           "sim": {"events": 10, "wall_s": 5.0}}
    old = {"seed": 1, "key": "b", "phases": [{"lp_r": 0.7, "lp_s": 9.0}], "sim": {"events": 10, "wall_s": 7.0}}
    assert pt.diff(rec, old) == []
    changed = copy.deepcopy(old)
    changed["phases"][0]["lp_r"] = 0.71
    changed["sim"]["events"] = 11
    assert len(pt.diff(rec, changed)) == 2
    assert pt.diff(rec, None)


def test_static_match_compares_every_registered_field(built):
    _, out = built
    static = out["ring"][0]
    archived = [{"fabric": "rng", "workload": "ring", "mode": "oracle", "seed": 1,
                 "phases": [{k: v for k, v in p.items()} for p in static["phases"]]}]
    assert pt._static_match("ring", 1, static, archived)["equal"]
    archived[0]["phases"][0]["split_r"] = dict(archived[0]["phases"][0]["split_r"], agnostic=1.0)
    assert not pt._static_match("ring", 1, static, archived)["equal"]
    assert not pt._static_match("ring", 2, static, archived)["equal"]


def test_transfer_static_adds_only_the_transfer_weights(built):
    _, out = built
    static, build, ev = out["all_to_all"]
    t = pt.transfer_static(static, build, ev)
    assert t["weights"]["transfer"] == build["weights"] and set(static["weights"]) < set(t["weights"])
    assert all(p["split_r"]["transfer"] == ev["fluid"]["transfer"] for p in t["phases"])
    assert "transfer" not in static["phases"][0]["split_r"] and t["static_key"] != static["static_key"]


@needs_binary
def test_a_transfer_run_follows_the_routing_and_carries_its_split(built):
    d, out = built
    static, build, ev = out["ring"]
    log = logging.getLogger("p3u15-test")
    rec = pt._run(pt.job_view(SMALL), {"fabric": "rng", "workload": "ring", "mode": "transfer", "variant": "base",
                                       "seed": 1}, pt.transfer_static(static, build, ev), d, log, time.perf_counter())
    assert rec["weights"] == "transfer" and rec["forwarding"]["illegal"] == 0
    assert rec["completion"]["split_over_nic"] == pytest.approx(max(1.0, ev["fluid"]["transfer"]))
    assert rec["completion"]["unfinished"] == 0
    again = pt._run(pt.job_view(SMALL), {"fabric": "rng", "workload": "ring", "mode": "transfer", "variant": "base",
                                         "seed": 1}, pt.transfer_static(static, build, ev), d, log, time.perf_counter())
    assert again["from_checkpoint"] and pt.diff(again, rec) == []
    assert np.isfinite(rec["completion"]["t_over_nic"])


def test_diagnosis_splits_the_hottest_target_link_by_pair(built, tmp_path):
    spec = importlib.util.spec_from_file_location("p3u15_diagnose", REPO / "scripts" / "p3u15_diagnose.py")
    diagnose = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(diagnose)
    d, out = built
    static, build, ev = out["ring"]
    out_cell = diagnose.cell(SMALL | {"checkpoint": d}, build)
    assert out_cell["peak_target"] == pytest.approx(ev["fluid"]["transfer"], rel=1e-9)
    assert 0 < out_cell["top5_share_of_peak"] <= 1 + 1e-9 and out_cell["pairs_on_peak"] >= 1
    assert set(out_cell["mean_utilization"]) == {"transfer", "even"}
