"""Run one crossover LP per subprocess. Only completed, verified optima can be reused."""

import hashlib
import json
import math
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

HOUR = 3600.0
REAP_RESERVE = 5.0  # killing a multi-GB worker and releasing its mappings is not instantaneous


def _fingerprint() -> str:
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for source in sorted(root.rglob("*.py")):
        digest.update(str(source.relative_to(root)).encode())
        digest.update(source.read_bytes())
    for name in ("highspy", "numpy", "scipy", "networkx"):
        digest.update(f"{name}={version(name)}".encode())
    return digest.hexdigest()


def _reusable(row: dict, spec: dict, limit: float) -> bool:
    return (all(row.get(k) == v for k, v in spec.items()) and row.get("status") == "Optimal"
            and row.get("verify_ok") is True and 0 <= row.get("lp_s", math.inf) < limit
            and 0 < row.get("r_feasible", math.inf) < math.inf)


class LPWorker:
    """Persist each finished LP before returning it to the search, even during a partial screen."""

    def __init__(self, run_dir: Path | None, resume_from: Path | None):
        self.source = resume_from
        self.output = run_dir / "lp" if run_dir else None
        if self.output:
            self.output.mkdir(exist_ok=True)
        self.code = _fingerprint()

    def __call__(self, spec: dict, options: dict) -> dict:
        identity = {"code": self.code, "spec": spec, "lp": options}
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest() + ".json"
        limit = min(float(options.get("time_limit", HOUR)), HOUR)
        row = None
        if self.source and (self.source / "lp" / key).is_file():
            saved = json.loads((self.source / "lp" / key).read_text())
            if saved["identity"] == identity and _reusable(saved["record"], spec, limit):
                row = {**saved["record"], "reused_from": self.source.name}
        if row is None:
            row = _execute(spec, options, limit)
        if self.output:
            with NamedTemporaryFile("w", dir=self.output, delete=False) as tmp:
                json.dump({"identity": identity, "record": row}, tmp)
            Path(tmp.name).replace(self.output / key)
        return row


def _execute(spec: dict, options: dict, limit: float) -> dict:
    # HiGHS checks its time limit periodically. Bound the entire process, including model setup,
    # and reap it on timeout. Each other LP has its own process and deadline.
    start = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, "-m", "rnglab.experiments.lp_checkpoint"],
                              input=json.dumps([spec, options]), capture_output=True, text=True,
                              timeout=min(limit, HOUR - REAP_RESERVE), check=True)
    except subprocess.TimeoutExpired:
        reason = "Time limit reached"
    except subprocess.CalledProcessError as exc:
        reason = f"worker exited {exc.returncode}: {exc.stderr[-500:]}"
    else:
        row = json.loads(proc.stdout)
        row["wall_s"] = time.monotonic() - start
        if row["wall_s"] < limit:
            return row
        reason = "Time limit reached"
    elapsed = time.monotonic() - start
    return {**spec, "status": reason, "lp_s": elapsed, "wall_s": elapsed, "verify_ok": False, "r_feasible": None}


if __name__ == "__main__":
    from rnglab.experiments.nonblocking_search import _job

    print(json.dumps(_job(*json.load(sys.stdin))))
