"""Independently reconstruct P3-U21 connection matrices and completion ratios.

Uses NumPy for the public RNG streams. No rnglab driver, gate, solver or
simulator is imported. Run the archive gate as well to check routing and
provenance. Use --tsv to export every seed-level measurement.
"""

import argparse
import base64
import csv
import hashlib
import json
import math
import sys
import zlib
from functools import lru_cache
from pathlib import Path
from statistics import fmean

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
H = "p3u20-breakout/20261219T040925Z-98bdd5f"
JOB = {20480: ("20261215T071917Z-ce21b6b", 147, 203), 81920: ("20261215T095631Z-62a2b3a", 291, 402)}
NAMES = ("ring", "all_to_all", "reassigned")
FABRICS = ("breakout", "rng", "fat_tree")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder):
    return json.loads((ROOT / "results" / folder / "result.json").read_bytes())["result"]


@lru_cache(maxsize=2)
def sources(gpus):
    prior = read(f"p3u11-packets-{gpus}/{JOB[gpus][0]}")
    fluid = {(s["fabric"], s["workload"], s["seed"]): s["phases"][0] for s in prior["statics"]}
    history, = (b for b in read(H)["batches"] if b["stage"] == "historical" and b["case"]["gpus"] == gpus)
    return fluid, {b["plant"]["seed"]: b for b in history["blocks"]}


def matrix(gpus, work, seed, sigma, pilot):
    """Reconstruct the exact bytes of the htsim file from the plan, not its summary."""
    n = gpus // 8
    scale = 32 if pilot else 1
    count, triggers = (14 * n, n) if work == "all_to_all" else (n, 0)
    h = hashlib.sha256(f"Nodes {n}\nConnections {count}\nTriggers {triggers}\n".encode())
    if work == "ring":
        amount = round((gpus - 1) * 25_000_000 / (gpus * scale))
        src = np.random.default_rng([seed, 1]).permutation(n).tolist()
        pairs = list(zip(src, src[1:] + src[:1], strict=True))
    elif work == "reassigned":
        amount = 16_000_000 // scale
        racks = JOB[gpus][1]
        low, extra = divmod(n, racks)
        rows, start = [], 0
        for rack in range(racks):
            end = start + low + (rack < extra)
            rows.append(range(start, end))
            start = end
        require(sorted(sigma) == list(range(racks)) and all(i != j for i, j in enumerate(sigma)), "invalid H")
        pairs = [(a, b) for i, j in enumerate(sigma) for a, b in zip(rows[i], rows[j], strict=True)]
    else:
        amount = 2_000_000 // scale  # 16 MB / 8 including the local expert
        groups = np.random.default_rng([seed, 2]).permutation(n).reshape(-1, 8).tolist()
        pairs = [(a, b) for team in groups for a in team for b in team if a != b]
    for i, (a, b) in enumerate(pairs, 1):
        signal = f" send_done_trigger {b + 1}" if triggers else ""
        h.update(f"{a}->{b} id {i} start 0 size {amount}{signal}\n".encode())
    if triggers:
        for i, (a, b) in enumerate(pairs, len(pairs) + 1):
            h.update(f"{b}->{a} id {i} trigger {b + 1} size {amount}\n".encode())
        for i in range(1, n + 1):
            h.update(f"trigger id {i} barrier count 7\n".encode())
    # Equal endpoint IDs need not be equally local on the two leaf layouts.
    # Combine reverses the same pairs, retaining their locality.
    racks = JOB[gpus][1]
    low, extra = divmod(n, racks)
    tor = np.repeat(np.arange(racks), low + (np.arange(racks) < extra))
    leaf = np.arange(n) // {20480: 32, 81920: 64}[gpus]
    a, b = np.asarray(pairs).T
    repeat = 2 if triggers else 1
    rng = np.tile(tor[a] != tor[b], repeat)
    clos = np.tile(leaf[a] != leaf[b], repeat)
    dispatch = (a, b) if triggers else None
    return h.hexdigest(), amount, count, dispatch, dict(breakout=rng, rng=rng, fat_tree=clos)


def lane_rates(finish, size, remote):
    """Sender-completion payload rates for the single-transfer-per-NIC H jobs."""
    out = dict(remote_flows=None, above_100g=None, remote_min=None, remote_median=None, remote_max=None)
    if remote is not None:
        ends = finish[remote]
        rates = 8000 * size / ends
        out.update(remote_flows=int(ends.size), above_100g=int(np.count_nonzero(8000 * size > 100 * ends)),
                   remote_min=float(rates.min()), remote_median=float(np.median(rates)), remote_max=float(rates.max()))
    return out


def control_packets(record, job, finish, expected):
    """Recount RTS controls directly from the retained upstream finish messages."""
    count, excess = job["rx_mismatch"], job["delivered_bytes"] - expected
    if count == 0 and excess == 0:
        return {}
    require(0 < count <= len(finish) and excess > 0, "unexplained delivery mismatch")
    path = ROOT / "results" / record["experiment"] / record["run"] / "ack-replay" / (job["key"] + ".json")
    proof = json.loads(path.read_bytes())
    require(proof["matched_sha256"] == job["output_sha256"] and proof["matched_bytes"] == job["output_bytes"]
            and proof["key"] == job["key"] and proof["connections"] == len(finish), "wrong trace replay")
    extra = {}
    for pair in proof["exceptions"]:
        parts = pair["sender"].split()
        idx, src, dst, size, _, t, start, end, ack = map(int, pair["receiver"].split())
        require(0 <= idx < len(finish) and idx not in extra and int(finish[idx]) == t, "wrong finish")
        require(parts[1] == f"Uec_{src}_{dst}_{idx}" and int(parts[3]) == idx + 1, "different RTS flow")
        controls = int(parts[parts.index("RTS") + 1])
        sent = int(parts[parts.index("packets") + 1])
        data = (size + 4031) // 4032
        require(controls > 0 and sent - controls == data and data * 4096 * len(finish) == expected,
                "inconsistent control count")
        require(start == 0 and ack == end == sent * 4096, "bad cumulative ACK")
        extra[idx] = controls
    require(len(extra) == count == len(proof["exceptions"]) and 4096 * sum(extra.values()) == excess,
            "unmatched RTS")
    return extra


def rts_timing(finish, incoming, idx):
    """Signed lag to the latest peer. This is ordering, not a causal estimate of delay."""
    t = int(finish[idx])
    row = dict(phase="one", finish_ps=t, to_job_end_ps=int(finish.max()) - t,
               expert=None, barrier_ps=None, vs_last_peer_ps=None, last_reply_ps=None)
    if incoming is not None:
        n = len(incoming)
        expert = incoming[idx % n]
        group = np.flatnonzero(incoming == expert)
        phase = "dispatch" if idx < n else "combine"
        same_phase = group if idx < n else group + n
        row.update(phase=phase, expert=int(expert), barrier_ps=int(finish[group].max()),
                   vs_last_peer_ps=t - int(finish[same_phase[same_phase != idx]].max()),
                   last_reply_ps=int(finish[group + n].max()))
    return row


def verify(record, gpus, pilot=False, *, rts_events=None):
    n = gpus // 8
    prior, physical = sources(gpus)
    data = record["result"]
    statics = {s["key"]: s for s in data["statics"]}
    seeds = [1] if pilot else [1, 2, 3]
    grid = set()
    for seed in seeds:
        for work in NAMES:
            for fabric in FABRICS:
                if work == "reassigned" and fabric == "rng":
                    continue
                grid.add((seed, work, fabric, "oblivious"))
                if fabric != "fat_tree":
                    grid.add((seed, work, fabric, "oracle"))
                if work != "reassigned" or fabric == "breakout":
                    grid.add((seed, work, fabric, "reps"))
                if work == "reassigned" and fabric == "breakout":
                    grid.add((seed, work, fabric, "single"))
    require(len(data["statics"]) == len(statics) == 8 * len(seeds), "LP count")
    require(len(data["records"]) == len(grid), "job count")
    matrices = {}
    checked = set()
    rows = []
    for job in data["records"]:
        st = statics[job["static_key"]]
        case, x = st["case"], st["inputs"]
        w, seed, fabric, mode = case["workload"], case["seed"], case["fabric"], job["mode"]
        key = seed, w, fabric, mode
        require(key in grid and case == job["case"], f"unexpected job {key}")
        grid.remove(key)
        block = physical[seed]
        if (seed, w) not in matrices:
            matrices[seed, w] = matrix(gpus, w, seed, block["stress"]["sigma"], pilot)
        digest, size, count, dispatch, masks = matrices[seed, w]
        incoming = dispatch[1] if dispatch is not None else None
        remote = masks[fabric]
        per_nic = count // n
        # The overlay reports cumulative ACKs in MTU units. A final short
        # packet serializes only the remaining payload and its header.
        pkts = (size + 4031) // 4032
        padded = pkts * 4096
        serialized = size + pkts * 64
        nic_ps = 20 * padded * per_nic  # 8 bits / 400 Gb/s = 20 ps per byte
        serial_ps = 20 * serialized * per_nic
        require(x["connections"] == count and x["matrix_sha256"] == digest, f"wrong transfers {key}")
        require(x["hosts"] == n and x["switches"] == JOB[gpus][2 if fabric == "fat_tree" else 1], "fabric size")
        require(x["payload_bytes"] == count * size and x["wire_bytes"] == count * padded, f"wrong byte count {key}")
        require(round(1e12 * x["t_nic_s"]) == nic_ps, f"NIC time {key}")
        if fabric == "breakout":
            require(x["plant_sha256"] == block["plant"]["sha256"], "wrong H plant")
            if w == "reassigned":
                e2, = (a for a in block["records"] if a["kind"] == "reassigned")
                require(e2["traffic_sha"] == x["h_traffic_sha"] and
                        math.isclose(st["ecmp_r"], e2["ecmp_r"], rel_tol=1e-12), "different H permutation")
        elif w != "reassigned" and not pilot:
            control = prior[fabric, w, seed]
            require(st["inputs"]["pairs"] == control["pairs"] and st["ecmp_r"] == control["ecmp_r"]
                    and st["lp_r"] == control["lp_r"] and st["split_r"] == control["split_r"]["oracle"],
                    f"U11 fluid control changed {key}")
        checked.add(st["key"])
        raw = base64.b64decode(job["finish_ps"], validate=True)
        finish = np.frombuffer(zlib.decompress(raw), dtype="<i8")
        require(len(finish) == count and finish.min() >= 20 * serialized and finish.max() <= 10**11,
                f"finishes {key}")
        controls = control_packets(record, job, finish, count * padded)
        if rts_events is not None:
            for idx, number in controls.items():
                rts_events.append(dict(gpus=gpus, seed=seed, workload=w, fabric=fabric, mode=mode,
                                       flow_id=idx + 1, rts=number, **rts_timing(finish, incoming, idx)))
        if incoming is not None:
            first, second = np.split(finish, 2)
            opened = np.zeros(n, dtype=np.int64)
            np.maximum.at(opened, incoming, first)
            require((second >= opened[incoming] + 20 * serialized).all(), "combine precedes its barrier")
            # All MoE transfers have equal size. The kth completion on a
            # single 400G interface needs at least k transfer times.
            outgoing = dispatch[0]
            for ids, times, label in (
                (incoming, second - opened[incoming], "combine"),
                (np.concatenate((outgoing, incoming)), finish, "sender"),
                (np.concatenate((incoming, outgoing)), finish, "receiver"),
            ):
                ordered = np.sort(times[ids.argsort()].reshape(n, -1), axis=1)
                ranks = np.arange(1, ordered.shape[1] + 1)
                require((ordered >= ranks * 20 * serialized).all(), f"{label} exceeds 400G")
        if mode == "single":
            require(int(finish.min()) >= 4 * serial_ps, "single-lane bound")
        end = int(finish.max())
        trace = job["trace"]
        require(not any(trace[k] for k in ("illegal", "unfinished", "untraced")), "trace errors")
        require(trace["first_hop"]["connections"] == int(remote.sum()), "wrong locality")
        require(end >= serial_ps and round(1e12 * job["completion"]["t_s"]) == end, f"makespan {key}")
        lane = 100 if fabric == "breakout" else 400
        require(job["header"]["linkspeed_bps"] == lane * 10**9 and job["header"]["nic_bps"] == 400 * 10**9,
                "bit rates")
        packet_peak = trace["lanes_trace"]["max_packets"] * 4096
        byte_peak = trace["lanes_window"]["max_bytes"]
        allowance = nic_ps * lane / 8000  # bytes per lane during the padded reference interval
        rows.append(dict(gpus=gpus, seed=seed, workload=w, fabric=fabric, mode=mode,
                         t_ps=end, nic_ps=nic_ps, serial_ps=serial_ps, over_nic=end / nic_ps,
                         over_serial=end / serial_ps, efficiency=nic_ps / end, serial_efficiency=serial_ps / end,
                         rts_packets=sum(controls.values()),
                         payload_gbps=8000 * per_nic * size / end, first_lanes=trace["first_hop"]["source_egress_lanes"]["mean"],
                         revisits=trace["first_hop"]["revisit_connections"], hops=trace["fabric_hops_packets"],
                         trimmed=trace["trimmed_packets"], packets=trace["data_packets"], trace_rows=trace["trace_rows"],
                         peak_attempt=packet_peak / allowance, peak_wire=byte_peak / allowance,
                         lp=st["lp_r"], even=st["ecmp_r"], split=st["split_r"], rounded=st["quantized_r"],
                         local=int(count - remote.sum()), connections=count,
                         **lane_rates(finish, size, remote if fabric == "breakout" and incoming is None else None)))
    require(checked == set(statics) and not grid, "unaccounted input")
    return rows


def latest(name):
    return json.loads(max((ROOT / "results" / name).glob("*/result.json")).read_bytes())


def ratios(rows, work, left, right):
    pair = {(r["fabric"], r["mode"], r["seed"]): r["t_ps"] for r in rows if r["workload"] == work}
    return [pair[(*left, seed)] / pair[(*right, seed)] for seed in (1, 2, 3)]


def verdicts(rows):
    for mode in ("oblivious", "oracle", "reps"):
        control = "reps" if mode == "reps" else "oblivious"
        groups = [ratios(rows, w, ("breakout", mode), ("fat_tree", control)) for w in NAMES[:2]]
        result = "MEETS" if max(map(fmean, groups)) <= 1.15 else "FAILS"
        yield mode, result, groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpus", type=int, choices=tuple(JOB))
    parser.add_argument("--pilot", action="store_true")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--tsv", action="store_true")
    output.add_argument("--rts", action="store_true", help="TSV of affected flows and their timing within the job")
    args = parser.parse_args()
    writer = None
    for scale in ([20480] if args.pilot else [args.gpus] if args.gpus else JOB):
        name = "p3u21-pilot" if args.pilot else f"p3u21-packets-{scale}"
        events = []
        rows = verify(latest(name), scale, args.pilot, rts_events=events)
        if args.rts:
            if not events:
                continue
            rows = events
        if args.tsv or args.rts:
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), delimiter="\t", lineterminator="\n")
                writer.writeheader()
            writer.writerows(rows)
        else:
            total = sum(r["rts_packets"] for r in rows)
            status = f"{total} RTS confirmed by sender replay" if total else "no receive counter mismatch"
            print(f"{name} verified {len(rows)} jobs including all per-expert barriers, {status}")
            if not args.pilot:
                for mode, result, groups in verdicts(rows):
                    print(mode, result, *(f"{fmean(g):.5f} [{min(g):.5f}, {max(g):.5f}]" for g in groups))


if __name__ == "__main__":
    main()
