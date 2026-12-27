import math
import random

import networkx as nx
import pytest

from scto.graph import CityGraph, generate_city, random_traffic_updates
from scto.pathfinding import astar, bfs, dfs, dijkstra, dijkstra_all, euclid_heuristic


@pytest.mark.parametrize("n,seed", [(9, 0), (50, 1), (200, 2), (500, 3)])
def test_generator_reproducible_and_strongly_connected(n, seed):
    g1, g2 = generate_city(n, seed), generate_city(n, seed)
    assert list(g1.edges()) == list(g2.edges())
    assert g1.n == n
    assert nx.is_strongly_connected(g1.to_networkx())


def test_weights_never_below_euclid():
    g = generate_city(300, 5)
    for u, v, w in g.edges():
        assert w >= g.euclid(u, v) - 1e-12


@pytest.mark.parametrize("n,seed", [(25, 0), (100, 1), (400, 2), (900, 3)])
def test_dijkstra_and_astar_match_networkx(n, seed):
    g = generate_city(n, seed)
    G = g.to_networkx()
    rng = random.Random(seed)
    nx_all = nx.single_source_dijkstra_path_length(G, 0, weight="weight")
    dist, _, _ = dijkstra_all(g, 0)
    for v in range(n):
        assert dist[v] == pytest.approx(nx_all[v])
    for _ in range(20):
        s, t = rng.randrange(n), rng.randrange(n)
        ref = nx.dijkstra_path_length(G, s, t, weight="weight")
        d, a = dijkstra(g, s, t), astar(g, s, t)
        assert d.cost == pytest.approx(ref)
        assert a.cost == pytest.approx(ref)
        assert g.path_cost(d.path) == pytest.approx(ref)
        assert g.path_cost(a.path) == pytest.approx(ref)
        assert d.path[0] == s and d.path[-1] == t


def test_heuristic_admissible_and_consistent():
    g = generate_city(200, 7)
    t = 123
    h = euclid_heuristic(g, t)
    dist_to_t = nx.single_source_dijkstra_path_length(g.to_networkx().reverse(), t, weight="weight")
    for v in range(g.n):
        assert h(v) <= dist_to_t[v] + 1e-9          # admissible
    for u, v, w in g.edges():
        assert h(u) <= w + h(v) + 1e-9               # consistent


def test_astar_expands_no_more_than_dijkstra_on_average():
    g = generate_city(1600, 4)
    rng = random.Random(0)
    da = dd = 0
    for _ in range(30):
        s, t = rng.randrange(g.n), rng.randrange(g.n)
        da += astar(g, s, t).expanded
        dd += dijkstra(g, s, t).expanded
    assert da < dd


def test_bfs_is_fewest_hops_and_dfs_valid_but_not_weighted_optimal():
    g = generate_city(400, 9)
    G = g.to_networkx()
    rng = random.Random(1)
    worse_seen = False
    for _ in range(30):
        s, t = rng.randrange(g.n), rng.randrange(g.n)
        b, d, opt = bfs(g, s, t), dfs(g, s, t), dijkstra(g, s, t)
        assert len(b.path) - 1 == nx.shortest_path_length(G, s, t)   # fewest hops
        for p in (b.path, d.path):
            assert p[0] == s and p[-1] == t
            assert all(G.has_edge(x, y) for x, y in zip(p, p[1:]))
        assert b.cost >= opt.cost - 1e-9 and d.cost >= opt.cost - 1e-9
        worse_seen |= b.cost > opt.cost + 1e-9
    assert worse_seen, "BFS should sometimes give a non-optimal weighted path"


def test_bfs_not_weighted_shortest_small_example():
    g = CityGraph([(0, 0), (1, 0), (2, 0)])
    g.add_edge(0, 2, 10.0)   # one hop, expensive
    g.add_edge(0, 1, 1.0)
    g.add_edge(1, 2, 1.0)    # two hops, cheap
    assert bfs(g, 0, 2).path == [0, 2] and bfs(g, 0, 2).cost == 10.0
    assert dijkstra(g, 0, 2).path == [0, 1, 2] and dijkstra(g, 0, 2).cost == 2.0


def test_unreachable_and_trivial():
    g = CityGraph([(0, 0), (1, 0)])
    g.add_edge(0, 1, 1.0)
    for fn in (dijkstra, astar, bfs, dfs):
        assert fn(g, 1, 0).path == [] and math.isinf(fn(g, 1, 0).cost)
        assert fn(g, 0, 0).path == [0]


def test_traffic_updates_keep_admissibility():
    g = generate_city(200, 3)
    for u, v, w in random_traffic_updates(g, 500, seed=1):
        g.set_weight(u, v, w)
        assert w >= g.euclid(u, v) - 1e-12
