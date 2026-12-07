"""U3: forwarding entries per router, k-shortest paths against Spraypoint (paper §3, p.3).

The paper's count: each of the k paths of every ordered pair puts one entry in every
router it traverses, so n=10K routers, k=8 and 4-router paths give 4kn^2 entries, 4kn =
320K per router. Measured here: Yen's k paths for `pairs` uniform ordered pairs per
seed, (n-1) times the mean routers per pair. Spraypoint by the same count: one entry
per (router, destination, next hop) over `destinations` sampled destination rows, plus
the one spray group of d next hops every router holds for all destinations.
"""

import dataclasses
import time

import numpy as np

from rnglab import graphs
from rnglab.experiments import spread
from rnglab.paths import k_shortest, k_shortest_entries, next_hop_entries
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

PAPER_ROUTERS_PER_PATH = 4


def run(config: dict, log) -> dict:
    n, d, k = config["n"], config["d"], config["k"]
    sp = config["spraypoint"]
    per_seed = []
    for seed in config["seeds"]:
        topo = graphs.make(config.get("graph", "random_regular"), n, d, seed)
        rng = np.random.default_rng([seed, 1])
        t = rng.integers(0, n, size=config["pairs"])
        s = rng.integers(0, n - 1, size=config["pairs"])
        s += s >= t
        t0 = time.perf_counter()
        paths = k_shortest(topo, s, t, [k])[k]
        t1 = time.perf_counter()

        mask = np.zeros(n, dtype=bool)
        mask[np.random.default_rng([seed, 3]).choice(n, size=config["destinations"], replace=False)] = True
        routed = dataclasses.replace(topo, endpoint=mask)
        routing = build(routed, SpraypointConfig(p=sp["p"], h=sp["h"], seed=seed))
        t2 = time.perf_counter()
        next_hops = next_hop_entries(routing)
        run = {
            "seed": seed,
            "k_shortest_entries": k_shortest_entries(n, paths["routers"]),
            "routers_per_path": float(paths["routers"].sum() / paths["paths"].sum()),
            "min_paths_found": int(paths["paths"].min()),
            "spraypoint_next_hop_entries": float(next_hops.mean()),
            "spraypoint_spray_group": float(topo.degree.mean()),
            "spraypoint_entries": float(next_hops.mean() + topo.degree.mean()),
            "spraypoint_verify_ok": verify(routed, routing).ok,
            "ell": routing.meta["ell"],
            "k_shortest_s": t1 - t0,
            "spraypoint_build_s": t2 - t1,
        }
        per_seed.append(run)
        log.info("seed %d: %d-shortest %.0f entries/router (%.3f routers/path, %.1fs); Spraypoint %.0f "
                 "(%.0f next hops + %.0f spray), verify %s", seed, k, run["k_shortest_entries"],
                 run["routers_per_path"], t1 - t0, run["spraypoint_entries"],
                 run["spraypoint_next_hop_entries"], run["spraypoint_spray_group"], run["spraypoint_verify_ok"])
    keys = [key for key, value in per_seed[0].items() if key != "seed" and not isinstance(value, bool)]
    return {
        "paper_entries": PAPER_ROUTERS_PER_PATH * k * n,
        "paper_counting": "4kn^2 entries over n routers: each of k paths per ordered pair, one entry per router traversed",
        **{key: spread([r[key] for r in per_seed]) for key in keys},
        "spraypoint_verify_ok_all": all(r["spraypoint_verify_ok"] for r in per_seed),
        "per_seed": per_seed,
    }
