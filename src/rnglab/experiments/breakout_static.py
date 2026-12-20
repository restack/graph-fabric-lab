"""LP preparation and content-addressed checkpoints for P3-U21.

The ordinary rnglab run command performs this stage. It can also be prepared
ahead of the packet run with python -m rnglab.experiments.breakout_static YAML.
Only job concurrency is configurable through RNGLAB_U21_LP_WORKERS (default 1).
"""

import json
import logging
import math
import multiprocessing
import os
import resource
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import yaml

from rnglab import htsim_export as hx
from rnglab import oversub, weight_precision
from rnglab.experiments import breakout_inputs as bi


def cache_dir(cfg):
    root = bi.ROOT / "results" / (cfg["experiment"] + "-checkpoint")
    root.mkdir(parents=True, exist_ok=True)
    return root


def clean_head(cfg):
    config = bi.ROOT / "experiments" / (cfg["experiment"] + ".yaml")
    if cfg != yaml.safe_load(config.read_text()):
        raise ValueError("use the experiment's committed configuration")
    if bi.git("status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock", "experiments",
              "scripts", "third_party/uet-htsim"):
        raise ValueError("P3-U21 requires a clean code tree")
    return bi.git("rev-parse", "HEAD")


def save(path, row):
    """Commit a job only after any extra evidence it needs has been moved into place."""
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps({"record": row, "sha256": bi.digest(row)}, allow_nan=False))
    tmp.replace(path)


def load(path, key):
    obj = json.loads(path.read_text())
    row = obj["record"]
    if row["key"] != key or bi.digest(row) != obj["sha256"]:
        raise ValueError(f"inconsistent checkpoint {path}")
    return row


def lp_key(cfg, case, inputs, code):
    return bi.digest([cfg, case, inputs, code])


def check_weight(cache, static):
    if static["weight_sha256"] is None:
        return None
    path = cache / (static["key"] + ".weights")
    if bi.sha(path) != static["weight_sha256"]:
        raise ValueError("weight file digest mismatch")
    return path


def solve(cfg, scene, file):
    """Solve once, then replay the continuous and the wire-format splits separately."""
    topo, route, tr = scene.topo, scene.route, scene.demand
    t0 = time.monotonic()
    optimum, split = oversub.lp_split(topo, route, tr, **cfg["lp"])
    seconds = time.monotonic() - t0
    if seconds >= 3600 or optimum.status == "Time limit reached":
        raise TimeoutError("LP budget exhausted")
    if optimum.status != "Optimal":
        raise ValueError(f"inconclusive LP: {optimum.status}")
    split_r = oversub.split_load(topo, route, tr, split).r
    even_r = oversub.ecmp(topo, route, tr).r
    out = dict(lp_s=seconds, status=optimum.status, columns=int(optimum.size["columns"]),
               lp_r=float(optimum.r), split_r=float(split_r), ecmp_r=float(even_r),
               quantized_r=None, weight_sha256=None, rows=None)
    if file is not None:
        scale = cfg["modes"]["oracle"]["weight_scale"]
        out["rows"] = hx.write_weights(file, topo, route, split, scale=scale)
        out["weight_sha256"] = bi.sha(file)
        del split
        # This decoder multiplies the per-link weight by arc multiplicity, matching GraphSwitch.
        weights = weight_precision.parse_weights(file, topo.n)
        weight_precision.validate(weights, topo, route)
        decoded = weight_precision.replay_split(weights, topo, route)
        del weights
        out["quantized_r"] = float(oversub.split_load(topo, route, tr, decoded).r)
    if any(not math.isfinite(v) or v <= 0 for k, v in out.items() if k.endswith("_r") and v is not None):
        raise ValueError("invalid LP or replay")
    return out


def prepare(cfg, case, modes, commit, code):
    cache = cache_dir(cfg)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        scene = bi.export(cfg, case, Path(temp))
        key = lp_key(cfg, case, scene.inputs, code)
        path = cache / (key + ".lp")
        if path.exists():
            saved = load(path, key)
            if (saved["case"] != case or saved["inputs"] != scene.inputs or saved["code"] != code
                    or saved["status"] != "Optimal" or not 0 < saved["lp_s"] <= saved["elapsed_s"] < 3600
                    or ("oracle" in modes) != (check_weight(cache, saved) is not None)):
                raise ValueError(f"invalid saved LP for {bi.label(case)}")
            return saved | {"from_checkpoint": True}
        weight = Path(temp) / "weights.txt" if "oracle" in modes else None
        result = solve(cfg, scene, weight)
        elapsed = time.monotonic() - start
        if elapsed >= 3600:
            raise TimeoutError(f"LP and replay budget exhausted for {bi.label(case)}")
        if weight:
            weight.replace(cache / (key + ".weights"))
        row = dict(case=case, inputs=scene.inputs, key=key, code=code, commit=commit,
                   elapsed_s=elapsed, rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, **result)
        save(path, row)
        return row | {"from_checkpoint": False}


def logline(row):
    return (f"LP {bi.label(row['case'])} {row['status']} {row['lp_s']:.2f}s "
            f"r={row['lp_r']:.8f} even={row['ecmp_r']:.8f} rss_kib={row['rss_kib']} "
            f"cached={row['from_checkpoint']} sha256={bi.digest(row)}")


def stage(cfg, log, commit):
    workers = int(os.getenv("RNGLAB_U21_LP_WORKERS", "1"))
    if not 1 <= workers <= 3:
        raise ValueError("use 1 to 3 LP workers")
    code = bi.source_id(commit, packets=False)
    jobs = list(bi.cases(cfg))
    # Avoid concurrent large breakout MoE LPs: submit one such case per seed
    # with the two other fabrics and the smaller workloads between them.
    jobs.sort(key=lambda j: (j[0]["seed"], j[0]["workload"] != "all_to_all"))
    rows = {}
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"),
                             max_tasks_per_child=1) as pool:
        futures = {pool.submit(prepare, cfg, case, modes, commit, code): case for case, modes in jobs}
        try:
            for future in as_completed(futures):
                case = futures[future]
                try:
                    row = future.result()
                except Exception:
                    log.error("LP failed for %s", bi.label(case))
                    raise
                rows[bi.label(case)] = row
                log.info(logline(row))
        finally:
            for future in futures:
                future.cancel()
    return [rows[bi.label(case)] for case, _ in bi.cases(cfg)]


if __name__ == "__main__":
    config = yaml.safe_load(Path(sys.argv[1]).read_text())
    head = clean_head(config)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logger = logging.getLogger("breakout_static")
    logger.info("prepare %s commit %s", config["experiment"], head)
    logger.info("prepared %d LPs", len(stage(config, logger, head)))
