"""P3-U16 gate: the registered rule on known numbers, and mutation tests. A synthetic result that
is exactly the plan passes `problems`; each single corruption must be caught by `problems` or make
the run invalid (phase3/notes/u16.md sections 4-7)."""

import copy
import importlib.util
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]


def gate_module():
    spec = importlib.util.spec_from_file_location("p3u16_gate", REPO / "scripts" / "gate_units" / "p3u16.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


g = gate_module()


def test_registered_settings_are_the_committed_configs():
    for name, registered in (("p3u16-weight-precision", g.REGISTERED), ("p3u16-pilot", g.PILOT)):
        config = yaml.safe_load((REPO / "experiments" / f"{name}.yaml").read_text())
        assert {k: v for k, v in config.items() if k not in g.FREE_KEYS} == registered


def good_record(r_hat_slots=0.0):
    statics = []
    for s in g.SEEDS:
        for w in g.WORKLOADS:
            conds = {}
            for name, c in g.CONDITIONS.items():
                table = "t16" if c["bits"] == 16 else f"t-{name}"
                r = 0.70 + 0.01 * (c["bits"] < 16) + (r_hat_slots if c["interpretation"] == "slots" else 0.0)
                conds[name] = {"interpretation": c["interpretation"], "bits": c["bits"], "sha256": f"{w}{s}{name}",
                               "table_sha256": table, "matches_rule": True, "r_hat": r}
            statics.append({"workload": w, "seed": s, "lp_status": "Optimal", "lp_s": 50.0, "lp_r": 0.7, "full_r": 0.7,
                            "conditions": conds})
    trig = g.trigger(g.CONDITIONS, statics)
    records = []
    for s in g.SEEDS:
        for w in g.WORKLOADS:
            for name, c in g.CONDITIONS.items():
                if c["packets"] is True or (c["packets"] == "conditional" and trig[name]["fires"]):
                    st = next(x for x in statics if (x["workload"], x["seed"]) == (w, s))
                    records.append({
                        "workload": w, "seed": s, "condition": name, "interpretation": c["interpretation"],
                        "bits": c["bits"], "lb": "oblivious", "paths": 32768, "switches": 232, "hosts": 4096,
                        "inputs": {"weights_sha256": st["conditions"][name]["sha256"],
                                   "table_sha256": st["conditions"][name]["table_sha256"]},
                        "forwarding": {"illegal": 0, "off_support": 0, "untraced": 0, "multipath": 0},
                        "completion": {"t_over_nic": 1.1 + 0.001 * s, "unfinished": 0},
                        "q_gap": {"l1": 0.01}, "sim": {"events": 100, "wall_s": 1.0}})
    config = copy.deepcopy(g.REGISTERED) | {"checkpoint": "results/x", "tmpdir": "results/y"}
    return {"config": config, "result": {"statics": statics, "records": records,
                                         "slot_trigger": {k: v | {"scale": "", "max_gap": 0, "max_r_hat": 0}
                                                          for k, v in trig.items()}}}


def test_the_planned_result_has_no_problem_and_every_run_is_valid():
    record = good_record()
    assert g.problems(record, g.REGISTERED) == []
    assert len(record["result"]["records"]) == 24
    assert len(g.valid_times(record)) == 24


def test_a_fired_slot_trigger_adds_twelve_planned_runs():
    record = good_record(r_hat_slots=0.03)
    assert g.problems(record, g.REGISTERED) == []
    assert len(record["result"]["records"]) == 36


def _set(path, value):
    def apply(record):
        target = record
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return apply


def _run(i, path, value):
    return lambda record: _set(path, value)(record["result"]["records"][i])


STRUCTURE = {
    "seeds": _set(("config", "seeds"), [1, 2]),
    "bits": _set(("config", "conditions", "scale6", "bits"), 5),
    "paths": _set(("config", "transport", "paths"), 256),
    "design": _set(("config", "design", "p"), 4),
    "lp": _set(("config", "lp", "solver"), "ipm"),
    "size": _set(("config", "workloads", "ring", "size"), 50.0e6),
    "missing run": lambda r: r["result"]["records"].pop(3),
    "duplicate run": lambda r: r["result"]["records"].append(copy.deepcopy(r["result"]["records"][0])),
    "order": lambda r: r["result"]["records"].insert(0, r["result"]["records"].pop(2)),
    "unplanned slot run": lambda r: r["result"]["records"].append(
        copy.deepcopy(r["result"]["records"][0]) | {"condition": "slots6", "interpretation": "slots", "bits": 6}),
    "missing static": lambda r: r["result"]["statics"].pop(),
    "file off its rule": lambda r: _set(("conditions", "scale7", "matches_rule"), False)(r["result"]["statics"][1]),
    "q16 != scale16": lambda r: _set(("conditions", "scale16", "table_sha256"), "x")(r["result"]["statics"][0]),
    "static interpretation": lambda r: _set(("conditions", "scale6", "interpretation"), "slots")(r["result"]["statics"][0]),
    "stored trigger": _set(("result", "slot_trigger", "slots6", "fires"), True),
    "run bits": _run(2, ("bits",), 5),
    "run lb": _run(1, ("lb",), "reps"),
    "run size": _run(1, ("hosts",), 1024),
}


@pytest.mark.parametrize("name", STRUCTURE)
def test_problems_catch_each_structural_corruption(name):
    record = good_record()
    STRUCTURE[name](record)
    assert g.problems(record, g.REGISTERED), name


INVALID = {
    "illegal": _run(5, ("forwarding", "illegal"), 1),
    "off support": _run(5, ("forwarding", "off_support"), 2),
    "untraced": _run(5, ("forwarding", "untraced"), 1),
    "unfinished": _run(5, ("completion", "unfinished"), 3),
    "weights sha": _run(5, ("inputs", "weights_sha256"), "deadbeef"),
    "table sha": _run(5, ("inputs", "table_sha256"), "deadbeef"),
}


@pytest.mark.parametrize("name", INVALID)
def test_run_issues_exclude_each_invalid_run(name):
    record = good_record()
    INVALID[name](record)
    r = record["result"]["records"][5]
    assert g.run_issues(r, g._static_of(record, r))
    assert (r["workload"], r["seed"], r["condition"]) not in g.valid_times(record)
    assert len(g.valid_times(record)) == 23


def test_a_non_optimal_lp_excludes_every_run_of_its_cell():
    record = good_record()
    record["result"]["statics"][0]["lp_status"] = "Time limit reached"
    times = g.valid_times(record)
    assert len(times) == 20 and not any(k[:2] == ("ring", 1) for k in times)


def times(d6, d7, noise, workloads=g.WORKLOADS, seeds=g.SEEDS):
    t = {}
    for w in workloads:
        for i, s in enumerate(seeds):
            t[w, s, "q16"] = 1.0
            t[w, s, "scale17"] = 1.0 + noise[i]
            t[w, s, "scale6"] = d6[i]
            t[w, s, "scale7"] = d7[i]
    return t


def test_verdict_labels_and_overall_word():
    cells, overall = g.verdict(times([1.00, 1.02, 1.03], [1.06, 1.06, 1.07], [0.01, -0.01, 0.0]))
    assert cells[6, "ring"]["label"] == "PRESERVED" and cells[6, "ring"]["flags"] == ""
    assert cells[7, "ring"]["label"] == "DEGRADED" and overall == {6: "PRESERVED", 7: "DEGRADED"}
    cells, overall = g.verdict(times([1.04, 1.04, 1.04], [1.0, 1.0, 1.0], [0.0, 0.0, 0.0]))
    assert cells[6, "all_to_all"]["label"] == "MARGINAL" and overall[6] == "MARGINAL"


def test_verdict_flags_a_crossing_seed_range_and_large_rehash_noise():
    cells, _ = g.verdict(times([1.00, 1.01, 1.06], [1.0, 1.0, 1.0], [0.0, 0.04, 0.0]))
    assert cells[6, "ring"]["label"] == "PRESERVED"  # mean 1.0233
    assert "seed range crosses" in cells[6, "ring"]["flags"] and "noise" in cells[6, "ring"]["flags"]
    assert "seed range" not in cells[7, "ring"]["flags"] and "noise" in cells[7, "ring"]["flags"]
    cells, _ = g.verdict(times([1.02, 1.04, 1.06], [1.0, 1.0, 1.0], [0.0, 0.01, 0.0]))
    assert cells[6, "ring"]["label"] == "MARGINAL" and cells[6, "ring"]["flags"] == " (seed range crosses)"


def test_verdict_needs_two_paired_seeds():
    t = times([1.0, 1.0, 1.0], [1.0, 1.0, 1.0], [0.0, 0.0, 0.0])
    del t["ring", 1, "scale6"], t["ring", 2, "q16"]
    cells, overall = g.verdict(t)
    assert cells[6, "ring"]["label"] == "INCOMPLETE" and overall[6] == "INCOMPLETE"
    assert cells[7, "ring"]["label"] == "PRESERVED"  # seeds 1 and 3 remain paired for 7 bits


def test_u5_clause_reads_against_the_stored_tree():
    u5 = {"records": []}
    for w, tree, reps in (("ring", 1.16, 1.60), ("all_to_all", 1.105, 1.62)):
        for s in g.SEEDS:
            u5["records"] += [{"fabric": "fat_tree", "workload": w, "mode": m, "seed": s,
                               "completion": {"t_over_nic": tree + (0.01 if m == "oblivious" else 0)}}
                              for m in ("oblivious", "reps")]
            u5["records"].append({"fabric": "rng", "workload": w, "mode": "reps", "seed": s,
                                  "completion": {"t_over_nic": reps}})
    t = times([1.30, 1.30, 1.30], [1.10, 1.10, 1.10], [0.0, 0.0, 0.0])
    clause = g.u5_clause(t, u5)
    assert clause[7]["holds"] and not clause[6]["holds"]
    assert clause[6]["ring"]["ratio"] == pytest.approx(1.30 / 1.16)
    assert clause[16]["ring"]["w"] and clause[16]["all_to_all"]["absolute"]


def test_provenance_reports_a_changed_control():
    u5 = {"statics": [{"fabric": "rng", "workload": "ring", "seed": 1,
                       "phases": [{"lp_r": 0.7, "split_r": {"oracle": 0.70001}}]}],
          "records": [{"fabric": "rng", "workload": "ring", "mode": "oracle", "seed": 1,
                       "completion": {"t_over_nic": 1.12}, "sim": {"events": 10}}]}
    statics = [{"workload": "ring", "seed": 1, "lp_r": 0.7, "full_r": 0.70001}]
    assert g.provenance_lp(statics, u5)[0]["match"]
    statics[0]["full_r"] = 0.70002
    assert not g.provenance_lp(statics, u5)[0]["match"]
    run = {"workload": "ring", "seed": 1, "condition": "q16", "completion": {"t_over_nic": 1.12}, "sim": {"events": 11}}
    assert not g.provenance_control([run], u5)[0]["match"]
