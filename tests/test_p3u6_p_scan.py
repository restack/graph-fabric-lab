import logging

from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import p_scan

CONFIG = {"seeds": [1, 2], "matrices": 2, "workers": 2, "pass_tolerance": 1e-4,
          "lp": {"solver": "ipm", "tolerance": 1e-7},
          "design": {"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "h": 4}, "p": [1, 2, 8]}


def test_scan_names_the_smallest_p_whose_worst_lp_is_one_to_one():
    out = p_scan.run(CONFIG, logging.getLogger("test"))
    assert len(out["records"]) == 3 * 2 * 2
    for row in out["by_p"]:
        rs = [r for r in out["records"] if r["p"] == row["p"]]
        assert row["worst"] == max(r["r_feasible"] for r in rs)
        assert row["one_to_one"] == (row["worst"] <= 1 + 1e-4)
    ok = [row["p"] for row in out["by_p"] if row["one_to_one"]]
    assert out["smallest_one_to_one"] == (ok[0] if ok else None)


def test_scan_runs_p3u1s_job_on_the_design_candidate():
    out = p_scan.run(CONFIG | {"seeds": [1], "matrices": 1, "p": [8]}, logging.getLogger("test"))
    cand = ns.candidate(ns.Case("t", "rail", 256, 16, (4,), {}), 32)
    spec = ns._cand_fields(cand) | {"p": 8, "h": 4, "seed": 1, "matrix": 0}
    again = ns._job(spec, CONFIG["lp"])
    assert out["records"][0]["r_feasible"] == again["r_feasible"]
    assert out["records"][0]["routing_sha"] == again["routing_sha"]
