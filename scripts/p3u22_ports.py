"""P3-U22 post hoc. Count interfaces and group widths, without assuming a hardware encoding.

uv run --frozen python scripts/p3u22_ports.py
uv run --frozen python scripts/p3u22_ports.py --weights  # U21 local checkpoints
uv run --frozen python scripts/p3u22_ports.py --resolve  # redo 18 U21 LPs if needed
"""

import argparse
import tempfile
from pathlib import Path

import numpy as np
import yaml

from rnglab import weight_precision as wp
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import first_hop as exp
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as source

LIMIT = 128


def wiring(graph, ports):
    """Return per-switch counts. Include only working lanes in the default spray."""
    host, remainder = np.divmod(graph.capacity, 4)
    if remainder.any() or (graph.link_degree > 4 * ports).any():
        raise ValueError("unexpected NIC or lane capacity")
    # If neighbors have equal-cost slots and a second pick among their links,
    # counts have to be proportional to lane multiplicities for uniform spray.
    gcd = np.gcd.reduceat(graph.arc_capacity, graph.indptr[:-1])
    return {"nic": host.astype(int), "active_lanes": graph.link_degree,
            "neighbors": graph.degree, "equal_slots": graph.link_degree // gcd}


def written_rows(graph, route, tab):
    """Count positive choices of each explicit row, ignoring implicit defaults."""
    wp.validate(tab, graph, route)
    links = np.zeros((graph.n, graph.n), dtype=int)
    links[graph.arc_src, graph.nbr] = graph.arc_capacity
    for kind in ("spray", "point"):
        rows = [(u, [v for v, weight in w.items() if weight > 0])
                for (k, _, u), w in tab.items() if k == kind]
        neighbors = np.array([len(v) for _, v in rows], dtype=int)
        lanes = np.array([links[u, v].sum() for u, v in rows], dtype=int)
        yield kind, neighbors, lanes


def plants(cfg):
    print("gpus\tseed\tmetric\tcount\tmin\tmean\tmax\tover_128")
    ports = {case["gpus"]: case["fabric_ports"] for case in cfg["cases"]}
    for group in exp.groups(cfg):
        draw = group[0]
        size, seed = draw.identity["gpus"], draw.identity["seed"]
        graph, _, _, _, plant = pc.fabric(draw.design, seed, draw.settings)
        if plant["sha256"] != draw.identity["fabric_sha256"]:
            raise ValueError("wrong plant")
        for label, values in wiring(graph, ports[size]).items():
            print(size, seed, label, len(values), values.min(), f"{values.mean():.6f}", values.max(),
                  (values > LIMIT).sum(), sep="\t")


def tables(cfg, resolve):
    print("gpus\tworkload\tseed\tkind\trows\tmax_neighbors\tneighbors_over_128\tmax_lanes\tlanes_over_128")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for src in cfg["packet_sources"]:
            record = source._read(src)
            packet = record["config"]
            for st in sorted(record["result"]["statics"], key=lambda s: bi.label(s["case"])):
                case = st["case"]
                if case["fabric"] != "breakout":
                    continue
                scene = bi.export(packet, case, folder)
                if scene.inputs != st["inputs"]:
                    raise ValueError("packet input mismatch")
                if resolve:
                    path = folder / "split.weights"
                    bs.solve(packet, scene, path)
                else:
                    path = bi.ROOT / "results" / (src["experiment"] + "-checkpoint") / (st["key"] + ".weights")
                if bi.sha(path) != st["weight_sha256"]:
                    raise ValueError("different weight file")
                tab = wp.parse_weights(path, scene.topo.n)
                for kind, neighbors, lanes in written_rows(scene.topo, scene.route, tab):
                    if neighbors.size != st["rows"][kind]:
                        raise ValueError("wrong number of overrides")
                    print(packet["design"]["gpus"], case["workload"], case["seed"], kind, len(neighbors),
                          neighbors.max(initial=0), (neighbors > LIMIT).sum(), lanes.max(initial=0),
                          (lanes > LIMIT).sum(), sep="\t", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--weights", action="store_true", help="inspect U21 overrides from local weight files")
    how.add_argument("--resolve", action="store_true", help="regenerate and inspect U21 overrides")
    args = parser.parse_args()
    config = yaml.safe_load((bi.ROOT / "experiments/p3u22-first-hop.yaml").read_bytes())
    if args.weights or args.resolve:
        tables(config, args.resolve)
    else:
        plants(config)
