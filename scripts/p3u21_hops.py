"""Check the U21 H static peak and hop mix from the actual simulator inputs.

This post-hoc diagnostic does not enter the packet decision. Recreate the
graph and matrix, then get the weights from the local checkpoints or rerun
the LP with --resolve. Match all three to the original digests. The analysis
below reads those files independently of the rnglab link-load code.

The final six TSV fields give the fractions of off-rack demand reaching
their destination after 1, 2 and 3 fabric hops for each of the two splits.
"""

import argparse
import json
import math
import tempfile
from pathlib import Path

import numpy as np

from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_static as bs


def check(test, cause):
    if not test:
        raise ValueError(cause)


def count(f, header):
    key, value = next(f).split()
    check(key == header, header)
    return int(value)


def network(path):
    """Return physical multiplicities and unweighted pointing candidates."""
    with path.open() as f:
        next(f)
        check(count(f, "htsim-graph") == 1, "graph format")
        n = count(f, "switches")
        check(1 < n <= 291, "H rack count")
        check(next(f).strip() == "first_hop all_neighbors", "expected spraying")
        hops = count(f, "max_switch_hops")
        check(hops == 3, "expected three hops on the H plants")
        lanes = np.zeros((n, n), dtype=np.int32)
        for _ in range(count(f, "links")):
            u, v = map(int, next(f).split())
            check(0 <= u < v < n, "physical link")
            lanes[u, v] += 1
            lanes[v, u] += 1
        hosts = []
        for _ in range(count(f, "hosts")):
            u, rate = map(int, next(f).split())
            check(0 <= u < n and rate == 4, "400G NIC on 100G lanes")
            hosts.append(u)
        point = np.zeros((n, n, n), dtype=np.int32)
        for _ in range(count(f, "routes")):
            t, u, *vs = map(int, next(f).split())
            check(0 <= t < n and 0 <= u < n and t != u and vs and min(vs) >= 0 and max(vs) < n
                  and len(vs) == len(set(vs)) and all(lanes[u, vs]), "pointing hops")
            point[t, u, vs] = 1
    return lanes, hosts, point, hops


def demand(path, hosts, n):
    """Reconstruct NIC-limited off-rack demand from the first phase in matrix.cm."""
    q = np.zeros((n, n), dtype=np.int64)
    with path.open() as f:
        check(count(f, "Nodes") == len(hosts), "host count")
        num, barriers = count(f, "Connections"), count(f, "Triggers")
        phases = 2 if barriers else 1
        check(num % phases == 0, "phase sizes")
        for phase in range(phases):
            total = np.zeros_like(q)
            out = np.zeros(len(hosts), dtype=np.int64)
            inc = out.copy()
            for _ in range(num // phases):
                parts = next(f).split()
                i, j = map(int, parts[0].split("->"))
                size = int(parts[parts.index("size") + 1])
                check(0 <= i < len(hosts) and 0 <= j < len(hosts) and size > 0, "matrix entry")
                total[hosts[i], hosts[j]] += size
                out[i] += size
                inc[j] += size
            check((out == out[0]).all() and (inc == out).all() and out[0] > 0, "unbalanced NICs")
            if phase == 0:
                q = total
            else:
                check(np.array_equal(q, total), "different MoE phases")
    np.fill_diagonal(q, 0)
    return q * (4 / out[0])


def apply_weights(path, spray, point):
    """A row replaces a group. Omitted neighbors in that row receive zero."""
    rows = {}
    with path.open() as f:
        next(f)
        check(count(f, "htsim-weights") == 1 and count(f, "switches") == len(spray), "weights")
        for kind, tab in (("spray", spray), ("point", point)):
            rows[kind] = count(f, kind)
            seen = set()
            for _ in range(rows[kind]):
                line = next(f).replace(":", " ")
                nums = np.fromstring(line, sep=" ", dtype=np.int32)
                t, u = nums[:2]
                check(0 <= t < len(tab) and 0 <= u < len(tab) and t != u and (t, u) not in seen,
                      "duplicate or invalid row")
                seen.add((t, u))
                v, w = nums[2::2], nums[3::2]
                check(len(v) == len(w) > 0 and v.min() >= 0 and v.max() < len(tab) and len(np.unique(v)) == len(v)
                      and tab[t, u, v].all() and w.min() > 0 and w.max() <= 65536,
                      "unknown or empty weight")
                tab[t, u] = 0
                tab[t, u, v] = w
    return rows


def propagate(lanes, offered, spray, point, hops):
    """Push traffic one hop at a time. Count traversals separately from arrivals."""
    check(offered.sum() > 0 and not offered.diagonal().any(), "expected off-rack demand")
    totals = np.zeros_like(offered, dtype=float)
    arrivals = np.zeros(hops)
    for t in range(len(lanes)):
        at = offered[:, t].copy()
        for h in range(hops):
            if not at.any():
                break
            weights = (spray if h == 0 else point)[t] * lanes
            divisor = weights.sum(axis=1)
            check(np.all((at == 0) | (divisor > 0)), "unroutable mass")
            sent = weights * (at / np.maximum(1, divisor))[:, None]
            totals += sent
            at = sent.sum(axis=0)
            arrivals[h] += at[t]
            at[t] = 0.
        check(not at.any(), "hop bound exceeded")
    check(math.isclose(arrivals.sum(), offered.sum(), rel_tol=1e-12), "undelivered")
    return float((totals / np.maximum(lanes, 1)).max()), arrivals / offered.sum()


def inspect(folder, st, file):
    lanes, hosts, point, hops = network(folder / "graph.txt")
    q = demand(folder / "matrix.cm", hosts, len(lanes))
    inputs = st["inputs"]
    check(lanes.sum() == 2 * inputs["fabric_links"] and np.count_nonzero(lanes) == 2 * inputs["neighbor_pairs"]
          and np.count_nonzero(q) == inputs["pairs"], "graph or matrix")
    spray = np.broadcast_to((lanes > 0).astype(np.int32), point.shape).copy()
    even, uniform = propagate(lanes, q, spray, point, hops)
    default = point.copy() if st["rows"]["point"] else None
    check(apply_weights(file, spray, point) == st["rows"], "row counts")
    weighted, oracle = propagate(lanes, q, spray, point, hops)
    check(math.isclose(even, st["ecmp_r"], rel_tol=1e-12)
          and math.isclose(weighted, st["quantized_r"], rel_tol=1e-12), "lane utilization")
    # Hold the first-hop weights fixed. This is a fluid diagnostic with
    # default pointing, without re-optimizing or modifying a packet run.
    spray_only = weighted if default is None else propagate(lanes, q, spray, default, hops)[0]
    return [even, weighted, spray_only, *uniform, *oracle]


def run(cfg, statics, resolve=False):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for st in sorted(statics, key=lambda s: bi.label(s["case"])):
            case = st["case"]
            if case["fabric"] != "breakout":
                continue
            scene = bi.export(cfg, case, folder)
            check(scene.inputs == st["inputs"], "input hashes")
            if resolve:
                table = folder / "split.weights"
                bs.solve(cfg, scene, table)
            else:
                cache = bi.ROOT / "results" / (cfg["experiment"] + "-checkpoint")
                table = cache / (st["key"] + ".weights")
            check(bi.sha(table) == st["weight_sha256"], "different weight file")
            x = inspect(folder, st, table)
            print(cfg["design"]["gpus"], case["workload"], case["seed"], st["rows"]["spray"], st["rows"]["point"],
                  *(f"{v:.8f}" for v in x), sep="\t", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resolve", action="store_true", help="regenerate the H tables from the LPs")
    parser.add_argument("--gpus", type=int, choices=(20480, 81920))
    args = parser.parse_args()
    print("gpus", "workload", "seed", "spray_rows", "point_rows", "even_r", "oracle_r", "spray_only_r",
          "even_1", "even_2", "even_3", "oracle_1", "oracle_2", "oracle_3", sep="\t")
    for scale in [args.gpus] if args.gpus else (20480, 81920):
        path = max((bi.ROOT / f"results/p3u21-packets-{scale}").glob("*/result.json"))
        record = json.loads(path.read_bytes())
        statics = record["result"]["statics"]
        expected = sorted((w, s) for w in ("ring", "all_to_all", "reassigned") for s in (1, 2, 3))
        actual = [st["case"] for st in statics if st["case"]["fabric"] == "breakout"]
        check(sorted((x["workload"], x["seed"]) for x in actual) == expected, "incomplete H grid")
        run(record["config"], statics, args.resolve)


if __name__ == "__main__":
    main()
