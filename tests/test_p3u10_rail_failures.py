"""P3-U10: per-pair split fractions, stranded-NIC treatments and the max-min completion on small fabrics."""

import json

import numpy as np
import pytest

from rnglab import aifabric, attachment, failures, oversub, shortest
from rnglab.experiments import rail_failures as rf
from rnglab.experiments.rail_clos import leaf_permutation
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import random_regular
from rnglab.traffic import GpuTraffic, permutation

LP = {"solver": "ipm", "tolerance": 1e-9}


def _pair_load(topo, routing, split, traffic):
    frac = rf.pair_fractions(topo, routing, split, traffic.src, traffic.dst)
    return frac.T @ (traffic.rate * topo.capacity[traffic.src])


@pytest.mark.parametrize("seed", [1, 2])
def test_pair_fractions_add_up_to_the_split_load_on_spraypoint(seed):
    topo = random_regular(32, 6, seed)
    routing = build(topo, SpraypointConfig(p=2, h=2, seed=seed))
    traffic = permutation(np.arange(32), seed)
    for split in (oversub.even_split(topo, routing), oversub.lp_split(topo, routing, traffic, **LP)[1]):
        want = oversub.split_load(topo, routing, traffic, split).arc_load
        assert np.allclose(_pair_load(topo, routing, split, traffic), want, atol=1e-9)
    assert np.isclose(_pair_load(topo, routing, oversub.even_split(topo, routing), traffic).max(),
                      oversub.ecmp(topo, routing, traffic).arc_load.max())


def test_pair_fractions_match_ecmp_on_a_rail_tree_after_a_failure():
    topo, att = aifabric.rail_fat_tree(1024, 64)
    topo = failures.fail(topo, nodes=[topo.meta["tiers"]["leaf"]])  # the first spine
    routing = shortest.build(topo)
    flows = GpuTraffic(src=np.arange(0, 512), dst=np.arange(512, 1024), bytes=np.ones(512), meta={})
    traffic = attachment.switch_traffic(att, flows)
    want = oversub.ecmp(topo, routing, traffic).arc_load
    assert np.allclose(_pair_load(topo, routing, oversub.even_split(topo, routing), traffic), want, atol=1e-9)


def _clos_leaf_failure(gpus=1024):
    topo, att = aifabric.per_rail_clos(gpus, 64)
    leaf = int(att.switch[0])  # holds NIC 0 of servers 0..31
    failed = failures.fail(topo, nodes=[leaf])
    routing = shortest.build(failed)
    stranded = att.switch == leaf
    return topo, att, failed, routing, stranded


def _routable(topo, routing):
    def check(s, d):
        from rnglab.traffic import Traffic
        cross = s != d
        ok = np.ones(s.size, dtype=bool)
        probe = Traffic(src=s[cross].astype(np.int32), dst=d[cross].astype(np.int32), rate=np.ones(int(cross.sum())),
                        meta={})
        ok[cross] = oversub.routable(topo, routing, probe)
        return ok
    return check


def _ring(att):
    from rnglab.experiments import htsim_transport as ht
    phases, _ = ht._workload(att, {"kind": "ring", "size": 8.0e6}, 1, 1)
    return phases[0]


def test_pxn1_on_the_clos_moves_both_ends_to_the_next_rail_and_doubles_the_busiest_nic():
    _, att, failed, routing, stranded = _clos_leaf_failure()
    flows = _ring(att)
    out, origin = rf.treat(flows, att, stranded, "pxn1", _routable(failed, routing))
    hit = stranded[flows.src] | stranded[flows.dst]
    moved = hit[origin]
    assert np.all(att.rail[out.src[moved]] == 1) and np.all(att.rail[out.dst[moved]] == 1)
    assert np.array_equal(out.src[~moved], flows.src[origin[~moved]])
    assert np.all(att.server[out.src] == att.server[flows.src[origin]])
    assert np.all(att.server[out.dst] == att.server[flows.dst[origin]])
    assert not stranded[out.src].any() and not stranded[out.dst].any()
    assert _routable(failed, routing)(att.switch[out.src], att.switch[out.dst]).all()
    assert np.isclose(out.bytes.sum(), flows.bytes.sum())
    assert np.isclose(rf._peak(out, att), 2 * rf._peak(flows, att))


def test_pxn_on_the_tree_moves_only_the_stranded_end():
    topo, att = aifabric.rail_fat_tree(1024, 64)
    leaf = int(att.switch[0])
    failed = failures.fail(topo, nodes=[leaf])
    routing = shortest.build(failed)
    stranded = att.switch == leaf
    flows = _ring(att)
    out, origin = rf.treat(flows, att, stranded, "pxn1", _routable(failed, routing))
    src_hit = stranded[flows.src[origin]] & ~stranded[flows.dst[origin]]
    assert src_hit.any() and np.all(att.rail[out.src[src_hit]] == 1)
    assert np.array_equal(out.dst[src_hit], flows.dst[origin[src_hit]])  # the healthy receiver keeps its NIC


def test_pxn7_spreads_over_the_other_rails_and_drop_removes_the_stranded_flows():
    _, att, failed, routing, stranded = _clos_leaf_failure()
    flows = _ring(att)
    out, origin = rf.treat(flows, att, stranded, "pxn7", _routable(failed, routing))
    hit = stranded[flows.src] | stranded[flows.dst]
    assert np.bincount(origin, minlength=flows.src.size)[hit].tolist() == [7] * int(hit.sum())
    assert np.isclose(out.bytes.sum(), flows.bytes.sum())
    assert np.isclose(rf._peak(out, att), 8 / 7 * rf._peak(flows, att))
    kept, keep = rf.treat(flows, att, stranded, "drop", None)
    assert np.array_equal(keep, np.flatnonzero(~hit)) and not stranded[kept.src].any()


def test_a_failed_spine_of_a_two_spine_plane_halves_the_plane_in_every_model():
    topo, att = aifabric.per_rail_clos(1024, 64)  # planes of 4 leaves and 2 spines, 16 links per pair
    spine = topo.meta["plane_tiers"]["leaf"]
    failed = failures.fail(topo, nodes=[spine])
    routing = shortest.build(failed)
    flows = leaf_permutation(topo, att, 1)  # every byte leaves its leaf
    norm = rf._peak(flows, att)
    res = rf._evaluate(failed, routing, att, flows, np.arange(flows.src.size), False, norm, LP, ["even"], flows)
    assert np.isclose(res["nic"], 1.0)
    for method in ("ecmp", "lp", "fluid_even"):
        assert res[method] == pytest.approx(2.0, rel=0.03), method  # fluid batches run up to 1% late


def test_all_to_all_fluid_runs_dispatch_then_combine():
    topo, att = aifabric.per_rail_clos(1024, 64)
    routing = shortest.build(topo)
    from rnglab.experiments import htsim_transport as ht
    phases, _ = ht._workload(att, {"kind": "all_to_all", "servers_per_group": 8, "size": 8.0e6}, 1, 1)
    flows = phases[0]
    norm = 2 * rf._peak(flows, att)
    t = rf._fluid(topo, routing, att, flows, flows.dst, True, norm, oversub.even_split(topo, routing))
    assert t == pytest.approx(1.0, rel=0.03)


def test_states_are_fixed_by_the_seed_and_tree_leaves_hold_the_clos_leaves_gpus():
    config = {"design": {"gpus": 1024, "ports": 64}, "instances": 2, "trials": 1, "levels": [0.05],
              "switch_roles": {"clos": ["spine", "leaf"], "tree": ["spine", "leaf"]}}
    for fabric in ("clos", "tree"):
        assert rf.state_specs(config, fabric, 1) == rf.state_specs(config, fabric, 1)
    fab = rf._fabric(json.dumps(config["design"], sort_keys=True), "tree", 1)
    clos = rf._fabric(json.dumps(config["design"], sort_keys=True), "clos", 1)
    spec = {"kind": "permutation"}
    a, b = rf.workload_flows(fab, spec, 1), rf.workload_flows(clos, spec, 1)
    assert np.array_equal(a.src, b.src) and np.array_equal(a.dst, b.dst)


def _gate():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "scripts" / "gate_units" / "p3u10.py"
    spec = importlib.util.spec_from_file_location("p3u10_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rows(fabric, method, by_class, treatment="pxn1"):
    out = []
    for (model, x), (s, a) in by_class.items():
        out.append({"fabric": fabric, "method": method, "model": model, "x": x, "k": 0, "seed": 1, "workload": "ring",
                    "treatment": "intact" if model in ("spine", "random", "link") else treatment, "self": s,
                    "over_clos": a})
    return out


def test_the_rule_reads_worst_cases_per_class():
    gate = _gate()
    classes = [("spine", None), ("leaf", None), ("tor", None), ("link", None), ("random", 0.01), ("random", 0.05),
               ("random", 0.1)]
    clos = _rows("clos", "ecmp", {c: (2.0, 2.0) for c in classes if c[0] != "tor"})
    rng = _rows("rng", "lp", {c: (1.5, 1.5) for c in classes if c[0] not in ("spine", "leaf")})
    j = gate.judge(clos + rng, "rng oracle")
    assert j["S"] == "RNG DEGRADES MORE GRACEFULLY" and j["A"] == "RNG FASTER AFTER FAILURE" and j["argument_for_rng"]
    tie = _rows("rng", "lp", {("tor", None): (1.995, 1.995)})  # within 1% of the Clos leaf: a tie
    j = gate.judge(clos + rng + tie, "rng oracle")
    assert j["classes"]["SWITCH"]["S"]["lower"] == "tie" and j["S"].startswith("MIXED") and not j["argument_for_rng"]
    pxn7 = _rows("rng", "lp", {("tor", None): (3.0, 3.0)}, treatment="pxn7")  # another treatment: not read
    assert gate.judge(clos + rng + pxn7, "rng oracle")["S"] == "RNG DEGRADES MORE GRACEFULLY"


def test_link_failure_rebuild_keeps_the_graphs_hash_seed():
    design = {"gpus": 256, "ports": 16, "rng": {"tors": 32, "p": 8, "h": 4}}
    fab = rf._fabric(json.dumps(design), "rng", 3)
    base = fab.route(fab.topo)
    damaged = failures.fail(fab.topo, links=failures.physical_links(fab.topo)[:1])
    after = fab.route(damaged)
    assert base.meta["seed"] == after.meta["seed"] == 3
    assert np.array_equal(after.next_hop, build(damaged, SpraypointConfig(p=8, h=4, seed=3)).next_hop)
    assert not np.array_equal(after.next_hop, base.next_hop)
