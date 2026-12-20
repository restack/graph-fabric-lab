"""P3-U20 G. Confirm fixed designs on historical and previously unused seeds."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow
from rnglab.experiments import shared_links as sl


def design(config):
    """Validate the partition before opening a pool. There is no size search."""
    seeds = config["historical_seeds"] + config["holdout_seeds"]
    if (not config["holdout_seeds"] or seeds != config["seeds"] or len(seeds) != len(set(seeds))):
        raise ValueError("historical and holdout seeds must partition the experiment")
    if config["draws"] != {"counting": [0, 1, 2], "search": [0, 1]}:
        raise ValueError("expected the original five draws")
    batches = []
    for case in config["cases"]:
        cand = pc.candidate(case, case["n"])
        if isinstance(cand, str) or cand.d != case["d"]:
            raise ValueError("invalid fixed design")
        if case["stages"] not in (["holdout"], ["historical", "holdout"]):
            raise ValueError("each case requires a distinct holdout")
        batches.extend((case, cand, stage) for stage in case["stages"])
    return batches


def prepare(cand, config, seed):
    graph, _, a, via, plant = pc.fabric(cand, seed, config)
    starts = [aa.sigma_of(pc.matrix(graph, a, via, seed, "counting", k))
              for k in config["draws"]["counting"]]
    best = sl.stress(graph, a, via, starts, seed, config["stress"])
    return {"plant": plant, "stress": best, "records": []}


def summarize(blocks):
    rows = [r for b in blocks for r in b["records"]]
    return {**follow.summary(rows),
            "strict_flows": sum(r["upper"]["num"] <= r["upper"]["den"] for r in rows if "upper" in r),
            "distinct_inputs": len({(r["fabric_sha256"], r["traffic_sha"]) for r in rows})}


def evaluate(pool, config, case, cand, stage, log):
    seeds = config[stage + "_seeds"]
    baseline = pc.baseline(case)
    draws = [(kind, i) for kind in ("counting", "search") for i in config["draws"][kind]]
    draws.append(("reassigned", 0))
    blocks = []
    # A wave has at most one LP per worker. Finish it before launching any
    # further jobs, so a timeout prevents subsequent LPs from starting.
    for offset in range(0, len(seeds), config["workers"]):
        batch = seeds[offset:offset + config["workers"]]
        jobs = [pool.submit(prepare, cand, config, s) for s in batch]
        plants = [job.result() for job in jobs]
        for kind, index in draws:
            jobs = [pool.submit(pc.solve, cand, config, seed, kind, index,
                                sigma=b["stress"]["sigma"] if kind == "reassigned" else None)
                    for seed, b in zip(batch, plants, strict=True)]
            for block, job in zip(plants, jobs, strict=True):
                plant, row = job.result()
                if plant != block["plant"] or row["verdict"] == "inconsistent":
                    raise ValueError("changed fabric or inconsistent LP evidence")
                if kind == "reassigned" and "upper" in row:
                    bound, upper = block["stress"], row["upper"]
                    if Fraction(bound["num"], bound["den"]) > Fraction(upper["num"], upper["den"]):
                        raise ValueError("unrestricted lower bound exceeds feasible load")
                block["records"].append(row)
                log.info("%s n=%d seed=%d %s[%d] %s %s %s feasible=%s split=%s %.3fs",
                         stage, cand.n, row["seed"], kind, index, row["traffic_sha"], row["status"],
                         row["verdict"], row["r_feasible"], row["r_split"], row["elapsed_s"])
        blocks.extend(plants)
    return dict(case=case, stage=stage, baseline=baseline, cost=pc.cost(case, baseline, cand),
                blocks=blocks, summary=summarize(blocks))


def run(config, log):
    batches = design(config)
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
        return {"batches": [evaluate(pool, config, *batch, log) for batch in batches]}
