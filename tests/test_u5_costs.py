"""Switch counts and Figure 14 reductions against the paper (Figure 14 readings +-0.5 point,
phase0/paper-unknowns.md section 5.1)."""

import pytest

from rnglab.costs import fat_tree, reduction


@pytest.mark.parametrize("k", [32, 128])
def test_nonblocking_fat_tree_is_the_k_ary_fat_tree(k):
    # A non-blocking 3-tier fat tree of k-port switches carries k^3/4 servers on 5k^2/4
    # switches (the classic k-ary fat tree); section 9.4 takes k^3/4 as Figure 14's largest size.
    tree = fat_tree(k**3 // 4, k, 1)
    assert (tree.tor, tree.aggregation, tree.spine) == (k * k / 2, k * k / 2, k * k / 4)
    assert tree.switches == 5 * k * k / 4


def test_figure13_saving():
    # Section 9.3 (p.11): at 61.4K servers, 960 ToRs, worst case 3:1, RNG uses 45% fewer switches.
    assert reduction(61_440, 128, 3) == pytest.approx(0.45, abs=0.005)


@pytest.mark.parametrize(
    ("ports", "servers", "oversub", "percent"),
    [
        (32, 2048, 1, 20.0),
        (32, 8192, 1, 8.5),
        (32, 4096, 2, 33.2),
        (128, 524_288, 1, 8.6),
        (128, 524_288, 3, 40.7),
        (128, 262_144, 15, 36.1),
    ],
)
def test_figure14_bars(ports, servers, oversub, percent):
    assert 100 * reduction(servers, ports, oversub) == pytest.approx(percent, abs=0.5)
