"""P3-U16 mechanism check: how close the LP split loads every link to its maximum, and how far each
precision's integer weights move the links (phase3/notes/u16.md, results section 6).

Usage:
    uv run --frozen python scripts/p3u16_perturbation.py [results/p3u16-weight-precision/<run>/result.json]

It rebuilds each (workload, seed) of the run through weight_precision._static with the run's config
and checkpoint, so it reuses the cached LP splits when present and solves them (one at a time, at
most a minute each) when not, then rewrites and parses the same weights files. Per cell it prints the
links within 1e-4, 1e-3 and 1e-2 (relative) of the full split's peak, and per condition the
replayed peak and the mean, standard deviation, 99th percentile and maximum of the per-link change
in utilization against the full split.
"""

import json
import sys
from pathlib import Path

import numpy as np

from rnglab import attachment, oversub
from rnglab import weight_precision as wp
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import weight_precision as ex

REPO = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else sorted((REPO / "results" / "p3u16-weight-precision").glob("*/result.json"))[-1]
    config = json.loads(path.read_text())["config"]
    design = json.dumps(config["design"], sort_keys=True)
    for s in config["seeds"]:
        for w in config["workloads"]:
            st = ex._static(config, w, s, Path(config["checkpoint"]))
            topo, att, routing = hw._fabric(design, "rng", s)
            phases, _ = hw._workload(att, topo.n, hw._spec(config, w, 1.0), 1, s)
            demand = attachment.switch_traffic(att, phases[0])
            base = Path(config["checkpoint"]) / "static" / f"{w}-{s}-{st['static_key']}.npz"
            saved = np.load(base)
            full = oversub.split_load(topo, routing, demand, oversub.Split(saved["spray"], saved["point"], {}))
            u = full.utilization
            near = [int((u >= full.r * (1 - e)).sum()) for e in (1e-4, 1e-3, 1e-2)]
            print(f"{w} seed {s}: {u.size} links, full r {full.r:.6f}, within 1e-4/1e-3/1e-2 of it: {near}")
            for name, c in st["conditions"].items():
                hat = wp.replay_split(wp.parse_weights(c["file"], topo.n), topo, routing)
                d = oversub.split_load(topo, routing, demand, hat).utilization - u
                print(f"  {name:8s} r_hat {(u + d).max():.6f}  change mean {d.mean():+.2e} "
                      f"std {d.std():.2e} p99 {np.quantile(d, 0.99):+.4f} max {d.max():+.4f} min {d.min():+.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
