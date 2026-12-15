"""One full plane of the resized U8 designs, with U5's per-NIC traffic."""

import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import attachment
from rnglab.experiments import htsim_weighted as hw

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json"


@pytest.mark.parametrize("gpus", [20480, 81920])
def test_plane_matches_audited_design_and_full_job(gpus):
    config = yaml.safe_load((ROOT / f"experiments/p3u11-packets-{gpus}.yaml").read_text())
    case, = [c for c in json.loads(AUDIT.read_text())["result"]["cases"] if c["gpus"] == gpus]
    resized, = [d for d in case["designs"] if d["pass"]]
    d = config["design"]
    assert config["seeds"] == [1, 2, 3]
    assert d["ports"] == case["ports"]
    assert {(r["p"], r["h"]) for r in resized["records"]} == {(d["p"], d["h"])}
    topo, rng, _ = hw._fabric(json.dumps(d), "rng", 1)
    tree, clos, _ = hw._fabric(json.dumps(d), "fat_tree", 1)
    assert (8 * topo.n, 8 * tree.n) == (resized["switches"], case["clos"]["wired"])
    assert np.all(topo.link_degree == resized["candidate"]["d"])
    assert max(tree.link_degree + tree.capacity) <= d["ports"]
    assert rng.gpus == clos.gpus == gpus // 8
    assert rng.gpus_per_server == clos.gpus_per_server == 1
    assert np.array_equal(topo.capacity, rng.switch_capacity(topo.n))
    # Full 8-GPU servers, with rail 0 selected after generating the complete job.
    full = attachment.per_rack(np.arange(gpus // 8), 1)
    for kind, original in config["workloads"].items():
        projected = hw._spec(config, kind, 1.0)
        _, all_rails = hw._workload(full, gpus // 8, original, 1, 1)
        keep = all_rails.src % 8 == 0
        for att, n in [(rng, topo.n), (clos, tree.n)]:
            _, plane = hw._workload(att, n, projected, 1, 1)
            assert np.array_equal(plane.src * 8, all_rails.src[keep])
            assert np.array_equal(plane.dst * 8, all_rails.dst[keep])
            assert np.array_equal(plane.size, all_rails.size[keep])
            assert np.array_equal(plane.phase, all_rails.phase[keep])


def test_partial_server_rejected():
    with pytest.raises(ValueError, match="whole servers"):
        hw._fabric(json.dumps({"placement": "per_rail", "gpus": 999}), "rng", 1)


@pytest.fixture(scope="module")
def gate():
    path = ROOT / "scripts" / "gate_units" / "p3u11.py"
    spec = importlib.util.spec_from_file_location("p3u11_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(t_rng, t_clos=1.0, status="Optimal", gpus=20480):
    """A valid p3u11 result.json with T(RNG, mode, workload, seed) = t_rng[mode][workload][seed - 1] seconds."""
    config = yaml.safe_load((ROOT / f"experiments/p3u11-packets-{gpus}.yaml").read_text())
    hosts, switches = gpus // 8, {"rng": config["design"]["tors"], "fat_tree": {20480: 203, 81920: 402}[gpus]}
    runs, statics = [], []
    for fabric in ("rng", "fat_tree"):
        for w in ("ring", "all_to_all"):
            for seed in (1, 2, 3):
                lp = status if fabric == "rng" and w == "ring" else "Optimal"
                phases = [{"lp_status": lp, "lp_r": 0.6 + seed / 100}] * (1 + (w == "all_to_all"))
                statics.append({"fabric": fabric, "workload": w, "seed": seed, "size_scale": 1.0,
                                "static_key": f"{fabric}-{w}", "phases": phases})
                for mode in (["oblivious", "oracle"] if fabric == "rng" else ["oblivious"]):
                    t = t_rng[mode][w][seed - 1] if fabric == "rng" else t_clos
                    runs.append({"fabric": fabric, "workload": w, "mode": mode, "seed": seed, "variant": "base",
                                 "lb": "oblivious", "paths": 32768, "weights": "oracle" if mode == "oracle" else "even",
                                 "connections_per_pair": 1, "connections": hosts * (14 if w == "all_to_all" else 1),
                                 "switches": switches[fabric], "hosts": hosts, "phases": phases,
                                 "completion": {"t_s": t, "t_nic_s": 0.5, "unfinished": 0},
                                 "forwarding": {"untraced": 0, "illegal": 0, "multipath": 0}})
    return {"experiment": config["experiment"], "config": config, "git": {"commit": "0" * 40, "dirty": False},
            "result": {"records": runs, "statics": statics}}


def cells(**values):
    return {m: {w: values.get(f"{m}_{w}", [1.0] * 3) for w in ("ring", "all_to_all")} for m in ("oblivious", "oracle")}


def test_rule_meets_on_both_workloads_and_fails_on_one(gate):
    j = gate.judge(record(cells(oblivious_ring=[1.5, 1.6, 1.4], oracle_ring=[1.10, 1.20, 1.15])), 20480)
    assert j["validity"]["ok"] and j["validity"]["expected"] == 18 and j["validity"]["lps"] == 12
    assert j["modes"] == {"oblivious": "FAILS", "oracle": "MEETS"}
    ring = j["cells"]["oracle", "ring"]
    assert ring["cell"] == "WITHIN" and ring["mean"] == pytest.approx(1.15) and ring["max"] == pytest.approx(1.20)
    assert j["cells"]["oblivious", "all_to_all"]["cell"] == "WITHIN"
    assert gate.judge(record(cells(), gpus=81920), 81920)["validity"]["ok"]


def test_rule_pairs_each_seed_with_its_own_clos_run(gate):
    rec = record(cells(oracle_all_to_all=[2.0, 2.0, 2.0]))
    for r in rec["result"]["records"]:
        if r["fabric"] == "fat_tree" and r["workload"] == "all_to_all":
            r["completion"]["t_s"] = {1: 2.0, 2: 1.0, 3: 4.0}[r["seed"]]
    cell = gate.judge(rec, 20480)["cells"]["oracle", "all_to_all"]
    assert [round(x, 6) for _, x in cell["pairs"]] == [1.0, 2.0, 0.5]
    assert cell["cell"] == "SLOWER"  # mean 7/6 > 1.15


def test_rule_leaves_a_workload_undecided_without_an_optimal_lp(gate):
    j = gate.judge(record(cells(), status="Timeout"), 20480)
    assert j["validity"]["ok"] and j["validity"]["nonoptimal"] == ["ring"]
    assert j["cells"]["oracle", "ring"]["cell"] == "UNDECIDED" and j["cells"]["oracle", "all_to_all"]["cell"] == "WITHIN"
    assert j["modes"] == {"oblivious": "UNDECIDED", "oracle": "UNDECIDED"}
    j = gate.judge(record(cells(oracle_all_to_all=[1.3] * 3), status="Timeout"), 20480)
    assert j["modes"]["oracle"] == "FAILS"  # one workload already misses


def _runs(rec):
    return rec["result"]["records"]


def _statics(rec):
    return rec["result"]["statics"]


def _drop_seed(rec):
    """Seed 3 gone everywhere, the run's own config included: still 12 runs that agree with that config."""
    rec["config"]["seeds"] = [1, 2]
    rec["result"]["records"] = [r for r in _runs(rec) if r["seed"] != 3]
    rec["result"]["statics"] = [s for s in _statics(rec) if s["seed"] != 3]


def _other_design(rec):
    """Seed 2 of the RNG oblivious all-to-all taken from the failed 142-ToR design."""
    run, = [r for r in _runs(rec) if (r["fabric"], r["workload"], r["mode"], r["seed"]) == ("rng", "all_to_all", "oblivious", 2)]
    run["switches"] = 142


def _other_config(rec):
    rec["config"]["design"]["tors"] = 142
    for r in _runs(rec):
        if r["fabric"] == "rng":
            r["switches"] = 142


def _static_missing(rec):
    rec["result"]["statics"] = [s for s in _statics(rec) if (s["fabric"], s["workload"], s["seed"]) != ("fat_tree", "ring", 2)]


def _static_duplicate(rec):
    _statics(rec).append(dict(_statics(rec)[0]))


def _static_key_mixed(rec):
    _statics(rec)[1]["static_key"] = "other-settings"


def _run_not_on_its_lp(rec):
    _runs(rec)[0]["phases"] = [{"lp_status": "Optimal", "lp_r": 0.5}]


BROKEN = {
    "seed missing with its config": _drop_seed,
    "run from another design": _other_design,
    "config of another design": _other_config,
    "mode settings changed": lambda rec: rec["config"]["modes"]["oblivious"].update(paths=256),
    "workload size changed": lambda rec: rec["config"]["workloads"]["ring"].update(size=50.0e6),
    "record of another experiment": lambda rec: rec.update(experiment="p3u11-packets-81920"),
    "run missing": lambda rec: _runs(rec).pop(),
    "run duplicated": lambda rec: _runs(rec).append(dict(_runs(rec)[0])),
    "static LP missing": _static_missing,
    "static LP duplicated": _static_duplicate,
    "static input keys mixed": _static_key_mixed,
    "run not on its static LP": _run_not_on_its_lp,
    "unfinished": lambda rec: _runs(rec)[0]["completion"].update(unfinished=1),
    "untraced": lambda rec: _runs(rec)[0]["forwarding"].update(untraced=3),
    "illegal hop": lambda rec: _runs(rec)[0]["forwarding"].update(illegal=1),
    "dirty tree": lambda rec: rec["git"].update(dirty=True),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_rule_refuses_runs_off_the_registered_plan(gate, name):
    rec = record(cells())
    BROKEN[name](rec)
    j = gate.judge(rec, 20480)
    assert not j["validity"]["ok"]
    assert j["modes"] == {"oblivious": "INVALID", "oracle": "INVALID"}


RUNS = {20480: ROOT / "results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json",
        81920: ROOT / "results/p3u11-packets-81920/20261215T095631Z-62a2b3a/result.json"}
VERDICTS = {20480: {"oblivious": "FAILS", "oracle": "MEETS"}, 81920: {"oblivious": "FAILS", "oracle": "MEETS"}}
# The 81920 run resumed from the checkpoint of 20261215T072341Z-ce21b6b, stopped after an OOM at 6/18.
RESUMED = {81920: ROOT / "results/p3u11-packets-81920/20261215T072341Z-ce21b6b/run.log"}
LOG_LINE = re.compile(r"\] base (\S+) (\S+) (\S+) seed (\d)( \(checkpoint\))?: T/t_nic ([0-9.]+) \(lp ([0-9.]+) "
                      r"ecmp ([0-9.]+) split ([0-9.]+) fluid ([0-9.]+)\), LP link gap ([0-9.]+), slowest ([0-9.]+), "
                      r"illegal (\d+) multipath (\d+), (\d+) conns")


def logged(record: dict) -> list[str]:
    c = record["completion"]
    return [f"{c['t_over_nic']:.3f}", f"{c['lp_over_nic']:.2f}", f"{c['ecmp_over_nic']:.2f}",
            f"{c['split_over_nic']:.2f}", f"{c['fluid_over_nic']:.2f}", f"{record['lp_gap']['l1']:.3f}",
            f"{record['slowest']['sim']:.3f}", str(record["forwarding"]["illegal"]),
            str(record["forwarding"]["multipath"]), str(record["connections"])]


def stored(gpus):
    if not RUNS[gpus].exists():
        pytest.skip(f"{RUNS[gpus].relative_to(ROOT)} not present")
    return json.loads(RUNS[gpus].read_text())


@pytest.mark.parametrize("gpus", sorted(VERDICTS))
def test_stored_run_passes_the_plan_checks_and_keeps_its_verdict(gate, gpus):
    j = gate.judge(stored(gpus), gpus)
    assert j["validity"]["ok"] and j["validity"]["optimal"] == j["validity"]["lps"] == 12
    assert j["modes"] == VERDICTS[gpus]


@pytest.mark.parametrize("gpus", sorted(RUNS))
def test_stored_records_match_their_run_logs(gpus):
    rec = stored(gpus)
    lines = {(m[1], m[2], m[3], int(m[4])): m for m in LOG_LINE.finditer(RUNS[gpus].with_name("run.log").read_text())}
    runs = rec["result"]["records"]
    assert len(lines) == len(runs) == 18
    for r in runs:
        m = lines[r["fabric"], r["workload"], r["mode"], r["seed"]]
        assert [m[i] for i in range(6, 16)] == logged(r) and bool(m[5]) == r["from_checkpoint"]
    if gpus in RESUMED:  # what the resumed run read back is what the stopped run logged
        first = {(m[1], m[2], m[3], int(m[4])): m for m in LOG_LINE.finditer(RESUMED[gpus].read_text())}
        reused = [r for r in runs if r["from_checkpoint"]]
        assert len(first) == len(reused) == 6
        assert all([first[r["fabric"], r["workload"], r["mode"], r["seed"]][i] for i in range(6, 16)] == logged(r)
                   for r in reused)


@pytest.mark.parametrize("gpus", sorted(RUNS))
def test_stored_stage1_matrices_and_ecmp_reproduce(gpus):
    from rnglab import oversub

    rec = stored(gpus)
    config, design = rec["config"], json.dumps(rec["config"]["design"], sort_keys=True)
    statics = rec["result"]["statics"]
    assert len(statics) == 12
    for st in statics:
        topo, att, routing = hw._fabric(design, st["fabric"], st["seed"])
        phases, _ = hw._workload(att, topo.n, hw._spec(config, st["workload"], 1.0), 1, st["seed"])
        demand = attachment.switch_traffic(att, phases[0])
        p = st["phases"][0]
        assert (demand.src.size, demand.meta["peak_nic_bytes"]) == (p["pairs"], p["peak_nic_bytes"])
        assert oversub.ecmp(topo, routing, demand).r == p["ecmp_r"]


def test_stored_lp_resolves_to_the_same_split():
    from rnglab import oversub

    rec = stored(20480)
    config = rec["config"]
    st, = [s for s in rec["result"]["statics"] if (s["fabric"], s["workload"], s["seed"]) == ("rng", "ring", 1)]
    topo, att, routing = hw._fabric(json.dumps(config["design"], sort_keys=True), "rng", 1)
    phases, _ = hw._workload(att, topo.n, hw._spec(config, "ring", 1.0), 1, 1)
    demand = attachment.switch_traffic(att, phases[0])
    result, split = oversub.lp_split(topo, routing, demand, **config["lp"])
    assert (result.status, result.r) == ("Optimal", st["phases"][0]["lp_r"])
    assert oversub.split_load(topo, routing, demand, split).r == st["phases"][0]["split_r"]["oracle"]
