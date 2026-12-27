import random

import pytest

from scto.dynamic import DynamicSSSP, recompute_from_scratch
from scto.graph import generate_city, random_traffic_updates
from scto.pathfinding import dijkstra_all


@pytest.mark.parametrize("n,seed", [(25, 0), (100, 1), (400, 2), (900, 3)])
def test_dynamic_matches_full_recompute_after_every_update(n, seed):
    g = generate_city(n, seed)
    src = random.Random(seed).randrange(n)
    dyn = DynamicSSSP(g, src)
    for a, b, w in random_traffic_updates(g, 150, seed=seed, clear_prob=0.4):
        dyn.update(a, b, w)
        ref, _, _ = dijkstra_all(g, src)
        assert dyn.dist == pytest.approx(ref)
    # parent pointers form valid shortest paths
    for t in range(n):
        p = dyn.route(t)
        assert p[0] == src and p[-1] == t
        assert g.path_cost(p) == pytest.approx(dyn.dist[t])


def test_all_update_kinds_exercised():
    g = generate_city(200, 11)
    dyn = DynamicSSSP(g, 0)
    kinds = {s.kind for s in dyn.apply(random_traffic_updates(g, 400, seed=3, clear_prob=0.5))}
    assert {"decrease", "increase-tree", "increase-nontree"} <= kinds


def test_baseline_gives_same_answer():
    g1, g2 = generate_city(300, 4), generate_city(300, 4)
    ups = random_traffic_updates(g1, 50, seed=8)
    dyn = DynamicSSSP(g1, 5)
    dyn.apply(ups)
    assert dyn.dist == pytest.approx(recompute_from_scratch(g2, 5, ups))


def test_repair_touches_fewer_nodes_than_full_dijkstra():
    g = generate_city(2500, 6)
    dyn = DynamicSSSP(g, 0)
    stats = dyn.apply(random_traffic_updates(g, 200, seed=2))
    assert sum(s.pops for s in stats) / len(stats) < g.n / 10


def test_two_trees_share_one_graph_via_repair():
    g = generate_city(300, 12)
    d1, d2 = DynamicSSSP(g, 0), DynamicSSSP(g, 150)
    for a, b, w in random_traffic_updates(g, 100, seed=5):
        old = g.set_weight(a, b, w)
        d1.repair(a, b, old, w)
        d2.repair(a, b, old, w)
    assert d1.dist == pytest.approx(dijkstra_all(g, 0)[0])
    assert d2.dist == pytest.approx(dijkstra_all(g, 150)[0])
