import itertools

import numpy as np
import pytest
import scipy.optimize
import scipy.sparse.csgraph

from rnglab import oversub, traffic
from rnglab.paths import path_length_pmf
from rnglab.routing import Routing
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import adjacency, from_edges, random_regular
from rnglab.verify import verify


def complete(n):
    topo = from_edges(n, list(itertools.combinations(range(n), 2)))
    return topo, build(topo, SpraypointConfig(p=1, h=2, seed=1))


@pytest.mark.parametrize("n", [4, 5, 8])
@pytest.mark.parametrize("seed", [0, 1])
def test_complete_graph_permutation_by_hand(n, seed):
    # On K_n Spraypoint has WP0 = every other node and no WP1, so s reaches t directly
    # or through any third node v. Each source sends n - 1 = its degree.
    # LP: the direct arc (s, t) carries only s's flow, so at most 1; every other arc (s, v)
    # carries s's flow via v and the flow of v's sender via s, so 2-hop paths get at most
    # 1/2 each. lambda (n - 1) = 1 + (n - 2) / 2, so r = 2(n - 1)/n; total capacity shows
    # no split does better. ECMP: each arc (s, v), v != t, gets 1 from s's spray plus 1
    # forwarded for v, so r = 2.
    topo, routing = complete(n)
    tr = traffic.permutation(np.arange(n), seed)

    assert oversub.lp(topo, routing, tr).r == pytest.approx(2 * (n - 1) / n, rel=1e-6)
    assert oversub.ecmp(topo, routing, tr).r == pytest.approx(2.0)


def four_cycle_shortest_paths():
    # 0-1-2-3-0. Toward t, its two neighbours step to t and the opposite node splits
    # over both neighbours: the ECMP shortest-path DAG, first hop by next_hop.
    topo = from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)])
    next_hop = np.full((4, 4, 2), -1, dtype=np.int32)
    level = np.zeros((4, 4), dtype=np.int8)
    for t in range(4):
        for u in range(4):
            gap = (u - t) % 4
            level[t, u] = min(gap, 4 - gap)
            if level[t, u] == 1:
                next_hop[t, u, 0] = t
            elif level[t, u] == 2:
                next_hop[t, u, :] = [(u + 1) % 4, (u - 1) % 4]
    routing = Routing(level=level, next_hop=next_hop, first_hop="next_hop",
                      dst_index=np.arange(4, dtype=np.int32), meta={"routing": "hand"})
    return topo, routing


def test_shortest_path_routing_by_hand():
    # 0 and 1 each send half their capacity (1 unit) to 2. Node 1's only path is the
    # arc (1, 2). ECMP sends half of 0's unit through 1, so (1, 2) carries 1.5. The LP sends
    # all of 0's traffic through 3, every arc carries at most 1, and r = 1.
    topo, routing = four_cycle_shortest_paths()
    assert verify(topo, routing).ok
    tr = traffic.Traffic(src=np.array([0, 1]), dst=np.array([2, 2]), rate=np.array([0.5, 0.5]), meta={})

    lp = oversub.lp(topo, routing, tr)
    load = oversub.ecmp(topo, routing, tr)

    assert lp.r == pytest.approx(1.0, rel=1e-6)
    assert load.r == pytest.approx(1.5)
    assert load.arc_load.sum() == pytest.approx(1 * 2 + 1 * 1)  # 0's unit takes 2 hops, 1's takes 1


def shortest_path_routing(topo):
    """ECMP over every shortest path, first hop by next_hop: an independent second Routing kind."""
    dist = scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True).astype(int)
    k = int(topo.degree.max())
    next_hop = np.full((topo.n, topo.n, k), -1, dtype=np.int32)
    for t in range(topo.n):
        for u in range(topo.n):
            closer = [w for w in topo.neighbors(u) if dist[w, t] == dist[u, t] - 1]
            next_hop[t, u, : len(closer)] = closer
    return Routing(level=dist.astype(np.int8), next_hop=next_hop, first_hop="next_hop",
                   dst_index=np.arange(topo.n, dtype=np.int32), meta={"routing": "shortest"})


def path_lp_ratio(topo, routing, tr):
    """Interpretation A: one variable per routing path, solved by scipy. Enumerates paths,
    so only for small graphs."""
    arc = {(int(u), int(w)): a for a, (u, w) in enumerate(zip(topo.arc_src, topo.nbr))}

    def walks(u, t, row):
        if u == t:
            yield [u]
            return
        for w in routing.next_hop[row, u]:
            if w >= 0:
                for rest in walks(int(w), t, row):
                    yield [u, *rest]

    columns, pair_of = [], []
    for e, (s, t) in enumerate(zip(tr.src.tolist(), tr.dst.tolist())):
        row = routing.dst_index[t]
        firsts = topo.neighbors(s) if routing.first_hop == "all_neighbors" else routing.next_hop[row, s]
        for v in firsts[firsts >= 0].tolist():
            for walk in walks(v, t, row):
                columns.append([arc[s, v]] + [arc[a, b] for a, b in zip(walk, walk[1:])])
                pair_of.append(e)
    demand_amount = traffic.demand(tr, topo.capacity)
    n_paths, n_pairs = len(columns), tr.src.size
    a_eq = np.zeros((n_pairs, 1 + n_paths))
    a_eq[:, 0] = -demand_amount
    a_eq[pair_of, 1 + np.arange(n_paths)] = 1
    a_ub = np.zeros((topo.nbr.size, 1 + n_paths))
    for j, path in enumerate(columns):
        np.add.at(a_ub[:, 1 + j], path, 1)
    cost = np.zeros(1 + n_paths)
    cost[0] = -1
    res = scipy.optimize.linprog(cost, A_ub=a_ub, b_ub=np.ones(topo.nbr.size), A_eq=a_eq, b_eq=np.zeros(n_pairs))
    return 1 / res.x[0]


@pytest.mark.parametrize("kind", ["spraypoint", "shortest"])
@pytest.mark.parametrize(("pattern", "seed"), [("matchings", 0), ("matchings", 1), ("clique", 0), ("hubs", 2)])
def test_lp_matches_a_path_based_lp(kind, pattern, seed):
    topo = random_regular(16, 4, seed=seed + 10)
    if kind == "spraypoint":
        routing = build(topo, SpraypointConfig(p=2, h=2, seed=seed))
    else:
        routing = shortest_path_routing(topo)
    assert verify(topo, routing).ok
    f = 1.0 if pattern == "matchings" else 0.3
    tr = traffic.PATTERNS[pattern](np.arange(topo.n), f, seed)

    assert oversub.lp(topo, routing, tr).r == pytest.approx(path_lp_ratio(topo, routing, tr), rel=1e-6)


@pytest.fixture(scope="module")
def small_rng():
    topo = random_regular(64, 8, seed=2)
    return topo, build(topo, SpraypointConfig(p=2, h=2, seed=2))


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_lp_never_worse_than_ecmp_and_respects_capacity(small_rng, seed):
    topo, routing = small_rng
    tr = traffic.permutation(np.arange(topo.n), seed)

    lp = oversub.lp(topo, routing, tr)
    ecmp = oversub.ecmp(topo, routing, tr)

    assert lp.status == "Optimal"
    assert 1.0 <= lp.r <= ecmp.r
    assert lp.arc_load.max() <= 1 + 1e-6
    assert lp.dual_bound == pytest.approx(lp.lam, rel=1e-5)


def test_pdlp_at_loose_tolerance_agrees_with_interior_point(small_rng):
    # The L runs use PDLP at 1e-5 because interior point is too slow there.
    topo, routing = small_rng
    tr = traffic.permutation(np.arange(topo.n), 0)

    exact = oversub.lp(topo, routing, tr)
    fast = oversub.lp(topo, routing, tr, solver="pdlp", tolerance=1e-5)

    assert fast.status == "Optimal"
    assert fast.r == pytest.approx(exact.r, rel=1e-4)


def test_ecmp_mean_arc_load_is_mean_path_length_for_all_to_all(small_rng):
    # clique(1) sends 1/(n-1) of d from every node to every other, so total load is d times
    # the mean path length over pairs, spread over n d arcs.
    topo, routing = small_rng
    tr = traffic.clique(np.arange(topo.n), 1.0, seed=0)
    pmf = path_length_pmf(topo, routing)

    load = oversub.ecmp(topo, routing, tr)

    assert load.arc_load.mean() == pytest.approx(np.arange(pmf.size) @ pmf)


def test_ecmp_report_splits_the_hottest_arc(small_rng):
    topo, routing = small_rng
    tr = traffic.permutation(np.arange(topo.n), 3)

    report = oversub.ecmp_report(topo, routing, tr)
    hot = report["hottest"]

    assert report["r"] == pytest.approx(hot["load"])
    assert hot["spray"] + hot["pointing"] == pytest.approx(hot["load"])
    assert report["adjacent"]["on_hottest"] + report["non_adjacent"]["on_hottest"] == pytest.approx(hot["load"])
    assert report["adjacent"]["pairs"] + report["non_adjacent"]["pairs"] == topo.n
    assert sum(c["load"] for c in hot["top"]) <= hot["pointing"] + 1e-9


def test_rejects_traffic_to_a_node_that_is_not_a_destination():
    topo = from_edges(4, list(itertools.combinations(range(4), 2)), endpoint=[False, True, True, True])
    routing = build(topo, SpraypointConfig(p=1, h=2, seed=1))
    tr = traffic.Traffic(src=np.array([1]), dst=np.array([0]), rate=np.array([1.0]), meta={})

    with pytest.raises(ValueError):
        oversub.ecmp(topo, routing, tr)
    with pytest.raises(ValueError):
        oversub.lp(topo, routing, tr)
