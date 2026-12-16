"""P3-U16 integer weights: the precision rules on known groups, the file round trip, the parser's
rejections, and the replay of a table (phase3/notes/u16.md section 3)."""

import numpy as np
import pytest

from rnglab import htsim_export as hx
from rnglab import oversub, shortest, spraypoint, traffic
from rnglab import weight_precision as wp
from rnglab.experiments import htsim_weighted_check
from rnglab.topology import from_edges, random_regular


def small_rng(seed=1):
    topo = random_regular(16, 4, seed)
    return topo, spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=seed))


@pytest.fixture(scope="module")
def lp_case():
    topo, routing = small_rng()
    tr = traffic.permutation(np.flatnonzero(topo.endpoint), 2)
    _, split = oversub.lp_split(topo, routing, tr)
    return topo, routing, tr, split


def test_scale_rounds_half_to_even_and_drops_zeros():
    x = np.array([0.5, 0.25, 15.5 / 64, 0.5 / 64])
    assert wp.scale_weights(x, 6).tolist() == [32, 16, 16, 0]
    assert wp.scale_weights(x, 7).tolist() == [64, 32, 31, 1]
    assert wp.scale_weights(np.array([1 - 0.4 / 64, 0.4 / 64]), 6).tolist() == [64, 0]  # 2^b needs b + 1 bits


def test_slots_fill_exactly_by_largest_remainder():
    tie = np.arange(3, dtype=np.uint64)
    assert wp.slot_weights(np.array([0.5, 0.3, 0.2]), 2, tie).tolist() == [2, 1, 1]
    assert wp.slot_weights(np.array([0.6, 0.4, 0.0]), 2, tie).tolist() == [2, 2, 0]
    assert wp.slot_weights(np.array([0.9, 0.05, 0.05]), 2, tie).tolist() == [4, 0, 0]
    x = np.array([0.02] * 50)
    w = wp.slot_weights(x, 5, np.arange(50, dtype=np.uint64))
    assert w.sum() == 32 and set(w.tolist()) == {0, 1} and w[:32].all() and not w[32:].any()


def test_slot_ties_go_to_the_larger_share_then_the_tie_key():
    # Remainders all 0.25: the extra slot goes to the largest share, whatever the tie key says.
    w = wp.slot_weights(np.array([0.3125, 0.5625, 0.0625, 0.0625]), 2, np.array([0, 9, 1, 2], dtype=np.uint64))
    assert w.tolist() == [1, 3, 0, 0]
    # One slot, remainders 0.375, 0.375, 0.25 and equal top shares: the smaller tie key wins.
    w = wp.slot_weights(np.array([0.375, 0.375, 0.25]), 0, np.array([9, 1, 0], dtype=np.uint64))
    assert w.tolist() == [0, 1, 0]
    third = np.full(3, 1 / 3)
    picks = {tuple(wp.slot_weights(third, 2, wp.tie_key(t, u, np.array([3, 5, 7]))).tolist())
             for t in range(6) for u in range(6)}
    assert all(sum(p) == 4 and sorted(p) == [1, 1, 2] for p in picks)
    assert len(picks) == 3  # the extra slot does not always go to the lowest neighbour


def test_tie_key_is_fixed():
    assert wp.tie_key(3, 7, np.array([0, 1])).tolist() == wp.tie_key(3, 7, np.array([0, 1])).tolist()
    assert wp.tie_key(3, 7, np.array([1])) != wp.tie_key(7, 3, np.array([1]))


@pytest.mark.parametrize("bits", [16, 7, 6])
def test_scale_table_is_write_weights_at_that_scale(tmp_path, lp_case, bits):
    topo, routing, _, split = lp_case
    hx.write_weights(tmp_path / "w.txt", topo, routing, split, scale=1 << bits)
    tab, classes = wp.table(topo, routing, split, "scale", bits)
    assert wp.parse_weights(tmp_path / "w.txt", topo.n) == tab
    assert classes["spray_W"] + classes["point_W"] > 0
    assert sum(1 for k in tab if k[0] == "spray") == classes["spray_U"] + classes["spray_W"]


def test_default_export_is_scale_16(tmp_path, lp_case):
    topo, routing, _, split = lp_case
    hx.write_weights(tmp_path / "w.txt", topo, routing, split)
    assert wp.parse_weights(tmp_path / "w.txt", topo.n) == wp.table(topo, routing, split, "scale", 16)[0]


@pytest.mark.parametrize("bits", [7, 6])
def test_slot_table_keeps_even_and_uniform_groups_and_fills_weighted_ones(lp_case, bits):
    topo, routing, _, split = lp_case
    scale, _ = wp.table(topo, routing, split, "scale", bits)
    slots, _ = wp.table(topo, routing, split, "slots", bits)
    assert set(scale) == set(slots)
    for key, weights in slots.items():
        if set(weights.values()) == {1} and set(scale[key].values()) == {1}:
            continue
        assert sum(weights.values()) == 1 << bits


@pytest.mark.parametrize("interpretation", ["scale", "slots"])
def test_written_table_round_trips_and_replays_like_the_existing_reader(tmp_path, lp_case, interpretation):
    topo, routing, _, split = lp_case
    tab, _ = wp.table(topo, routing, split, interpretation, 6)
    wp.write_table(tmp_path / "w.txt", tab, topo.n, f"test {interpretation}")
    parsed = wp.parse_weights(tmp_path / "w.txt", topo.n)
    assert parsed == tab and wp.table_digest(parsed) == wp.table_digest(tab)
    wp.validate(parsed, topo, routing)
    mine = wp.replay_split(parsed, topo, routing)
    theirs = htsim_weighted_check.read_weights(tmp_path / "w.txt", topo, routing)
    assert np.array_equal(mine.spray, theirs.spray) and np.array_equal(mine.point, theirs.point)


def test_replay_uses_weight_over_total(lp_case):
    topo, routing, _, _ = lp_case
    s = 0
    nbrs = topo.neighbors(s).tolist()
    t = next(x for x in range(1, topo.n) if x not in nbrs)
    hat = wp.replay_split({("spray", t, s): {nbrs[0]: 5, nbrs[2]: 3}}, topo, routing)
    assert hat.spray[s, routing.dst_index[t], :4].tolist() == [5 / 8, 0.0, 3 / 8, 0.0]
    even = oversub.even_split(topo, routing)
    assert np.array_equal(np.delete(hat.spray, s, axis=0), np.delete(even.spray, s, axis=0))


def test_a_group_rounding_to_zero_is_refused(lp_case):
    topo, routing, _, _ = lp_case
    split = oversub.even_split(topo, routing)
    spray = split.spray.copy()
    spray[0, 5, :4] = [0.3, 0.3, 0.2, 0.2]
    split = oversub.Split(spray=spray, point=split.point, meta={})
    assert wp.table(topo, routing, split, "scale", 1)[0][("spray", routing.destinations[5], 0)]
    with pytest.raises(ValueError, match="all zero"):
        wp.table(topo, routing, split, "scale", 0)


def test_parallel_links_are_refused():
    topo = from_edges(4, [(0, 1), (0, 1), (1, 2), (2, 3), (3, 0)])
    routing = shortest.build(topo)
    with pytest.raises(ValueError, match="parallel"):
        wp.table(topo, routing, oversub.even_split(topo, routing), "scale", 6)


GOOD = "# c\nhtsim-weights 1\nswitches 16\nspray 1\n1 0 4:40 7:17 8:6 15:1\npoint 0\n"


@pytest.mark.parametrize("text", [
    GOOD.replace("htsim-weights 1", "htsim-weights 2"),
    GOOD.replace("switches 16", "switches 15"),
    GOOD.replace("4:40", "4-40"),
    GOOD.replace("8:6", "4:6"),  # repeated neighbour
    GOOD.replace("4:40", "4:40abc"),  # std::stoul would read 40; refuse
    GOOD.replace("4:40", "4:-40"),
    GOOD.replace("4:40", "4:0x28"),
    GOOD.replace("4:40", "4:4294967296"),
    GOOD.replace("spray 1", "spray 2"),  # section ends early
    GOOD + "extra 1\n",
    GOOD.replace("1 0 4:40", "16 0 4:40"),
    GOOD.replace("point 0\n", "point 0\n \n"),  # a blank-looking line is no comment
    GOOD.replace("spray 1\n1 0 4:40 7:17 8:6 15:1\n", "spray 2\n1 0 4:40\n1 0 7:17\n"),
])
def test_parser_refuses_what_htsim_would_not_read_as_written(tmp_path, text):
    (tmp_path / "w.txt").write_text(text)
    with pytest.raises(ValueError):
        wp.parse_weights(tmp_path / "w.txt", 16)


def test_parser_reads_the_good_file(tmp_path):
    (tmp_path / "w.txt").write_text(GOOD)
    assert wp.parse_weights(tmp_path / "w.txt", 16) == {("spray", 1, 0): {4: 40, 7: 17, 8: 6, 15: 1}}


def test_validate_refuses_non_candidates_and_zero_totals(lp_case):
    topo, routing, _, _ = lp_case
    s = 0
    nbrs = topo.neighbors(s).tolist()
    far = next(x for x in range(1, topo.n) if x not in nbrs)
    with pytest.raises(ValueError, match="not candidates"):
        wp.validate({("spray", far, s): {far: 1}}, topo, routing)
    with pytest.raises(ValueError, match="total 0"):
        wp.validate({("spray", far, s): {nbrs[0]: 0}}, topo, routing)
    row = routing.dst_index[far]
    u = next(u for u in range(topo.n) if (routing.next_hop[row, u] >= 0).sum() >= 1 and u != far)
    hops = set(routing.next_hop[row, u][routing.next_hop[row, u] >= 0].tolist())
    other = next(v for v in topo.neighbors(u).tolist() if v not in hops)
    with pytest.raises(ValueError, match="not candidates"):
        wp.validate({("point", far, u): {other: 3}}, topo, routing)
    with pytest.raises(ValueError, match="not a routed"):
        wp.validate({("spray", s, s): {nbrs[0]: 1}}, topo, routing)


def test_support_stats_on_a_known_group(lp_case):
    topo, routing, _, _ = lp_case
    s = 0
    nbrs = topo.neighbors(s).tolist()
    t = next(x for x in range(1, topo.n) if x not in nbrs)
    row = routing.dst_index[t]
    even = oversub.even_split(topo, routing)
    spray = even.spray.copy()
    spray[s, row, :4] = [0.6, 0.395, 0.005, 0.0]
    full = oversub.Split(spray=spray, point=even.point, meta={})
    tr = oversub.Traffic(src=np.array([s], dtype=np.int32), dst=np.array([t], dtype=np.int32), rate=np.array([2.0]),
                         meta={})
    tab, classes = wp.table(topo, routing, full, "scale", 6)
    assert tab[("spray", t, s)] == {nbrs[0]: 38, nbrs[1]: 25}
    hat = wp.replay_split(tab, topo, routing)
    pairs = oversub._Commodities(topo, routing, tr)
    through = oversub.split_load(topo, routing, tr, full).through
    stats = wp.support_stats(routing, full, hat, pairs, through, tab, 6)
    assert stats["spray"]["entries_dropped"] == 1 and stats["spray"]["groups_with_drop"] == 1
    assert stats["spray"]["dropped_flow_fraction"] == pytest.approx(0.005)
    moved = 0.5 * (abs(38 / 63 - 0.6) + abs(25 / 63 - 0.395) + 0.005)
    assert stats["spray"]["moved_flow_fraction"] == pytest.approx(moved)
    assert stats["spray"]["max_dropped_share"] == pytest.approx(0.005)
    assert stats["weights"]["max"] == 38 and stats["weights"]["at_or_above_2_to_bits"] == 0
    assert stats["point"]["entries_dropped"] == 0


def test_free_bsd_hash_matches_upstream_values():
    # Printed by the C++ freeBSDHash of datacenter/fat_tree_switch.h, compiled from upstream.
    assert wp.free_bsd_hash(1, 2, 3) == 1890041921
    assert wp.free_bsd_hash(0, 0, 0) == 3175731469
    assert wp.free_bsd_hash(12345, 65535, 4000000000) == 1454352092
    assert wp.free_bsd_hash(7, 1, 0x5EED) == 2750564801
