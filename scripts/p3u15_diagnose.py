"""P3-U15 post-hoc diagnosis (written after the fluid prediction was logged): which target pairs
load the hottest link under the transfer split, and how the transfer split differs from even spray.

Usage: uv run python scripts/p3u15_diagnose.py [results/p3u15-fluid/<run>/result.json]

Reads the fluid record and rebuilds each transfer split with placement_transfer._build, which loads
the checkpoint or re-solves the source LP. Prints one JSON object per cell; nothing is written.
"""

import json
import sys
from pathlib import Path

import numpy as np

from rnglab import oversub
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import placement_transfer as pt
from rnglab.traffic import Traffic, demand

ROOT = Path(__file__).resolve().parents[1]


def cell(config: dict, build: dict) -> dict:
    w, s = build["workload"], build["seed"]
    design = json.dumps(config["design"], sort_keys=True)
    topo, att, routing = hw._fabric(design, "rng", s)
    spec = hw._spec(config, w, 1.0)
    source, target = pt.matrix(att, topo.n, spec, build["source_seed"]), pt.matrix(att, topo.n, spec, s)
    fresh = pt._build(config, w, s, build["source_seed"], str(ROOT / config["checkpoint"]))
    if fresh["weights_sha256"] != build["weights_sha256"]:
        raise ValueError(f"{w} seed {s}: rebuilt weights differ from the record")
    split = pt._float_split(fresh)
    on_target = oversub.split_load(topo, routing, target, split)
    even = oversub.ecmp(topo, routing, target)
    peak = int(np.argmax(on_target.utilization))
    n = topo.n
    source_demand = np.zeros(n * n)
    np.add.at(source_demand, source.src.astype(np.int64) * n + source.dst, demand(source, topo.capacity))
    target_demand = demand(target, topo.capacity)
    key = target.src.astype(np.int64) * n + target.dst
    on_peak = []
    for i in range(target.src.size):
        one = Traffic(src=target.src[i:i + 1], dst=target.dst[i:i + 1], rate=target.rate[i:i + 1], meta={})
        load = oversub.split_load(topo, routing, one, split).arc_load[peak]
        if load > 1e-9:
            on_peak.append((float(load), int(target.src[i]), int(target.dst[i]), float(target_demand[i]),
                            float(source_demand[key[i]])))
    on_peak.sort(reverse=True)
    rows = routing.dst_index[source.dst]
    shares = split.spray[source.src, rows, :]
    direct = np.array([shares[i, j] if (j := np.searchsorted(topo.neighbors(a), t)) < topo.degree[a]
                       and topo.neighbors(a)[j] == t else np.nan
                       for i, (a, t) in enumerate(zip(source.src.tolist(), source.dst.tolist()))])
    covered = source_demand[key] > 0
    ratio = target_demand[covered] / source_demand[key][covered]
    head = on_peak[0]
    return {
        "workload": w, "seed": s, "source_seed": build["source_seed"],
        "peak_arc": [int(topo.arc_src[peak]), int(topo.nbr[peak])],
        "peak_target": float(on_target.utilization[peak]), "peak_source_same_arc": float(
            oversub.split_load(topo, routing, source, split).utilization[peak]),
        "largest_pair_on_peak": {"pair": head[1:3], "load": head[0], "target_demand": head[3], "source_demand": head[4],
                                 "adjacent_over_peak": bool(head[1] == topo.arc_src[peak] and head[2] == topo.nbr[peak])},
        "pairs_on_peak": len(on_peak), "top5_share_of_peak": sum(x[0] for x in on_peak[:5]) / sum(x[0] for x in on_peak),
        "source_adjacent_pairs": int((~np.isnan(direct)).sum()),
        "source_direct_share_median": float(np.nanmedian(direct)),
        "spray_effective_arcs_median": float(np.median(1.0 / (shares ** 2).sum(axis=1))),
        "covered_volume_ratio": {"median": float(np.median(ratio)), "p90": float(np.quantile(ratio, 0.9)),
                                 "max": float(ratio.max())},
        "mean_utilization": {"transfer": float(on_target.utilization.mean()), "even": float(even.utilization.mean())},
        "arcs_over_capacity": {"transfer": int((on_target.utilization > 1).sum()), "even": int((even.utilization > 1).sum())},
    }


def main(argv: list[str]) -> None:
    path = Path(argv[0]) if argv else max((ROOT / "results" / "p3u15-fluid").glob("*/result.json"))
    record = json.loads(path.read_text())
    for build in record["result"]["builds"]:
        print(json.dumps(cell(record["config"], build)), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
