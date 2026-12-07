"""U7: ShuffleBox graphs against random regular graphs of the same n, d and seed.

Per case and seed: audit the ShuffleBox plant, then for both graphs the degree, spectral gap,
diameter, mean distance, and Spraypoint level sizes and path length distribution at every p in
`ps` (default flags, verifier run on each table). A case may set `shufflebox:` keyword
arguments for rnglab.shufflebox.generate.
"""

import time

import numpy as np

from rnglab.experiments import spread
from rnglab.paths import path_length_pmf
from rnglab.shufflebox import audit, generate
from rnglab.spraypoint import SpraypointConfig, build, level_sizes
from rnglab.topology import distance_profile, random_regular, spectral_gap
from rnglab.verify import verify


def run(config: dict, log) -> dict:
    baselines: dict[tuple, dict] = {}  # (n, d, seed) -> random regular measurements, shared by cases
    cases = {}
    for case in config["cases"]:
        n, d, args = case["n"], case["d"], case.get("shufflebox", {})
        per_seed = []
        for seed in config["seeds"]:
            t0 = time.perf_counter()
            topo = generate(n, d, seed, **args)
            report = audit(topo)
            sb = _measure(topo, seed, config)
            key = (n, d, seed)
            if key not in baselines:
                baselines[key] = _measure(random_regular(n, d, seed), seed, config)
            rr = baselines[key]
            per_seed.append({"seed": seed, "audit": report, "shufflebox": sb, "random_regular": rr})
            log.info("%s seed %d: degree %.2f [%d, %d] paths %s violations %d | gap %.2f vs %.2f, "
                     "diameter %d vs %d, mean %.4f vs %.4f, CDF(3) %s vs %s (%.1f s)",
                     case["name"], seed, report["degree"]["mean"], report["degree"]["min"],
                     report["degree"]["max"], report["paths"], sum(report["violations"].values()),
                     sb["spectral_gap"], rr["spectral_gap"], sb["diameter"], rr["diameter"],
                     sb["mean_distance"], rr["mean_distance"],
                     {p: round(sb["spraypoint"][str(p)]["cdf"][3], 4) for p in config["ps"]},
                     {p: round(rr["spraypoint"][str(p)]["cdf"][3], 4) for p in config["ps"]},
                     time.perf_counter() - t0)
        cases[case["name"]] = {
            "n": n,
            "d": d,
            "shufflebox_args": args,
            "audit": _summarize_audit([s["audit"] for s in per_seed]),
            "shufflebox": _summarize([s["shufflebox"] for s in per_seed]),
            "random_regular": _summarize([s["random_regular"] for s in per_seed]),
            "per_seed": per_seed,
        }
    return {"ps": config["ps"], "h": config["h"], "cases": cases}


def _measure(topo, seed: int, config: dict) -> dict:
    profile = distance_profile(topo)
    spectrum = spectral_gap(topo)
    out = {
        "degree_mean": float(topo.degree.mean()),
        "connected": profile["connected"],
        "diameter": profile["diameter"],
        "mean_distance": profile["mean"],
        "hop_fraction": profile["fraction"],
        "spectral_gap": spectrum["gap"],
        "lambda": spectrum["lambda"],
        "lambda_over_ramanujan": spectrum["lambda"] / spectrum["ramanujan_bound"],
        "spraypoint": {},
    }
    for p in config["ps"]:
        routing = build(topo, SpraypointConfig(p=p, h=config["h"], seed=seed))
        pmf = path_length_pmf(topo, routing)
        out["spraypoint"][str(p)] = {
            "ell": routing.meta["ell"],
            "verify_ok": verify(topo, routing).ok,
            "levels": {k: float(v.mean()) for k, v in level_sizes(routing).items()},
            "pmf": pmf.tolist(),
            "cdf": np.cumsum(pmf).tolist(),
            "mean_length": float(np.arange(pmf.size) @ pmf / pmf.sum()),
        }
    return out


def _summarize(runs: list[dict]) -> dict:
    scalars = ["degree_mean", "diameter", "mean_distance", "spectral_gap", "lambda", "lambda_over_ramanujan"]
    out = {k: spread([r[k] for r in runs]) for k in scalars}
    out["connected_all"] = all(r["connected"] for r in runs)
    out["spraypoint"] = {}
    for p, first in runs[0]["spraypoint"].items():
        rows = [r["spraypoint"][p] for r in runs]
        hops = max(len(x["pmf"]) for x in rows)
        pmfs = np.array([x["pmf"] + [0.0] * (hops - len(x["pmf"])) for x in rows])
        cdfs = np.cumsum(pmfs, axis=1)
        out["spraypoint"][p] = {
            "ell": first["ell"],
            "verify_ok_all": all(x["verify_ok"] for x in rows),
            "levels": {k: spread([x["levels"][k] for x in rows]) for k in first["levels"]},
            "pmf": {str(k): spread(pmfs[:, k]) for k in range(hops)},
            "cdf": {str(k): spread(cdfs[:, k]) for k in range(hops)},
            "mean_length": spread([x["mean_length"] for x in rows]),
        }
    return out


def _summarize_audit(reports: list[dict]) -> dict:
    return {
        "geometry": reports[0]["geometry"],
        "geometry_same_all": all(r["geometry"] == reports[0]["geometry"] for r in reports),
        "violations": {k: sum(r["violations"][k] for r in reports) for k in reports[0]["violations"]},
        "rooms": reports[0]["rooms"],
        "boxes": spread([r["boxes"] for r in reports]),
        "trunks_per_room_pair": [min(r["trunks_per_room_pair"][0] for r in reports),
                                 max(r["trunks_per_room_pair"][1] for r in reports)],
        "rport_shuffleback_fraction": spread([r["rport_shuffleback_fraction"] for r in reports]),
        "cport_shuffleback_fraction": spread([r["cport_shuffleback_fraction"] for r in reports]),
        "max_connectors_enabled": max(r["max_connectors_enabled"] for r in reports),
        "max_connectors_any": max(len(r["connectors_histogram"]) - 1 for r in reports),
        "paths": {k: spread([r["paths"][k] for r in reports]) for k in reports[0]["paths"]},
        "degree_mean": spread([r["degree"]["mean"] for r in reports]),
        "degree_min": min(r["degree"]["min"] for r in reports),
        "degree_max": max(r["degree"]["max"] for r in reports),
    }
