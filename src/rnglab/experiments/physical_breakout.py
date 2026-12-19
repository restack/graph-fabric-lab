"""P3-U20 H: keep U8 NICs and bandwidth fixed while breaking each fabric port into lanes.

The LP unit is one lane. A NIC injects the same four units as the four
lanes on a fabric port. Compare demands in NIC units to the pinned A record.
"""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import fixed_confirmation as fixed
from rnglab.experiments import physical_baseline as baseline
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow


def candidates(case, units):
    """Return designs in physical port units and in solver (100G lane) units."""
    q = units["lanes_per_port"]
    if (type(q) is not int or q != pc.shufflebox.F_R or units["lane_gbps"] <= 0
            or units["nic_gbps"] != units["port_gbps"] or q * units["lane_gbps"] != units["port_gbps"]):
        raise ValueError("NIC and port rates must equal the total lane rate")
    n = case["n"]
    if case["gpus"] % pc.RAILS or n != case["u8_tors"]:
        raise ValueError("changed U8 switch count or incomplete rails")
    lo, extra = divmod(case["gpus"] // pc.RAILS, n)
    hi = lo + bool(extra)
    d = case["fabric_ports"]
    if d <= 0 or d + hi != case["ports"] or n * d % 2:
        raise ValueError("physical port budget")
    return pc.ns.Candidate(n, d, lo, hi, extra), pc.ns.Candidate(n, d*q, lo*q, hi*q, extra)


def cost(case, ports, lanes):
    counts = pc.cost(case, pc.baseline(case), ports)
    return {**counts, "allocated_400g_pairs": counts["allocated_fabric_ports"] // 2,
            "allocated_100g_pairs": lanes.n * lanes.d * pc.RAILS // 2}


def history(config, source, case):
    """Match the old 400G loads, including U8's two shared random draws per seed."""
    if (source["kind"] != "physical_baseline" or source["seeds"] != config["historical_seeds"]
            or source["config"]["wiring"] != config["plant"]):
        raise ValueError("wrong reference sample")
    data = source["result"]
    gpus = case["gpus"]
    des, = [x for x in data["designs"] if x["gpus"] == gpus]
    ports, lanes = candidates(case, config["units"])
    if (baseline.capacity(des).tolist() != ports.capacity().tolist()
            or (des["n"], des["d"], des["ports"]) != (ports.n, ports.d, case["ports"])
            or config["spraypoint"] != {k: des[k] for k in ("p", "h")}):
        raise ValueError("U8 placement or topology changed")

    all_seeds = {}
    for s in source["seeds"]:
        graph, _, adj, via = baseline.logical(des, s)
        old = [r for r in data["lps"] if r["group"] == "replay" and r["gpus"] == gpus and r["seed"] == s]
        expected = [(k, i) for k in ("counting", "search") for i in config["draws"][k]]
        if [(r["kind"], r["index"]) for r in old] != expected:
            raise ValueError("incomplete or duplicated U8 samples")
        inputs = {}
        for r in old:
            kind, i = r["kind"], r["index"]
            tr = pc.matrix(graph, adj, via, s, kind, i)
            sigma = aa.sigma_of(tr)
            if aa.traffic_sha(tr, graph.capacity) != r["traffic_sha"]:
                raise ValueError("U8 demand changed")
            if kind == "search":
                new = pc.ns.switch_permutation(lanes.capacity(), pc.ns.traffic_seed(s, i))
                if not np.array_equal(aa.sigma_of(new), sigma):
                    raise ValueError("new random draw is not the U8 permutation")
            key = ("u8_counting" if kind == "counting" else "search", i)
            inputs[key] = (sigma, r["traffic_sha"])
        witnesses = [w for w in data["witnesses"] if w["gpus"] == gpus and w["seed"] == s]
        roles = ["plant", "template"] if ports.d % pc.shufflebox.F_R else ["plant"]
        if sorted(w["role"] for w in witnesses) != roles:
            raise ValueError("A witness inventory")
        for w in witnesses:
            sigma = aa.unpack(w["sigma"], aa.SIGMA_DTYPE)
            tr = pc.full_permutation(graph, sigma)
            if aa.traffic_sha(tr, graph.capacity) != w["traffic_sha"]:
                raise ValueError("wrong A witness")
            inputs["a_" + w["role"], 0] = (sigma, w["traffic_sha"])
        all_seeds[s] = inputs
    return all_seeds


def controls(pool, config, batch, history_by_seed, log):
    """Add only the historical demands not already present as random draws."""
    case = batch["case"]
    ports, lanes = candidates(case, config["units"])
    reference = []
    for block in batch["blocks"]:
        s = block["plant"]["seed"]
        graph, _, a, via, _ = pc.fabric(lanes, s, config)
        for row in block["records"]:
            if row["kind"] == "search":
                i = row["index"]
                tr = pc.matrix(graph, a, via, s, "search", i)
                if aa.traffic_sha(tr, ports.capacity()) != history_by_seed[s]["search", i][1]:
                    raise ValueError("nonmatching 400G control")
    keys = [key for key in next(iter(history_by_seed.values())) if key[0] != "search"]
    for kind, i in keys:
        jobs = [pool.submit(pc.solve, lanes, config, s, kind, i, sigma=history_by_seed[s][kind, i][0])
                for s in history_by_seed]
        for block, job in zip(batch["blocks"], jobs, strict=True):
            info, row = job.result()
            if info != block["plant"] or row["verdict"] == "inconsistent":
                raise ValueError("inconsistent H control")
            s = row["seed"]
            old_sha = history_by_seed[s][kind, i][1]
            reference.append(dict(row, original_sha=old_sha))
            log.info("control n=%d seed=%d %s[%d] %s -> %s %s %s feasible=%s split=%s %.3fs",
                     lanes.n, s, kind, i, old_sha, row["traffic_sha"], row["status"], row["verdict"],
                     row["r_feasible"], row["r_split"], row["elapsed_s"])
    batch["controls"] = reference
    batch["control_summary"] = fixed.summarize([{"records": reference}])


def run(config, log):
    seeds = config["historical_seeds"] + config["holdout_seeds"]
    if (not config["holdout_seeds"] or seeds != config["seeds"] or len(set(seeds)) != len(seeds)
            or config["workers"] < len(config["historical_seeds"])):
        raise ValueError("invalid seed partition or insufficient control wave size")
    source = follow._read(config["source"])
    histories = [history(config, source, case) for case in config["cases"]]
    batches = []
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=config["workers"], mp_context=ctx) as pool:
        for case, old in zip(config["cases"], histories, strict=True):
            ports, lanes = candidates(case, config["units"])
            for stage in ("historical", "holdout"):
                batch = fixed.evaluate(pool, config, case, lanes, stage, log)
                batch["cost"] = cost(case, ports, lanes)
                if stage == "historical":
                    controls(pool, config, batch, old, log)
                batches.append(batch)
    return dict(batches=batches)
