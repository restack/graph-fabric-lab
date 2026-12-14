"""P3-U2 job layouts, PXN rail alignment, the fat tree's closed-form r and the H1 rule."""

import numpy as np
import pytest

from rnglab import aifabric, attachment, collectives, oversub, shortest
from rnglab.experiments.collective_lp import (_summary, busiest_endpoint, collective_flows, crossing, h1_case,
                                              job_servers, merge, rail_align)


def test_pxn_moves_the_sending_nic_to_the_receivers_rail():
    # 2 servers x 4 GPUs: 1 -> 6 crosses servers and leaves from GPU 2, the sender-side GPU on
    # rail 6 % 4; 1 -> 3 stays on NVLink and keeps its sender.
    flows = collectives._flows([1, 1], [6, 3], [5.0, 7.0], {})
    aligned = rail_align(flows, 4)
    assert aligned.src.tolist() == [2, 1]
    assert aligned.dst.tolist() == [6, 3]
    assert aligned.bytes.tolist() == [5.0, 7.0]


def test_pxn_keeps_ring_flows_and_every_byte():
    ring = collectives.ring_allreduce([3, 0, 5], 64)
    aligned = rail_align(ring, 8)
    assert np.array_equal(aligned.src, ring.src)
    a2a = collectives.all_to_all(collectives.job_gpus([0, 1]).reshape(1, 16), 16.0, skew=0.5, seed=1)
    aligned = rail_align(a2a, 8)
    assert aligned.bytes.sum() == pytest.approx(a2a.bytes.sum())
    cross = aligned.src // 8 != aligned.dst // 8
    assert np.all(aligned.src[cross] % 8 == aligned.dst[cross] % 8)


def test_filled_jobs_cover_every_server_once():
    for how in ("contiguous", "random", "shuffled"):
        jobs = job_servers(64, 0.25, how, "filled", (1, 2))
        assert len(jobs) == 4 and all(j.size == 16 for j in jobs)
        assert sorted(np.concatenate(jobs).tolist()) == list(range(64))
    assert [j.tolist() for j in job_servers(8, 0.5, "contiguous", "filled", 0)] == [[0, 1, 2, 3], [4, 5, 6, 7]]


def test_random_jobs_rank_in_host_order_and_shuffled_ones_do_not():
    random = job_servers(64, 0.25, "random", "single", 7)[0]
    shuffled = job_servers(64, 0.25, "shuffled", "single", 7)[0]
    assert np.array_equal(random, np.sort(random))
    assert not np.array_equal(shuffled, np.sort(shuffled))
    # At f = 1 the random job is the contiguous one; the shuffled one is a permutation.
    assert job_servers(16, 1.0, "random", "single", 3)[0].tolist() == list(range(16))
    assert sorted(job_servers(16, 1.0, "shuffled", "single", 3)[0].tolist()) == list(range(16))


def test_parameter_server_shards_every_eighth_server():
    # Ranks 7 and 15 of servers 10..25 are servers 17 and 25: 16 shard GPUs, 14 * 8 workers.
    flows = collective_flows({"name": "parameter_server", "ps_every": 8}, np.arange(10, 26), 8, 0)
    assert flows.meta["servers"] == 16 and flows.meta["workers"] == 14 * 8
    push = slice(0, flows.src.size // 2)
    assert set((flows.dst[push] // 8).tolist()) == {17, 25}
    assert set((flows.src[push] // 8).tolist()) == set(range(10, 26)) - {17, 25}
    # A job under 8 servers keeps one shard server, its last rank.
    small = collective_flows({"name": "parameter_server", "ps_every": 8}, np.array([4, 9, 2]), 8, 0)
    assert set((small.dst[: small.src.size // 2] // 8).tolist()) == {2}


def test_all_to_all_groups_must_divide_the_job():
    coll = {"name": "all_to_all", "group": 64}
    assert collective_flows(coll, np.arange(4), 8, 0) is None
    flows = collective_flows(coll, np.arange(16), 8, 0)
    assert flows.meta["groups"] == 2 and flows.meta["group_size"] == 64
    # A group of 8 is one server: every byte stays on NVLink.
    one = collective_flows({"name": "all_to_all", "group": 8}, np.arange(4), 8, 0)
    assert np.all(one.src // 8 == one.dst // 8)


def test_fat_tree_lp_and_ecmp_equal_the_busiest_leaf():
    # 3-tier rail tree, 32 servers of 2 GPUs: a shuffled ring and a skewed all-to-all.
    topo, att = aifabric.rail_fat_tree(64, 8, gpus_per_server=2)
    routing = shortest.build(topo)
    servers = job_servers(32, 0.75, "shuffled", "single", 4)[0]
    flows = merge([collectives.ring_allreduce(servers, 1.0, gpus_per_server=2),
                   collectives.all_to_all(collectives.job_gpus(servers[:8], 2).reshape(2, 8), 1.0, skew=1.0, seed=2)])
    tr = attachment.switch_traffic(att, rail_align(flows, 2))
    expected = busiest_endpoint(topo, tr)
    assert 0 < expected <= 1
    assert oversub.lp(topo, routing, tr).r == pytest.approx(expected, rel=1e-5)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(expected, rel=1e-9)


def point(f, mean, lo, hi):
    return {"f": f, "lp": {"mean": mean, "min": lo, "max": hi}}


def test_h1_holds_when_the_fat_tree_wins_small_jobs_and_the_rng_wins_the_whole_fabric():
    ft = [point(0.1, 0.10, 0.09, 0.11), point(0.5, 0.50, 0.49, 0.51), point(1.0, 0.90, 0.88, 0.92)]
    rng = [point(0.1, 0.30, 0.28, 0.32), point(0.5, 0.40, 0.39, 0.41), point(1.0, 0.60, 0.58, 0.62)]
    case = h1_case(ft, rng, "lp", 0.05)
    assert case["holds"] and case["headroom_only"]
    # gap -0.2 at f = 0.1 and +0.1 at f = 0.5: zero two thirds of the way.
    assert case["crossover_f"] == [pytest.approx(0.1 + 0.4 * 2 / 3)]
    assert (case["low"], case["high"]) == ("fat_tree_lower", "rng_lower")


def test_h1_fails_when_seed_ranges_overlap_or_the_margin_is_short():
    ft = [point(0.1, 0.10, 0.09, 0.29), point(1.0, 0.90, 0.88, 0.92)]
    rng = [point(0.1, 0.30, 0.28, 0.32), point(1.0, 0.60, 0.58, 0.62)]
    assert not h1_case(ft, rng, "lp", 0.05)["holds"]
    ft = [point(0.1, 0.10, 0.09, 0.11), point(1.0, 0.62, 0.62, 0.62)]
    rng = [point(0.1, 0.30, 0.28, 0.32), point(1.0, 0.60, 0.60, 0.60)]
    case = h1_case(ft, rng, "lp", 0.05)
    assert case["fat_tree_lower_at_low_f"] and not case["rng_lower_at_f1"] and not case["holds"]


def test_crossing_reports_no_crossover_when_the_fat_tree_stays_lower():
    out = crossing([0.1, 0.5, 1.0], [0.0, 0.0, 0.03], [0.2, 0.3, 0.4])
    assert out["crossover_f"] == [] and out["low"] == out["high"] == "fat_tree_lower"


def curve(values):
    return [{"f": f, "lp": {"mean": v, "min": v, "max": v}, "ecmp": {"mean": v, "min": v, "max": v},
             "fabric_bytes_share": {"max": float(v > 0)}}
            for f, v in zip((0.25, 1.0), values)]


def test_summary_keeps_the_rng_placement_beside_the_pattern_error():
    curves = {"d": {"ring": {"shuffled": {"single": {"rail_fat_tree": curve([0.1, 0.9]),
                                                      "rng/per_rack": curve([0.3, 0.6])}}},
                    "matchings": {"random": {"single": {"rail_fat_tree": curve([1.0, 1.0]),
                                                        "rng/per_rack": curve([0.4, 0.7])}}}}}
    config = {"h1": {"margin": 0.05}, "rng": {"placements": ["per_rack"]}, "collectives": [{"name": "ring"}],
              "placements": ["shuffled"]}
    summary = _summary(curves, config)
    assert summary["h1"]["lp"]["verdict"] == "holds"
    assert summary["overload"]["rng/per_rack"]["grid"] == 2  # exclude synthetic matchings
    (a,) = summary["approximation"]
    assert (a["rng"], a["pattern"]) == ("rng/per_rack", "matchings")
    assert a["error"]["rail_fat_tree"]["mean"] == pytest.approx((0.9 + 0.1) / 2)
    assert a["error"]["rng"]["mean"] == pytest.approx((0.1 + 0.1) / 2)


def test_overload_counts_active_grid_points_by_seed_mean_and_tree_only_once():
    single = {"rail_fat_tree": curve([0, 1]), "rng/per_rack": curve([0, 1.2]), "rng/rail": curve([0.1, 0.9])}
    single["rng/rail"][1]["ecmp"]["max"] = 1.2
    curves = {"d": {"ring": {"random": {"single": single, "filled": single}}}}
    config = {"h1": {"margin": 0.05}, "rng": {"placements": ["per_rack", "rail"]},
              "collectives": [{"name": "ring"}], "placements": ["random"]}
    assert _summary(curves, config)["overload"] == {
        "rail_fat_tree": {"grid": 2, "active": 1, "over": 0},
        "rng/per_rack": {"grid": 2, "active": 1, "over": 1},
        "rng/rail": {"grid": 2, "active": 2, "over": 0},
    }
