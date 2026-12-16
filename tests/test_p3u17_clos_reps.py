"""P3-U17: REPS on the wired Clos of P3-U11, paired with U11's stored records."""

import copy
import importlib.util
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pytest
import yaml

from rnglab.experiments import htsim_weighted as hw

ROOT = Path(__file__).resolve().parents[1]
SCALES = (20480, 81920)
U5_RUN = ROOT / "results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gate():
    return _load("p3u17_gate", ROOT / "scripts" / "gate_units" / "p3u17.py")


def config(gpus: int, unit: str = "p3u17") -> dict:
    name = f"p3u17-clos-reps-{gpus}" if unit == "p3u17" else f"p3u11-packets-{gpus}"
    return yaml.safe_load((ROOT / "experiments" / f"{name}.yaml").read_text())


def planned_jobs(cfg: dict) -> set:
    """htsim_weighted.run's job list for a config."""
    modes = cfg["modes"]
    return {(f, w, m, s) for f in hw.FABRICS for w in cfg["workloads"] for m in modes for s in cfg["seeds"]
            if f in modes[m].get("fabrics", hw.FABRICS) and w in modes[m].get("workloads", [w])
            and s in modes[m].get("seeds", [s])}


# --- the registered settings -------------------------------------------------------------------------


@pytest.mark.parametrize("gpus", SCALES)
def test_config_keeps_every_u11_input(gpus):
    mine, theirs = config(gpus), config(gpus, "p3u11")
    run_keys = {"experiment", "workers", "lp_workers", "checkpoint", "modes"}
    assert {k: v for k, v in mine.items() if k not in run_keys} == {k: v for k, v in theirs.items() if k not in run_keys}
    assert (mine["workers"], mine["lp_workers"], mine["lp"]["threads"]) == (1, 1, 1)
    assert mine["checkpoint"] == f"results/p3u17-clos-reps-{gpus}-checkpoint"
    # The control is U11's Clos mode; REPS is P3-U5's (also U4's and U9's).
    restrict = ("fabrics", "seeds", "workloads")
    assert {k: v for k, v in mine["modes"]["oblivious"].items() if k not in restrict} == theirs["modes"]["oblivious"]
    u5 = json.loads(U5_RUN.read_text())["config"]["modes"]["reps"]
    assert u5 == {"lb": "reps", "paths": 256}
    assert mine["modes"]["reps"] == u5 | {"fabrics": ["fat_tree"]}


@pytest.mark.parametrize("gpus", SCALES)
def test_gate_plan_is_the_config_and_its_jobs(gate, gpus):
    cfg = config(gpus)
    record = {"experiment": cfg["experiment"], "config": cfg}
    assert gate.config_diff(record, gpus) == []
    assert planned_jobs(cfg) == gate.expected_jobs(gpus)
    assert len(gate.expected_jobs(gpus)) == {20480: 8, 81920: 7}[gpus]


def test_hop_candidates_per_entropy_budget():
    """The plan's comparability note: U5's tree and the 20480 Clos pick among at most 32 links per hop,
    the 81920 Clos among at most 64, so 256 entropies give 8 and 4 per candidate on average."""
    widest = {}
    for name, design in [("u5", json.loads(U5_RUN.read_text())["config"]["design"])] + [
            (g, config(g)["design"]) for g in SCALES]:
        topo, _, routing = hw._fabric(json.dumps(design, sort_keys=True), "fat_tree", 1)
        exported = (routing.next_hop >= 0).sum(axis=2)
        # Parallel links are separate htsim candidates: count physical links per next hop.
        links = np.zeros_like(exported)
        rows, nodes = np.nonzero(exported)
        for r, u in zip(rows.tolist(), nodes.tolist()):
            hops = routing.next_hop[r, u][routing.next_hop[r, u] >= 0]
            arcs = topo.indptr[u] + np.searchsorted(topo.neighbors(u), hops)
            links[r, u] = int(topo.arc_capacity[arcs].sum())
        widest[name] = int(links.max())
    assert widest == {"u5": 32, 20480: 32, 81920: 64}


# --- the rules on synthetic records --------------------------------------------------------------------
# Synthetic records carry real commits of this repository whose experiments/<experiment>.yaml is the
# current file, so they pass the provenance check; `make` writes their run directory (config.yaml, run.log
# in htsim_weighted's log format, result.json) under a temporary results root and pins the U11 digest.

NIC = {"ring": 2.0e-3, "all_to_all": 2.25e-3}
CLOS_EVEN = {"ring": [1.17, 1.18, 1.19], "all_to_all": [1.30, 1.35, 1.40]}  # T / t_nic
RNG = {"oblivious": {"ring": [1.70, 1.75, 1.80], "all_to_all": [1.70, 1.72, 1.74]},
       "oracle": {"ring": [1.12, 1.13, 1.14], "all_to_all": [1.01, 1.01, 1.01]}}
TRANSPORT = {"fat_tree": (13996800, 43, 176128), "rng": (11664000, 36, 147456)}
PROVENANCE = {("p3u11", 20480): ("ce21b6b16e6e97f3e4517c78c1d638ce01d8de87", "2026-12-15T07:19:17+00:00"),
              ("p3u11", 81920): ("62a2b3a9e93663464501c0551419cb93637f1c4d", "2026-12-15T09:56:31+00:00"),
              # Synthetic reruns use their own names, distinct from the archived measurements.
              ("p3u17", 20480): ("de950063d29d98046b53827fecfd2cafbf9d3df6", "2026-12-16T12:49:11+00:00"),
              ("p3u17", 81920): ("1d176073a0045407803e25dc0b6b99a9625353df", "2026-12-16T14:05:57+00:00")}


def _run(gpus, fabric, w, mode, seed, t_over_nic, phases, lb, paths, weights):
    hosts = gpus // 8
    switches = {"rng": {20480: 147, 81920: 291}[gpus], "fat_tree": {20480: 203, 81920: 402}[gpus]}[fabric]
    rtt, bdp, queue = TRANSPORT[fabric]
    t = t_over_nic * NIC[w]
    return {"fabric": fabric, "workload": w, "mode": mode, "variant": "base", "seed": seed, "lb": lb, "paths": paths,
            "weights": weights, "connections_per_pair": 1, "connections": hosts * (14 if w == "all_to_all" else 1),
            "switches": switches, "hosts": hosts, "key": f"{fabric}-{w}-{mode}-{seed}", "phases": phases,
            "forwarding": {"illegal": 0, "multipath": 0, "untraced": 0, "fabric_hops": 3.5},
            "completion": {"t_s": t, "t_nic_s": NIC[w], "t_over_nic": t / NIC[w], "lp_over_nic": 1.0,
                           "ecmp_over_nic": 1.0, "split_over_nic": 1.0, "fluid_over_nic": 1.05, "unfinished": 0},
            "slowest": {"sim": 0.85}, "imbalance": {"sim": 1.2}, "lp_gap": {"l1": 0.01},
            "sim": {"events": 1000 * seed, "wall_s": 500.0, "process_s": 501.0, "rtt_ps": rtt, "bdp_pkt": bdp,
                    "queue_bytes": queue, "simulated_s": 0.1},
            "from_checkpoint": False}


def _phases(fabric, w, seed, lp_s=10.0, status="Optimal"):
    lp_r = 1.0 if fabric == "fat_tree" else 0.6 + seed / 100
    return [{"lp_r": lp_r, "lp_status": status, "ecmp_r": 1.0 if fabric == "fat_tree" else 1.5,
             "split_r": {"oracle": lp_r}, "peak_nic_bytes": 1.0e6, "pairs": 2000 + seed, "lp_s": lp_s,
             "lp_columns": 300000}] * (1 + (w == "all_to_all"))


def _record(unit: str, gpus: int, runs: list, statics: list) -> dict:
    cfg = config(gpus, unit)
    sha, started = PROVENANCE[unit, gpus]
    run = f"{datetime.fromisoformat(started):%Y%m%dT%H%M%SZ}-{sha[:7]}"
    return {"experiment": cfg["experiment"], "kind": cfg["kind"], "run": run, "seeds": cfg["seeds"],
            "git": {"commit": sha, "dirty": False}, "started_utc": started, "elapsed_s": 1234.567, "config": cfg,
            "result": {"records": runs, "statics": statics}}


def u11_record(gpus=20480, clos=CLOS_EVEN, rng=RNG, status="Optimal") -> dict:
    """A valid p3u11 result.json with T/t_nic from `clos` and `rng`; its ring LPs carry `status`."""
    runs, statics = [], []
    for fabric in ("rng", "fat_tree"):
        for w in ("ring", "all_to_all"):
            for seed in (1, 2, 3):
                phases = _phases(fabric, w, seed, status=status if w == "ring" else "Optimal")
                statics.append({"fabric": fabric, "workload": w, "seed": seed, "size_scale": 1.0,
                                "static_key": f"{fabric}-{w}", "weights": {}, "phases": phases,
                                "from_checkpoint": False})
                if fabric == "fat_tree":
                    runs.append(_run(gpus, fabric, w, "oblivious", seed, clos[w][seed - 1], phases, "oblivious",
                                     32768, "even"))
                    continue
                for mode in ("oblivious", "oracle"):
                    runs.append(_run(gpus, fabric, w, mode, seed, rng[mode][w][seed - 1], phases, "oblivious", 32768,
                                     "oracle" if mode == "oracle" else "even"))
    return _record("p3u11", gpus, runs, statics)


def u17_record(control: dict, gpus=20480, reps=None) -> dict:
    """A valid p3u17 result.json against `control`: REPS at T/t_nic `reps` (default: the even spray's)."""
    stored = {(r["fabric"], r["workload"], r["mode"], r["seed"]): r for r in control["result"]["records"]}
    controls = {20480: {("ring", 1), ("all_to_all", 1)}, 81920: {("ring", 1)}}[gpus]
    runs, statics = [], []
    for st in control["result"]["statics"]:
        if st["fabric"] != "fat_tree":
            continue
        mine = copy.deepcopy(st)
        for p in mine["phases"]:
            p["lp_s"] = p["lp_s"] + 7.0  # timing differs between solves
        statics.append(mine)
        w, s = st["workload"], st["seed"]
        even = stored["fat_tree", w, "oblivious", s]
        t = (reps or {}).get(w, [even["completion"]["t_over_nic"]] * 3)[s - 1]
        runs.append(_run(gpus, "fat_tree", w, "reps", s, t, mine["phases"], "reps", 256, "even"))
        if (w, s) in controls:
            rerun = copy.deepcopy(even) | {"key": "rerun", "phases": mine["phases"]}
            rerun["sim"] |= {"wall_s": 900.0, "process_s": 905.0}
            runs.append(rerun)
    return _record("p3u17", gpus, runs, statics)


def render_log(record: dict) -> str:
    """run.log as rnglab.cli and htsim_weighted.run write it."""
    cfg, runs = record["config"], record["result"]["records"]
    lines = [f"experiment {record['experiment']} kind {cfg['kind']} seeds {cfg['seeds']}",
             f"git commit {record['git']['commit']}" + (" (dirty code tree)" if record["git"]["dirty"] else "")]
    for st in record["result"]["statics"]:
        p = st["phases"][0]
        lines.append(f"static {st['fabric']} {st['workload']} x1 seed {st['seed']}: LP r {p['lp_r']:.4f} "
                     f"({p['lp_status']}), ECMP r {p['ecmp_r']:.4f}, split r {{'oracle': {round(p['lp_r'], 4)}}}, "
                     f"{p['pairs']} pairs" + (" (checkpoint)" if st["from_checkpoint"] else ""))
    lines.append(f"{len(runs)} htsim jobs in 1 workers (1 heavy at most), htsim 65ea315, checkpoint results/x")
    for i, r in enumerate(runs, 1):
        c = r["completion"]
        lines.append(f"[{i}/{len(runs)} {10 * i} s] {r['variant']} {r['fabric']} {r['workload']} {r['mode']} seed "
                     f"{r['seed']}{' (checkpoint)' if r['from_checkpoint'] else ''}: T/t_nic {c['t_over_nic']:.3f} "
                     f"(lp {c['lp_over_nic']:.2f} ecmp {c['ecmp_over_nic']:.2f} split {c['split_over_nic']:.2f} fluid "
                     f"{c['fluid_over_nic']:.2f}), LP link gap {r['lp_gap']['l1']:.3f}, slowest {r['slowest']['sim']:.3f}, "
                     f"illegal {r['forwarding']['illegal']} multipath {r['forwarding']['multipath']}, {r['connections']} "
                     f"conns, {r['sim']['events'] / 1e6:.1f} M events in {r['sim']['wall_s']:.0f} s")
    lines.append(f"done in {record['elapsed_s']:.1f} s")
    return "".join(f"2026-12-16 12:00:00,000 INFO {line}\n" for line in lines)


def materialize(root: Path, record: dict) -> Path:
    folder = root / record["experiment"] / record["run"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.yaml").write_text(yaml.safe_dump(record["config"], sort_keys=False))
    (folder / "run.log").write_text(render_log(record))
    (folder / "result.json").write_text(json.dumps(record))
    return folder


class World(NamedTuple):
    record: dict
    control: dict
    root: Path
    gpus: int

    def judge(self, gate):
        return gate.judge(self.record, self.gpus, self.control, results=self.root)


@pytest.fixture
def make(gate, tmp_path, monkeypatch):
    """Build, write and pin a valid pair of synthetic records."""
    def build(gpus=20480, reps=None, status="Optimal") -> World:
        control = u11_record(gpus, status=status)
        record = u17_record(control, gpus, reps)
        for rec in (control, record):
            materialize(tmp_path / "results", rec)
        monkeypatch.setitem(gate.CONTROL_DIGESTS, gpus, gate.record_digest(control))
        return World(record, control, tmp_path / "results", gpus)
    return build


@pytest.mark.parametrize("gpus", SCALES)
def test_synthetic_records_are_valid(gate, make, gpus):
    w = make(gpus)
    assert _load("p3u11_check", ROOT / "scripts/gate_units/p3u11.py").validity(w.control, gpus)["ok"]
    v = gate.validity(w.record, gpus, w.control, results=w.root)
    assert v["ok"], v
    assert not v["malformed"] and not v["integrity"]
    assert (v["runs"], v["statics"], v["controls"]) == ({20480: 8, 81920: 7}[gpus], 6, {20480: 2, 81920: 1}[gpus])


@pytest.mark.parametrize("ratios, word", [
    ([0.90, 0.95, 0.97], "FASTER"),  # mean 0.94, every seed faster
    ([0.90, 0.90, 1.01], "MIXED"),  # mean 0.937, one seed slower
    ([0.949, 0.949, 0.949], "FASTER"),
    ([0.951, 0.951, 0.951], "SIMILAR"),
    ([0.97, 1.00, 1.03], "SIMILAR"),
    ([1.051, 1.051, 1.051], "SLOWER"),
    ([1.049, 1.049, 1.049], "SIMILAR"),
    ([1.20, 1.10, 0.99], "MIXED"),  # mean 1.097, one seed faster
])
def test_rule2_classes(gate, ratios, word):
    assert gate.reps_effect(ratios) == word


def test_rules_pair_each_seed_with_its_own_runs(gate, make):
    reps = {"ring": [1.10, 1.17, 1.24], "all_to_all": [1.30, 1.35, 1.40]}
    j = make(reps=reps).judge(gate)
    assert j["validity"]["ok"]
    ring = j["effect"]["ring"]
    assert [round(r["a"], 6) for r in ring["seeds"]] == [round(x / y, 6) for x, y in zip(reps["ring"], CLOS_EVEN["ring"])]
    assert ring["class"] == "SIMILAR" and j["effect"]["all_to_all"]["class"] == "SIMILAR"
    # (even - reps) / (even - t_nic) on the NIC-normalized times
    assert ring["seeds"][0]["recovered"] == pytest.approx((1.17 - 1.10) / 0.17)
    cell = j["cells"]["oracle", "ring"]
    assert [round(x, 6) for _, x in cell["pairs"]] == [round(x / y, 6) for x, y in zip(RNG["oracle"]["ring"], reps["ring"])]
    assert cell["cell"] == "WITHIN" and cell["u11"] == "WITHIN" and cell["mean"] == pytest.approx(0.96778, abs=1e-5)
    assert cell["rng_faster"] is True
    assert j["u11"] == {"oblivious": "FAILS", "oracle": "MEETS"}
    assert j["modes"] == {"oblivious": "FAILS", "oracle": "MEETS"}
    assert j["changes"] == {"oblivious": "UNCHANGED", "oracle": "UNCHANGED"}


def test_rule1_reports_a_changed_verdict(gate, make):
    """REPS 30% slower on the Clos than even spray turns even-spray RNG WITHIN on both workloads."""
    j = make(reps={w: [1.3 * x for x in CLOS_EVEN[w]] for w in CLOS_EVEN}).judge(gate)
    assert j["effect"]["ring"]["class"] == j["effect"]["all_to_all"]["class"] == "SLOWER"
    assert j["effect"]["ring"]["recovered"]["mean"] < 0
    assert j["modes"]["oblivious"] == "MEETS" and j["changes"]["oblivious"] == "CHANGED"
    assert j["modes"]["oracle"] == "MEETS" and j["changes"]["oracle"] == "UNCHANGED"


def test_oracle_verdict_is_bounded_by_the_nic(gate, make):
    """B_oracle <= T(RNG oracle)/t_nic whatever the Clos does, since no valid run beats t_nic."""
    j = make(reps={w: [1.0001] * 3 for w in CLOS_EVEN}).judge(gate)
    for w in ("ring", "all_to_all"):
        assert j["cells"]["oracle", w]["max"] <= max(RNG["oracle"][w]) / 1.0001 + 1e-12
        assert j["effect"][w]["class"] == "FASTER"
        assert j["cells"]["oracle", w]["rng_faster"] is False  # 1.01-1.14 over a Clos at the NIC bound
    assert j["modes"]["oracle"] == "MEETS"


def test_rule1_leaves_a_workload_undecided_without_an_optimal_lp(gate, make):
    j = make(status="Timeout").judge(gate)
    assert j["validity"]["ok"] and j["validity"]["nonoptimal"] == ["ring"]
    assert j["cells"]["oracle", "ring"]["cell"] == "UNDECIDED"
    assert j["modes"] == {"oblivious": "FAILS", "oracle": "UNDECIDED"}


# --- runs off the plan are refused ----------------------------------------------------------------------


def _runs(rec):
    return rec["result"]["records"]


def _one(rec, w="all_to_all", mode="reps", seed=2):
    run, = [r for r in _runs(rec) if (r["workload"], r["mode"], r["seed"]) == (w, mode, seed)]
    return run


def _set_phases(rec, key, **change):
    """Change the stage-1 record of (workload, seed) and every run on it alike."""
    w, s = key
    st, = [st for st in rec["result"]["statics"] if (st["workload"], st["seed"]) == (w, s)]
    st["phases"] = [dict(p, **change) for p in st["phases"]]
    for r in _runs(rec):
        if (r["workload"], r["seed"]) == (w, s):
            r["phases"] = st["phases"]


def _drop_seed(rec, control):
    rec["config"]["seeds"] = [1, 2]
    rec["result"]["records"] = [r for r in _runs(rec) if r["seed"] != 3]
    rec["result"]["statics"] = [s for s in rec["result"]["statics"] if s["seed"] != 3]


def _reps_paths(rec, control):
    rec["config"]["modes"]["reps"]["paths"] = 32768
    for r in _runs(rec):
        if r["mode"] == "reps":
            r["paths"] = 32768


def _faster_than_nic(rec, control):
    c = _one(rec)["completion"]
    c["t_s"] = 0.9 * c["t_nic_s"]
    c["t_over_nic"] = c["t_s"] / c["t_nic_s"]


BROKEN = {
    "seed missing with its config": _drop_seed,
    "REPS entropies changed with the config": _reps_paths,
    "workload size changed": lambda rec, c: rec["config"]["workloads"]["ring"].update(size=50.0e6),
    "transport extra flag": lambda rec, c: rec["config"]["sim"].update(extra=["-q_bdp", "2"]),
    "record of another experiment": lambda rec, c: rec.update(experiment="p3u17-clos-reps-81920"),
    "run missing": lambda rec, c: _runs(rec).remove(_one(rec)),
    "control rerun missing": lambda rec, c: _runs(rec).remove(_one(rec, "ring", "oblivious", 1)),
    "run duplicated": lambda rec, c: _runs(rec).append(copy.deepcopy(_one(rec))),
    "RNG run added": lambda rec, c: _runs(rec).append(dict(_one(rec), fabric="rng", switches=147)),
    "run on another plane": lambda rec, c: _one(rec).update(hosts=2561),
    "unfinished": lambda rec, c: _one(rec)["completion"].update(unfinished=1),
    "untraced": lambda rec, c: _one(rec)["forwarding"].update(untraced=4),
    "illegal hop": lambda rec, c: _one(rec)["forwarding"].update(illegal=1),
    "faster than the NIC bound": _faster_than_nic,
    "dirty tree": lambda rec, c: rec["git"].update(dirty=True),
    "static LP missing": lambda rec, c: rec["result"]["statics"].pop(),
    "static LP duplicated": lambda rec, c: rec["result"]["statics"].append(copy.deepcopy(rec["result"]["statics"][0])),
    "static input keys mixed": lambda rec, c: rec["result"]["statics"][1].update(static_key="other-settings"),
    "run not on its static LP": lambda rec, c: _one(rec).update(phases=[dict(_one(rec)["phases"][0], lp_r=0.5)]),
    "static LP differs from U11": lambda rec, c: _set_phases(rec, ("ring", 2), lp_r=0.999),
    "static LP over one hour": lambda rec, c: _set_phases(rec, ("ring", 2), lp_s=3601.0),
    "static LP with a negative time": lambda rec, c: _set_phases(rec, ("ring", 2), lp_s=-1.0),
    "NIC bound differs": lambda rec, c: _one(rec)["completion"].update(t_nic_s=2.3e-3),
    "Clos transport differs": lambda rec, c: _one(rec)["sim"].update(queue_bytes=88064),
    "control rerun differs": lambda rec, c: _one(rec, "all_to_all", "oblivious", 1)["sim"].update(events=7),
    "control rerun has another result": lambda rec, c: _one(rec, "ring", "oblivious", 1)["completion"].update(t_s=1.0),
    "U11 control fails its own checks": lambda rec, c: c["git"].update(dirty=True),
    "U11 control lacks a pair": lambda rec, c: c["result"]["records"].remove(
        next(r for r in c["result"]["records"] if (r["fabric"], r["mode"], r["workload"], r["seed"])
             == ("rng", "oracle", "ring", 2))),
}


def assert_invalid(j):
    assert not j["validity"]["ok"]
    assert j["modes"] == {"oblivious": "INVALID", "oracle": "INVALID"}
    assert j["changes"] == {} and j["u11"] == {}
    assert {e["class"] for e in j["effect"].values()} == {"INVALID"}
    assert all(c["cell"] == "INVALID" and not c["pairs"] for c in j["cells"].values())


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_rules_refuse_runs_off_the_registered_plan(gate, make, name):
    w = make()
    BROKEN[name](w.record, w.control)
    assert_invalid(w.judge(gate))


def test_volatile_fields_only(gate):
    a = {"key": 1, "sim": {"wall_s": 1, "events": 5}, "phases": [{"lp_s": 1, "lp_r": 1.0}], "from_checkpoint": True}
    b = {"key": 2, "sim": {"wall_s": 9, "events": 5}, "phases": [{"lp_s": 7, "lp_r": 1.0}], "from_checkpoint": False}
    assert gate.differing(a, b) == []
    assert gate.differing(a, b | {"phases": [{"lp_s": 7, "lp_r": 1.0000001}]}) == ["phases.0.lp_r"]
    assert gate.differing(a, b | {"sim": {"wall_s": 9}}) == ["sim.events"]


# --- the stored runs ------------------------------------------------------------------------------------

RUNS = {20480: ROOT / "results/p3u17-clos-reps-20480/20261216T124910Z-de95006/result.json",
        81920: ROOT / "results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/result.json"}
LOG_LINE = re.compile(r"\] base (\S+) (\S+) (\S+) seed (\d)( \(checkpoint\))?: T/t_nic ([0-9.]+) \(lp ([0-9.]+) "
                      r"ecmp ([0-9.]+) split ([0-9.]+) fluid ([0-9.]+)\), LP link gap ([0-9.]+), slowest ([0-9.]+), "
                      r"illegal (\d+) multipath (\d+), (\d+) conns")


def stored(gpus):
    if gpus not in RUNS or not RUNS[gpus].exists():
        pytest.skip(f"no stored P3-U17 run at {gpus} GPUs")
    return json.loads(RUNS[gpus].read_text())


def logged(record: dict) -> list[str]:
    c = record["completion"]
    return [f"{c['t_over_nic']:.3f}", f"{c['lp_over_nic']:.2f}", f"{c['ecmp_over_nic']:.2f}",
            f"{c['split_over_nic']:.2f}", f"{c['fluid_over_nic']:.2f}", f"{record['lp_gap']['l1']:.3f}",
            f"{record['slowest']['sim']:.3f}", str(record["forwarding"]["illegal"]),
            str(record["forwarding"]["multipath"]), str(record["connections"])]


@pytest.mark.parametrize("gpus", SCALES)
def test_stored_records_match_their_run_log(gpus):
    rec = stored(gpus)
    lines = {(m[1], m[2], m[3], int(m[4])): m for m in LOG_LINE.finditer(RUNS[gpus].with_name("run.log").read_text())}
    runs = rec["result"]["records"]
    assert len(lines) == len(runs) == {20480: 8, 81920: 7}[gpus]
    for r in runs:
        m = lines[r["fabric"], r["workload"], r["mode"], r["seed"]]
        assert [m[i] for i in range(6, 16)] == logged(r) and bool(m[5]) == r["from_checkpoint"]


@pytest.mark.parametrize("gpus", SCALES)
def test_stored_clos_matrices_and_ecmp_reproduce(gpus):
    from rnglab import attachment, oversub

    rec = stored(gpus)
    cfg, design = rec["config"], json.dumps(rec["config"]["design"], sort_keys=True)
    statics = rec["result"]["statics"]
    assert {(st["fabric"], st["workload"], st["seed"]) for st in statics} == {
        ("fat_tree", w, s) for w in ("ring", "all_to_all") for s in (1, 2, 3)}
    for st in statics:
        topo, att, routing = hw._fabric(design, st["fabric"], st["seed"])
        phases, _ = hw._workload(att, topo.n, hw._spec(cfg, st["workload"], 1.0), 1, st["seed"])
        demand = attachment.switch_traffic(att, phases[0])
        p = st["phases"][0]
        assert (demand.src.size, demand.meta["peak_nic_bytes"]) == (p["pairs"], p["peak_nic_bytes"])
        assert oversub.ecmp(topo, routing, demand).r == p["ecmp_r"]


# Pinned outcomes of the stored runs: the verdict words and the paired means (seeds 1-3).
VERDICTS = {20480: {"effect": {"ring": "SIMILAR", "all_to_all": "FASTER"},
                    "modes": {"oblivious": "FAILS", "oracle": "MEETS"},
                    "changes": {"oblivious": "UNCHANGED", "oracle": "UNCHANGED"},
                    "a": {"ring": 0.9929, "all_to_all": 0.9448},
                    "b": {("oblivious", "ring"): 1.4753, ("oblivious", "all_to_all"): 1.3690,
                          ("oracle", "ring"): 0.9683, ("oracle", "all_to_all"): 0.8088}},
            81920: {"effect": {"ring": "SIMILAR", "all_to_all": "SIMILAR"},
                    "modes": {"oblivious": "FAILS", "oracle": "MEETS"},
                    "changes": {"oblivious": "UNCHANGED", "oracle": "UNCHANGED"},
                    "a": {"ring": 1.0159, "all_to_all": 0.9571},
                    "b": {("oblivious", "ring"): 1.4765, ("oblivious", "all_to_all"): 1.2712,
                          ("oracle", "ring"): 0.9437, ("oracle", "all_to_all"): 0.7338}}}


@pytest.mark.parametrize("gpus", SCALES)
def test_stored_run_passes_the_plan_checks_and_keeps_its_verdict(gate, gpus):
    rec = stored(gpus)
    j = gate.judge(rec, gpus, json.loads(gate.CONTROLS[gpus].read_text()))
    v = j["validity"]
    assert v["ok"] and v["reproduced"] and v["controls"] == v["expected_controls"]
    assert v["optimal"] == v["lps"] == 6 and v["lp_max_s"] < 3600
    want = VERDICTS[gpus]
    assert {w: e["class"] for w, e in j["effect"].items()} == want["effect"]
    assert (j["modes"], j["changes"], j["u11"]) == (want["modes"], want["changes"], want["modes"])
    for w, a in want["a"].items():
        assert j["effect"][w]["a"]["mean"] == pytest.approx(a, abs=5e-5)
    for (m, w), b in want["b"].items():
        assert j["cells"][m, w]["mean"] == pytest.approx(b, abs=5e-5)


# --- records that do not hold together are refused, without an exception ----------------------------------


def _set(rec, path, value):
    *keys, last = path.split(".")
    for k in keys:
        rec = rec[k]
    rec[last] = value


def _del(rec, path):
    *keys, last = path.split(".")
    for k in keys:
        rec = rec[k]
    del rec[last]


def _scale(path, factor):
    def change(rec):
        *keys, last = path.split(".")
        for k in keys:
            rec = rec[k]
        rec[last] *= factor
    return change


def _first_run(change):
    return lambda rec: change(rec["result"]["records"][0])


def _clos_run(control, w="ring", s=2):
    return next(r for r in control["result"]["records"] if (r["fabric"], r["workload"], r["mode"], r["seed"])
                == ("fat_tree", w, "oblivious", s))


def _rng_oracle(control, w="ring", s=1):
    return next(r for r in control["result"]["records"] if (r["fabric"], r["workload"], r["mode"], r["seed"])
                == ("rng", w, "oracle", s))


BAD_VALUES = {"zero": 0.0, "negative": -1.0, "NaN": float("nan"), "inf": float("inf"), "None": None,
              "text": "0.002", "bool": True}
# (where, mutation): on the U17 record or on the U11 record it pairs with.
MALFORMED = {
    **{f"U17 T {k}": ("U17", _first_run(lambda r, v=v: _set(r, "completion.t_s", v))) for k, v in BAD_VALUES.items()},
    **{f"U17 t_nic {k}": ("U17", _first_run(lambda r, v=v: _set(r, "completion.t_nic_s", v))) for k, v in BAD_VALUES.items()},
    **{f"U11 Clos T {k}": ("U11", lambda c, v=v: _set(_clos_run(c), "completion.t_s", v)) for k, v in BAD_VALUES.items()},
    **{f"U11 RNG oracle T {k}": ("U11", lambda c, v=v: _set(_rng_oracle(c), "completion.t_s", v))
       for k, v in BAD_VALUES.items()},
    "U17 T missing": ("U17", _first_run(lambda r: _del(r, "completion.t_s"))),
    "U17 completion missing": ("U17", _first_run(lambda r: _del(r, "completion"))),
    "U17 phases empty": ("U17", _first_run(lambda r: _set(r, "phases", []))),
    "U17 LP time NaN everywhere": ("U17", lambda rec: [p.update(lp_s=float("nan")) for st in rec["result"]["statics"]
                                                       for p in st["phases"]]),
    "U17 LP time missing": ("U17", lambda rec: [p.pop("lp_s", None) for st in rec["result"]["statics"]
                                                for p in st["phases"]]),
    "U17 seed as text": ("U17", _first_run(lambda r: _set(r, "seed", "1"))),
    "U17 events as NaN": ("U17", _first_run(lambda r: _set(r, "sim.events", float("nan")))),
    "U17 records not a list": ("U17", lambda rec: _set(rec, "result.records", {"a": 1})),
    "U17 a run that is not a record": ("U17", lambda rec: rec["result"]["records"].append(None)),
    "U17 result missing": ("U17", lambda rec: _del(rec, "result")),
    "U17 git missing": ("U17", lambda rec: _del(rec, "git")),
    "U17 elapsed NaN": ("U17", lambda rec: _set(rec, "elapsed_s", float("nan"))),
    "U17 start time not a date": ("U17", lambda rec: _set(rec, "started_utc", "yesterday")),
    "U11 t_nic missing": ("U11", lambda c: _del(_clos_run(c), "completion.t_nic_s")),
    "U11 statics missing": ("U11", lambda c: _del(c, "result.statics")),
    "U11 T/t_nic inf": ("U11", lambda c: _set(_clos_run(c), "completion.t_over_nic", float("inf"))),
}


def _apply(where, change, record, control):
    change(record if where == "U17" else control)


@pytest.mark.parametrize("name", sorted(MALFORMED))
def test_malformed_input_is_invalid_without_an_exception(gate, make, name):
    w = make()
    _apply(*MALFORMED[name], w.record, w.control)
    assert_invalid(w.judge(gate))


@pytest.mark.parametrize("record, control", [(None, "ok"), ("ok", None), ([], "ok"), ("ok", "text")])
def test_records_that_are_not_records_are_invalid(gate, make, record, control):
    w = make()
    j = gate.judge(w.record if record == "ok" else record, 20480, w.control if control == "ok" else control,
                   results=w.root)
    assert_invalid(j)
    assert j["validity"]["malformed"]


def _log_edit(old, new):
    """Replace text in the U17 run.log on disk."""
    def change(w):
        path = w.root / w.record["experiment"] / w.record["run"] / "run.log"
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new, 1))
    return change


def _u11_log_edit(old, new):
    def change(w):
        path = w.root / w.control["experiment"] / w.control["run"] / "run.log"
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new, 1))
    return change


def _rename_run(w):
    moved = datetime.fromisoformat(w.record["started_utc"]) + timedelta(seconds=1)
    w.record["run"] = f"{moved:%Y%m%dT%H%M%SZ}-{w.record['git']['commit'][:7]}"
    materialize(w.root, w.record)  # its own folder exists, but the name no longer follows the start time


def _restart(w):
    w.record["started_utc"] = (datetime.fromisoformat(w.record["started_utc"]) + timedelta(seconds=1)).isoformat()


def _unknown_commit(w):
    w.record["git"]["commit"] = "f" * 40


def _commit_without_the_config(w):
    """A real commit (the base of this branch) that has no experiments/p3u17-clos-reps-20480.yaml."""
    sha = "d0b9e9f59359f3a6338ad061401c17c60e1f9ff5"
    w.record["git"]["commit"] = sha
    w.record["run"] = w.record["run"][:-7] + sha[:7]
    materialize(w.root, w.record)


def _config_file(w):
    path = w.root / w.record["experiment"] / w.record["run"] / "config.yaml"
    path.write_text(path.read_text().replace("paths: 256", "paths: 512"))


def _no_log(w):
    (w.root / w.record["experiment"] / w.record["run"] / "run.log").unlink()


def _double_with_ratio(w):
    c = _one(w.record, "ring", "reps", 1)["completion"]
    c["t_s"] *= 2
    c["t_over_nic"] *= 2


def _u11_double_with_ratio(w):
    c = _rng_oracle(w.control)["completion"]
    c["t_s"] *= 2
    c["t_over_nic"] *= 2


def _beyond_window(w):
    c = _one(w.record, "ring", "reps", 1)["completion"]
    c["t_s"] = 0.2
    c["t_over_nic"] = c["t_s"] / c["t_nic_s"]


INTEGRITY = {
    "U17 T doubled": lambda w: _scale("completion.t_s", 2)(_one(w.record, "ring", "reps", 1)),
    "U17 T/t_nic doubled": lambda w: _scale("completion.t_over_nic", 2)(_one(w.record, "ring", "reps", 1)),
    "U17 T and T/t_nic doubled together": _double_with_ratio,
    "U17 T beyond the simulated window": _beyond_window,
    "U11 RNG oracle T doubled": lambda w: _scale("completion.t_s", 2)(_rng_oracle(w.control)),
    "U11 RNG oracle T and T/t_nic doubled together": _u11_double_with_ratio,
    "U11 Clos T/t_nic changed": lambda w: _scale("completion.t_over_nic", 1.01)(_clos_run(w.control)),
    "commit of zeros": lambda w: w.record["git"].update(commit="0" * 40),
    "commit not in this repository": _unknown_commit,
    "commit without the experiment's config": _commit_without_the_config,
    "dirty flag set": lambda w: w.record["git"].update(dirty=True),
    "dirty flag not a boolean": lambda w: w.record["git"].update(dirty=0),
    "run name not the start time": _rename_run,
    "start time moved": _restart,
    "mismatched seeds": lambda w: w.record.update(seeds=[1, 2]),
    "mismatched kind": lambda w: w.record.update(kind="another_experiment"),
    "unrepresentable time": lambda w: w.record.update(elapsed_s=10 ** 400),
    "elapsed time not the logged one": lambda w: w.record.update(elapsed_s=w.record["elapsed_s"] + 1),
    "config.yaml differs": _config_file,
    "run.log missing": _no_log,
    "run.log from a dirty tree": lambda w: _log_edit("git commit de950063d29d98046b53827fecfd2cafbf9d3df6",
                                                     "git commit de950063d29d98046b53827fecfd2cafbf9d3df6 "
                                                     "(dirty code tree)")(w),
    "run.log with another T/t_nic": lambda w: _log_edit("seed 1: T/t_nic 1.170", "seed 1: T/t_nic 1.171")(w),
    "run.log without a stage-1 line": lambda w: _log_edit("static fat_tree ring x1 seed 3", "static fat_tree ring x1 "
                                                          "seed 9")(w),
    "run.log of the U11 run edited": lambda w: _u11_log_edit("seed 1: T/t_nic 1.120", "seed 1: T/t_nic 1.121")(w),
    "LP time over one hour in a run only": lambda w: _one(w.record, "ring", "reps", 1).update(
        phases=[dict(p, lp_s=4000.0) for p in _one(w.record, "ring", "reps", 1)["phases"]]),
}


@pytest.mark.parametrize("name", sorted(INTEGRITY))
def test_records_that_do_not_hold_together_are_invalid(gate, make, name):
    w = make()
    INTEGRITY[name](w)
    j = w.judge(gate)
    assert_invalid(j)
    assert j["validity"]["integrity"] or j["validity"]["malformed"] or not j["validity"]["static_ok"]


def test_check_reports_a_broken_scale_without_raising(gate):
    """check() on the stored runs, the 20480 one with a zero time: FAIL rows there, no exception, 81920 PASS."""
    records = {gpus: stored(gpus) for gpus in SCALES}
    records[20480]["result"]["records"][0]["completion"]["t_s"] = 0.0
    rows, notes = [], []
    gate.check(lambda *row: rows.append(row), {gate.EXPERIMENTS[g]: r for g, r in records.items()}.get, notes)
    broken = [(name, ok) for _, name, ok, _, _ in rows if name.startswith("20480")]
    fine = [(name, ok) for _, name, ok, _, _ in rows if name.startswith("81920")]
    assert broken[0] == ("20480 GPUs: record integrity (times, provenance, logs, archived digests)", False)
    assert all(not ok for name, ok in broken if " rule " in name) and len(broken) == len(fine) == 9
    assert all(ok for _, ok in fine)
    assert notes and all(" 81920 " in n for n in notes)


# --- the stored runs under tampering ----------------------------------------------------------------------


@pytest.mark.parametrize("gpus", SCALES)
def test_control_digests_pin_the_stored_u11_records(gate, gpus):
    assert gate.record_digest(json.loads(gate.CONTROLS[gpus].read_text())) == gate.CONTROL_DIGESTS[gpus]


@pytest.mark.parametrize("gpus", SCALES)
def test_archived_time_change_below_log_precision_is_invalid(gate, gpus):
    rec, control = _stored_pair(gate, gpus)
    assert gate.record_digest(rec) == gate.ARCHIVED_DIGESTS[rec["run"]]
    c = rec["result"]["records"][0]["completion"]
    c["t_s"] += 1e-12
    c["t_over_nic"] = c["t_s"] / c["t_nic_s"]
    assert not gate.log_check(rec, "U17") and not gate.timing(rec, "U17")
    j = gate.judge(rec, gpus, control)
    assert_invalid(j)
    assert any("U17 archived run" in error for error in j["validity"]["integrity"])


def _stored_pair(gate, gpus):
    return stored(gpus), json.loads(gate.CONTROLS[gpus].read_text())


def _both_doubled(rec, control):
    c = rec["result"]["records"][0]["completion"]
    c["t_s"] *= 2
    c["t_over_nic"] *= 2


STORED_TAMPER = {
    "U11 RNG oracle ring seed 1 T doubled": lambda rec, c: _scale("completion.t_s", 2)(_rng_oracle(c)),
    "U11 RNG oracle ring seed 1 T and T/t_nic doubled": lambda rec, c: [
        _scale(p, 2)(_rng_oracle(c)) for p in ("completion.t_s", "completion.t_over_nic")],
    "U11 Clos ring seed 2 T zero": lambda rec, c: _set(_clos_run(c), "completion.t_s", 0.0),
    "U17 first run T doubled": lambda rec, c: _scale("completion.t_s", 2)(rec["result"]["records"][0]),
    "U17 first run T/t_nic doubled": lambda rec, c: _scale("completion.t_over_nic", 2)(rec["result"]["records"][0]),
    "U17 first run T and T/t_nic doubled": _both_doubled,
    "U17 commit of zeros": lambda rec, c: rec["git"].update(commit="0" * 40),
    "U17 first run T zero": lambda rec, c: _set(rec["result"]["records"][0], "completion.t_s", 0.0),
    "U17 first run T NaN": lambda rec, c: _set(rec["result"]["records"][0], "completion.t_s", float("nan")),
    "U17 first run T missing": lambda rec, c: _del(rec["result"]["records"][0], "completion.t_s"),
}


@pytest.mark.parametrize("gpus", SCALES)
@pytest.mark.parametrize("name", sorted(STORED_TAMPER))
def test_stored_runs_refuse_tampering(gate, gpus, name):
    rec, control = _stored_pair(gate, gpus)
    STORED_TAMPER[name](rec, control)
    assert_invalid(gate.judge(rec, gpus, control))


def _copy_runs(gate, gpus, root: Path) -> tuple[dict, dict]:
    """The stored U17 and U11 run directories copied under `root`, and their records."""
    rec, control = _stored_pair(gate, gpus)
    for r in (rec, control):
        source = gate.run_dir(r)
        target = root / r["experiment"] / r["run"]
        target.mkdir(parents=True)
        for name in ("config.yaml", "run.log", "result.json"):
            (target / name).write_bytes((source / name).read_bytes())
    return rec, control


def _edit(path: Path, old: str, new: str):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def _stored_log_line(gate, rec, root):
    """Change the T/t_nic of the first run on its run.log line."""
    r = rec["result"]["records"][0]
    _edit(root / rec["experiment"] / rec["run"] / "run.log",
          f"seed {r['seed']}: T/t_nic {r['completion']['t_over_nic']:.3f}",
          f"seed {r['seed']}: T/t_nic {r['completion']['t_over_nic'] + 0.001:.3f}")


FILE_TAMPER = {
    "U17 run.log line": lambda gate, rec, c, root: _stored_log_line(gate, rec, root),
    "U11 run.log line": lambda gate, rec, c, root: _stored_log_line(gate, c, root),
    "U17 run.log missing": lambda gate, rec, c, root: (root / rec["experiment"] / rec["run"] / "run.log").unlink(),
    "U17 config.yaml": lambda gate, rec, c, root: _edit(root / rec["experiment"] / rec["run"] / "config.yaml",
                                                        "paths: 256", "paths: 512"),
    "U11 config.yaml missing": lambda gate, rec, c, root: (root / c["experiment"] / c["run"] / "config.yaml").unlink(),
}


@pytest.mark.parametrize("gpus", SCALES)
def test_stored_run_copies_pass_untouched(gate, gpus, tmp_path):
    rec, control = _copy_runs(gate, gpus, tmp_path)
    j = gate.judge(rec, gpus, control, results=tmp_path)
    assert j["validity"]["ok"] and j["modes"] == VERDICTS[gpus]["modes"]


@pytest.mark.parametrize("gpus", SCALES)
@pytest.mark.parametrize("name", sorted(FILE_TAMPER))
def test_stored_run_files_refuse_tampering(gate, gpus, name, tmp_path):
    rec, control = _copy_runs(gate, gpus, tmp_path)
    FILE_TAMPER[name](gate, rec, control, tmp_path)
    j = gate.judge(rec, gpus, control, results=tmp_path)
    assert_invalid(j)
    assert j["validity"]["integrity"]


@pytest.mark.parametrize("problem", ["wrong directory", "truncated JSON", "missing U17", "truncated U11"])
def test_check_isolates_bad_newest_result(gate, tmp_path, monkeypatch, problem):
    for gpus in SCALES:
        _, control = _copy_runs(gate, gpus, tmp_path)
        monkeypatch.setitem(gate.CONTROLS, gpus, gate.run_dir(control, tmp_path) / "result.json")
    monkeypatch.setattr(gate, "RESULTS", tmp_path)
    if problem == "truncated U11":
        gate.CONTROLS[20480].write_text("{")
    elif problem == "missing U17":
        (gate.run_dir(stored(20480), tmp_path) / "result.json").unlink()
    else:
        newer = tmp_path / gate.EXPERIMENTS[20480] / "20990101T000000Z-0000000" / "result.json"
        newer.parent.mkdir()
        newer.write_text("{" if problem == "truncated JSON" else json.dumps(stored(20480)))

    def latest(name):
        return json.loads(max((tmp_path / name).glob("*/result.json")).read_text())

    rows, notes = [], []
    gate.check(lambda *row: rows.append(row), latest, notes)
    rules = [(name, ok) for _, name, ok, _, _ in rows if name.startswith("20480 GPUs rule")]
    assert len(rules) == 4 and all("INVALID" in name and not ok for name, ok in rules)
    assert [ok for _, name, ok, _, _ in rows if name.startswith("81920")] == [True] * 9
    assert notes and all(" 81920 " in note for note in notes)
