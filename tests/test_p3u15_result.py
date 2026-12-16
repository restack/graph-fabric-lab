"""Pin the clean P3-U15 runs to the numbers in phase3/notes/u15.md sections 12-15."""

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


PACKET_RUN = "20261216T131003Z-946ae7c"
ARCHIVE = ROOT / gate.ARCHIVE
# (workload, seed): T/t_nic of transfer, oracle, even (oblivious), agnostic; rho; kappa
PACKETS = {
    ("ring", 1): (2.924, 1.120, 1.991, 5.319, 2.611, -1.071),
    ("ring", 2): (3.526, 1.147, 1.948, 4.839, 3.073, -1.971),
    ("ring", 3): (2.798, 1.138, 1.912, 4.375, 2.458, -1.144),
    ("all_to_all", 1): (3.546, 1.012, 1.757, 2.746, 3.503, -2.405),
    ("all_to_all", 2): (2.450, 1.012, 1.775, 2.615, 2.420, -0.886),
    ("all_to_all", 3): (2.188, 1.012, 1.716, 2.499, 2.161, -0.671),
}


@pytest.fixture(scope="module")
def packets():
    return json.loads((ROOT / "results" / gate.PACKETS / PACKET_RUN / "result.json").read_text())


def test_the_packet_run_passes_its_audit_and_reads_no(packets, fluid):
    archive = json.loads(ARCHIVE.read_text())["result"]["records"]
    out = gate.audit_packets(packets, fluid, archive, gate.PLANS[gate.PACKETS])
    words = out["verdict"]["words"]
    assert out["verdict"]["overall"] == "NO"
    assert all(words[w]["word"] == "NO" and words[w]["harmful"] and not words[w]["noise"] for w in words)
    assert round(words["ring"]["rho"], 3) == 2.714 and round(words["ring"]["kappa"], 3) == -1.395
    assert round(words["all_to_all"]["rho"], 3) == 2.695 and round(words["all_to_all"]["kappa"], 3) == -1.320


def test_both_replays_equal_the_archive_and_select_it(packets):
    r = packets["result"]
    assert r["controls"] == "archive" and [x["differences"] for x in r["replays"]] == [[], []]
    assert [x["events"] for x in r["replays"]] == [[376469760, 376469760], [403413136, 403413136]]
    assert not [x for x in r["records"] if x["mode"] != "transfer"]


@pytest.mark.parametrize("cell", sorted(PACKETS))
def test_packet_cells(packets, cell):
    c = next(x for x in packets["result"]["cells"] if (x["workload"], x["seed"]) == cell)
    t = c["t"]
    got = [t["transfer"], t["oracle"], t["oblivious"], t["agnostic"], c["rho"], c["kappa"]]
    assert [round(v, 3) for v in got] == list(PACKETS[cell])
    assert t["transfer"] > t["oblivious"]  # slower than even spray on every seed


def test_transfer_runs_follow_their_fluid_split(packets):
    for r in packets["result"]["records"]:
        c = r["completion"]
        assert r["forwarding"]["illegal"] == 0 and r["forwarding"]["untraced"] == 0 and c["unfinished"] == 0
        ratio = c["t_over_nic"] / c["fluid_over_nic"]
        assert (0.99 < ratio < 1.01) if r["workload"] == "ring" else (1.1 < ratio < 1.25)
