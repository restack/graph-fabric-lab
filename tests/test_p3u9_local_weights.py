import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import htsim_export as hx
from rnglab import local_weights as lw
from rnglab import oversub
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import nonblocking_search as ns

DESIGN = {"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "p": 8, "h": 4}
SMALL_P = {"gpus": 256, "ports": 16, "placement": "rail", "tors": 32, "p": 2, "h": 2}
ROOMY = {"gpus": 320, "ports": 32, "placement": "rail", "tors": 24, "p": 4, "h": 4}  # 13-14 NICs, d = 18


def fabric(design=DESIGN, seed=1):
    return hw._fabric(json.dumps(design, sort_keys=True), "rng", seed)


def mean_hops(topo, routing, split):
    """Expected source-to-destination hops of each pair's spray."""
    _, depth, real = lw._spray_slots(topo, routing)
    return (split.spray * np.where(real, depth + 1, 0)).sum(axis=2)


@pytest.mark.parametrize("design", [DESIGN, SMALL_P, ROOMY])
def test_every_next_hop_of_a_node_is_one_hop_closer(design):
    topo, _, routing = fabric(design)
    depth = lw.pointing_depth(routing)
    valid = routing.next_hop >= 0
    ahead = depth[np.arange(depth.shape[0])[:, None, None], np.where(valid, routing.next_hop, 0)]
    assert np.all(depth >= 0)
    assert np.all(~valid | (ahead == depth[..., None] - 1))  # so distance-weighted pointing is the even split


def test_base_one_is_the_even_split_and_base_zero_sprays_over_the_closest_neighbours():
    topo, _, routing = fabric()
    even = oversub.even_split(topo, routing)
    assert np.allclose(lw.distance_split(topo, routing, 1.0).spray, even.spray)
    shortest = lw.distance_split(topo, routing, 0.0)
    _, depth, real = lw._spray_slots(topo, routing)
    closest = depth == np.where(real, depth, 99).min(axis=2, keepdims=True)
    pairs = ~np.eye(topo.n, dtype=bool)  # every node is a destination here
    assert np.allclose(shortest.spray.sum(axis=2)[pairs], 1.0)
    assert np.all((shortest.spray > 0) == (real & closest))
    assert np.all(mean_hops(topo, routing, shortest)[pairs] < mean_hops(topo, routing, even)[pairs] + 1e-12)


def test_hose_split_fills_the_shortest_levels_up_to_the_hose_bound():
    topo, _, routing = fabric(ROOMY)
    hose = lw.hose_split(topo, routing)
    links, depth, real = lw._spray_slots(topo, routing)
    pairs = ~np.eye(topo.n, dtype=bool)
    cap = 1.0 / topo.capacity
    per_link = np.where(real, hose.spray / np.maximum(links, 1), 0.0)
    assert np.allclose(hose.spray.sum(axis=2)[pairs], 1.0)
    assert np.all(per_link[pairs] <= cap[:, None, None].repeat(topo.n, 1)[pairs] + 1e-12)
    # a deeper level gets traffic only once every shallower link is at the cap
    for s, t in zip(*np.nonzero(pairs)):
        used = real[s, t] & (hose.spray[s, t] > 0)
        deepest = depth[s, t][used].max()
        shallower = real[s, t] & (depth[s, t] < deepest)
        assert np.allclose(per_link[s, t][shallower], cap[s])
    even = oversub.even_split(topo, routing)
    assert np.all(mean_hops(topo, routing, hose)[pairs] <= mean_hops(topo, routing, even)[pairs] + 1e-12)


def test_no_hose_matrix_overloads_a_source_link_under_the_hose_split():
    topo, _, routing = fabric(ROOMY)
    hose = lw.hose_split(topo, routing)
    for seed in range(3):
        perm = ns.switch_permutation(topo.capacity, (seed, 7))  # every switch sends all it can to one switch
        assert oversub.split_load(topo, routing, perm, hose).spray_load.max() <= 1 + 1e-9
        assert oversub.split_load(topo, routing, perm, lw.distance_split(topo, routing, 0.0)).spray_load.max() > 1


def test_hose_split_is_even_when_a_switch_has_as_many_links_as_nics():
    topo, _, routing = fabric()  # 8 NICs and 8 links per switch
    assert np.allclose(lw.hose_split(topo, routing).spray, oversub.even_split(topo, routing).spray)


def test_written_weights_carry_the_split(tmp_path):
    topo, _, routing = fabric(ROOMY)
    for split in (lw.hose_split(topo, routing), lw.distance_split(topo, routing, 0.0)):
        hx.write_weights(tmp_path / "w.txt", topo, routing, split)
        rows = [line.split() for line in (tmp_path / "w.txt").read_text().splitlines()
                if line[:1].isdigit() and len(line.split()) > 2]
        t, s = map(int, rows[0][:2])
        written = dict(map(int, e.split(":")) for e in rows[0][2:])
        arcs = np.arange(topo.indptr[s], topo.indptr[s + 1])
        share = split.spray[s, routing.dst_index[t], : arcs.size]
        expect = {int(v): x for v, x in zip(topo.nbr[arcs], share) if x > 0}
        total = sum(written.values())
        assert written.keys() == expect.keys()
        assert all(abs(written[v] / total - x) < 1e-3 for v, x in expect.items())


@pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
def test_equal_weights_and_variants_run_through_the_weighted_kind(tmp_path):
    config = {"design": ROOMY, "lp": {}, "sim": {"end_us": 20000},
              "workloads": {"permutation": {"kind": "permutation", "end_us": 600, "window_us": [300, 600]}},
              "weightings": {"equal": {"kind": "distance", "base": 1.0, "every_row": True}, "hose": {"kind": "hose"}},
              "modes": {"oblivious": {"lb": "oblivious", "paths": 256},
                        "equal": {"lb": "oblivious", "paths": 256, "weights": "equal"},
                        "hose": {"lb": "oblivious", "paths": 256, "weights": "hose"}},
              "variants": {"base": {}, "queue-half": {"extra": ["-q_bdp", 0.5]}}}
    for name in ("equal", "hose"):
        assert hw._local(config, name, 1, str(tmp_path))["weight_rows"]["spray"] > 0
    static = hw._static(config, "rng", "permutation", 1, str(tmp_path))
    split_r = static["phases"][0]["split_r"]
    assert split_r["equal"] == pytest.approx(static["phases"][0]["ecmp_r"], rel=1e-9)
    assert split_r["hose"] < split_r["equal"] * 2
    run = {m: hw._job(config, {"fabric": "rng", "workload": "permutation", "mode": m, "variant": "base", "seed": 1},
                      static, str(tmp_path)) for m in ("oblivious", "equal", "hose")}
    assert run["equal"]["sim"]["events"] == run["oblivious"]["sim"]["events"]
    assert run["equal"]["completion"] == run["oblivious"]["completion"] | {"split_over_nic": run["equal"]["completion"]["split_over_nic"]}
    assert run["hose"]["forwarding"]["illegal"] == 0
    half = hw._job(config, {"fabric": "rng", "workload": "permutation", "mode": "oblivious", "variant": "queue-half",
                            "seed": 1}, static, str(tmp_path))
    bdp = run["oblivious"]["sim"]["bdp_pkt"]
    assert half["sim"]["queue_bytes"] == np.ceil(bdp / 2) * run["oblivious"]["sim"]["queue_bytes"] / bdp
    assert half["variant"] == "queue-half" and half["sim"]["events"] != run["oblivious"]["sim"]["events"]
    # Oblivious packets have identical inputs in the two runs, but their
    # reported reference loads must come from the current static phase.
    job = {"fabric": "rng", "workload": "permutation", "mode": "oblivious", "variant": "base", "seed": 1}
    assert hw._job(config, job, static, str(tmp_path))["from_checkpoint"]
    del config["modes"]["equal"]
    fewer = hw._static(config, "rng", "permutation", 1, str(tmp_path))
    replay = hw._job(config, job, fewer, str(tmp_path))
    assert not replay["from_checkpoint"] and replay["key"] != run["oblivious"]["key"]
    assert "equal" not in replay["phases"][0]["split_r"]
    assert replay["sim"]["events"] == run["oblivious"]["sim"]["events"]


def test_changing_distance_under_same_name_recomputes_static_split(tmp_path):
    config = {"design": DESIGN, "lp": {}, "workloads": {"ring": {"kind": "ring", "size": 1e6}},
              "modes": {"custom": {"weights": "custom"}}}

    def run(base, folder):
        config["weightings"] = {"custom": {"kind": "distance", "base": base}}
        local = hw._local(config, "custom", 1, str(folder))
        result = hw._static(config, "rng", "ring", 1, str(folder))
        assert result["weights"]["custom"] == local["weights"]
        return result["phases"][0]["split_r"]["custom"], result["from_checkpoint"]

    first, _ = run(0, tmp_path)
    changed, hit = run(1, tmp_path)
    assert not hit and changed != first
    assert run(1, tmp_path / "fresh") == (changed, False)
    assert run(1, tmp_path) == (changed, True)


@pytest.mark.parametrize("reverse", [False, True])
def test_shared_checkpoint_in_both_p3u9_run_orders(tmp_path, reverse):
    names = ["sensitivity", "distributed"]
    for name in reversed(names) if reverse else names:
        path = Path(__file__).resolve().parents[1] / "experiments" / f"p3u9-{name}.yaml"
        config = yaml.safe_load(path.read_text()) | {"design": DESIGN, "lp": {}}
        for scheme in config["weightings"]:
            hw._local(config, scheme, 1, str(tmp_path))
        static = hw._static(config, "rng", "ring", 1, str(tmp_path))
        expected = {"oracle", *config["weightings"]}
        assert set(static["weights"]) == set(static["phases"][0]["split_r"]) == expected
        assert all(Path(w).is_file() for w in static["weights"].values())
