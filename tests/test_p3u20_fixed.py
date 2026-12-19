"""P3-U20 G. Exercise the fixed protocol on tiny physical fabrics."""

import copy
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import fixed_confirmation as fixed
from rnglab.experiments import physical_crossover as pc

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg():
    return yaml.safe_load((ROOT / "experiments/p3u20-fixed-confirmation.yaml").read_text())


@pytest.fixture
def tiny(cfg):
    cfg.update(historical_seeds=[1], holdout_seeds=[2, 3], seeds=[1, 2, 3], workers=1)
    cfg["plant"]["rooms"] = 2
    cfg["stress"]["rounds"] = 2
    cfg["cases"] = [dict(gpus=128, ports=16, u8_tors=14, n=16, d=12, stages=["historical", "holdout"])]
    return cfg


def test_settings_repeat_the_original_and_adaptive_protocols(cfg):
    def plan(name):
        return yaml.safe_load((ROOT / f"experiments/p3u20-{name}.yaml").read_text())

    d = plan("expanded-sample")
    assert cfg["historical_seeds"] == d["seeds"]
    assert cfg["holdout_seeds"] == list(range(19, 25))
    assert all(cfg[k] == d[k] for k in ("plant", "draws", "spraypoint", "pass_tolerance"))
    assert cfg["stress"] == plan("shared-links")["stress"]
    assert cfg["strict_witness"] is True and cfg["lp"] == plan("reassigned-tight")["lp"]
    batches = [(c.n, c.d, stage, len(cfg[stage + "_seeds"])) for _, c, stage in fixed.design(cfg)]
    assert batches == [(160, 48, "holdout", 6), (301, 92, "historical", 18), (301, 92, "holdout", 6)]


@pytest.mark.parametrize("bad", ["overlap", "missing", "empty", "size", "stages", "draws"])
def test_invalid_setup_stops_before_opening_pool(cfg, bad):
    if bad == "overlap":
        cfg["historical_seeds"][-1] = cfg["seeds"][17] = 19
    elif bad == "missing":
        cfg["seeds"].pop()
    elif bad == "empty":
        cfg["holdout_seeds"] = []
        cfg["seeds"] = cfg["historical_seeds"]
    elif bad == "size":
        cfg["cases"][1]["d"] = 96
    elif bad == "stages":
        cfg["cases"][0]["stages"] = ["historical"]
    else:
        cfg["draws"]["counting"].pop()
    with pytest.raises(ValueError):
        fixed.design(cfg)


def test_all_draws_and_no_cross_seed_reuse(tiny):
    result = fixed.run(tiny, logging.getLogger("G"))
    historical, holdout = result["batches"]
    assert len(historical["blocks"]) == 1
    assert holdout["summary"]["strict_flows"] == 12
    for seed, block in enumerate(holdout["blocks"], 2):
        assert seed == block["plant"]["seed"]
        assert len(block["stress"]["costs"]) == 15
        keys = [(r["kind"], r["index"]) for r in block["records"]]
        assert keys == [("counting", 0), ("counting", 1), ("counting", 2),
                        ("search", 0), ("search", 1), ("reassigned", 0)]
        graph = pc.plant(pc.candidate(holdout["case"], 16), seed, tiny["plant"])
        tr = pc.full_permutation(graph, block["stress"]["sigma"])
        assert block["records"][-1]["traffic_sha"] == pc.aa.traffic_sha(tr, graph.capacity)
        assert {r["fabric_sha256"] for r in block["records"]} == {block["plant"]["sha256"]}


def test_stop_after_a_single_timed_out_wave(tiny, monkeypatch):
    calls = []

    def timeout(cand, cfg, seed, kind, index, *, sigma):
        calls.append((seed, kind, index))
        raise TimeoutError

    monkeypatch.setattr(pc, "solve", timeout)
    with ThreadPoolExecutor(1) as pool, pytest.raises(TimeoutError):
        fixed.evaluate(pool, tiny, *fixed.design(tiny)[1], logging.getLogger("G"))
    assert calls == [(2, "counting", 0)]


def test_duplicate_demand_counts_as_one_distinct_input():
    row = dict(verdict="pass", fabric_sha256="g", traffic_sha="t", upper={"num": 1, "den": 1},
               r_feasible=.9, r_split=.9, ecmp_r=2)
    block = {"records": [row, copy.deepcopy(row)]}
    result = fixed.summarize([block])
    assert result["counts"] == {"pass": 2} and result["distinct_inputs"] == 1

@pytest.fixture(scope="module")
def gate():
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("p3u20g", ROOT / "scripts/gate_units/p3u20.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def sample():
    class Capture:
        def __init__(self):
            self.lines = []

        def info(self, template, *args):
            self.lines.append(template % args)

    cfg = yaml.safe_load((ROOT / "experiments/p3u20-fixed-confirmation.yaml").read_text())
    cfg.update(historical_seeds=[1], holdout_seeds=[2, 3, 4], seeds=[1, 2, 3, 4], workers=2)
    cfg["plant"]["rooms"] = 2
    cfg["stress"]["rounds"] = 2
    cfg["cases"] = [dict(gpus=128, ports=16, u8_tors=14, n=16, d=12, stages=["historical", "holdout"])]
    capture = Capture()
    return fixed.run(cfg, capture), cfg, capture.lines


def test_complete_small_run_passes_without_resolving(gate, sample, monkeypatch):
    result, config, lines = sample
    monkeypatch.setattr(gate, "provenance", lambda *_: (config, lines))
    count, notes = gate.verify_fixed({"result": result})
    assert count == 24 and len(notes) == 2
    assert "historical" in notes[0] and "holdout" in notes[1]


@pytest.mark.parametrize("field", ["stage", "seed", "fresh", "cost", "load", "draw", "missing",
                                    "proof", "assignment", "proposal", "summary", "strict", "log"])
def test_bad_evidence_withholds_all_g_findings(gate, sample, monkeypatch, field):
    result, config, lines = copy.deepcopy(sample)
    batch = result["batches"][-1]
    block = batch["blocks"][0]
    row = block["records"][-1]
    if field == "stage":
        batch["stage"] = "historical"
    elif field == "seed":
        block["plant"]["seed"] = 1
    elif field == "fresh":
        batch["blocks"][-1] = result["batches"][0]["blocks"][0]
    elif field == "cost":
        batch["cost"]["switches"] -= 8
    elif field == "load":
        row["r_split"] = 0
    elif field == "draw":
        row["kind"] = "counting"
    elif field == "missing":
        block["records"].pop()
    elif field == "proof":
        row["upper"]["num"] += 1
    elif field == "assignment":
        block["stress"]["sigma"][0] = 0
    elif field == "proposal":
        costs = block["stress"]["costs"]
        costs[-1 if costs.index(min(costs)) == 0 else 0] += 1
    elif field == "summary":
        batch["summary"]["distinct_inputs"] -= 1
    elif field == "strict":
        batch["summary"]["strict_flows"] -= 1
    else:
        lines.pop()
    monkeypatch.setattr(gate, "provenance", lambda *_: (config, lines))
    with pytest.raises(ValueError):
        gate.validate({"result": result}, gate.FIXED)
