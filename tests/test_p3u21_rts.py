"""Post-hoc UEC sender confirmation must account for every extra sequence number."""

import copy
import hashlib
import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def check():
    path = Path(__file__).resolve().parents[1] / "scripts/p3u21_rts.py"
    spec = importlib.util.spec_from_file_location("p3u21_rts", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@pytest.fixture
def pair(tmp_path):
    # The logs arrive out of order. Only flow 0 sent a control packet.
    trace = tmp_path / "trace.txt"
    timed = ("htsim-graph-result 1\ntransport uec\nlinkspeed_bps 100000000000\nnic_bps 400000000000\n"
             "end_ps 100000000000 events 5454 wall_s 11.2\nwindow_ps 0 100000000000\nflows 2\n"
             "0 0 2 2000000 0 653600640 0 2039808 2039808\n"
             "1 1 2 2000000 0 710632320 0 2035712 2035712\nlinks 1\n2320\ntrace 1\n0 1 2 2\n")
    original = timed.replace("wall_s 11.2", "wall_s 922").encode()
    trace.write_text(timed)
    log = tmp_path / "senders.log"
    log.write_text("Flow Uec_1_2_1 flowId 2 uecSrc 1 finished at 710.632 total messages 1 "
                   "total packets 497 RTS 0 total bytes 2003904 in_flight now 0\n"
                   "Flow Uec_0_2_0 flowId 1 uecSrc 0 finished at 653.601 total messages 1 "
                   "total packets 498 RTS 1 total bytes 2003904 in_flight now 0\n")
    inputs = dict(connections=2, wire_bytes=2 * 497 * 4096, payload_bytes=4_000_000)
    row = dict(key="a" * 64, args=["-trace"], output_sha256=hashlib.sha256(original).hexdigest(),
               output_bytes=len(original), header=dict(wall_s=922., mtu=4096),
               delivered_bytes=995 * 4096, rx_mismatch=1)
    return trace, log, row, inputs, [653600640, 710632320]


def test_strict_gate_unless_extra_rts_is_replayed(check, pair):
    trace, log, row, inputs, finish = pair
    with pytest.raises(ValueError, match="unverified"):
        check.validate(row, inputs, finish)
    proof = check.collect(trace, log, row, inputs)
    assert len(proof["exceptions"]) == 1
    assert proof["sender_bytes"] == log.stat().st_size
    assert proof["sender_sha256"] == hashlib.sha256(log.read_bytes()).hexdigest()
    assert check.validate(row, inputs, finish, proof) == 1
    clean = dict(row, delivered_bytes=inputs["wire_bytes"], rx_mismatch=0)
    assert check.validate(clean, inputs, finish) == 0
    with pytest.raises(ValueError, match="spurious"):
        check.validate(clean, inputs, finish, proof)


@pytest.mark.parametrize("old,new", [
    ("0 1 2 2", "0 1 2 3"), ("events 5454", "events 5453"),
    ("0 653600640", "0 653600641"), ("links 1", "links 2"), ("2035712", "2039808"),
])
def test_entire_trace_must_match(check, pair, old, new):
    trace, log, row, inputs, _ = pair
    trace.write_text(trace.read_text().replace(old, new))
    with pytest.raises(ValueError, match="trace differs"):
        check.collect(trace, log, row, inputs)


@pytest.mark.parametrize("old,new", [
    ("RTS 1", "RTS 0"), ("497 RTS 0", "498 RTS 1"), ("flowId 1", "flowId 3"),
    ("2003904", "2003905"), ("653.601", "653.602"), ("Uec_1_2_1", "Uec_1_2_0"),
    ("Uec_1_2_1", "Uec_1_3_1"), ("finished at", "no completion"),
])
def test_sender_check_is_per_flow(check, pair, old, new):
    trace, log, row, inputs, _ = pair
    log.write_text(log.read_text().replace(old, new))
    with pytest.raises(ValueError):
        check.collect(trace, log, row, inputs)


@pytest.mark.parametrize("key,value", [
    ("key", "b" * 64), ("matched_sha256", "d" * 64), ("matched_bytes", 1), ("args", ["-trace"]),
    ("connections", 3), ("counters_sha256", "4" * 64), ("exceptions", []), ("schema", "unknown"),
    ("sender_bytes", 0), ("sender_sha256", "x" * 64),
])
def test_archive_evidence_is_bound_to_the_exact_run(check, pair, key, value):
    trace, log, row, inputs, finish = pair
    proof = check.collect(trace, log, row, inputs)
    with pytest.raises(ValueError):
        check.validate(row, inputs, finish, proof | {key: value})


def test_excess_cannot_be_reclassified_without_matching_data(check, pair):
    trace, log, row, inputs, finish = pair
    proof = check.collect(trace, log, row, inputs)
    for delta in (-4096, -1, 1, 4096):
        with pytest.raises(ValueError):
            check.validate(row | {"delivered_bytes": row["delivered_bytes"] + delta}, inputs, finish, proof)
    with pytest.raises(ValueError):
        check.validate(row, inputs, [finish[0] + 1, finish[1]], proof)
    changed = copy.deepcopy(proof)
    changed["exceptions"][0]["sender"] = changed["exceptions"][0]["sender"].replace("RTS 1", "RTS 0")
    with pytest.raises(ValueError):
        check.validate(row, inputs, finish, changed)
