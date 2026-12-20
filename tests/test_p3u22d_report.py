import base64
import json
import struct
import sys
import zlib
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22d_report as report
from gate_units import p3u22, p3u22d


@pytest.fixture(scope="module")
def data():
    run, _ = report.ARCHIVED_RUNS[p3u22d.NAME]
    path = ROOT / "results" / p3u22d.NAME / run / "result.json"
    return json.loads(path.read_bytes()), report.profiles("u22d", report.DESIGNS)


def test_nearest_rank_and_last_flow():
    values = [*range(1, 100), 501]
    raw = struct.pack("<100q", *reversed(values))
    packet = {"finish_ps": base64.b64encode(zlib.compress(raw)), "completion": {"t_s": 501e-12}}
    assert report.times(packet, 100) == (501, 99, 402)
    packet["completion"]["t_s"] = 500e-12
    with pytest.raises(ValueError, match="time"):
        report.times(packet, 100)


@pytest.mark.parametrize("gate", [p3u22d, report.p3u22f, report.p3u22g_packets])
def test_published_packet_report_checks_run_and_exact_file(gate):
    run, digest = report.ARCHIVED_RUNS[gate.NAME]
    record = json.loads((ROOT / "results" / gate.NAME / run / "result.json").read_bytes())
    with pytest.raises(ValueError, match="wrong archived run"):
        gate.validate(record, pinned=("wrong", digest))
    with pytest.raises(ValueError, match="archived result digest"):
        gate.validate(record, pinned=(run, "0" * 64))
    record["elapsed_s"] += 1
    with pytest.raises(ValueError, match="payload differs"):
        gate.validate(record, pinned=(run, digest))


def test_slots_and_first_hops_paired_to_exact_inputs(data, tmp_path, monkeypatch):
    record, profiles = data
    rows = report.collect(record, profiles, report.DESIGNS)
    assert len(rows) == 27
    assert report.table(rows) == (report.NOTES / "u22d-times.tsv").read_text()
    # A newer run must still govern the research gate, but never replace a published table.
    folder = tmp_path / "results" / p3u22d.NAME
    newer = folder / "20990101T000000Z-0000000"
    newer.mkdir(parents=True)
    (newer / "result.json").write_text("{}")
    (folder / record["run"]).symlink_to(ROOT / "results" / p3u22d.NAME / record["run"])
    monkeypatch.setattr(report, "bi", SimpleNamespace(ROOT=tmp_path))
    check_path = p3u22.archive.check_path
    monkeypatch.setattr(p3u22.archive, "check_path",
                        lambda base, name, data: check_path(tmp_path / "results", name, data))
    with pytest.raises(ValueError, match="newest result"):
        p3u22d.validate(record)
    archived, findings, comparisons = report.read_evidence("u22d", p3u22d, report.DESIGNS)
    assert archived == rows
    assert len(comparisons) == 7
    assert {label for _, label, _, _, _ in comparisons} == set().union(*[set(v.values()) for v in report.DESIGNS.values()])
    with pytest.raises(ValueError, match="different gate"):
        list(report.groups(rows, [(size, label, "different", ratios, clos)
                                  for size, label, _, ratios, clos in findings], report.DESIGNS))


@pytest.mark.parametrize("invalid", ["duplicate", "missing", "table", "rate", "repeat", "matrix", "packet_count",
                                     "prefix", "prefix_lane", "prefix_summary", "cycle", "cycle_size",
                                     "hops", "lost", "rts", "duration"])
def test_report_withholds_unpaired_or_inconsistent_data(data, invalid):
    record, profiles = deepcopy(data)
    items = record["result"]["records"]
    item = next(i for i in items if i["static"]["variant"] == "slots_full")
    st, packet = item["static"], item["packet"]
    row, = (r for r in profiles if r["weight_sha256"] == st["weight_sha256"])
    if invalid == "duplicate":
        items[0] = items[1]
    elif invalid == "missing":
        profiles.remove(row)
    elif invalid == "table":
        row["weight_sha256"] = "0" * 64
    elif invalid == "rate":
        row["fluid_r"] = "1.000000001"
    elif invalid == "repeat":
        next(i["packet"] for i in items if i["static"]["variant"] == "repeat")["finish_ps"] = None
    elif invalid == "matrix":
        st["inputs"]["matrix_sha256"] = "1" * 64
    elif invalid == "packet_count":
        packet["trace"]["data_packets"] = 0
    elif invalid == "prefix":
        row["peak_packets"] = 10**9
    elif invalid == "prefix_lane":
        row["peak_lane"] = -1
    elif invalid == "prefix_summary":
        row["peak_over_nic"] = "1.000000000"
    elif invalid == "cycle":
        row["cycle_peak_packets"] = int(row["cycle_peak_packets"]) + 1
    elif invalid == "cycle_size":
        row["cycle_packets_per_flow"] = row["packets_per_flow"]
    elif invalid == "hops":
        row["crossings"] = 0
    elif invalid == "lost":
        packet["trace"]["lost_packets"] = 1
    elif invalid == "rts":
        packet["rx_mismatch"] = 1
    elif invalid == "duration":
        packet["completion"]["t_s"] *= 2
    with pytest.raises(ValueError):
        report.collect(record, profiles, report.DESIGNS)
