"""Exercise the independent U20 replay with hand-computable parallel links."""

import base64
import zlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("u20_verify", ROOT / "scripts/p3u20_verify_flows.py")
verify = module_from_spec(spec)
spec.loader.exec_module(verify)


def packed(entries):
    return base64.b64encode(zlib.compress(np.array(entries, dtype="<u4").tobytes())).decode()


def example():
    # 0 -> 1 -> 2 -> 0 uses direct arcs, with a single fiber only between 2 and 0.
    # Prices on direct arcs are 3. A two-hop route of cost 1+1 exists for each.
    capacity = np.array([[0, 2, 1], [2, 0, 2], [1, 2, 0]])
    hops = np.array([[-1, 0, 0], [1, -1, 1], [2, 2, -1]])[:, :, None]
    traffic = (np.array([1, 2, 0]), np.ones(3, dtype=int))
    row = {"columns": 10, "verdict": "pass",
           "upper": {"num": 1, "den": 1, "scale": 2, "flow": packed([0, 0, 0, 2, 0, 0, 2, 2, 0])},
           "lower": {"num": 6, "den": 20, "prices": packed([3, 1, 1, 3, 3, 1])}}
    return (capacity, hops, *traffic), row


def test_dense_replay_counts_all_sinks_and_shortest_admissible_paths():
    inputs, row = example()
    verify.replay(*inputs, row)
    # Source 0 now takes 0 -> 2 -> 1, so its direct injection is zero.
    row["upper"]["flow"] = packed([0, 2, 0, 0, 2, 0, 2, 2, 0])
    verify.replay(*inputs, row)


@pytest.mark.parametrize("part, key, value, error", [
    ("upper", "flow", packed([0, 0, 0, 2, 0, 0, 2, 2]), "dimension"),
    ("upper", "flow", packed([0, 0, 0, 1, 0, 0, 2, 2, 0]), "injected volume"),
    ("upper", "flow", packed([0, 1, 0, 2, 0, 0, 2, 2, 0]), "nonconserved"),
    ("upper", "num", 2, "integer peak"),
    ("upper", "scale", 2.0, "integer scale"),
    ("lower", "prices", packed([1]), "price dimension"),
    ("lower", "num", 9, "integer price"),
    ("lower", "den", 12, "integer price"),
])
def test_altered_certificate(part, key, value, error):
    inputs, row = example()
    row[part][key] = value
    with pytest.raises(ValueError, match=error):
        verify.replay(*inputs, row)


def test_missing_evidence():
    inputs, row = example()
    del row["upper"]
    with pytest.raises(ValueError, match="missing or unexpected flow"):
        verify.replay(*inputs, row)
    del row["lower"]
    row["verdict"] = "proven_overload"
    with pytest.raises(ValueError, match="missing price bound"):
        verify.replay(*inputs, row)


def test_directed_distances_over_parallel_cables():
    (m, _, sigma, demand), _ = example()
    # Direct cost six, the two-hop detour costs three plus three.
    def proof(entries):
        return dict(prices=base64.b64encode(zlib.compress(bytes(entries))).decode(), num=2, den=5)

    p = proof([6, 3, 3, 6, 6, 3])
    counts = verify.unrestricted(m, sigma, demand, p)
    assert counts == dict(prices=1, pairs=3, longer=0, overloads=0)
    with pytest.raises(ValueError, match="below six"):
        verify.unrestricted(m, sigma, demand, proof([6, 2, 3, 6, 6, 3]))
    with pytest.raises(ValueError, match="price bound"):
        verify.unrestricted(m, sigma, demand, dict(p, den=4))
    with pytest.raises(ValueError, match="price vector"):
        verify.unrestricted(m, sigma, demand, proof([6]))
