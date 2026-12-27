import random

import networkx as nx
import pytest

from scto.graph import generate_city
from scto.np_reduction import (has_ham_cycle_brute, ham_cycle_to_tsp, tsp_decision,
                               verify_certificate)
from scto.tsp import (branch_and_bound, brute_force, christofides, city_instance,
                      euclidean_instance, held_karp, is_symmetric, is_valid_tour,
                      mst_lower_bound, nearest_neighbor, satisfies_triangle,
                      symmetric_metric_instance, tour_cost)


def city_D(k, seed):
    g = generate_city(150, seed)
    stops = random.Random(seed).sample(range(g.n), k)
    return city_instance(g, stops)


@pytest.mark.parametrize("n", range(2, 9))
@pytest.mark.parametrize("seed", range(5))
def test_exact_methods_equal_brute_force(n, seed):
    for D in (euclidean_instance(n, seed), city_D(n, seed)):
        bf = brute_force(D).cost
        for algo in (branch_and_bound, held_karp):
            r = algo(D)
            assert is_valid_tour(r.tour, n)
            assert r.cost == pytest.approx(bf)
            assert tour_cost(D, r.tour) == pytest.approx(bf)


def test_city_instance_is_metric_but_asymmetric():
    D = city_D(8, 3)
    assert satisfies_triangle(D)
    assert not is_symmetric(D)
    S = symmetric_metric_instance(D)
    assert is_symmetric(S) and satisfies_triangle(S)


def test_christofides_rejects_asymmetric():
    with pytest.raises(ValueError):
        christofides(city_D(8, 1))


@pytest.mark.parametrize("n", range(4, 10))
@pytest.mark.parametrize("seed", range(6))
def test_christofides_within_1_5_of_optimum(n, seed):
    for D in (euclidean_instance(n, seed), symmetric_metric_instance(city_D(n, seed))):
        opt = brute_force(D).cost if n <= 8 else held_karp(D).cost
        c = christofides(D)
        assert is_valid_tour(c.tour, n)
        assert opt - 1e-9 <= c.cost <= 1.5 * opt + 1e-9
        nn = nearest_neighbor(D)
        assert is_valid_tour(nn.tour, n) and nn.cost >= opt - 1e-9


def test_christofides_vs_networkx_and_large_bounds():
    D = euclidean_instance(80, 1)
    c = christofides(D)
    assert is_valid_tour(c.tour, 80)
    lb = mst_lower_bound(D)
    assert lb <= c.cost <= 2 * 1.5 * lb   # OPT >= MST, C <= 1.5 OPT
    G = nx.Graph()
    for i in range(80):
        for j in range(i + 1, 80):
            G.add_edge(i, j, weight=D[i][j])
    ref = nx.approximation.christofides(G, weight="weight")
    ref_cost = tour_cost(D, ref)
    assert abs(c.cost - ref_cost) / ref_cost < 0.15   # same algorithm family, tie-breaks differ


def random_graph(n, p, seed):
    rng = random.Random(seed)
    return [(i, j) for i in range(n) for j in range(i + 1, n) if rng.random() < p]


@pytest.mark.parametrize("seed", range(40))
def test_reduction_ham_cycle_iff_tsp_tour_le_n(seed):
    rng = random.Random(seed)
    n = rng.randint(3, 7)
    E = random_graph(n, rng.uniform(0.3, 0.8), seed)
    D, K = ham_cycle_to_tsp(n, E)
    assert satisfies_triangle(D)
    assert has_ham_cycle_brute(n, E) == tsp_decision(D, K)


def test_certificate_verifier():
    n, E = 4, [(0, 1), (1, 2), (2, 3), (3, 0)]
    D, K = ham_cycle_to_tsp(n, E)
    assert verify_certificate(D, K, [0, 1, 2, 3])
    assert not verify_certificate(D, K, [0, 2, 1, 3])   # uses non-edges -> cost 6 > 4
    assert not verify_certificate(D, K, [0, 1, 1, 3])   # not a permutation
