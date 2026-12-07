import numpy as np
import pytest

from rnglab.topology import (
    configuration_model,
    distance_profile,
    from_edges,
    is_simple,
    random_regular,
    spectral_gap,
)

# Triangular prism: triangles 0-1-2 and 3-4-5 joined by 0-3, 1-4, 2-5. 3-regular, 6 nodes.
PRISM = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (0, 3), (1, 4), (2, 5)]


def test_from_edges_stores_sorted_neighbours_and_reverse_arcs():
    topo = from_edges(6, PRISM)

    assert topo.neighbors(0).tolist() == [1, 2, 3]
    assert topo.neighbors(4).tolist() == [1, 3, 5]
    assert topo.degree.tolist() == [3] * 6
    for a in range(topo.nbr.size):
        u, v = topo.arc_src[a], topo.nbr[a]
        assert (topo.arc_src[topo.rev[a]], topo.nbr[topo.rev[a]]) == (v, u)
    assert topo.capacity.tolist() == [3.0] * 6
    assert topo.endpoint.all()


def test_from_edges_rejects_self_loops():
    with pytest.raises(ValueError, match="self-loop"):
        from_edges(3, [(0, 1), (1, 1)])


def test_repeated_edges_are_parallel_links_on_one_arc():
    # 0-1 three times (either orientation), 1-2 once.
    topo = from_edges(3, [(0, 1), (1, 0), (0, 1), (1, 2)])

    assert topo.neighbors(1).tolist() == [0, 2]
    assert topo.degree.tolist() == [1, 2, 1]
    assert topo.arc_capacity.tolist() == [3, 3, 1, 1]  # arcs 0->1, 1->0, 1->2, 2->1
    assert topo.link_degree.tolist() == [3, 4, 1]
    assert topo.capacity.tolist() == [3.0, 4.0, 1.0]
    assert not is_simple(topo)
    assert is_simple(from_edges(6, PRISM))


def test_topology_arrays_are_read_only():
    topo = from_edges(6, PRISM)
    with pytest.raises(ValueError):
        topo.nbr[0] = 5


def test_prism_distances_by_hand():
    # Each node has 3 neighbours at 1 hop and the other 2 nodes at 2 hops.
    profile = distance_profile(from_edges(6, PRISM))

    assert profile["histogram"] == [0, 18, 12]
    assert profile["connected"] is True
    assert profile["diameter"] == 2
    assert profile["mean"] == pytest.approx((18 * 1 + 12 * 2) / 30)


def test_disconnected_graph_has_no_diameter():
    profile = distance_profile(from_edges(4, [(0, 1), (2, 3)]))

    assert profile["connected"] is False
    assert profile["diameter"] is None


def test_prism_spectral_gap_by_hand():
    # Prism = C3 x K2, so its eigenvalues are {2, -1, -1} + {1, -1}: 3, 1, 0, 0, -2, -2.
    spectrum = spectral_gap(from_edges(6, PRISM))

    assert spectrum["lambda1"] == pytest.approx(3)
    assert spectrum["lambda2"] == pytest.approx(1)
    assert spectrum["lambda_min"] == pytest.approx(-2)
    assert spectrum["gap"] == pytest.approx(1)


def test_configuration_model_merges_parallel_edges():
    topo = configuration_model(64, 8, seed=7)

    assert is_simple(topo)
    assert topo.degree.max() <= 8
    assert topo.degree.sum() < 64 * 8  # some pairings repeat an edge or close a loop
    assert np.array_equal(topo.nbr, configuration_model(64, 8, seed=7).nbr)


def test_random_regular_is_simple_regular_connected_and_seeded():
    topo = random_regular(64, 8, seed=7)

    assert is_simple(topo)
    assert set(topo.degree.tolist()) == {8}
    assert distance_profile(topo)["connected"]
    assert np.array_equal(topo.nbr, random_regular(64, 8, seed=7).nbr)
    assert not np.array_equal(topo.nbr, random_regular(64, 8, seed=8).nbr)
