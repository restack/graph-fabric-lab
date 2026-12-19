"""Re-run a U21 ACK discrepancy with the very same binary, saving its UEC sender log.

    uv run --frozen python scripts/p3u21_rts.py --gpus 81920 [--check]

One job at a time. Use a memory-limited scope as for the original simulation.
The regular gate checks the compact evidence. --check here re-simulates the
affected jobs and compares the evidence. Never rewrite the original record.
"""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

MTU, MSS = 4096, 4032
STDOUT = ["-stdout", "senders.log"]
FINISH = re.compile(
    r"Flow Uec_(\d+)_(\d+)_(\d+) flowId (\d+) uecSrc \d+ finished at (\S+) "
    r"total messages 1 total packets (\d+) RTS (\d+) total bytes (\d+) "
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def evidence_path(folder, row):
    require(re.fullmatch(r"[0-9a-f]{64}", row["key"]), "invalid replay key")
    return folder / "ack-replay" / (row["key"] + ".json")


def match_trace(path, row):
    """Rehash the entire output in bounded space, substituting only the wall-clock token."""
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        for _ in range(4):
            line = f.readline()
            sha.update(line)
            size += len(line)
        line = f.readline()
        require(re.fullmatch(rb"end_ps \d+ events \d+ wall_s [\d.e+-]+\n", line), "unexpected wall time line")
        line = line.rsplit(b" ", 1)[0] + b" " + format(row["header"]["wall_s"], ".6g").encode() + b"\n"
        sha.update(line)
        size += len(line)
        for block in iter(lambda: f.read(8 << 20), b""):
            sha.update(block)
            size += len(block)
    require((size, sha.hexdigest()) == (row["output_bytes"], row["output_sha256"]), "replay trace differs")


def parse_pair(receiver, sender):
    """Check the unrounded receive counters against the sender's UEC finish record."""
    i, src, dst, payload, _, finish, start, end, rx = map(int, receiver.split())
    match = FINISH.match(sender)
    require(match is not None, "bad sender record")
    a, b, j, fid, us, packets, rts, total = match.groups()
    require((src, dst, i, i + 1) == tuple(map(int, (a, b, j, fid))), "different flow")
    require(finish > 0 and us == format(finish / 1e6, ".6g"), "different finish time")
    data = (payload + MSS - 1) // MSS
    require(payload > 0 and int(packets) - int(rts) == data and int(total) == data * MSS, "wrong data count")
    require(start == 0 and end == rx == int(packets) * MTU, "different sink counter")
    return i, finish, data, int(rts)


def counters(ident, data, rts):
    return f"{ident} {data + rts} {rts} {data}\n".encode()


def collect(path, console, row, inputs):
    """Retain verbatim records for every exception and a digest over all counter tuples."""
    match_trace(path, row)
    senders = {}
    with console.open() as log:
        for line in log:
            if " finished at " not in line:
                continue
            match = FINISH.match(line)
            require(match is not None, "unknown sender finish")
            i = int(match[3])
            require(i not in senders, "duplicate sender finish")
            senders[i] = line.rstrip("\n")
    n = inputs["connections"]
    require(len(senders) == n, "missing or extra sender finishes")
    h = hashlib.sha256()
    exceptions = []
    with path.open() as trace:
        for _ in range(6):
            next(trace)
        require(trace.readline() == f"flows {n}\n", "flow count")
        for i in range(n):
            receiver = trace.readline().rstrip("\n")
            sender = senders.pop(i)
            idx, _, data, rts = parse_pair(receiver, sender)
            require(idx == i and data * MTU * n == inputs["wire_bytes"], "unexpected transfer")
            h.update(counters(i, data, rts))
            if rts:
                exceptions.append(dict(receiver=receiver, sender=sender))
    with console.open("rb") as log:
        fingerprint = hashlib.file_digest(log, "sha256").hexdigest()
    return dict(schema="rnglab.u21.rts/1", key=row["key"], args=row["args"] + STDOUT,
                sender_bytes=console.stat().st_size, sender_sha256=fingerprint,
                matched_bytes=row["output_bytes"], matched_sha256=row["output_sha256"],
                connections=n, counters_sha256=h.hexdigest(), exceptions=exceptions)


def validate(row, inputs, finish, evidence=None):
    """No tolerances. Either the counters agree directly or every excess is replayed."""
    count = row["rx_mismatch"]
    delivered = row["delivered_bytes"]
    n, expected = inputs["connections"], inputs["wire_bytes"]
    require(type(count) is int and type(delivered) is int, "invalid receive counters")
    if count == 0 and delivered == expected:
        require(evidence is None, "spurious RTS evidence")
        return 0
    require(0 < count <= n and delivered > expected and evidence is not None, "unverified delivery mismatch")
    require(evidence["schema"] == "rnglab.u21.rts/1" and evidence["key"] == row["key"]
            and evidence["args"] == row["args"] + STDOUT and row["header"]["mtu"] == MTU
            and evidence["matched_bytes"] == row["output_bytes"]
            and evidence["matched_sha256"] == row["output_sha256"], "different replay")
    require(re.fullmatch(r"[0-9a-f]{64}", evidence["sender_sha256"])
            and type(evidence["sender_bytes"]) is int and evidence["sender_bytes"] > 0, "missing sender log identity")
    require(n == evidence["connections"] and len(evidence["exceptions"]) == count, "RTS connection count")
    per_flow, rem = divmod(expected, MTU * n)
    require(rem == 0 and per_flow > 0, "unequal transfers")
    rts_counts = {}
    for pair in evidence["exceptions"]:
        idx, end, data, rts = parse_pair(pair["receiver"], pair["sender"])
        require(0 <= idx < n and idx not in rts_counts and end == int(finish[idx]), "invalid RTS flow")
        require(rts > 0 and data == per_flow and int(pair["receiver"].split()[3]) * n == inputs["payload_bytes"],
                "unexpected RTS data length")
        rts_counts[idx] = rts
    total = sum(rts_counts.values())
    require(delivered == expected + total * MTU, "unexplained counter excess")
    h = hashlib.sha256()
    for i in range(n):
        h.update(counters(i, per_flow, rts_counts.get(i, 0)))
    require(h.hexdigest() == evidence["counters_sha256"], "different per-flow counts")
    return total


def replay(cfg, engine, st, row):
    from rnglab.experiments import adversarial_audit as aa
    from rnglab.experiments import breakout_inputs as bi
    from rnglab.experiments import breakout_packets as bp
    from rnglab.experiments import breakout_static as bs

    revision = bi.git("rev-parse", "HEAD")
    require(not bi.git("status", "--porcelain", "--", "scripts/p3u21_rts.py", "src", "third_party/uet-htsim"),
            "replay requires committed code")
    require(engine["binary_sha256"] == bi.sha(bp.BINARY), "not the original binary")
    require(all(row[k] == v for k, v in bp.identity(cfg, st, row["mode"], engine).items()), "wrong job")
    cache = bs.cache_dir(cfg)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        cwd = Path(temp)
        require(bi.export(cfg, row["case"], cwd).inputs == st["inputs"], "different simulation inputs")
        if row["mode"] == "oracle":
            (cwd / "weights.txt").symlink_to(bs.check_weight(cache, st))
        print(f"Replaying {row['key']} {bi.label(row['case'])}-{row['mode']}", flush=True)
        subprocess.run([bp.BINARY, *row["args"], *STDOUT], cwd=cwd, check=True)
        result = collect(cwd / "trace.txt", cwd / STDOUT[1], row, st["inputs"])
        result.update(replay_commit=revision, script_sha256=bi.sha(Path(__file__)))
        total = validate(row, st["inputs"], aa.unpack(row["finish_ps"], "<i8"), result)
        print(f"Matched full trace, {result['connections']} senders, {total} RTS", flush=True)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpus", type=int, required=True, choices=[20480, 81920])
    parser.add_argument("--check", action="store_true", help="replay and compare with existing evidence")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    path = max((root / f"results/p3u21-packets-{args.gpus}").glob("*/result.json"))
    record = json.loads(path.read_bytes())
    data = record["result"]
    statics = {s["key"]: s for s in data["statics"]}
    for row in data["records"]:
        st = statics[row["static_key"]]
        if row["rx_mismatch"] == 0 and row["delivered_bytes"] == st["inputs"]["wire_bytes"]:
            continue
        result = replay(record["config"], data["engine"], st, row)
        dest = evidence_path(path.parent, row)
        if args.check or dest.exists():
            previous = json.loads(dest.read_bytes())
            # Re-checks run on later commits. Only the checkout revision may differ.
            require(previous | {"replay_commit": result["replay_commit"]} == result, "replay evidence differs")
        else:
            dest.parent.mkdir(exist_ok=True)
            with dest.open("x") as f:
                f.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
