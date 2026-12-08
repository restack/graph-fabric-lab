"""P2-U1b pod_size_failures: the cut bound against the LP, and the binomial pool model."""

import numpy as np

from rnglab import fattree, oversub, shortest, traffic
from rnglab.experiments.pod_size_failures import pod_cut, pool_model
from rnglab.failures import fail
from rnglab.topology import arc_index


def test_an_intra_pod_pair_with_one_shared_aggregation_switch_sets_r():
    # 8 ports, 3:1: pods of 6 ToRs, 4 aggregation switches (ids 12-15), one link per ToR-aggregation pair.
    base = fattree.topology(8, 3, 2, tors_per_pod=6)
    lost = arc_index(base, [0, 0, 1], [12, 13, 14])  # ToR 0 keeps 14 and 15, ToR 1 keeps 12, 13 and 15
    topo = fail(base, links=lost)
    tr = traffic.Traffic(src=np.array([0]), dst=np.array([1]), rate=np.array([1.0]), meta={})
    cut = pod_cut(topo, tr)
    assert cut["pod"] == 0 and cut["tor"] == 2.0  # ToR 0 sends 4 over 2 uplinks
    assert cut["pair"] == 4.0  # only aggregation switch 15 reaches both
    assert np.isclose(oversub.lp(topo, shortest.build(topo), tr).r, 4.0)


def test_pool_model_matches_simulation():
    n, m, x = 64, 10, 0.3
    fewest = np.random.default_rng(0).binomial(n, 1 - x, size=(200_000, m)).min(axis=1)
    draws = (1 - x) * n / fewest
    assert abs(pool_model(n, m, x) - draws.mean()) < 4 * draws.std() / np.sqrt(draws.size)


def test_a_bigger_pool_degrades_less():
    total = 20480
    assert pool_model(128, total / 128, 0.3) > pool_model(256, total / 256, 0.3) > pool_model(512, total / 512, 0.3)
