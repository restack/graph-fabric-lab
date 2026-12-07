"""Closed-form models against values the paper prints or plots.

Figure readings are phase0/paper-unknowns.md section 10 (precision +-0.015 for Figure 7,
+-0.03 for Figure 11); text values cite the paper section and page.
"""

import math

import pytest

from rnglab.model import (
    design,
    edge_disjoint_paths,
    oversubscription,
    oversubscription_h2_approx,
    path_length_fractions,
    regime,
)


def cdf(fractions: dict[int, float]) -> list[float]:
    return [sum(v for k, v in fractions.items() if k <= i) for i in range(1, 6)]


# Model 7.3 ---------------------------------------------------------------------------------


def test_default_point_matches_figure11_model_curve():
    # Figure 11 model curves pass 3.27 at n=1000, d=64, p=4, h=2 (d, p and h panels). The
    # appendix G.2 printing of mu5 with sigma4 (crosscheck E1) gives 2.84 here instead.
    assert oversubscription(1000, 64, 4, 2).ratio == pytest.approx(3.27, abs=0.01)


@pytest.mark.parametrize(
    ("n", "d", "p", "h", "reading"),
    [
        (1000, 20, 4, 2, 4.03),
        (1000, 96, 4, 2, 3.12),
        (1000, 64, 1, 2, 3.50),
        (1000, 64, 32, 2, 2.93),  # sigma4 < 0 here: only the max(mu, 0) of eq. (10) gives 2.93
        (1000, 64, 4, 1, 3.92),
        (1000, 64, 4, 16, 3.20),
    ],
)
def test_figure11_model_curve_points(n, d, p, h, reading):
    assert oversubscription(n, d, p, h).ratio == pytest.approx(reading, abs=0.03)


@pytest.mark.parametrize(("n", "reading"), [(500, 3.16), (1000, 3.32), (2000, 3.50), (4000, 3.66)])
def test_footnote7_matches_figure11_n_panel(n, reading):
    # Figure 11's n panel model curve (d=64, p=4, h=2) follows footnote 7's log_d(n/p) + 2.
    assert oversubscription_h2_approx(n, 64, 4) == pytest.approx(reading, abs=0.03)


def test_two_hop_term_is_d_over_n():
    # Section 7.3: mu2 = d/n, the 2-hop share every flow gets.
    assert oversubscription(2000, 50, 4, 2).mu2 == pytest.approx(0.025)


# Model 7.2 ---------------------------------------------------------------------------------


def test_figure7_model_p2():
    assert cdf(path_length_fractions(1000, 64, 2)) == pytest.approx([0.00, 0.06, 0.19, 1.00, 1.00], abs=0.015)


def test_figure7_model_p16_reaches_one_at_three_hops():
    # pd > n: the 3-hop term pd/n = 1.024 overflows and the model line hits 1 at length 3.
    assert cdf(path_length_fractions(1000, 64, 16)) == pytest.approx([0.00, 0.06, 1.00, 1.00, 1.00], abs=0.015)


def test_five_hop_paths_are_negligible_when_one_level():
    # Section 7.2 takeaway (p.7): with l = 1 the longest path is 5 hops, and 5-hop paths are
    # exp(-pd^2/n) ~ 0.0003 of all for n=1K, d=64, p=2.
    fractions = path_length_fractions(1000, 64, 2)
    assert max(fractions) == 5
    assert fractions[5] == pytest.approx(0.0003, abs=0.00005)
    assert sum(fractions.values()) == pytest.approx(1.0)


def test_three_levels_by_hand():
    # n=1000, d=8, p=2: n / 2d^2 = 7.8, so l = 3 (section 5). Model 7.2 then gives 1/n,
    # d/n, pd/n, p^2 d/n, p^3 d/n for lengths 1..5, exp(-p^3 d^2/n) for 7 and the rest for 6.
    expected = {1: 0.001, 2: 0.008, 3: 0.016, 4: 0.032, 5: 0.064, 7: math.exp(-0.512)}
    expected[6] = 1 - sum(expected.values())
    assert path_length_fractions(1000, 8, 2) == pytest.approx(expected)


# Model 7.1 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("h", "fraction"), [(1, 0.63), (2, 0.86), (4, 0.98)])
def test_edge_disjoint_paths_most_sources(h, fraction):
    # Appendix F.3 (p.24): d (1 - exp(-h)) for most s.
    assert edge_disjoint_paths(64, 4, h, neighbor=False) / 64 == pytest.approx(fraction, abs=0.01)


@pytest.mark.parametrize(
    ("p", "fractions"),
    [(0, (0.63, 0.86, 0.98)), (24, (0.53, 0.75, 0.75)), (32, (0.49, 0.66, 0.66)), (48, (0.39, 0.5, 0.5))],
)
def test_edge_disjoint_paths_neighbor_table_f3(p, fractions):
    # Appendix F.3 table (p.24), rows p = 0, d/4, d/3, d/2 with d = 96; the paper truncates 2/3 to 0.66.
    got = [edge_disjoint_paths(96, p, h, neighbor=True) / 96 for h in (1, 2, 4)]
    assert got == pytest.approx(fractions, abs=0.01)


# Regime and design -------------------------------------------------------------------------


def test_regime_floor():
    # Section 9.1 (p.10): d = 20 at n = 1K is outside the regime; section 7 (p.7): the floor
    # is about 28 at n = 10K.
    assert not regime(1000, 20, 4, 2)["i_d_floor"]
    assert all(regime(1000, 64, 4, 2).values())
    assert not regime(10_000, 28, 4, 2)["i_d_floor"]
    assert regime(10_000, 29, 4, 2)["i_d_floor"]


def test_regime_p_floor():
    # Condition (ii) with l = 1: p >= n / d^2 = 4 at n = 16384, d = 64.
    assert not regime(16_384, 64, 3, 2)["ii_p_floor"]
    assert regime(16_384, 64, 4, 2)["ii_p_floor"]


def test_design_for_figure13_fabric():
    # Section 9.3 (p.11): 61.4K servers on 960 ToRs at worst case 3:1, so 64 server ports per ToR.
    fabric = design(61_440, 128, 3)
    assert (fabric.n, fabric.d) == (960, 64)
    assert oversubscription(fabric.n, fabric.d, fabric.p, fabric.h).ratio <= 3


def test_design_rejects_an_unreachable_target():
    # With 32 ports the ToR ratio (P-d)/d is at least 1/31 and a mesh never beats 1:1.
    with pytest.raises(ValueError):
        design(4096, 32, 0.01)
