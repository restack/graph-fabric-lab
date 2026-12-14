"""Post-hoc P3-U8 checks. Replicate one wired Clos plane and one RNG eight times.

Reopen the recorded per-rail wins so that the traffic seeds, n, p and h are
traceable to the original search. Each resized graph gets its own permutations.
"""
import json
import math
from pathlib import Path

import numpy as np

from rnglab import aifabric, fattree, oversub, shortest, traffic
from rnglab.experiments import permutation_audit, spread
from rnglab.experiments.tier_crossover import RAILS, clos


def clos_reference(endpoints, ports, seeds):
    """Compare ECMP on actual wires with the original full-spine count."""
    topo, att = aifabric.rail_fat_tree(endpoints, ports, gpus_per_server=1)
    m = topo.meta
    leaves = np.arange(m["tiers"]["leaf"], dtype=np.int32)
    shift = traffic.Traffic(leaves, (leaves + m["leaves_per_pod"]) % len(leaves), np.ones(len(leaves)), {})
    route = shortest.build(topo)
    random_r = [oversub.ecmp(topo, route, traffic.permutation(leaves, seed)).r for seed in seeds]
    full = fattree.topology(ports, 1, m["pods"], tors_per_pod=m["leaves_per_pod"])
    ideal = clos(endpoints, ports)["switches"]
    if full.n != ideal:
        raise ValueError("full-spine control disagrees with the registered count")
    return {"ideal": RAILS * ideal, "wired": RAILS * topo.n, "plane": aifabric.counts(topo, att),
            "pods": m["pods"], "leaves_per_pod": m["leaves_per_pod"], "spine_pod_links": m["spine_pod_links"],
            "max_ports": int((topo.link_degree + topo.capacity).max()),
            "full_shift_r": oversub.ecmp(full, shortest.build(full), shift).r,
            "wired_shift_r": oversub.ecmp(topo, route, shift).r,
            "wired_random_r": random_r, "random_stats": spread(random_r)}


def run(config, log):
    source = json.loads(Path(config["source"]).read_text())
    if source["seeds"] != config["seeds"] or source["config"]["matrices"] != 2:
        raise ValueError("expected the original P3-U8 two permutations per graph seed")
    cases = []
    for case in source["result"]["checks"]:
        if case["rng"] != "per_rail":
            continue
        e, p, found = case["endpoints"], case["ports"], case["found"]
        ref = clos_reference(e, p, config["seeds"])
        log.info("%d endpoints, %d ports, Clos %s", e, p, ref)
        designs = []
        for n in (found["n"], math.ceil(found["n"] * (1 + config["step"]))):
            # figure14 is the single-NIC placement used by tier_crossover for one rail.
            design = dict(gpus=e, ports=p, placement="figure14", tors=n, h=found["routing"]["h"])
            audit = permutation_audit.run({**config, "design": design, "p": [found["routing"]["p"]]}, log)
            rows = audit["records"]
            if not all(r["status"] == "Optimal" and r["verify_ok"] for r in rows):
                raise RuntimeError(f"incomplete audit of {n} ToRs")
            stats = {kind: {k: spread([r[k] for r in rows if r["kind"] == kind])
                            for k in ("r_count", "r_feasible", "r_split")} for kind in ("search", "counting")}
            passed = all(max(r["r_feasible"], r["r_split"]) <= 1 + config["pass_tolerance"] for r in rows)
            saving = {k: 1 - RAILS * n / ref[k] for k in ("ideal", "wired")}
            log.info("n=%d, pass=%s, stats=%s, savings=%s", n, passed, stats, saving)
            designs.append({"candidate": audit["candidate"], "switches": RAILS * n, "pass": passed,
                            "saving": saving, "stats": stats, "records": rows})
        cases.append({"gpus": RAILS * e, "ports": p, "clos": ref, "designs": designs})
    return {"source_run": source["run"], "cases": cases}
