"""U1: random regular graph properties per scale and seed (PLAN section 4)."""

import time

from rnglab.experiments import spread
from rnglab.topology import distance_profile, is_simple, random_regular, spectral_gap


def run(config: dict, log) -> dict:
    scales = {}
    for scale in config["scales"]:
        name, n, d = scale["name"], scale["n"], scale["d"]
        per_seed = []
        for seed in config["seeds"]:
            t0 = time.perf_counter()
            topo = random_regular(n, d, seed)
            profile = distance_profile(topo)
            spectrum = spectral_gap(topo)
            per_seed.append({
                "seed": seed,
                "simple": is_simple(topo),
                "regular": bool((topo.degree == d).all()),
                "connected": profile["connected"],
                "diameter": profile["diameter"],
                "mean_distance": profile["mean"],
                "hop_fraction": profile["fraction"],
                "spectrum": spectrum,
            })
            log.info("%s n=%d d=%d seed %d: diameter %s mean %.4f hops %s gap %.3f (%.2f s)",
                     name, n, d, seed, profile["diameter"], profile["mean"],
                     [round(f, 4) for f in profile["fraction"][1:]], spectrum["gap"], time.perf_counter() - t0)
        max_hop = max(len(s["hop_fraction"]) for s in per_seed)
        scales[name] = {
            "n": n,
            "d": d,
            "all_simple_regular_connected": all(s["simple"] and s["regular"] and s["connected"] for s in per_seed),
            "hop_fraction": {
                str(k): spread([s["hop_fraction"][k] if k < len(s["hop_fraction"]) else 0.0 for s in per_seed])
                for k in range(1, max_hop)
            },
            "diameter": spread([s["diameter"] for s in per_seed]),
            "mean_distance": spread([s["mean_distance"] for s in per_seed]),
            "spectral_gap": spread([s["spectrum"]["gap"] for s in per_seed]),
            "lambda": spread([s["spectrum"]["lambda"] for s in per_seed]),
            "ramanujan_bound": per_seed[0]["spectrum"]["ramanujan_bound"],
            "per_seed": per_seed,
        }
    return {"scales": scales}
