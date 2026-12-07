"""fattree.pod_cut_bound against the LP on fat trees small enough to solve, and by hand."""

import numpy as np
import pytest

from rnglab import fattree, oversub, shortest, traffic

LAYOUTS = [(4, 3, 2), (8, 3, 2), (8, 3, 4), (16, 3, 4), (16, 3, 8), (4, 1, 4)]


@pytest.mark.parametrize(("ports", "ratio", "pods"), LAYOUTS)
@pytest.mark.parametrize("pattern", ["matchings", "clique", "hubs"])
@pytest.mark.parametrize("f", [0.1, 0.3, 0.6, 1.0])
def test_bound_equals_lp_and_ecmp(ports, ratio, pods, pattern, f):
    topo = fattree.topology(ports, ratio, pods)
    routing = shortest.build(topo)
    tr = traffic.PATTERNS[pattern](np.flatnonzero(topo.endpoint), f, (ports, pods, round(100 * f)))
    bound = fattree.pod_cut_bound(tr, topo.meta["tors_per_pod"], ratio)
    assert oversub.lp(topo, routing, tr).r == pytest.approx(bound, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(bound, rel=1e-9)


@pytest.mark.parametrize("seed", range(4))
def test_bound_equals_lp_on_uneven_rates(seed):
    # Not one of the section 9.3 patterns: random pairs at random rates, some rows above 1.
    topo = fattree.topology(8, 3, 4)
    routing = shortest.build(topo)
    rng = np.random.default_rng(seed)
    src = rng.integers(0, 24, 40)
    dst = (src + rng.integers(1, 24, 40)) % 24
    tr = traffic.Traffic(src=src.astype(np.int32), dst=dst.astype(np.int32), rate=rng.uniform(0.05, 0.6, 40), meta={})
    bound = fattree.pod_cut_bound(tr, 6, 3)
    assert oversub.lp(topo, routing, tr).r == pytest.approx(bound, rel=1e-6)


@pytest.mark.parametrize(("senders", "expected"), [(1, 1.0), (8, 1.0), (12, 1.5), (24, 3.0)])
def test_paper_scale_pod_by_hand(senders, expected):
    # 960 ToRs in pods of 24 at 3:1: a pod has 24 * 64 / 3 = 512 spine links, so k ToRs of pod 0
    # sending full rate to pod 1 load them k * 64 / 512 = k / 8, and r = max(1, k / 8).
    src = np.arange(senders, dtype=np.int32)
    tr = traffic.Traffic(src=src, dst=src + 24, rate=np.ones(senders), meta={})
    assert fattree.pod_cut_bound(tr, 24, 3) == pytest.approx(expected)


def test_traffic_inside_pods_is_non_blocking():
    src = np.arange(960, dtype=np.int32)
    dst = (src // 24) * 24 + (src + 1) % 24
    tr = traffic.Traffic(src=src, dst=dst.astype(np.int32), rate=np.ones(960), meta={})
    assert fattree.pod_cut_bound(tr, 24, 3) == 1.0
