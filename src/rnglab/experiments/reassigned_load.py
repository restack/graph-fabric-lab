"""P3-U20 F. Replay the strongest E2 demand of each fixed plant on Spraypoint."""

import hashlib
import json
import multiprocessing
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction

from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import shared_links as sl
from rnglab.experiments import spread


def _read(source):
    path = sl.ROOT / "results" / source["experiment"] / source["run"] / "result.json"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("source digest")
    record = json.loads(raw)
    if (record["run"] != source["run"] or record["experiment"] != source["experiment"]
            or record["git"]["dirty"] is not False):
        raise ValueError("wrong input record")
    return record


def focus(record):
    """All original demands without a proof at one or above 1.0001."""
    return [(batch["case"]["gpus"], row["seed"])
            for batch in record["result"]["cases"] for row in batch["records"]
            if not (("upper" in row and row["upper"]["num"] <= row["upper"]["den"])
                    or ("lower" in row and row["lower"]["num"]*10000 > row["lower"]["den"]*10001))]


def inventory(config):
    """Fix the exact E2 winners. There is no search over sizes or demands in F."""
    record = _read(config["source"])
    expected = [(c["gpus"], c["n"], c["d"], s) for c in config["cases"] for s in config["seeds"]]
    trials = [b for b in record["result"]["blocks"] if "stress" in b]
    if "refine" in config:
        initial = _read(config["refine"])
        chosen = focus(initial)
        if (initial["config"]["source"] != config["source"]
                or chosen != [(g, s) for g, n, d, s in expected]):
            raise ValueError("refinement must cover precisely the original boundary cases")
        trials = [b for b in trials if (b["gpus"], b["seed"]) in chosen]
    elif record["seeds"] != config["seeds"]:
        raise ValueError("wrong seed inventory")
    if [(b["gpus"], b["n"], b["d"], b["seed"]) for b in trials] != expected:
        raise ValueError("incomplete or reordered set of E2 finalists")
    return {(b["gpus"], b["seed"]): b["stress"] for b in trials}


def summary(rows):
    counts = dict(Counter(r["verdict"] for r in rows))
    loads = {k: spread([r[k] for r in rows]) for k in ("r_feasible", "r_split", "ecmp_r")
             if all(r[k] is not None for r in rows)}
    return {"counts": counts, **loads}


def run(config, log):
    winners = inventory(config)
    cases = []
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=ctx) as pool:
        for case in config["cases"]:
            gpus = case["gpus"]
            cand = pc.candidate(case, case["n"])
            if isinstance(cand, str) or cand.d != case["d"]:
                raise ValueError("changed finalist")
            jobs = {seed: pool.submit(pc.solve, cand, config, seed, "reassigned", 0,
                                      sigma=winners[gpus, seed]["sigma"]) for seed in config["seeds"]}
            rows = []
            for seed, job in jobs.items():
                plant, row = job.result()
                w = winners[gpus, seed]
                lower = Fraction(w["num"], w["den"])
                if "upper" in row:
                    upper = row["upper"]
                    if lower > Fraction(upper["num"], upper["den"]):
                        raise ValueError("E lower bound exceeds F feasible load")
                if row["verdict"] == "inconsistent":
                    raise ValueError("inconsistent LP bounds")
                rows.append(dict(**row, plant=plant, unrestricted_lower=str(lower)))
                log.info("%d seed=%d %s %s %s feasible=%s split=%s %.3fs", gpus, seed,
                         row["traffic_sha"], row["status"], row["verdict"], row["r_feasible"],
                         row["r_split"], row["elapsed_s"])
            cases.append(dict(case=case, records=rows, summary=summary(rows)))
    return {"cases": cases}
