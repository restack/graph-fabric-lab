"""Read the physical cables and check the strongest E2 witnesses via all paths."""

import json
import zlib
from base64 import b64decode
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from scipy.sparse.csgraph import shortest_path

from rnglab import shufflebox

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def records():
    def read(name):
        paths = sorted((ROOT / "results" / f"p3u20-{name}").glob("*/result.json"))
        if not paths:
            pytest.skip(f"missing {name}")
        return json.loads(paths[-1].read_text())
    return read("shared-links"), read("expanded-sample")


def test_unrestricted_rejection_inventory(records):
    e, _ = records
    rejected = [(b["n"], b["seed"], p["index"]) for b in e["result"]["blocks"]
                for p in b["original"] if p["status"] == "overload"]
    assert sorted(rejected) == [(n, s, 0) for n in range(294, 299) for s in (1, 2, 3)
                                if (n, s) != (298, 3)] + [(299, 6, 2)]
    trials = [b for b in e["result"]["blocks"] if "stress" in b]
    assert len(trials) == 36
    assert sum(len(b["stress"]["costs"]) for b in trials) == 2700
    assert {(b["n"], b["seed"]) for b in trials if b["stress"]["status"] == "overload"} == {(300, 5)}
    assert {(b["n"], b["seed"]) for b in trials if b["stress"]["num"] > b["stress"]["den"]} == {
        (300, 3), (300, 5)}


@pytest.mark.parametrize("seed,cost", [(3, 61436), (5, 61404)])
def test_direct_fiber_count_and_shortest_paths(records, seed, cost):
    e, d = records
    b, = [b for b in e["result"]["blocks"] if b["n"] == 300 and b["seed"] == seed and "stress" in b]
    proof = b["stress"]
    cfg = d["config"]["plant"]
    graph = shufflebox.generate(300, 92, seed, **cfg)
    layout, paths = graph.meta["plant"], graph.meta["paths"]
    count = np.zeros((300, 300), dtype=np.int64)
    for fp, ports in zip(paths.fp, paths.ports, strict=True):
        s, t = layout.rport_router[np.asarray(fp) // layout.lanes]
        if s != t and (np.asarray(ports) >= 0).sum() <= cfg["max_connectors"]:
            count[s, t] += 1
            count[t, s] += 1
    # Prices are encoded in row-major order of the directed, active neighbor pairs.
    lengths = np.zeros_like(count)
    lengths[count > 0] = np.frombuffer(zlib.decompress(b64decode(proof["prices"])), dtype="u1")
    targets = np.asarray(proof["sigma"])
    nodes = np.arange(300)
    demand = 34 + (nodes < 40).astype(int)
    assert np.array_equal(np.sort(targets), nodes) and np.all(targets != nodes)
    assert np.array_equal(demand[targets], demand)
    distances = shortest_path(lengths, directed=True, method="FW")[nodes, targets]
    assert np.all(distances >= 6)
    assert int((lengths * count).sum()) == cost
    assert Fraction(proof["num"], proof["den"]) == Fraction(6 * int(demand.sum()), cost)
    assert (61440*10000 > cost*10001) == (seed == 5)
