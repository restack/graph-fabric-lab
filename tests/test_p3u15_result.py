"""Pin the clean P3-U15 runs to the numbers in phase3/notes/u15.md sections 11-14."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u15", ROOT / "scripts/gate_units/p3u15.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
FLUID_RUN = "20261216T125558Z-b94d9e6"

# (workload, seed): source seed, (target pairs, common pairs), fluid r (LP, transfer, even, agnostic),
# covered share of target demand, share of the hottest link from fully source-decided traffic
FLUID = {
    ("ring", 1): (2, (3096, 1320), (0.7009, 2.9179, 1.4964, 5.3241), 0.424, 0.721),
    ("ring", 2): (3, (2976, 1488), (0.7025, 3.5356, 1.6938, 4.8494), 0.488, 0.808),
    ("ring", 3): (1, (3112, 1424), (0.7172, 2.8195, 1.5380, 4.3567), 0.464, 0.747),
    ("all_to_all", 1): (2, (6464, 6416), (0.6785, 3.1139, 1.4635, 2.4752), 0.995, 1.000),
    ("all_to_all", 2): (3, (6448, 6384), (0.6775, 1.9786, 1.5683, 2.4050), 0.987, 0.998),
    ("all_to_all", 3): (1, (6432, 6400), (0.6804, 1.9365, 1.4387, 2.1642), 0.995, 0.982),
}


@pytest.fixture(scope="module")
def fluid():
    return json.loads((ROOT / "results" / gate.FLUID / FLUID_RUN / "result.json").read_text())


def test_the_fluid_run_passes_its_audit(fluid):
    out = gate.audit_fluid(fluid, gate.PLANS[gate.FLUID], rederive=gate._rederive)
    assert out["lps"] == 15 and out["prediction"] == "NO"
    assert out["self_gap"] < 1e-5 and out["written_gap"] < 1e-4


def test_every_static_cell_equals_the_archived_p3u5_values(fluid):
    assert [m["equal"] for m in fluid["result"]["static_match"]] == [True] * 6


@pytest.mark.parametrize("cell", sorted(FLUID))
def test_fluid_numbers(fluid, cell):
    source, (pairs, common), r, demand, peak = FLUID[cell]
    e = next(x for x in fluid["result"]["evaluations"] if (x["workload"], x["seed"]) == cell)
    f = e["fluid"]
    assert e["source_seed"] == source
    assert (e["matrices"]["target_pairs"], e["matrices"]["common_pairs"]) == (pairs, common)
    assert [round(f[k], 4) for k in ("lp", "transfer", "even", "agnostic")] == list(r)
    assert round(e["coverage"]["demand_share"], 3) == demand
    assert round(e["coverage"]["peak_covered_share"], 3) == peak
    assert e["coverage"]["full_share"] == pytest.approx(e["coverage"]["demand_share"], abs=1e-3)
    assert f["transfer"] > f["even"]  # every cell: the transfer split loads the target worse than even spray
    assert f["transfer_side"] == pytest.approx(f["transfer"], abs=1e-3)  # theta 0 changes nothing


def test_the_source_matrix_of_graph_s_is_p3u5s_target_of_graph_s_plus_1(fluid):
    by = {(e["workload"], e["seed"]): e["matrices"] for e in fluid["result"]["evaluations"]}
    for w in ("ring", "all_to_all"):
        for s, nxt in ((1, 2), (2, 3), (3, 1)):
            assert by[w, s]["source_sha256"] == by[w, nxt]["target_sha256"]
            assert by[w, s]["source_sha256"] != by[w, s]["target_sha256"]
