from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from rnglab import htsim_export as hx
from rnglab import topology
from rnglab import weight_precision as wp


@pytest.fixture(scope="module")
def replay():
    path = Path(__file__).resolve().parents[1] / "scripts/p3u22d_entropy.py"
    spec = spec_from_file_location("p3u22d_entropy", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pinned_uec_initialization(replay):
    # First three pairs printed by UecMpOblivious(debug=true), 2,560 NICs, seed 1.
    assert replay.initial_entropy(2560, 3, 1).tolist() == [63104, 35214, 27447]


def test_vector_matches_scalar_over_a_full_cycle(replay):
    ev = np.arange(32768, dtype=np.uint32) ^ 63104
    f = np.arange(1, 32769, dtype=np.uint32)
    salt = np.repeat([0, 1, 0x70000001, 0xffffffff], 8192)
    actual = replay.hash32(f, ev, salt)
    reference = [wp.free_bsd_hash(*args) for args in zip(f.tolist(), ev.tolist(), salt.tolist(), strict=True)]
    assert np.array_equal(actual, reference)


def example():
    # Two flows from 0 to 3. Node 1 can point back to 0, which must then
    # point to 3 rather than spray. Its point port order is 3, 0 (unsorted).
    g = topology.from_edges(4, [(0, 1)] * 2 + [(0, 2)] * 3 + [(0, 3)] * 2 + [(1, 3)] + [(2, 3)] * 2)
    hosts = hx.Hosts(np.array([0, 0, 3, 3]), np.full(4, 4.))
    hop = np.full((4, 4, 2), -1)
    hop[3, 0, 0] = 3
    hop[3, 1, :] = [3, 0]
    hop[3, 2, 0] = 3
    route = SimpleNamespace(next_hop=hop, dst_index=np.arange(4), first_hop="all_neighbors")
    flows = SimpleNamespace(src=np.array([0, 1]), dst=np.array([2, 3]))
    scene = SimpleNamespace(topo=g, hosts=hosts, links=hx.links(g, hosts), route=route, schedule=flows,
                            inputs={"max_switch_hops": 3})
    return scene, {("spray", 3, 0): {1: 3, 2: 1}, ("point", 3, 1): {3: 2, 0: 1}}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_parallel_lanes_and_same_entropy_on_revisit(replay, seed):
    scene, table = example()
    length = 3969
    first = replay.initial_entropy(4, 2, seed)
    salt = [wp.free_bsd_hash(s, seed, 0x5eed) for s in range(4)]
    actual = np.zeros((2, scene.links.fabric), dtype=int)
    for f, e in replay.assignments(scene, table, seed, length):
        np.add.at(actual, (f, e), 1)
    # Port ids from graph.txt. Use explicit repeated entries instead of CDFs.
    expected = np.zeros_like(actual)
    for f in (0, 1):
        for seq in range(length):
            ev = int(first[f]) ^ seq
            a = wp.free_bsd_hash(f + 1, ev, salt[0])
            e = [0, 0, 0, 2, 2, 2, 4, 6, 8][a % 9]
            expected[f, e] += 1
            if e < 4:
                b = wp.free_bsd_hash(f + 1, ev, salt[1])
                point = [14, 14, 1, 3][b % 4]
                expected[f, point] += 1
                if point != 14:
                    expected[f, [10, 12][a % 2]] += 1
            else:
                c = wp.free_bsd_hash(f + 1, ev, salt[2])
                expected[f, [16, 18][c % 2]] += 1
    assert np.array_equal(actual, expected)
    assert (actual[:, 10:14].sum(axis=1) > 0).all()
    single = np.zeros_like(actual)
    for f, e in replay.assignments(scene, table, seed, length, np.array([False, True])):
        np.add.at(single, (f, e), 1)
    assert not single[0].any() and np.array_equal(single[1], expected[1])


@pytest.mark.parametrize("packets", [0, 32769])
def test_reject_invalid_prefix(replay, packets):
    scene, table = example()
    with pytest.raises(ValueError, match="cycle"):
        list(replay.assignments(scene, table, 1, packets))


def test_no_silently_truncated_hops(replay):
    scene, table = example()
    scene.inputs["max_switch_hops"] = 2
    with pytest.raises(ValueError, match="overlong"):
        list(replay.assignments(scene, table, 1, 100))


def test_profiles_include_each_control_once(replay):
    seen = set()
    for name, n in ((replay.NAME, 27), (replay.SPARSE, 12)):
        cfg = yaml.safe_load((replay.bi.ROOT / "experiments" / (name + ".yaml")).read_bytes())
        keys = [(t.size, t.seed, t.variant) for t in replay.cases(cfg)]
        assert len(keys) == len(set(keys)) == n
        assert seen.isdisjoint(keys)
        seen.update(keys)
    for g in (20480, 81920):
        for seed in (1, 2, 3):
            labels = {v for size, s, v in seen if size == g and s == seed}
            base = {"repeat", "first_only", "slots_full", "slots_narrow", "sparse_max", "sparse_scale"}
            assert labels == (base | {"neighbors"} if g == 81920 else base)
