"""P3-U22 post hoc. Count interfaces and group widths, without assuming a hardware encoding.

uv run --frozen python scripts/p3u22_ports.py
uv run --frozen python scripts/p3u22_ports.py --weights  # U21 local checkpoints
uv run --frozen python scripts/p3u22_ports.py --resolve  # redo 18 U21 LPs if needed
Add --members to --weights or --resolve to count entries per switch.
Use --check to compare the wiring to u22-ports.tsv. With --weights or --resolve,
also check u22-weights.tsv and u22-members.tsv in a single pass.
"""

import argparse
import io
import math
import sys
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


def plants(cfg, out=None):
    print("gpus\tseed\tmetric\tcount\tmin\tmean\tmax\tover_128", file=out)
    ports = {case["gpus"]: case["fabric_ports"] for case in cfg["cases"]}
    for group in exp.groups(cfg):
        draw = group[0]
        size, seed = draw.identity["gpus"], draw.identity["seed"]
        graph, _, _, _, plant = pc.fabric(draw.design, seed, draw.settings)
        if plant["sha256"] != draw.identity["fabric_sha256"]:
            raise ValueError("wrong plant")
        for label, values in wiring(graph, ports[size]).items():
            print(size, seed, label, len(values), values.min(), f"{values.mean():.6f}", values.max(),
                  (values > LIMIT).sum(), sep="\t", file=out)


def local_counts(graph, tab):
    """One group per explicit row, grouped by the switch that forwards it.

    Also count a more permissive encoding. Coalesce scalar multiples of
    the same weight vector across destinations and roles, and do not
    charge deterministic single-lane rows. This preserves proportions
    but can change hashed paths. Implicit default rows are never charged.
    """
    widths = np.zeros((graph.n, graph.n), dtype=int)
    widths[graph.arc_src, graph.nbr] = graph.arc_capacity
    sums = {k: np.zeros(graph.n, dtype=int)
            for k in ("groups", "neighbors", "lanes", "shared_lanes")}
    seen = [set() for _ in range(graph.n)]
    for (_, _, u), w in tab.items():
        positive = sorted((v, c) for v, c in w.items() if c)
        if not positive or any(c < 0 or not widths[u, v] for v, c in positive):
            raise ValueError("invalid choice")
        lanes = sum(widths[u, v] for v, _ in positive)
        sums["groups"][u] += 1
        sums["neighbors"][u] += len(positive)
        sums["lanes"][u] += lanes
        if lanes > 1:
            gcd = math.gcd(*(c for v, c in positive))
            key = tuple((v, c // gcd) for v, c in positive)
            if key not in seen[u]:
                sums["shared_lanes"][u] += lanes
                seen[u].add(key)
    return sums


def weight_files(cfg, resolve):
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
                yield packet["design"]["gpus"], st, scene, tab


def tables(cfg, resolve, *, weights=None, members=None):
    """Share each checked weight file between the per-row and per-switch summaries."""
    if weights is None and members is None:
        weights = sys.stdout
    if weights is not None:
        print("gpus\tworkload\tseed\tkind\trows\tmax_neighbors\tneighbors_over_128\tmax_lanes\tlanes_over_128",
              file=weights)
    if members is not None:
        print("gpus\tworkload\tseed\tmetric\tswitches\tmin\tmean\tmax\targmax\tgt_16000\tgt_16384", file=members)
    for size, st, scene, tab in weight_files(cfg, resolve):
        case = st["case"]
        key = size, case["workload"], case["seed"]
        if weights is not None:
            for kind, neighbors, lanes in written_rows(scene.topo, scene.route, tab):
                if neighbors.size != st["rows"][kind]:
                    raise ValueError("wrong number of overrides")
                print(*key, kind, len(neighbors), neighbors.max(initial=0), (neighbors > LIMIT).sum(),
                      lanes.max(initial=0), (lanes > LIMIT).sum(), sep="\t", file=weights, flush=True)
        else:
            wp.validate(tab, scene.topo, scene.route)
        if members is not None:
            data = local_counts(scene.topo, tab)
            if int(data["groups"].sum()) != sum(st["rows"].values()):
                raise ValueError("wrong local row total")
            for name, counts in data.items():
                print(*key, name, len(counts), counts.min(), f"{counts.mean():.6f}", counts.max(), counts.argmax(),
                      (counts > 16_000).sum(), (counts > 16_384).sum(), sep="\t", file=members, flush=True)


def check(cfg, notes, *, weights=False, resolve=False):
    def compare(name, data):
        path = notes / f"u22-{name}.tsv"
        if path.read_text() != data.getvalue():
            raise ValueError(f"changed {path.name}")

    wiring_out = io.StringIO()
    plants(cfg, wiring_out)
    compare("ports", wiring_out)
    if weights or resolve:
        widths, counts = io.StringIO(), io.StringIO()
        tables(cfg, resolve, weights=widths, members=counts)
        compare("weights", widths)
        compare("members", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--weights", action="store_true", help="inspect U21 overrides from local weight files")
    how.add_argument("--resolve", action="store_true", help="regenerate and inspect U21 overrides")
    parser.add_argument("--members", action="store_true", help="count U21 group entries per switch")
    parser.add_argument("--check", action="store_true", help="check wiring and, if selected, both weight summaries")
    args = parser.parse_args()
    if args.members and not (args.weights or args.resolve):
        parser.error("--members requires --weights or --resolve")
    config = yaml.safe_load((bi.ROOT / "experiments/p3u22-first-hop.yaml").read_bytes())
    if args.check:
        check(config, bi.ROOT / "phase3/notes", weights=args.weights, resolve=args.resolve)
    elif args.weights or args.resolve:
        tables(config, args.resolve, members=sys.stdout if args.members else None)
    else:
        plants(config)
