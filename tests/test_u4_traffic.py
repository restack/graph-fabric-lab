import numpy as np
import pytest

from rnglab import traffic


def dense(tr, n):
    m = np.zeros((n, n))
    np.add.at(m, (tr.src, tr.dst), tr.rate)
    return m


@pytest.mark.parametrize("seed", [0, 1, (7, 3)])
def test_permutation_is_a_derangement_at_full_rate(seed):
    n = 50
    m = dense(traffic.permutation(np.arange(n), seed), n)

    assert np.all((m == 0) | (m == 1))
    assert m.sum(axis=0).tolist() == [1] * n
    assert m.sum(axis=1).tolist() == [1] * n
    assert np.trace(m) == 0


def test_seed_fixes_the_matrix():
    a = traffic.permutation(np.arange(30), (1, 0))
    b = traffic.permutation(np.arange(30), (1, 0))
    c = traffic.permutation(np.arange(30), (1, 1))

    assert np.array_equal(a.dst, b.dst)
    assert not np.array_equal(a.dst, c.dst)


def test_derangement_of_two_swaps():
    rng = np.random.default_rng(0)
    assert [traffic.derangement(2, rng).tolist() for _ in range(5)] == [[1, 0]] * 5


@pytest.mark.parametrize("f", [0.0, 0.2, 0.5, 1.0])
def test_matchings_use_round_f_n_nodes_each_once(f):
    n = 40
    m = dense(traffic.matchings(np.arange(n), f, seed=2), n)
    k = max(2, round(f * n))
    active = np.flatnonzero(m.sum(axis=1))

    assert active.size == k
    assert np.array_equal(np.flatnonzero(m.sum(axis=0)), active)
    assert m[np.ix_(active, active)].sum(axis=1).tolist() == [1] * k
    assert np.trace(m) == 0


@pytest.mark.parametrize("f", [0.0, 0.25, 1.0])
def test_clique_members_send_equally_to_each_other(f):
    n = 40
    m = dense(traffic.clique(np.arange(n), f, seed=5), n)
    k = max(2, round(f * n))
    active = np.flatnonzero(m.sum(axis=1))

    assert active.size == k
    block = m[np.ix_(active, active)]
    assert block[~np.eye(k, dtype=bool)] == pytest.approx(np.full(k * (k - 1), 1 / (k - 1)))
    assert m.sum() == pytest.approx(k)


@pytest.mark.parametrize("f", [0.0, 0.1, 1.0])
def test_hubs_fill_hub_rows_and_columns(f):
    n = 40
    m = dense(traffic.hubs(np.arange(n), f, seed=4), n)
    k = max(1, round(f * n))
    rows, cols = m.sum(axis=1), m.sum(axis=0)
    hub = np.isclose(rows, 1)

    assert hub.sum() == k
    assert cols[hub] == pytest.approx(np.ones(k))
    assert rows[~hub] == pytest.approx(np.full(n - k, k / (n - 1)))
    assert cols[~hub] == pytest.approx(np.full(n - k, k / (n - 1)))
    assert m[np.ix_(~hub, ~hub)].sum() == 0
    assert np.trace(m) == 0


@pytest.mark.parametrize("pattern", ["matchings", "clique", "hubs"])
def test_patterns_only_touch_the_given_endpoints(pattern):
    endpoints = np.arange(10, 40, 3)
    tr = traffic.PATTERNS[pattern](endpoints, 0.5, seed=1)

    assert set(tr.src) | set(tr.dst) <= set(endpoints.tolist())


def test_demand_scales_rate_by_sender_capacity():
    tr = traffic.clique(np.arange(4), 1.0, seed=0)
    capacity = np.array([3.0, 6.0, 9.0, 12.0])

    assert traffic.demand(tr, capacity) == pytest.approx(capacity[tr.src] / 3)
