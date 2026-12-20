"""P3-U21. Recompute packet verdicts from the registered files and per-connection finish times.

    uv run python scripts/gate_units/p3u21.py [--local] [--resolve] [--name p3u21-pilot]

The regular gate needs the tracked inputs and full git history. --local additionally
checks the local simulator and the untracked LP, weight and simulation checkpoints.
--resolve independently repeats the solver calls and compares weight file digests.
"""

import argparse
import base64
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import zlib
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from statistics import fmean

import numpy as np
import yaml

from rnglab import breakout_trace, oversub, weight_precision
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import physical_archive as archive

# Direct invocation starts Python in scripts/gate_units. The sender replay lives one level up.
sys.path.insert(0, str(bi.ROOT / "scripts"))
import p3u21_rts as rts  # noqa: E402

RESULTS = bi.ROOT / "results"
PILOT = "p3u21-pilot"
PLANS = {
    PILOT: "89d350bfe92a77c19cb4caf55a25dcda94619b36b480af2cf3c7f40d15a93f10",
    "p3u21-packets-20480": "ab2867057e8761ad76000e773f4b40cfb1120353e12426498c0f44f393e3a7da",
    "p3u21-packets-81920": "6b9294914df0cc35ea67dc47373b35f2de524962782815642f1550abf12a94c1",
}
WORKLOADS = ("ring", "all_to_all")
CONTROLS = {"oblivious": "oblivious", "oracle": "oblivious", "reps": "reps"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def is_hash(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def plan(name):
    path = bi.ROOT / "experiments" / f"{name}.yaml"
    require(bi.sha(path) == PLANS[name], "settings differ from 47e1e68")
    return yaml.safe_load(path.read_text())


@lru_cache(maxsize=128)
def producer(name, commit, descendant, packets):
    require(re.fullmatch("[0-9a-f]{40}", commit), "invalid commit")
    bi.git("merge-base", "--is-ancestor", commit, descendant)
    raw = subprocess.check_output(["git", "show", f"{commit}:experiments/{name}.yaml"], cwd=bi.ROOT)
    require(raw == (bi.ROOT / "experiments" / f"{name}.yaml").read_bytes(), "producer settings")
    return bi.source_id(commit, packets=packets)


def envelope(record, name, cfg):
    require(record["experiment"] == name and record["kind"] == cfg["kind"], "wrong experiment")
    commit = record["git"]["commit"]
    require(record["git"]["dirty"] is False, "dirty code")
    require(archive.matches(cfg, record["config"]) and archive.matches(cfg["seeds"], record["seeds"]), "wrong grid")
    start = datetime.fromisoformat(record["started_utc"])
    require(record["run"] == f"{start:%Y%m%dT%H%M%SZ}-{commit[:7]}", "run identity")
    engine = record["result"]["engine"]
    require(engine["code"] == producer(name, commit, bi.git("rev-parse", "HEAD"), True), "simulator sources")
    require(is_hash(engine["binary_sha256"]), "binary digest")
    require(engine["upstream"] == bi.git("show", f"{commit}:third_party/uet-htsim/COMMIT"), "upstream pin")
    return engine


def check_key(row, job):
    require(all(archive.matches(row[k], v) for k, v in job.items()), "packet command or job identity")


def headers(cfg, mode, inputs):
    sim, option = cfg["sim"], cfg["modes"][mode]
    k, mtu = inputs["max_switch_hops"], sim["mtu"]
    lane, nic = inputs["lane_bps"], inputs["nic_bps"]
    us = (k + 2) * sim["hop_latency_us"] + (k + 1) * sim["switch_latency_us"]
    serial = (mtu + 64) * 8 * (k + 2 * lane / nic) / lane
    rtt = 2 * us * 10**6 + int(serial * 10**12)

    def bdp(rate):
        return math.ceil(rtt * rate / (8 * mtu * 10**12))

    end = sim["end_us"] * 10**6
    return dict(transport=sim["transport"], lb=option["lb"], paths=option["paths"], mtu=mtu,
                linkspeed_bps=lane, nic_bps=nic, bdp_pkt=bdp(lane), queue_bytes=mtu * bdp(lane),
                nic_bdp_pkt=bdp(nic), nic_queue_bytes=mtu * bdp(nic), rtt_ps=rtt,
                end_ps=end, window_ps=[0, end])


def finishes(row, inputs):
    count = inputs["connections"]
    compressed = base64.b64decode(row["finish_ps"], validate=True)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, count * 8 + 1)
    require(decoder.eof and len(raw) == count * 8 and not decoder.unused_data, "completion vector length")
    finish = np.frombuffer(raw, dtype="<i8")
    require((finish > 0).all() and finish.max() <= row["header"]["end_ps"], "unfinished or out of range")
    return finish


def check_trace(row, inputs):
    trace, header = row["trace"], row["header"]
    n = inputs["connections"]
    require(trace["schema"] == breakout_trace.SCHEMA and trace["lb"] == header["lb"]
            and trace["transport"] == header["transport"] and trace["connections"] == n, "trace identity")
    require(archive.matches(trace["malformed"], dict.fromkeys(breakout_trace.MALFORMED, 0)), "malformed trace")
    for k in ("unfinished", "untraced", "illegal", "illegal_connections", "untraced_unfinished"):
        require(archive.matches(trace[k], 0), k)
    require(archive.matches(trace["multipath"], 0 if row["mode"] == "single" else None), "unexpected multipath")
    require(2 * n <= trace["trace_rows"] <= header["events"], "trace row count")
    for k in ("data_packets", "downlink_packets", "lost_packets", "trimmed_packets", "header_lane_crossings"):
        require(type(trace[k]) is int and trace[k] >= 0, k)
    require(trace["downlink_packets"] + trace["lost_packets"] == trace["data_packets"]
            and trace["downlink_packets"] - trace["trimmed_packets"] >= inputs["wire_bytes"] // header["mtu"],
            "packet accounting")
    require(0 < trace["fabric_hops_packets"] <= inputs["max_switch_hops"], "hop count")
    # Every completed connection has exactly one uplink row and one downlink row.
    lanes = 2 * inputs["fabric_links"]
    width = trace["fabric_lanes"]
    require(type(trace["trace_rows"]) is int and width["mean"] == (trace["trace_rows"] - 2 * n) / n
            and 0 <= width["min"] <= width["mean"] <= width["max"] <= lanes, "trace row accounting")
    require(trace["fabric_hops"] == (width["mean"] if row["mode"] == "single" else trace["fabric_hops_packets"]),
            "inconsistent hop mean")
    for field, unit in (("lanes_window", "bytes"), ("lanes_trace", "packets")):
        stats = trace[field]
        require(stats["lanes"] == lanes and 0 < stats["used"] <= lanes
                and 0 <= stats["busiest"]["link"] < lanes, "physical lane count")
        peak, mean = stats["max_" + unit], stats["mean_" + unit]
        require(0 < mean <= peak and math.isclose(peak / mean, stats["max_over_mean"]), "lane imbalance")
    require(trace["max_link_bytes"] == trace["lanes_window"]["max_bytes"], "peak bytes")
    first = trace["first_hop"]
    require(0 < first["connections"] <= n, "nonlocal connections")
    require(type(first["revisit_connections"]) is int and 0 <= first["revisit_connections"] <= first["connections"],
            "source revisits")
    require(first["source_neighbors"]["mean"] <= first["source_egress_lanes"]["mean"], "neighbor count")
    for field in ("source_egress_lanes", "source_neighbors"):
        spread = first[field]
        require(0 < spread["min"] <= spread["mean"] <= spread["max"] <= lanes, "first-hop usage")


def check_packet(cfg, static, mode, row, engine, commit, evidence=None):
    check_key(row, bp.identity(cfg, static, mode, engine))
    require(type(row["from_checkpoint"]) is bool and (row["from_checkpoint"] or row["commit"] == commit),
            "packet producer")
    code = producer(cfg["experiment"], row["commit"], commit, True)
    require(code == engine["code"] and is_hash(row["output_sha256"]), "packet source or trace digest")
    for k in ("process_s", "read_s", "output_bytes", "sim_rss_kib", "reader_rss_kib"):
        require(positive(row[k]), k)
    inputs, header = static["inputs"], row["header"]
    expected = headers(cfg, mode, inputs)
    require(archive.matches({k: header[k] for k in expected}, expected), "NIC, queues or simulator settings")
    require(positive(header["events"]) and positive(header["wall_s"])
            and header["wall_s"] <= row["process_s"] * 1.001, "simulator counters")
    finish = finishes(row, inputs)
    rts.validate(row, inputs, finish, evidence)
    values = bp.times(finish, inputs)
    require(archive.matches(row["completion"], values), "completion or padded reference")
    # rx_end counts cumulative ACKs times MTU. Only header + actual payload
    # consume the sender wire. A padded MTU is not a physical lower bound.
    packets = inputs["wire_bytes"] // header["mtu"]
    serialized = inputs["payload_bytes"] + packets * 64
    require(int(finish.max()) * inputs["hosts"] >= 20 * serialized, "400G NIC serialization")
    require(int(finish.min()) * inputs["connections"] >= 20 * serialized, "transfer exceeds 400G")
    if mode == "single":
        require(int(finish.min()) * inputs["hosts"] >= 80 * serialized, "one 100G path carried more than its rate")
    check_trace(row, inputs)


def check_static(cfg, case, modes, static, commit):
    require(archive.matches(case, static["case"]), "LP grid or ordering")
    code = producer(cfg["experiment"], static["commit"], commit, False)
    require(code == static["code"] == bi.source_id(commit, packets=False), "LP source")
    require(type(static["from_checkpoint"]) is bool and (static["from_checkpoint"] or static["commit"] == commit),
            "LP producer")
    require(static["key"] == bs.lp_key(cfg, case, static["inputs"], code), "LP identity")
    require(static["status"] == "Optimal" and 0 < static["lp_s"] <= static["elapsed_s"] < 3600,
            "solver status or budget")
    for k in ("lp_r", "split_r", "ecmp_r", "rss_kib", "columns"):
        require(positive(static[k]), k)
    if "oracle" in modes:
        require(positive(static["quantized_r"]) and is_hash(static["weight_sha256"])
                and positive(static["rows"]["spray"]) and type(static["rows"]["point"]) is int and static["rows"]["point"] >= 0, "missing weights")
    else:
        require(all(static[k] is None for k in ("weight_sha256", "rows", "quantized_r")), "unexpected weights")


def compare_checkpoint(path, row):
    cached = bs.load(path, row["key"])
    require(archive.matches(cached | {"from_checkpoint": row["from_checkpoint"]}, row), "checkpoint differs")


def check_schedule(scene, row):
    """Check individual finish times against the reconstructed triggers, including non-tail flows."""
    s, trace = scene.schedule, row["trace"]
    nonlocal_flows = np.count_nonzero(scene.hosts.switch[s.src] != scene.hosts.switch[s.dst])
    require(nonlocal_flows == trace["first_hop"]["connections"], "wrong locality")
    for kind in ("lanes_window", "lanes_trace"):
        top = trace[kind]["busiest"]
        link = top["link"]
        require((top["tail"], top["head"]) == (scene.links.tail[link], scene.links.head[link]), "wrong lane")
    if not s.barriers:
        return
    finish = finishes(row, scene.inputs)
    triggers, waiting = s.signals >= 0, s.after >= 0
    opened = np.zeros(s.barriers, dtype=np.int64)
    np.maximum.at(opened, s.signals[triggers], finish[triggers])
    # At each send-done time all earlier completions must already have
    # serialized on both NICs. Check each direction separately (full duplex).
    def deadlines(ids, times, costs, width, label):
        require(np.array_equal(np.bincount(ids), np.full(s.barriers, width)), f"{label} group size")
        order = np.lexsort((times, ids)).reshape(s.barriers, width)
        require((times[order] >= costs[order].cumsum(axis=1)).all(), f"{label} exceeds 400G")

    serialization = (s.size + 64 * ((s.size + 4031) // 4032)) * 20
    # Each expert's seven replies share a later release time.
    waits = s.after[waiting]
    elapsed = finish[waiting] - opened[waits]
    deadlines(waits, elapsed, serialization[waiting], 7, "combine group")
    deadlines(s.src, finish, serialization, 14, "sender")
    deadlines(s.dst, finish, serialization, 14, "receiver")


def replay(cfg, static, temp, local, resolve, jobs=()):
    case, inputs = static["case"], static["inputs"]
    scene = bi.export(cfg, case, temp)
    require(archive.matches(scene.inputs, inputs), "graph, demand, speed or schedule mismatch")
    for row, evidence in jobs:
        check_schedule(scene, row)
        if evidence is not None:
            for item in evidence["exceptions"]:
                i, src, dst, size = map(int, item["receiver"].split()[:4])
                s = scene.schedule
                require((src, dst, size) == (s.src[i], s.dst[i], s.size[i]), "wrong replay endpoints")
    ecmp = oversub.ecmp(scene.topo, scene.route, scene.demand)
    require(ecmp.r == static["ecmp_r"], "even-split replay")
    if local:
        cache = RESULTS / (cfg["experiment"] + "-checkpoint")
        compare_checkpoint(cache / (static["key"] + ".lp"), static)
        weight = bs.check_weight(cache, static)
        if weight:
            table = weight_precision.parse_weights(weight, scene.topo.n)
            weight_precision.validate(table, scene.topo, scene.route)
            split = weight_precision.replay_split(table, scene.topo, scene.route)
            del table
            r = oversub.split_load(scene.topo, scene.route, scene.demand, split).r
            require(r == static["quantized_r"], "rounded weight replay")
            del split
    if resolve:
        fresh = bs.solve(cfg, scene, temp / "new.weights" if static["weight_sha256"] else None)
        require(all(archive.matches(static[k], v) for k, v in fresh.items() if k != "lp_s"), "LP re-solve")


def paired(records, seeds, workload, left, right):
    data = {(r["case"]["fabric"], r["mode"], r["case"]["seed"]): r["completion"]["t_s"]
            for r in records if r["case"]["workload"] == workload}
    return [data[(*left, s)] / data[(*right, s)] for s in seeds]


def decisions(cfg, records):
    if cfg["pilot"]:
        return {}
    results = {}
    for mode, baseline in CONTROLS.items():
        rows = {w: paired(records, cfg["seeds"], w, ("breakout", mode), ("fat_tree", baseline))
                for w in WORKLOADS}
        ok = all(fmean(x) <= cfg["paired_limit"] for x in rows.values())
        results[mode] = dict(verdict="MEETS" if ok else "FAILS", ratios=rows)
    return results


def validate(record, name, *, local=False, resolve=False):
    cfg = plan(name)
    engine = envelope(record, name, cfg)
    commit = record["git"]["commit"]
    folder = RESULTS / name / record["run"]
    require(bi.sha(folder / "config.yaml") == PLANS[name], "run config bytes")
    messages = archive.verify_log(folder, record, cfg)
    require(messages[0] == "engine " + bi.digest(engine), "log simulator")
    statics, packets = record["result"]["statics"], record["result"]["records"]
    require(len(statics) == len(list(bi.cases(cfg))), "static count")
    require(len(packets) == sum(len(m) for _, m in bi.cases(cfg)), "packet count")
    require(Counter(messages[1:1 + len(statics)]) == Counter(map(bs.logline, statics)), "LP log")
    rest = messages[1 + len(statics):]
    starts = [f"start {bi.label(x['case'])}-{x['mode']}" for x in packets]
    require(Counter(rest) == Counter(starts + list(map(bp.logline, packets))), "simulation log")
    if local:
        require(engine["binary_sha256"] == bi.sha(bp.BINARY), "local binary digest")
    packet_iter = iter(packets)
    pairs = {}
    replays = {}
    for (case, modes), st in zip(bi.cases(cfg), statics, strict=True):
        check_static(cfg, case, modes, st, commit)
        pairing = (case["workload"], case["seed"])
        inputs = st["inputs"]
        pair = inputs["matrix_sha256"], inputs["t_nic_s"], inputs["connections"]
        require(pairs.setdefault(pairing, pair) == pair, "different endpoints, workload or NIC times")
        for mode in modes:
            row = next(packet_iter)
            proof = rts.evidence_path(folder, row)
            evidence = json.loads(proof.read_bytes()) if proof.is_file() else None
            check_packet(cfg, st, mode, row, engine, commit, evidence)
            if evidence is not None:
                revision = evidence["replay_commit"]
                require(producer(name, revision, bi.git("rev-parse", "HEAD"), True) == engine["code"],
                        "different replay sources")
                script = subprocess.check_output(["git", "show", f"{revision}:scripts/p3u21_rts.py"], cwd=bi.ROOT)
                require(hashlib.sha256(script).hexdigest() == evidence["script_sha256"], "replay script digest")
                replays[row["key"]] = evidence
            if local:
                compare_checkpoint(RESULTS / (name + "-checkpoint") / (row["key"] + ".sim"), row)
    require({p.stem for p in (folder / "ack-replay").glob("*.json")} == set(replays), "extra replay evidence")
    with tempfile.TemporaryDirectory() as temp:
        for static in statics:
            jobs = [(row, replays.get(row["key"])) for row in packets if row["static_key"] == static["key"]]
            replay(cfg, static, Path(temp), local, resolve, jobs)
            if resolve:
                print("LP reproduced", bi.label(static["case"]), flush=True)
    return decisions(cfg, packets)


def describe(name, verdicts):
    for mode, row in verdicts.items():
        numbers = " ".join(f"{w} {fmean(r):.4f} [{min(r):.4f}, {max(r):.4f}]"
                           for w, r in row["ratios"].items())
        yield f"{name} H {mode} / Clos {CONTROLS[mode]} {row['verdict']}, {numbers}"


def check(gate, newest_result, notes):
    for name in PLANS:
        try:
            record = newest_result(name)
            archive.check_path(RESULTS, name, record)
            verdicts = validate(record, name)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError,
                OSError, subprocess.CalledProcessError, zlib.error) as err:
            gate("P3-U21", name, False, f"WITHHELD ({str(err)[:140]})", "valid archive and replay")
            continue
        size = len(record["result"]["statics"])
        count = len(record["result"]["records"])
        gate("P3-U21", f"{name} inputs", True, f"{size} LPs", "registered, paired, Optimal, ECMP replay")
        gate("P3-U21", f"{name} packet evidence", True, f"{count} runs", "complete, traced, legal, 400G NIC")
        affected = [r for r in record["result"]["records"] if r["rx_mismatch"]]
        if affected:
            extra = sum(r["rx_mismatch"] for r in affected)
            notes.append(f"{name} RTS replay confirmed {extra} connection(s) in {len(affected)} job(s)")
        notes.extend(describe(name, verdicts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", choices=list(PLANS))
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--resolve", action="store_true")
    args = parser.parse_args()
    for name in [args.name] if args.name else PLANS:
        path = max((RESULTS / name).glob("*/result.json"))
        record = json.loads(path.read_text())
        archive.check_path(RESULTS, name, record)
        verdicts = validate(record, name, local=args.local, resolve=args.resolve)
        print(f"{name} verified {len(record['result']['records'])} packet jobs", *describe(name, verdicts),
              sep="\n", flush=True)
