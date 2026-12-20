"""Archive checks shared by the P3-U20 screening and LP gates."""

import json
import math
import re
from datetime import datetime, timedelta


def matches(left, right):
    """JSON equality without interchanging false, 0 and 0.0."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(matches(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(matches(a, b) for a, b in zip(left, right))
    return left == right


def check_path(results, name, record):
    """Apply to records read by scripts/gates.py's newest_result and the CLIs."""
    latest = max((results / name).glob("*/result.json"), default=None)
    if latest is None or not record or latest.parent.name != record["run"]:
        raise ValueError("newest result is outside its own run directory")


def verify_log(folder, record, cfg):
    """Check metadata, the file actually stored and log lines written by rnglab.cli."""
    start = datetime.fromisoformat(record["started_utc"])
    if start.utcoffset() != timedelta(0) or start.isoformat(timespec="seconds") != record["started_utc"]:
        raise ValueError("expected a UTC start at whole-second precision")
    if not matches(cfg, record["config"]) or not matches(cfg["seeds"], record["seeds"]):
        raise ValueError("wrong settings or seed types")
    elapsed = record["elapsed_s"]
    if type(elapsed) not in (float, int) or not math.isfinite(elapsed) or elapsed <= 0:
        raise ValueError("invalid elapsed time")
    if not matches(json.loads((folder / "result.json").read_bytes()), record):
        raise ValueError("payload differs from stored result.json")
    lines = (folder / "run.log").read_text().splitlines()
    messages = [line.partition(" INFO ")[2] for line in lines]
    header = [f"experiment {cfg['experiment']} kind {cfg['kind']} seeds {cfg['seeds']}",
              f"git commit {record['git']['commit']}"]
    if messages[:2] != header or not all(messages):
        raise ValueError("invalid run.log header or lines")
    done = re.fullmatch(r"done in (\d+\.\d) s", messages[-1])
    if not done or abs(float(done[1]) - elapsed) > .051:
        raise ValueError("run.log completion differs from elapsed time")
    if any(m.startswith(("done in ", "experiment ", "git commit ")) for m in messages[2:-1]):
        raise ValueError("duplicate run.log envelope")
    return messages[2:-1]
