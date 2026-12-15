"""Recheck every P3-U12 certificate above line rate without the experiment's own certificate code.

Usage:
    uv run --frozen python scripts/p3u12_verify_certificates.py [results/p3u12-adversarial-131072/<run>/result.json]

For every stored length vector (kept when a bound it backs exceeds r = 1: a counting matrix, a search LP, their
dual adversaries, a fictitious-play proposal), this rebuilds the graph (aifabric.regular) and Spraypoint routing
from the seeds, regenerates a counting matrix (capacity_bound.counting_permutation, rng [seed, COUNTING, draw])
and checks its hash or unpacks the recorded permutation, then recomputes the
weak-duality bound with its own shortest paths: Dijkstra from each destination on the reversed pointing DAG
(scipy.sparse.csgraph), lengths l + 1e-6 per arc so zero-length arcs stay edges and the integer part is the
exact l-distance, then min over the source's arcs. The bound num / den must equal the recorded integers.
The dual adversary's permutation is checked to be a derangement inside the NIC classes. Exit 1 on any mismatch.
"""

import base64
import hashlib
import json
import sys
import zlib
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np
import scipy.sparse
import scipy.sparse.csgraph

from rnglab import aifabric
from rnglab.experiments import capacity_bound as cb
from rnglab.spraypoint import SpraypointConfig, build

REPO = Path(__file__).resolve().parents[1]
EPS = 1e-6


def unpack(text: str, dtype) -> np.ndarray:
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype=dtype).astype(np.int64)


def fabric(des: dict, seed: int):
    capacity = np.full(des["n"], float(des["c_lo"]))
    capacity[: des["count_hi"]] = des["c_hi"]
    topo = replace(aifabric.regular(des["n"], des["d"], seed), capacity=capacity)
    routing = build(topo, SpraypointConfig(p=des["p"], h=des["h"], seed=seed))
    return topo, routing


def to_destination(topo, routing, lengths: np.ndarray) -> np.ndarray:
    """int64[n_dst, n]: exact l-distance from every node to each row's destination along its pointing DAG."""
    keys = topo.arc_src.astype(np.int64) * topo.n + topo.nbr
    out = np.empty((routing.destinations.size, topo.n), dtype=np.int64)
    for row, t in enumerate(routing.destinations):
        u, j = np.nonzero(routing.next_hop[row] >= 0)
        v = routing.next_hop[row][u, j].astype(np.int64)
        arc = np.searchsorted(keys, u * topo.n + v)
        assert np.array_equal(keys[arc], u * topo.n + v)
        graph = scipy.sparse.csr_array((lengths[arc] + EPS, (v, u)), shape=(topo.n, topo.n))
        dist = scipy.sparse.csgraph.dijkstra(graph, indices=int(t))
        assert np.isfinite(dist).all(), "a node cannot reach the destination"
        out[row] = np.floor(dist).astype(np.int64)
    return out


def pair_lengths(topo, lengths, to_dst, src, rows) -> list[int]:
    out = []
    for s, row in zip(src, rows):
        a = np.arange(topo.indptr[s], topo.indptr[s + 1])
        out.append(int((lengths[a] + to_dst[row, topo.nbr[a]]).min()))
    return out


def claims_of(des: dict, result: dict) -> list[tuple[int, str, str, list]]:
    """(seed, name, packed lengths, [(what, permutation source, record)]) for every stored set of lengths."""
    out = []
    for row in result["matrices"]:
        if row.get("lengths"):
            items = [("counting", ("draw", row["index"]), row["certificate"])]
            if row.get("adversary"):
                items.append(("dual adversary", ("packed", row["adversary"]["sigma"]), row["adversary"]))
            out.append((row["seed"], f"draw {row['index']}", row["lengths"], items, row["prepared"]["traffic_sha"]))
    for row in result.get("search", []):
        if row.get("lengths"):
            items = [("search", ("packed", row["sigma"]), row["certificate"])]
            if row.get("adversary"):
                items.append(("dual adversary", ("packed", row["adversary"]["sigma"]), row["adversary"]))
            out.append((row["seed"], f"search {row['round']}", row["lengths"], items, None))
        proposal = row.get("proposal") or {}
        if proposal.get("lengths"):
            out.append((row["seed"], f"mixture {row['round']}", proposal["lengths"],
                        [("mixture", ("packed", proposal["sigma"]), proposal)], None))
    return out


def check(des: dict, seed: int, name: str, packed: str, items: list, sha: str | None) -> list[str]:
    topo, routing = fabric(des, seed)
    capacity = topo.capacity
    nodes = np.arange(topo.n)
    lengths = unpack(packed, np.uint32)
    den = int(sum(int(c) * int(x) for c, x in zip(topo.arc_capacity, lengths)))
    to_dst = to_destination(topo, routing, lengths)
    problems = []
    for what, (kind, value), rec in items:
        if kind == "draw":
            adj, cn = cb.structure(topo)
            perm = cb.counting_permutation(adj, cn, capacity, np.random.default_rng([seed, cb.COUNTING, value]))
            got = hashlib.sha1(np.concatenate([nodes, perm]).astype(np.int64).tobytes()
                               + capacity.astype(np.float64).tobytes()).hexdigest()[:12]
            if got != sha:
                problems.append(f"{name}: matrix hash {got} != {sha}")
        else:
            perm = unpack(value, np.uint16)
        if np.any(perm == nodes) or not np.array_equal(np.sort(perm), nodes) or np.any(capacity[perm] != capacity):
            problems.append(f"{name} {what}: not a derangement inside the NIC classes")
        num = sum(int(d) * x for d, x in zip(capacity.astype(np.int64),
                                             pair_lengths(topo, lengths, to_dst, nodes, routing.dst_index[perm])))
        if (num, den) != (rec["num"], rec["den"]):
            problems.append(f"{name} {what}: recomputed {num}/{den} != recorded {rec['num']}/{rec['den']}")
        print(f"seed {seed} {name} {what}: r >= {num}/{den} = {num / den:.6f}"
              f" (above 1: {Fraction(num, den) > 1}, above 1.0001: {Fraction(num, den) > Fraction('1.0001')})")
    return problems


def main(argv: list[str]) -> int:
    if argv:
        path = Path(argv[0])
    else:
        runs = sorted((REPO / "results" / "p3u12-adversarial-131072").glob("*/result.json"))
        if not runs:
            print("no p3u12-adversarial-131072 run", file=sys.stderr)
            return 1
        path = runs[-1]
    record = json.loads(path.read_text())
    des = record["result"]["design"]
    claims = claims_of(des, record["result"])
    print(f"{path}: {len(claims)} stored length vectors back claims above line rate")
    problems = []
    for seed, name, packed, items, sha in claims:
        problems += [f"seed {seed}: {p}" for p in check(des, seed, name, packed, items, sha)]
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
