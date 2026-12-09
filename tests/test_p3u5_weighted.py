import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from rnglab import attachment
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import nonblocking_search as ns

DESIGN = json.dumps({"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "p": 8, "h": 4}, sort_keys=True)
UNEVEN = json.dumps({"gpus": 320, "ports": 32, "placement": "rail", "tors": 24, "p": 4, "h": 4}, sort_keys=True)


def gate_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "gate_units" / "p3u5.py"
    spec = importlib.util.spec_from_file_location("p3u5_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("design", [DESIGN, UNEVEN])
def test_class_permutation_is_p3u1s_switch_matrix_on_distinct_servers(design):
    topo, att, _ = hw._fabric(design, "rng", 2)
    flows = hw.class_permutation(att, topo.n, 2)
    assert np.all(att.server[flows.src] != att.server[flows.dst])
    assert np.array_equal(np.sort(flows.src), np.arange(att.gpus))  # every NIC sends once
    assert np.array_equal(np.sort(flows.dst), np.arange(att.gpus))  # and receives once
    switch_level = attachment.switch_traffic(att, flows)
    p3u1 = ns.switch_permutation(att.switch_capacity(topo.n), (2, 1))
    assert hw._same_matrix(switch_level, p3u1)


def test_the_uneven_design_has_two_load_classes():
    topo, att, _ = hw._fabric(UNEVEN, "rng", 1)
    assert sorted(np.unique(topo.capacity).tolist()) == [13.0, 14.0]


def test_uniform_all_to_all_sends_and_receives_each_switchs_capacity():
    capacity = np.where(np.arange(232) < 152, 18.0, 17.0)  # the main design's NIC counts
    tr = hw.uniform_all_to_all(capacity)
    sent = np.bincount(tr.src, tr.rate * capacity[tr.src])
    received = np.bincount(tr.dst, tr.rate * capacity[tr.src])
    assert np.allclose(sent, capacity)
    assert np.allclose(received, capacity, rtol=1e-3)


def test_oracle_static_writes_weights_that_carry_the_lp(tmp_path):
    config = {"design": json.loads(DESIGN), "lp": {}, "workloads": {"ring": {"kind": "ring", "size": 1.0e6}},
              "modes": {m: {"lb": "oblivious", "weights": m} for m in ("oracle", "agnostic")}}
    hw._agnostic(config, 1, str(tmp_path))
    static = hw._static(config, "rng", "ring", 1, str(tmp_path))
    phase = static["phases"][0]
    assert phase["split_r"]["oracle"] == pytest.approx(phase["lp_r"], rel=1e-6)
    assert phase["lp_r"] < phase["ecmp_r"]
    topo, _, routing = hw._fabric(DESIGN, "rng", 1)
    rows = Path(static["weights"]["oracle"]).read_text().splitlines()
    assert rows[1] == "htsim-weights 1" and rows[2] == f"switches {topo.n}"
    assert hw._static(config, "rng", "ring", 1, str(tmp_path))["from_checkpoint"]


def record(fabric, workload, mode, values):
    return [{"fabric": fabric, "workload": workload, "mode": mode, "seed": s, "completion": {"t_over_nic": v}}
            for s, v in enumerate(values, start=1)]


def runs_with(oracle, reps, tree=(1.02, 1.03, 1.02)):
    out = []
    for w in ("ring", "all_to_all", "permutation"):
        out += record("rng", w, "oracle", oracle[w]) + record("rng", w, "reps", reps[w])
        out += record("rng", w, "agnostic", [2.0] * 3) + record("rng", w, "single-16", [2.0] * 3)
        out += record("fat_tree", w, "oblivious", tree) + record("fat_tree", w, "reps", tree)
    return out


def test_verdict_reads_weights_needed_load_aware_and_neither():
    gate = gate_module()
    good, bad, mid = [1.05] * 3, [1.6] * 3, [1.2] * 3
    w = dict.fromkeys(("ring", "all_to_all", "permutation"))
    assert gate.verdict(runs_with({k: good for k in w}, {k: bad for k in w}))[1].startswith("WEIGHTS NEEDED")
    assert gate.verdict(runs_with({k: good for k in w}, {k: good for k in w}))[1].startswith("LOAD-AWARE ENOUGH")
    assert gate.verdict(runs_with({k: bad for k in w}, {k: bad for k in w}))[1].startswith("NEITHER")
    assert gate.verdict(runs_with({k: good for k in w}, {k: mid for k in w}))[1].startswith("MIXED")


def test_verdict_reads_against_the_tree_when_the_tree_is_transport_limited():
    gate = gate_module()
    w = dict.fromkeys(("ring", "all_to_all", "permutation"))
    cells, word = gate.verdict(runs_with({k: [1.3] * 3 for k in w}, {k: [1.8] * 3 for k in w}, tree=(1.2, 1.2, 1.2)))
    assert word.startswith("WEIGHTS NEEDED")  # 1.3 / 1.2 <= 1.15 and 1.8 / 1.2 >= 1.30
    assert cells["ring"]["read"].startswith("T_RNG / T_tree")


def test_verdict_marks_a_seed_range_across_a_threshold():
    gate = gate_module()
    w = dict.fromkeys(("ring", "all_to_all", "permutation"))
    cells, _ = gate.verdict(runs_with({k: [1.10, 1.12, 1.20] for k in w}, {k: [1.6] * 3 for k in w}))
    assert cells["ring"]["W"] == "True (within noise)"


@pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
def test_a_weighted_run_records_the_split_and_lp_references(tmp_path):
    config = {"design": json.loads(DESIGN), "lp": {}, "sim": {"end_us": 20000},
              "workloads": {"permutation": {"kind": "permutation", "end_us": 600, "window_us": [300, 600]}},
              "modes": {"oracle": {"lb": "oblivious", "paths": 256, "weights": "oracle"}}}
    hw._agnostic(config, 1, str(tmp_path))
    static = hw._static(config, "rng", "permutation", 1, str(tmp_path))
    job = {"fabric": "rng", "workload": "permutation", "mode": "oracle", "variant": "base", "seed": 1}
    r = hw._job(config, job, static, str(tmp_path))
    assert r["forwarding"]["illegal"] == 0 and r["weights"] == "oracle"
    assert r["completion"]["split_over_nic"] == pytest.approx(max(1.0, static["phases"][0]["lp_r"]), rel=1e-5)
    assert r["lp_gap"]["l1"] < 0.1
