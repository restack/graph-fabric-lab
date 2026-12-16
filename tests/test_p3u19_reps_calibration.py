"""P3-U19: parsers, input integrity, fabric equivalence and the registered verdict rules.

Mutation cases change one input (a recorded value, a parameter, a link, a host, a run) and check
that the matching check or rule reacts. The two simulator smoke tests run with -end 1, before any
connection can finish, and pin the static values the plan registered (phase3/notes/u19.md 1.4)
and the 1 ps RTT rounding found by the pre-measurement pilot.
"""

import copy
import math
import subprocess
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import htsim_export as hx
from rnglab import shortest
from rnglab.experiments import reps_calibration as rc
from rnglab.experiments.fabric_lp import _fabric
from rnglab.topology import from_edges

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "experiments" / "p3u19-reps-calibration.yaml").read_text())
UPSTREAM = hx.HTSIM_DIR / "src"
needs_upstream = pytest.mark.skipif(not (UPSTREAM / ".git").exists(), reason="run third_party/uet-htsim/build.sh")
needs_binaries = pytest.mark.skipif(
    not all((ROOT / b["path"]).exists() for b in CONFIG["binaries"].values()),
    reason="run scripts/p3u19_build_upstream.sh")


@pytest.fixture(scope="module")
def fabric():
    topo, routing = _fabric(CONFIG["fabric"], 0)
    return topo, routing, hx.hosts_per_switch(topo, CONFIG["fabric"]["hosts_per_switch"])


def upstream_text(name: str) -> str:
    return rc.upstream_bytes(CONFIG, name, CONFIG["upstream"]["recorded_commit"]).decode()


# ---------------------------------------------------------------- inputs


@needs_upstream
def test_registered_experiments_are_upstreams():
    record, spec = rc.parse_record(upstream_text("record")), rc.parse_spec(upstream_text("spec"))
    assert rc.compare_registered(CONFIG, record, spec) == []
    assert [r["tail_us"] for r in record] == [e["recorded"]["tail_us"] for e in CONFIG["experiments"]]
    assert all(s["tail_target_us"] == 220 for s in spec)
    assert rc.check_sources(CONFIG)["ok"]


@needs_upstream
@pytest.mark.parametrize("mutate", [
    lambda c: c["experiments"][6]["recorded"].__setitem__("tail_us", 208.24),
    lambda c: c["experiments"][0]["recorded"].__setitem__("rtx", 627),
    lambda c: c["experiments"][2]["params"].__setitem__(-1, 64),
    lambda c: c["experiments"].insert(0, c["experiments"].pop(2)),
    lambda c: c["experiments"][9].__setitem__("name", "Large permutation, mixed (1024 nodes)"),
])
def test_registered_table_rejects_any_change(mutate):
    config = copy.deepcopy(CONFIG)
    mutate(config)
    record, spec = rc.parse_record(upstream_text("record")), rc.parse_spec(upstream_text("spec"))
    assert rc.compare_registered(config, record, spec)


@needs_upstream
def test_sources_reject_a_wrong_digest():
    config = copy.deepcopy(CONFIG)
    config["upstream"]["files"]["matrix"]["sha256"] = "0" * 64
    checked = rc.check_sources(config)
    assert not checked["ok"] and any("matrix" in p for p in checked["problems"])


def test_parse_record_reads_validate_py_output():
    text = ("Using binary: ./htsim_uec\n\n\nExperiment: X (1024 nodes) \n=====\n"
            "Running ./htsim_uec -tm m.cm -sender_cc_only -paths 128 \n"
            "[FAIL] Tail FCT 221.895 us above the target of 220 us\n[PASS] Connection count 1024\n"
            "FCT Spread 167.573 -> 221.895 ratio 1.3241691680640677\n"
            "Summary: New: 501760 Rtx: 0 RTS: 0 Bounced: 0 ACKs: 187792 NACKs: 0 Pulls: 0 sleek_pkts: 0\n")
    [row] = rc.parse_record(text)
    assert row["name"] == "X (1024 nodes)" and row["tail_us"] == 221.895 and row["min_us"] == 167.573
    assert row["command"] == ["./htsim_uec", "-tm", "m.cm", "-sender_cc_only", "-paths", "128"]
    assert row["summary"]["acks"] == 187792 and row["connections_ok"]


def test_parse_uec_orders_by_source_and_reads_the_summary():
    text = ("Flow Uec_5_9 flowId 2 uecSrc 5 finished at 170.25 total messages 1 total packets 490 RTS 0\n"
            "noise\nFlow Uec_1_3 flowId 1 uecSrc 1 finished at 199.5 total messages 1 total packets 490\n"
            "New: 980 Rtx: 3 RTS: 0 Bounced: 0 ACKs: 400 NACKs: 3 Pulls: 0 sleek_pkts: 0\n")
    parsed = rc.parse_uec(text)
    assert parsed["src"].tolist() == [1, 5] and parsed["fct_us"].tolist() == [199.5, 170.25]
    assert parsed["summary"]["rtx"] == 3 and parsed["first_line_us"] == 170.25 and parsed["last_line_us"] == 199.5


@pytest.mark.parametrize("text", [
    "Flow Uec_1_3 flowId 1 uecSrc 1 finished at 1 total messages 1\n"
    "Flow Uec_1_4 flowId 2 uecSrc 1 finished at 2 total messages 1\n"
    "New: 1 Rtx: 0 RTS: 0 Bounced: 0 ACKs: 1 NACKs: 0 Pulls: 0 sleek_pkts: 0\n",
    "Flow Uec_1_3 flowId 1 uecSrc 1 finished at 1 total messages 2\n"
    "New: 1 Rtx: 0 RTS: 0 Bounced: 0 ACKs: 1 NACKs: 0 Pulls: 0 sleek_pkts: 0\n",
    "Flow Uec_1_3 flowId 1 uecSrc 1 finished at 1 total messages 1\n",
])
def test_parse_uec_rejects_duplicates_messages_and_missing_summary(text):
    with pytest.raises(ValueError):
        rc.parse_uec(text)


# ---------------------------------------------------------------- fabric


def test_fabric_is_upstreams_fat_tree(fabric):
    topo, routing, hosts = fabric
    checked = rc.check_fabric(topo, routing, hosts, CONFIG["fabric"])
    assert checked == {"ok": True, "problems": [], "switches": 320, "links": 2048, "hosts": 1024}


def test_fabric_check_catches_a_rewired_link(fabric):
    topo, _, hosts = fabric
    edges = rc._edges(topo).copy()
    core_links = np.flatnonzero(edges[:, 1] >= 256)
    a, b = core_links[0], core_links[-1]  # swap the cores of two aggregation uplinks
    edges[[a, b], 1] = edges[[b, a], 1]
    mutated = from_edges(topo.n, edges, endpoint=topo.endpoint, capacity=topo.capacity, meta=topo.meta)
    checked = rc.check_fabric(mutated, shortest.build(mutated), hosts, CONFIG["fabric"])
    assert not checked["ok"] and any("links differ" in p for p in checked["problems"])


def test_fabric_check_catches_moved_hosts(fabric):
    topo, routing, hosts = fabric
    moved = hx.Hosts(switch=np.roll(hosts.switch, 1), speed=hosts.speed)
    assert any("ToR-major" in p for p in rc.check_fabric(topo, routing, moved, CONFIG["fabric"])["problems"])


def test_fabric_check_catches_a_narrowed_ecmp_set(fabric):
    topo, routing, hosts = fabric
    next_hop = routing.next_hop.copy()
    row = routing.dst_index[100]
    next_hop[row, 0, 1:] = -1  # ToR 0 keeps one of its eight uplinks towards ToR 100
    narrowed = type(routing)(level=routing.level, next_hop=next_hop, first_hop=routing.first_hop,
                             dst_index=routing.dst_index, meta=routing.meta)
    assert any("next-hop" in p for p in rc.check_fabric(topo, narrowed, hosts, CONFIG["fabric"])["problems"])


def test_core_relabelling_is_a_bijection():
    edges = rc.upstream_edges(16)
    cores = np.unique(edges[edges[:, 1] >= 256, 1])
    assert cores.tolist() == list(range(256, 320)) and len(edges) == 2048


# ---------------------------------------------------------------- statistics and rules


def test_fct_stats_and_digest():
    fct = np.array([170.0, np.nan, 200.0, 180.0])
    s = rc.fct_stats(fct, 4)
    assert s["finished"] == 3 and s["tail_us"] == 200.0 and s["min_us"] == 170.0 and s["median_us"] == 180.0
    assert math.isclose(s["spread_ratio"], 200 / 170)
    src = np.arange(4)
    assert rc.fct_digest(fct, src) == rc.fct_digest(fct.copy(), src)
    assert rc.fct_digest(fct, src) != rc.fct_digest(fct + np.array([0, 0, 0.001, 0]), src)
    assert rc.fct_stats(np.array([np.nan]), 1)["finished"] == 0


def test_welch_interval():
    g, u = np.array([103.0, 104.0, 105.0]), np.array([99.0, 100.0, 101.0])
    d, (lo, hi) = rc.welch(g, u)
    assert math.isclose(d, 0.04) and lo < 0.04 < hi and lo > 0
    assert rc.welch(np.array([1.0, 1.0]), np.array([1.0, 1.0])) == (0.0, (0.0, 0.0))


@pytest.mark.parametrize("d, word", [(0.0, "PASS"), (0.03, "PASS"), (-0.0301, "NEAR"), (0.06, "NEAR"),
                                     (0.0601, "FAIL"), (-0.2, "FAIL")])
def test_c1_bands(d, word):
    assert rc.c1_word(d, (d, d), CONFIG["gates"])["word"] == word


def test_c1_marks_intervals_across_a_band_edge():
    gates = CONFIG["gates"]
    assert rc.c1_word(0.02, (0.01, 0.035), gates)["in_noise"]
    assert not rc.c1_word(0.02, (0.01, 0.025), gates)["in_noise"]


def synthetic_runs(graph_scale=1.0, drop=None, unfinished=None, l0_tail=None):
    """Runs shaped like run()'s record: upstream tails 200 + seed noise, graph tails scaled."""
    runs = []
    for e in CONFIG["experiments"]:
        rec = e["recorded"]
        for layer in ("L0", "L1"):
            tail = l0_tail if (layer == "L0" and l0_tail and e["key"] == "reps") else rec["tail_us"]
            runs.append(run_row(layer, e["key"], None, tail, rec["min_us"],
                                {k: rec.get(k, 0) for k in rc.SUMMARY_KEYS}, f"{e['key']}-13"))
    base = {"oblivious": 212.0, "bitmap": 201.0, "reps": 206.0, "mixed": 200.0}
    for seed in CONFIG["seeds"]:
        for k in CONFIG["calibrated"]:
            noise = 2.0 * math.sin(seed * 1.7 + len(k))
            u_tail = base[k] + noise
            rec = rc.experiment(CONFIG, k)["recorded"]
            if seed == 13:  # the recorded command line again, now with -seed 13
                row = run_row("L1b", k, seed, rec["tail_us"], rec["min_us"],
                              {s: rec.get(s, 0) for s in rc.SUMMARY_KEYS}, f"{k}-13")
            else:
                row = run_row("L1b", k, seed, u_tail, 168.0, {"new": 1}, f"{k}-{seed}")
            runs.append(row)
            g = run_row("L2", k, seed, (base[k] + 2.0 * math.cos(seed * 1.3 + len(k))) * graph_scale, 168.0, None,
                        f"g-{k}-{seed}")
            if unfinished == (k, seed):
                g["stats"]["finished"] = 1023
            if drop != (k, seed):
                runs.append(g)
    runs.append(run_row("D", "reps", 1, 0, 0, None, "g-reps-1"))
    for r in runs:
        if r["layer"] in ("L2", "D"):
            r["events"] = 7
    return runs



def run_row(layer, key, seed, tail, low, summary, digest):
    return {"layer": layer, "experiment": key, "seed": seed, "fct_sha256": digest, "summary": summary,
            "binary": {"L0": "recorded", "L1": "pinned", "L1b": "pinned"}.get(layer, "graph"),
            "stats": {"connections": 1024, "finished": 1024, "tail_us": tail, "min_us": low,
                      "median_us": (tail + low) / 2, "p99_us": tail, "spread_ratio": tail / low if low else 1.0}}


def test_verdicts_on_matching_distributions():
    v = rc.verdicts(synthetic_runs(), CONFIG)
    assert v["reproduction"]["L0"]["ok"] and v["reproduction"]["L1"]["ok"]
    assert v["determinism"] == {"seed13_equals_default": True, "graph_rerun_identical": True}
    assert all(row["c1"]["word"] == "PASS" for row in v["calibration"].values())
    assert v["overall"] == "CALIBRATED"
    assert v["calibration"]["oblivious"]["c4"] is None and v["calibration"]["reps"]["c4"]["ok"]


@pytest.mark.parametrize("scale, overall", [(1.045, "PARTLY"), (1.08, "NOT CALIBRATED"), (0.92, "NOT CALIBRATED")])
def test_verdicts_follow_the_registered_bands(scale, overall):
    assert rc.verdicts(synthetic_runs(graph_scale=scale), CONFIG)["overall"] == overall


def test_missing_or_unfinished_runs_are_invalid_not_dropped():
    v = rc.verdicts(synthetic_runs(drop=("reps", 7)), CONFIG)
    assert v["calibration"]["reps"]["c1"]["word"] == "INVALID" and v["overall"] == "UNRESOLVED"
    v = rc.verdicts(synthetic_runs(unfinished=("bitmap", 3)), CONFIG)
    assert v["calibration"]["bitmap"]["invalid"] and v["overall"] == "UNRESOLVED"


def test_reproduction_flags_a_different_recorded_value():
    v = rc.verdicts(synthetic_runs(l0_tail=208.24), CONFIG)
    assert not v["reproduction"]["L0"]["ok"] and v["reproduction"]["L0"]["rows"]["reps"]["differs"]
    assert v["reproduction"]["L1"]["ok"]


def test_plan_has_181_runs_in_registered_order():
    plan = rc.jobs(CONFIG)
    assert len(plan) == 10 + 10 + 80 + 80 + 1
    assert [j["layer"] for j in plan[:20]] == ["L0"] * 10 + ["L1"] * 10
    assert plan[20] == {"layer": "L1b", "experiment": "oblivious", "seed": 1, "repeat": 0}
    assert plan[-1] == {"layer": "D", "experiment": "reps", "seed": 1, "repeat": 1}
    assert {e["key"] for e in CONFIG["experiments"] if e["graph_lb"]} == set(CONFIG["calibrated"])


def test_graph_args_spell_the_recorded_command():
    args = rc.graph_args(CONFIG, rc.experiment(CONFIG, "reps"), 4)
    assert args == ["-transport", "uec", "-lb", "reps", "-paths", "128", "-end_us", "1000", "-seed", "4",
                    "-linkspeed_gbps", "100", "-mtu", "4150"]


def test_static_check_is_exact_and_reports_relative_gaps():
    line = "Initializing static NSCC parameters: _network_rtt=14022720 _alpha=0.00159158 _qa_gate=2^3"
    base = {"rtt_ps": 14022720, "bdp_pkt": 43, "queue_bytes": 178450, "mtu": 4150, "linkspeed_bps": 100000000000,
            "nscc_static": line, "ecn": [[37350, 145250]]}
    graph, pinned = {**base, "binary": "graph"}, {**base, "binary": "pinned"}
    assert rc.static_check([graph, pinned], CONFIG)["ok"]
    off = {**graph, "rtt_ps": 14022719, "nscc_static": line.replace("14022720", "14022719")}
    checked = rc.static_check([off, pinned], CONFIG)
    assert not checked["ok"] and math.isclose(checked["nscc_relative"]["_network_rtt"], 1 / 14022720)
    assert "_qa_gate" not in checked["nscc_relative"]


# ---------------------------------------------------------------- simulators, before any connection finishes


@needs_binaries
def test_both_simulators_derive_the_registered_statics(tmp_path, fabric):
    topo, routing, hosts = fabric
    matrix = rc.upstream_path(CONFIG, "matrix")
    hx.write_graph(tmp_path / "graph.txt", topo, routing, hosts)
    args = rc.graph_args(CONFIG, rc.experiment(CONFIG, "reps"), 1)
    args[args.index("-end_us") + 1] = "1"
    graph = [str(ROOT / CONFIG["binaries"]["graph"]["path"]), "-graph", str(tmp_path / "graph.txt"), "-tm",
             str(matrix), "-o", str(tmp_path / "out.txt"), "-stdout", str(tmp_path / "console.txt")] + args
    subprocess.run(graph, check=True, capture_output=True)
    res = hx.parse(tmp_path / "out.txt")
    console = (tmp_path / "console.txt").read_text()
    assert (res.header["bdp_pkt"], res.header["queue_bytes"], res.header["mtu"]) == (43, 178450, 4150)
    assert res.header["rtt_ps"] == 14022719  # one ps under upstream's 14022720 (pilot P3)
    assert rc.ECN_LINE.findall(console) == [("37350", "145250")]
    assert np.all(res.finish_ps == -1)

    upstream = [str(ROOT / CONFIG["binaries"]["pinned"]["path"]), "-tm", str(matrix)] + [
        "1" if p == 1000 else str(p) for p in rc.experiment(CONFIG, "reps")["params"]]
    out = subprocess.run(upstream, check=True, capture_output=True, text=True, cwd=tmp_path).stdout
    assert "network_max_unloaded_rtt 14.0227" in out and "Tier 0 QueueSize Down 178450 bytes" in out
    assert rc.ECN_LINE.findall(out) == [("37350", "145250")]
    assert "finished at" not in out
    gaps = rc.nscc_pairs(rc._first(rc.NSCC_STATIC, console), rc._first(rc.NSCC_STATIC, out))
    assert max(abs(a - b) / abs(b) for a, b in gaps.values() if b) < 1e-4


# ---------------------------------------------------------------- process accounting


@pytest.mark.skipif(not rc.TIME.exists(), reason="needs GNU time at /usr/bin/time")
def test_spawn_reports_the_simulators_own_peak_not_the_parents(tmp_path):
    """wait4 keeps the forked Python image's ru_maxrss across execve; GNU time does not (pilot in u19 2.6)."""
    wall, inherited, code, out, own = rc.spawn(["/bin/echo", "hi"], tmp_path, 10)
    assert code == 0 and out == "hi\n" and wall < 10
    assert own is not None and own < 20_000 < inherited


def test_spawn_timeout_kills_the_whole_session(tmp_path):
    marker = tmp_path / "alive"
    script = f"sleep 0.5; touch {marker}"
    with pytest.raises(TimeoutError):
        rc.spawn(["/bin/sh", "-c", script], tmp_path, 0.1)
    subprocess.run(["sleep", "0.8"])
    assert not marker.exists()
