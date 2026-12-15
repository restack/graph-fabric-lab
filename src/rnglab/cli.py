"""`rnglab run <config.yaml>` runs one experiment and records it.

Each run writes results/<experiment>/<run>/ with a copy of the config, run.log,
and result.json (seeds, git commit, timings, the experiment's result). The run
name is the UTC start time plus the short commit, so names sort by time.

A config names its experiment kind; the kind is the module
rnglab.experiments.<kind>, whose run(config, log) returns a JSON-able dict.
"""

import argparse
import importlib
import json
import logging
import platform
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import networkx
import numpy as np
import scipy
import yaml

CODE_PATHS = ["src", "experiments", "scripts", "pyproject.toml", "uv.lock"]
CHECKPOINTED = ("tier_crossover", "adversarial_audit")  # kinds whose run() takes run_dir and resume_from


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rnglab")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="run one experiment config")
    run_parser.add_argument("config", type=Path)
    run_parser.add_argument("--results", type=Path, default=Path("results"))
    run_parser.add_argument("--resume-from", type=Path, help="prior run directory with LP checkpoints "
                            f"({', '.join(CHECKPOINTED)})")
    args = parser.parse_args(argv)
    print(run(args.config, args.results, resume_from=args.resume_from))
    return 0


def run(config_path: Path, results_root: Path, *, resume_from: Path | None = None) -> Path:
    config = _parse_config(config_path)
    if resume_from is not None:
        if config["kind"] not in CHECKPOINTED or not (resume_from / "lp").is_dir():
            raise ValueError(f"--resume-from requires a {' or '.join(CHECKPOINTED)} run directory with LP checkpoints")
    commit, dirty = _git_state(config_path.resolve().parent)
    started = datetime.now(UTC)
    run_name = f"{started:%Y%m%dT%H%M%SZ}-{commit[:7]}"
    run_dir = results_root / config["experiment"] / run_name
    run_dir.mkdir(parents=True)
    shutil.copyfile(config_path, run_dir / "config.yaml")

    log = _open_log(run_dir / "run.log")
    try:
        log.info("experiment %s kind %s seeds %s", config["experiment"], config["kind"], config["seeds"])
        log.info("git commit %s%s", commit, " (dirty code tree)" if dirty else "")
        experiment = importlib.import_module(f"rnglab.experiments.{config['kind']}")
        t0 = time.perf_counter()
        if config["kind"] in CHECKPOINTED:
            result = experiment.run(config, log, run_dir=run_dir, resume_from=resume_from)
        else:
            result = experiment.run(config, log)
        elapsed = time.perf_counter() - t0
        log.info("done in %.1f s", elapsed)
    finally:
        _close_log(log)

    record = {
        "experiment": config["experiment"],
        "kind": config["kind"],
        "run": run_name,
        "seeds": config["seeds"],
        "git": {"commit": commit, "dirty": dirty},
        "started_utc": started.isoformat(timespec="seconds"),
        "elapsed_s": round(elapsed, 3),
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "networkx": networkx.__version__,
        },
        "config": config,
        "result": result,
    }
    (run_dir / "result.json").write_text(json.dumps(record, indent=2, default=_to_json) + "\n")
    return run_dir


def _parse_config(path: Path) -> dict:
    config = yaml.safe_load(path.read_text())
    if not isinstance(config, dict):
        raise ValueError(f"{path}: config must be a mapping")
    for key in ("experiment", "kind"):
        if not isinstance(config.get(key), str) or not config[key]:
            raise ValueError(f"{path}: '{key}' must be a non-empty string")
    seeds = config.get("seeds")
    if not isinstance(seeds, list) or not seeds or not all(isinstance(s, int) for s in seeds):
        raise ValueError(f"{path}: 'seeds' must be a non-empty list of integers")
    return config


def _git_state(cwd: Path) -> tuple[str, bool]:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    commit = git("rev-parse", "HEAD")
    root = Path(git("rev-parse", "--show-toplevel"))
    dirty = bool(git("-C", str(root), "status", "--porcelain", "--", *CODE_PATHS))
    return commit, dirty


def _open_log(path: Path) -> logging.Logger:
    log = logging.getLogger(f"rnglab.run.{path.parent.name}")
    log.setLevel(logging.INFO)
    log.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in (logging.FileHandler(path), logging.StreamHandler(sys.stderr)):
        handler.setFormatter(formatter)
        log.addHandler(handler)
    return log


def _close_log(log: logging.Logger) -> None:
    for handler in list(log.handlers):
        handler.close()
        log.removeHandler(handler)


def _to_json(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")
