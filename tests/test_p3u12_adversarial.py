"""P3-U12: the adversarial audit solves P3-U1's LP, realizes its split, and certifies overload exactly."""

import importlib.util
import json
import logging
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse
import scipy.sparse.csgraph
import yaml

from rnglab import oversub
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import permutation_audit as pa

ROOT = Path(__file__).resolve().parents[1]
IPM = {"solver": "ipm", "tolerance": 1e-9, "threads": 1, "time_limit": 3600}
# 512 GPUs on 32-port switches, rail placement. 40 ToRs: c 12-13, d 19, the counting matrix overloads.
# 64 ToRs: c 8, d 24, it fits.
OVER, FITS = 40, 64


@pytest.fixture(scope="module")
def gate():
    return _load(ROOT / "scripts" / "gate_units" / "p3u12.py", "p3u12_gate")


def _load(path: Path, name: str):
    module_spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return module


verifier = _load(ROOT / "scripts" / "p3u12_verify_certificates.py", "p3u12_verify")


def spec(tors: int, seed: int = 1, index: int = 0) -> dict:
    cand = pa._candidate({"gpus": 512, "ports": 32, "placement": "rail", "tors": tors, "h": 4})
    return ns._cand_fields(cand) | {"p": 4, "h": 4, "kind": "counting", "seed": seed, "index": index}


def instance(tors: int, seed: int = 1, index: int = 0):
    s = spec(tors, seed, index)
    topo, routing, adj, cn = aa.fabric(s)
    return s, topo, routing, adj, cn, aa.matrix(s, topo, adj, cn)


def certify(topo, routing, tr, lengths):
    dist = aa.distances(topo, routing, lengths)
    pair = aa.first_hop_distances(topo, lengths, dist, tr.src, routing.dst_index[tr.dst])
    return aa.bound(aa.integer_demand(tr, topo.capacity), pair, topo, lengths), dist


@pytest.mark.parametrize("tors", [OVER, FITS])
def test_solve_is_oversubs_lp_and_the_split_is_lp_splits(tors):
    _, topo, routing, _, _, tr = instance(tors)
    result, x, c, point_index, duals, info = aa.solve(topo, routing, tr, **IPM)
    assert result.r == oversub.lp(topo, routing, tr, **IPM).r and result.status == "Optimal"
    _, split = oversub.lp_split(topo, routing, tr, **IPM)
    want = oversub.split_load(topo, routing, tr, split).arc_load
    assert np.allclose(aa.realized_load(topo, routing, c, x, point_index), want, rtol=0, atol=1e-12)
    assert duals.size == topo.nbr.size and info["dual_valid"]


@pytest.mark.parametrize("tors", [OVER, FITS])
def test_certificate_bounds_every_split_and_meets_the_lp_at_its_optimum(tors):
    _, topo, routing, _, _, tr = instance(tors)
    result, *_, duals, _ = aa.solve(topo, routing, tr, **IPM)
    lengths = aa.lengths_from_duals(duals, 1, 16)
    b, _ = certify(topo, routing, tr, lengths)
    assert b["r_lb"] <= result.r <= b["r_lb"] * (1 + 1e-4)
    rng = np.random.default_rng(5)
    for _ in range(5):  # any nonnegative lengths give a valid bound
        b, _ = certify(topo, routing, tr, rng.integers(0, 50, topo.nbr.size))
        assert b["r_lb"] <= result.r * (1 + 1e-9)


def test_overload_is_proved_on_the_small_design_and_not_on_the_large_one():
    for tors, proved in ((OVER, True), (FITS, False)):
        _, topo, routing, _, _, tr = instance(tors)
        *_, duals, _ = aa.solve(topo, routing, tr, **IPM)
        b, _ = certify(topo, routing, tr, aa.lengths_from_duals(duals, 1, 16))
        assert aa.above(b["num"], b["den"], 1e-4) is proved


def test_distances_are_dijkstra_on_each_pointing_dag():
    _, topo, routing, _, _, _ = instance(OVER)
    lengths = np.random.default_rng(2).integers(0, 9, topo.nbr.size)
    dist = aa.distances(topo, routing, lengths)
    n = topo.n
    for row, t in enumerate(routing.destinations):
        u, j = np.nonzero(routing.next_hop[row] >= 0)
        v = routing.next_hop[row][u, j]
        # Reversed arcs, so Dijkstra from t is the distance to t; 1e-9 keeps zero-length arcs stored.
        w = lengths[aa.arc_index(topo, u, v)].astype(np.float64) + 1e-9
        want = scipy.sparse.csgraph.dijkstra(scipy.sparse.csr_array((w, (v, u)), shape=(n, n)), indices=t)
        ok = np.isfinite(want)
        assert ok.all() and np.allclose(dist[row], want, rtol=0, atol=1e-6)


def test_dual_adversary_is_a_class_derangement_at_least_as_hard_under_its_lengths():
    _, topo, routing, _, _, tr = instance(FITS)
    *_, duals, _ = aa.solve(topo, routing, tr, **IPM)
    lengths = aa.lengths_from_duals(duals, 1, 16)
    own, dist = certify(topo, routing, tr, lengths)
    pairs = aa.all_pair_distances(topo, routing, lengths, dist)
    assert np.array_equal(pairs[tr.src, routing.dst_index[tr.dst]],
                          aa.first_hop_distances(topo, lengths, dist, tr.src, routing.dst_index[tr.dst]))
    sigma = aa.dual_adversary(topo.capacity, pairs, routing.dst_index)
    nodes = np.arange(topo.n)
    aa.check_permutation(nodes, sigma, topo.capacity)
    adv = aa.bound(topo.capacity.astype(np.int64), pairs[nodes, routing.dst_index[sigma]], topo, lengths)
    assert adv["num"] * own["den"] >= own["num"] * adv["den"]
    lp = oversub.lp(topo, routing, pa._traffic(nodes, sigma, np.ones(topo.n), "adversary"), **IPM)
    assert lp.r >= adv["r_lb"] * (1 - 1e-9)


def test_matrices_are_permutation_audits_counting_draws():
    s, topo, routing, adj, cn, tr = instance(OVER, seed=2, index=1)
    want = pa._matrix({"kind": "counting", "seed": 2, "index": 1}, topo, adj, cn)
    assert np.array_equal(tr.src, want.src) and np.array_equal(tr.dst, want.dst)
    again = cb.counting_permutation(adj, cn, topo.capacity, np.random.default_rng([2, cb.COUNTING, 1]))
    assert np.array_equal(tr.dst[np.argsort(tr.src)], again)
    aa.check_permutation(tr.src, tr.dst, topo.capacity)
    assert sorted(np.unique(topo.capacity)) == [12, 13]


def test_an_explicit_permutation_is_the_same_matrix():
    s, topo, routing, adj, cn, tr = instance(OVER, seed=1, index=2)
    again = aa.matrix(s | {"kind": "search", "sigma": aa.pack(aa.sigma_of(tr), aa.SIGMA_DTYPE)}, topo, adj, cn)
    assert aa.traffic_sha(again, topo.capacity) == aa.traffic_sha(tr, topo.capacity)
    with pytest.raises(ValueError):
        aa.matrix(s | {"sigma": aa.pack(np.arange(topo.n), aa.SIGMA_DTYPE)}, topo, adj, cn)


def test_exact_threshold_and_packing():
    assert not aa.above(10001, 10000, 1e-4) and aa.above(100011, 100000, 1e-4)
    assert aa.above(10001, 10000, 0) and not aa.above(1, 1, 0) and not aa.above(1, 0, 0)
    values = np.array([0, 3, 65535, 7])
    assert np.array_equal(aa.unpack(aa.pack(values, np.uint16), np.uint16), values)
    lengths = aa.lengths_from_duals(np.array([-1.0, 0.0, 0.5, 2.0]), 1, 4)
    assert lengths.tolist() == [0, 0, 3, 15] and aa.lengths_from_duals(np.zeros(3), 1, 4) is None


@pytest.mark.parametrize("lp, cert, want", [
    ({"status": "Optimal", "verify_ok": True, "r_feasible": 0.99, "r_split": 1.0001}, None, "pass"),
    ({"status": "Optimal", "verify_ok": True, "r_feasible": 0.99, "r_split": 1.00011}, None, "fail_unproven"),
    ({"status": "Optimal", "verify_ok": True, "r_feasible": 1.02, "r_split": 1.02}, {"num": 102, "den": 100},
     "proven_overload"),
    ({"status": "Optimal", "verify_ok": True, "r_feasible": 1.02, "r_split": 1.02}, {"num": 100005, "den": 100000},
     "fail_unproven"),
    ({"status": "Time limit reached", "verify_ok": True, "r_feasible": 0.9, "r_split": 0.9}, None, "unresolved"),
    ({"status": "Time limit reached", "verify_ok": True, "r_feasible": 1.1, "r_split": 1.1}, {"num": 11, "den": 10},
     "proven_overload"),
    ({"status": aa.KILLED, "r_feasible": None}, None, "unresolved"),
    ({"status": "Optimal", "verify_ok": False, "r_feasible": 0.9, "r_split": 0.9}, None, "unresolved"),
    ({"status": "Optimal", "verify_ok": True, "r_feasible": 0.9, "r_split": 0.9}, {"num": 11, "den": 10},
     "inconsistent"),
    (None, None, "not_run"),
])
def test_classify(lp, cert, want, gate):
    assert aa.classify(lp, cert, 1e-4) == want
    assert gate.expected_class({"lp": lp, "certificate": cert}, 1e-4) == want


def test_verdict_order(gate):
    cases = [(["pass"] * 9, "pass_sample"), (["pass", "not_run"], "unresolved"),
             (["pass", "unresolved", "fail_unproven"], "fail"),
             (["unresolved", "proven_overload", "fail_unproven"], "proven_fail"),
             (["proven_overload", "inconsistent"], "inconsistent")]
    for classes, want in cases:
        assert aa.verdict(classes) == want == gate.expected_verdict(classes)


def test_registered_config_reads_the_p3u8_131072_design():
    config = yaml.safe_load((ROOT / "experiments/p3u12-adversarial-131072.yaml").read_text())
    assert config["kind"] == "adversarial_audit" and config["seeds"] == [1, 2, 3]
    assert config["adversarial"] == {"counting": 3} and config["pass_tolerance"] == 1e-4
    assert config["lp"] == {"solver": "pdlp", "tolerance": 1e-5, "threads": 1, "time_limit": 3600}
    assert config["workers"] == 3 and config["budget"]["process_s"] <= 3600
    des = aa.design({**config, "source": str(ROOT / config["source"])})
    assert {k: des[k] for k in ("n", "d", "c_lo", "c_hi", "count_hi", "p", "h")} == \
        {"n": 4176, "d": 96, "c_lo": 31, "c_hi": 32, "count_hi": 1616, "p": 96, "h": 4}
    assert des["routing_sha"] == {"1": "fadb19c16bee", "2": "269c8fe68d17", "3": "922306f85367"}
    jobs = aa.specs(config, des)
    assert [(j["index"], j["seed"]) for j in jobs[:4]] == [(0, 1), (0, 2), (0, 3), (1, 1)] and len(jobs) == 9


def small_source(tmp_path: Path, tors: int, seeds) -> tuple[dict, Path]:
    s = spec(tors)
    lps = []
    for seed in seeds:
        topo, routing, _, _ = aa.fabric(s | {"seed": seed})
        lps.append({k: s[k] for k in aa.FIELDS} | {"p": 4, "h": 4, "seed": seed, "routing_sha": aa.routing_sha(routing)})
    found = {k: s[k] for k in aa.FIELDS} | {"routing": {"p": 4, "h": 4}}
    record = {"run": "fake", "result": {"checks": [{"rng": "all_rail", "endpoints": 512, "ports": 32, "found": found}],
                                        "lps": lps}}
    path = tmp_path / "source.json"
    path.write_text(json.dumps(record))
    expect = {"endpoints": 512, "ports": 32, "placement": "rail"} | {k: s[k] for k in aa.FIELDS} | {"p": 4, "h": 4}
    config = {"source": str(path), "expect": expect, "seeds": list(seeds), "adversarial": {"counting": 2},
              "pass_tolerance": 1e-4, "workers": 2, "min_free_gb": 0, "memory_wait_s": 0, "lp": IPM,
              "budget": {"process_s": 600, "post_reserve_s": 60}, "certificate": {"scale_bits": 16},
              "dual_adversary": True, "search": {"rounds": 2}}
    return config, tmp_path / "run"


@pytest.mark.parametrize("tors, verdict", [(OVER, "proven_fail"), (FITS, "pass_sample")])
def test_run_classifies_every_matrix_end_to_end(tmp_path, tors, verdict):
    config, run_dir = small_source(tmp_path, tors, [1, 2])
    run_dir.mkdir()
    out = aa.run(config, logging.getLogger("test"), run_dir=run_dir)
    assert out["verdict"] == verdict and len(out["matrices"]) == 4 and not out["early_stop"]
    for row in out["matrices"]:
        lp, cert = row["lp"], row["certificate"]
        assert lp["status"] == "Optimal" and lp["traffic_sha"] == row["prepared"]["traffic_sha"]
        assert cert["r_lb"] <= lp["r"] * (1 + 1e-9) and row["adversary"]["r_lb"] >= cert["r_lb"] * (1 - 1e-12)
        assert row["prepared"]["r_count"] <= lp["r"] * (1 + 1e-9)
        assert row["prepared"]["hop_bound"]["r_lb"] <= lp["r"] * (1 + 1e-9)
        assert ("lengths" in row and row["lengths"] is not None) == (tors == OVER)
    if tors == OVER:  # every seed already holds a proof, so nothing is searched
        assert out["search"] == [] and out["counterexample_proven"]
    else:  # each seed searches until a permutation repeats or the rounds run out
        solved = [r for r in out["search"] if "class" in r]
        assert solved and {r["seed"] for r in out["search"]} == {1, 2}
        for r in solved:
            sigma = aa.unpack(r["sigma"], aa.SIGMA_DTYPE)
            topo, _, _, _ = aa.fabric(spec(tors, r["seed"]))
            aa.check_permutation(np.arange(topo.n), sigma, topo.capacity)
            assert r["lp"]["status"] == "Optimal" and r["certificate"]["r_lb"] <= r["lp"]["r_split"] * (1 + 1e-9)
            assert r["source"] in ("best_response", "mixture") and r["class"] in ("pass", "fail_unproven")
        counting = {m["prepared"]["sigma"] for m in out["matrices"] if m["seed"] == 1}
        assert all(r["sigma"] not in counting for r in solved if r["seed"] == 1)
    if tors == OVER:  # the stored lengths reproduce the certificate, also through the independent checker
        row = out["matrices"][0]
        s, topo, routing, _, _, tr = instance(tors, row["seed"], row["index"])
        b, _ = certify(topo, routing, tr, aa.unpack(row["lengths"], np.uint32))
        assert (b["num"], b["den"]) == (row["certificate"]["num"], row["certificate"]["den"])
        record = tmp_path / "result.json"
        record.write_text(json.dumps({"result": out}))
        assert verifier.main([str(record)]) == 0
        out["matrices"][1]["certificate"]["num"] += 1
        record.write_text(json.dumps({"result": out}))
        assert verifier.main([str(record)]) == 1
    (tmp_path / "run2").mkdir()
    again = aa.run(config, logging.getLogger("test"), run_dir=tmp_path / "run2", resume_from=run_dir)
    assert all(r["lp"].get("reused_from") == "run" for r in again["matrices"] + [r for r in again["search"]
                                                                                if "class" in r])
    assert [r["class"] for r in again["matrices"]] == [r["class"] for r in out["matrices"]]


def test_a_time_limit_stops_later_lps_and_memory_waits_stop_all(tmp_path, monkeypatch):
    config, run_dir = small_source(tmp_path, FITS, [1, 2])
    run_dir.mkdir()
    real = aa._stage
    calls = []

    def fake(stage, args, limit):
        if stage == "lp":
            calls.append(args["spec"]["seed"])
            return {"status": aa.KILLED, "wall_s": 1.0}
        return real(stage, args, limit)

    monkeypatch.setattr(aa, "_stage", fake)
    out = aa.run(config | {"workers": 1}, logging.getLogger("test"), run_dir=run_dir)
    assert calls == [1] and out["verdict"] == "unresolved" and out["search"] == []
    assert [r["class"] for r in out["matrices"]] == ["unresolved", "not_run", "not_run", "not_run"]
    assert "time limit" in out["early_stop"][0]

    monkeypatch.setattr(aa, "_stage", real)
    monkeypatch.setattr(aa, "mem_available_gb", lambda: 0.0)
    (tmp_path / "run3").mkdir()
    out = aa.run(config | {"min_free_gb": 1}, logging.getLogger("test"), run_dir=tmp_path / "run3")
    assert {r["class"] for r in out["matrices"]} == {"not_run"} and "MemAvailable" in out["early_stop"][0]


def test_design_rejects_a_routing_the_source_did_not_record(tmp_path):
    config, run_dir = small_source(tmp_path, FITS, [1])
    with pytest.raises(ValueError):
        aa.design(config | {"seeds": [1, 2]})
    with pytest.raises(ValueError):
        aa.design(config | {"expect": config["expect"] | {"n": 72}})


RUN = ROOT / "results/p3u12-adversarial-131072/20261215T075051Z-49cab77/result.json"


def gate_rows(gate, record) -> dict:
    rows = {}
    gate.check(lambda unit, name, ok, measured, target: rows.__setitem__(name, ok), lambda experiment: record, [])
    return rows


def _first(rows, status):
    return next(r for r in rows if r.get("lp") and r["lp"].get("status") == status)


def _drop_lp_sha(out):
    del _first(out["matrices"], "Optimal")["lp"]["traffic_sha"]


def _drop_unknown_lp_sha(out):
    del _first(out["matrices"], "Unknown")["lp"]["traffic_sha"]


def _other_lp_sha(out):
    _first(out["matrices"], "Optimal")["lp"]["traffic_sha"] = "000000000000"


def _drop_certificate_sha(out):
    del out["matrices"][0]["certificate"]["traffic_sha"]


def _other_certificate_sha(out):
    out["matrices"][4]["certificate"]["traffic_sha"] = out["matrices"][3]["prepared"]["traffic_sha"]


def _other_prepared_sigma(out):
    out["matrices"][2]["prepared"]["sigma"] = out["matrices"][5]["prepared"]["sigma"]


def _other_lp_routing(out):
    out["matrices"][1]["lp"]["routing_sha"] = "fadb19c16bee" if out["matrices"][1]["seed"] != 1 else "269c8fe68d17"


def _drop_lp_routing(out):
    del out["matrices"][7]["lp"]["routing_sha"]


def _lower_certificate_float(out):
    out["matrices"][0]["certificate"]["r_lb"] -= 1e-3


def _raise_certificate_fraction(out):
    out["matrices"][0]["certificate"]["num"] += 10**6  # class unchanged, but no longer r_lb


def _other_adversary_float(out):
    out["matrices"][6]["adversary"]["r_lb"] += 1e-6


def _other_proposal_fraction(out):
    next(r for r in out["search"] if r.get("proposal"))["proposal"]["den"] -= 1


def _drop_search_lp_sha(out):
    del _first(out["search"], "Optimal")["lp"]["traffic_sha"]


def _other_search_sigma(out):
    _first(out["search"], "Unknown")["sigma"] = out["matrices"][0]["prepared"]["sigma"]


def _other_search_certificate_sha(out):
    _first(out["search"], "Optimal")["certificate"]["traffic_sha"] = "000000000000"


def _other_search_routing(out):
    row = _first(out["search"], "Unknown")
    row["lp"]["routing_sha"] = "fadb19c16bee" if row["seed"] != 1 else "269c8fe68d17"


@pytest.mark.parametrize("tamper, broken", [
    (_drop_lp_sha, "nine registered counting matrices"),
    (_drop_unknown_lp_sha, "nine registered counting matrices"),
    (_other_lp_sha, "nine registered counting matrices"),
    (_drop_certificate_sha, "nine registered counting matrices"),
    (_other_certificate_sha, "nine registered counting matrices"),
    (_other_prepared_sigma, "nine registered counting matrices"),
    (_other_lp_routing, "design and routings are P3-U8's"),
    (_drop_lp_routing, "design and routings are P3-U8's"),
    (_lower_certificate_float, "certificates below realized splits"),
    (_raise_certificate_fraction, "certificates below realized splits"),
    (_other_adversary_float, "certificates below realized splits"),
    (_other_proposal_fraction, "certificates below realized splits"),
    (_drop_search_lp_sha, "search LPs follow the same rule"),
    (_other_search_sigma, "search LPs follow the same rule"),
    (_other_search_certificate_sha, "search LPs follow the same rule"),
    (_other_search_routing, "design and routings are P3-U8's"),
])
def test_gate_catches_a_tampered_record(gate, tamper, broken):
    record = json.loads(RUN.read_text())
    assert all(gate_rows(gate, record).values())
    tamper(record["result"])
    rows = gate_rows(gate, record)
    assert rows[broken] is False


def test_gate_keeps_the_recorded_run_at_nine_of_nine(gate):
    record = json.loads(RUN.read_text())
    rows = gate_rows(gate, record)
    assert len(rows) == 9 and all(rows.values())
    out = record["result"]
    assert out["verdict"] == "unresolved" and [r["class"] for r in out["matrices"]].count("pass") == 7
