"""U2: Spraypoint levels, verifier and path length distribution per case, flag variant and seed.

Each seed builds one graph (graph seed = hash key = the seed), then every flag variant on
that same graph, so a variant's difference from "default" is the flag's effect alone. A
case may set `graph` (default random_regular) and `variants` (a subset of the names; the
first one is the baseline the others are compared with).
"""

import time

import numpy as np

from rnglab.experiments import spread
from rnglab.paths import WEIGHTING, path_length_pmf
from rnglab.spraypoint import SpraypointConfig, build, level_sizes
from rnglab.topology import configuration_model, random_regular

GRAPHS = {"random_regular": random_regular, "configuration_model": configuration_model}
from rnglab.verify import verify


def run(config: dict, log) -> dict:
    variants = config["variants"]
    cases = {}
    for case in config["cases"]:
        names = case.get("variants", list(variants))
        per_variant = {name: [] for name in names}
        for seed in config["seeds"]:
            topo = GRAPHS[case.get("graph", "random_regular")](case["n"], case["d"], seed)
            default = None
            for name in names:
                cfg = SpraypointConfig(p=case["p"], h=config["h"], seed=seed, **variants[name])
                t0 = time.perf_counter()
                routing = build(topo, cfg)
                t1 = time.perf_counter()
                report = verify(topo, routing)
                t2 = time.perf_counter()
                pmf = path_length_pmf(topo, routing)
                default = default or (routing, pmf)
                sizes = level_sizes(routing)
                per_variant[name].append({
                    "seed": seed,
                    "ell": routing.meta["ell"],
                    "build_s": t1 - t0,
                    "verify_s": t2 - t1,
                    "verify_ok": report.ok,
                    "violations": report.violations,
                    "examples": report.examples[:5],
                    "or_nodes": report.stats["or_nodes"],
                    "or_without_ir_neighbor": report.stats["or_without_ir_neighbor"],
                    "max_pointing_hops": report.stats["max_pointing_hops"],
                    "level_mean": {k: float(v.mean()) for k, v in sizes.items()},
                    "level_min": {k: int(v.min()) for k, v in sizes.items()},
                    "level_max": {k: int(v.max()) for k, v in sizes.items()},
                    "pmf": pmf.tolist(),
                    "unreached": float(1 - pmf.sum()),
                    "mean_length": float(np.arange(pmf.size) @ pmf / pmf.sum()),
                    "same_tables_as_default": bool(
                        np.array_equal(routing.level, default[0].level)
                        and np.array_equal(routing.next_hop, default[0].next_hop)
                    ),
                    "max_abs_pmf_diff_vs_default": _max_abs_diff(pmf, default[1]),
                })
                log.info("%s %s seed %d: build %.2fs verify %.2fs ok=%s levels %s lengths %s",
                         case["name"], name, seed, t1 - t0, t2 - t1, report.ok,
                         {k: round(float(v.mean()), 1) for k, v in sizes.items()},
                         [round(100 * float(x), 2) for x in pmf])
        cases[case["name"]] = {**case, "h": config["h"],
                               "variants": {name: _summarize(runs) for name, runs in per_variant.items()}}
    return {"weighting": WEIGHTING, "cases": cases}


def _summarize(runs: list[dict]) -> dict:
    hops = max(len(r["pmf"]) for r in runs)
    pmfs = np.array([r["pmf"] + [0.0] * (hops - len(r["pmf"])) for r in runs])
    cdfs = np.cumsum(pmfs, axis=1)
    levels = runs[0]["level_mean"].keys()
    return {
        "verify_ok_all": all(r["verify_ok"] for r in runs),
        "ell": runs[0]["ell"],
        "level_mean": {k: spread([r["level_mean"][k] for r in runs]) for k in levels},
        "level_range": {k: [min(r["level_min"][k] for r in runs), max(r["level_max"][k] for r in runs)] for k in levels},
        "pmf": {str(k): spread(pmfs[:, k]) for k in range(hops)},
        "cdf": {str(k): spread(cdfs[:, k]) for k in range(hops)},
        "unreached": spread([r["unreached"] for r in runs]),
        "mean_length": spread([r["mean_length"] for r in runs]),
        "or_without_ir_neighbor": spread([r["or_without_ir_neighbor"] for r in runs]),
        "same_tables_as_default": [r["same_tables_as_default"] for r in runs],
        "max_abs_pmf_diff_vs_default": spread([r["max_abs_pmf_diff_vs_default"] for r in runs]),
        "build_s": spread([r["build_s"] for r in runs]),
        "verify_s": spread([r["verify_s"] for r in runs]),
        "per_seed": runs,
    }


def _max_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    size = max(a.size, b.size)
    return float(np.abs(np.pad(a, (0, size - a.size)) - np.pad(b, (0, size - b.size))).max())
