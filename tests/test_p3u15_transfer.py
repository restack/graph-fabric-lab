"""P3-U15 transfer split, coverage replay, matrix comparison and the registered rule."""

import numpy as np
import pytest

from rnglab import oversub, spraypoint, traffic
from rnglab import transfer_weights as tw
from rnglab.topology import random_regular
from rnglab.traffic import Traffic


def small(seed=1):
    topo = random_regular(16, 4, seed)
    return topo, spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=seed))


def subset(tr: Traffic, keep) -> Traffic:
    keep = np.asarray(keep)
    return Traffic(src=tr.src[keep], dst=tr.dst[keep], rate=tr.rate[keep], meta=dict(tr.meta))


@pytest.fixture(scope="module")
def case():
    topo, routing = small()
    source = traffic.permutation(np.flatnonzero(topo.endpoint), 2)
    result, split, transfer = tw.transfer_split(topo, routing, source, {}, 1e-5)
    return topo, routing, source, result, split, transfer


def test_covered_spray_rows_are_the_source_pairs_and_the_rest_are_even(case):
    topo, routing, source, _, split, transfer = case
    rows = routing.dst_index[source.dst]
    expected = np.zeros_like(transfer.spray_covered)
    expected[source.src, rows] = True
    assert np.array_equal(transfer.spray_covered, expected)
    even = oversub.even_split(topo, routing)
    assert np.array_equal(transfer.split.spray[~expected], even.spray[~expected])
    assert np.array_equal(transfer.split.spray[expected], split.spray[expected])


def test_pointing_states_below_theta_fall_back_to_even(case):
    topo, routing, source, _, split, transfer = case
    through = oversub.split_load(topo, routing, source, split).through
    choice = (routing.next_hop >= 0).sum(axis=2) >= 2
    assert np.array_equal(transfer.point_covered, choice & (through >= 1e-5))
    even = oversub.even_split(topo, routing)
    off = ~transfer.point_covered
    assert np.array_equal(transfer.split.point[off], even.point[off])
    assert np.array_equal(transfer.split.point[transfer.point_covered], split.point[transfer.point_covered])
    assert transfer.meta["choice_states"] == int(choice.sum())


def test_theta_zero_is_lp_split_unchanged(case):
    topo, routing, source, _, split, _ = case
    zero = tw.restrict(topo, routing, source, split, 0.0)
    assert np.array_equal(zero.split.point, split.point) and np.array_equal(zero.split.spray, split.spray)
    with pytest.raises(ValueError):
        tw.restrict(topo, routing, source, split, -1.0)


def test_a_huge_theta_leaves_only_spray_weights(case):
    topo, routing, source, _, split, _ = case
    none = tw.restrict(topo, routing, source, split, 1e9)
    assert not none.point_covered.any()
    assert np.array_equal(none.split.point, oversub.even_split(topo, routing).point)


def test_replay_carries_the_same_load_as_split_load(case):
    topo, routing, source, result, _, transfer = case
    target = traffic.permutation(np.flatnonzero(topo.endpoint), 7)
    out = tw.replay(topo, routing, target, transfer)
    reference = oversub.split_load(topo, routing, target, transfer.split)
    assert np.allclose(out["arc_load"], reference.arc_load, rtol=1e-12, atol=1e-12)
    assert out["r"] == pytest.approx(reference.r, rel=1e-12)
    assert out["delivered"] == pytest.approx(1.0, abs=1e-12)
    assert 0.0 <= out["full_share"] <= out["demand_share"] <= 1.0


def test_self_transfer_is_the_lp_and_fully_covered(case):
    topo, routing, source, result, _, transfer = case
    out = tw.replay(topo, routing, source, transfer)
    assert out["pair_share"] == 1.0 and out["demand_share"] == 1.0
    assert out["full_share"] == pytest.approx(1.0, abs=1e-4)
    assert out["r"] == pytest.approx(result.r, abs=1e-3)


def test_disjoint_target_pairs_are_uncovered(case):
    topo, routing, source, _, _, transfer = case
    pairs = set(zip(source.src.tolist(), source.dst.tolist()))
    nodes = np.flatnonzero(topo.endpoint)
    src, dst = zip(*[(s, t) for s in nodes for t in nodes if s != t and (s, t) not in pairs][:12])
    target = Traffic(src=np.array(src, dtype=np.int32), dst=np.array(dst, dtype=np.int32),
                     rate=np.full(len(src), 0.25), meta={})
    out = tw.replay(topo, routing, target, transfer)
    assert out["pairs_covered"] == 0 and out["full_share"] == 0.0 and out["peak_covered_share"] == 0.0


def test_matrix_digest_ignores_order_and_sees_rates():
    tr = traffic.permutation(np.arange(16), 3)
    flipped = subset(tr, np.arange(tr.src.size)[::-1])
    assert tw.matrix_digest(tr) == tw.matrix_digest(flipped)
    bumped = Traffic(src=tr.src, dst=tr.dst, rate=tr.rate * (1 + 1e-12), meta={})
    assert tw.matrix_digest(tr) != tw.matrix_digest(bumped)


def test_compare_reads_identical_partial_and_disjoint_matrices():
    capacity = np.ones(16)
    tr = traffic.permutation(np.arange(16), 3)
    same = tw.compare(tr, tr, capacity)
    assert same["jaccard"] == 1.0 and same["l1_over_target"] == 0.0 and same["source_sha256"] == same["target_sha256"]
    half = tw.compare(subset(tr, np.arange(8)), tr, capacity)
    assert half["common_pairs"] == 8 and half["target_demand_on_common"] == pytest.approx(0.5)
    shifted = Traffic(src=tr.src, dst=(tr.dst + 1) % 16, rate=tr.rate, meta={})
    keep = shifted.src != shifted.dst
    other = tw.compare(subset(shifted, keep), tr, capacity)
    assert other["common_pairs"] == int(np.sum(np.isin(shifted.src * 16 + shifted.dst, tr.src * 16 + tr.dst)[keep]))


def test_paired_ratio_and_gain_share():
    assert tw.paired(1.2, 1.0, 2.0) == pytest.approx((1.2, 0.8))
    assert tw.paired(2.0, 1.0, 2.0)[1] == 0.0
    assert tw.paired(3.0, 1.0, 2.0)[1] == -1.0


@pytest.mark.parametrize("rhos, kappas, word, harmful, noise", [
    ([1.10, 1.10, 1.10], [0.9] * 3, "TRANSFERS", False, False),       # at the threshold
    ([1.05, 1.20, 1.05], [0.9] * 3, "TRANSFERS", False, True),        # mean 1.10, range crosses
    ([1.20] * 3, [0.50] * 3, "PARTLY", False, False),
    ([1.30] * 3, [0.49] * 3, "NO", False, False),
    ([2.00] * 3, [-0.20] * 3, "NO", True, False),
    ([1.30] * 3, [0.40, 0.60, 0.55], "PARTLY", False, True),
])
def test_rule_words_and_flags(rhos, kappas, word, harmful, noise):
    out = tw.word(rhos, kappas)
    assert (out["word"], out["harmful"], out["noise"]) == (word, harmful, noise)


def test_overall_word():
    assert tw.overall({"ring": {"word": "NO"}, "all_to_all": {"word": "NO"}}) == "NO"
    assert tw.overall({"ring": {"word": "NO"}, "all_to_all": {"word": "PARTLY"}}) == "MIXED (ring NO, all_to_all PARTLY)"
