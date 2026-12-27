"""Travelling Salesman Problem for a service vehicle visiting city stops.

Instances are distance matrices D (D[i][j] = cost of going from stop i to j).
A tour starts and ends at stop 0 and visits every stop exactly once.

Two kinds of instance are built from the city:

* `city_instance` (asymmetric): D[i][j] = shortest-path cost in the directed
  road graph (metric closure).  It satisfies the triangle inequality but NOT
  symmetry, because one-way streets make D[i][j] != D[j][i].
* `symmetric_metric_instance`: Christofides' 3/2 guarantee needs an
  *undirected* (symmetric) metric: its MST, odd-degree matching and Euler
  tour argument all assume edge {i,j} costs the same both ways.  We build
  D'[i][j] = (D[i][j] + D[j][i]) / 2.  D' is symmetric, and it satisfies the
  triangle inequality because D does:
      D'(i,k) = (D(i,k) + D(k,i))/2 <= (D(i,j)+D(j,k) + D(k,j)+D(j,i))/2
              = D'(i,j) + D'(j,k).
  (Interpretation: a "round-trip average" cost, e.g. for a vehicle that is
  allowed to drive either way, such as an emergency vehicle.)

Algorithms
----------
* brute_force           O(n!)            exact, used only to verify.
* held_karp (DP)        O(n^2 2^n) time, O(n 2^n) space, exact.
* branch_and_bound      exact, DFS with lower bound, worst case O(n!).
* nearest_neighbor      O(n^2), no constant-factor guarantee.
* christofides          O(n^3), <= 1.5 * OPT on symmetric metric instances.
"""
from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass
from typing import List, Sequence

Matrix = List[List[float]]
INF = math.inf


@dataclass
class TourResult:
    tour: List[int]  # starts and ends at 0
    cost: float
    nodes: int = 0


def tour_cost(D: Sequence[Sequence[float]], tour: Sequence[int]) -> float:
    return sum(D[a][b] for a, b in zip(tour, tour[1:]))


def is_valid_tour(tour: Sequence[int], n: int) -> bool:
    return (len(tour) == n + 1 and tour[0] == tour[-1] == 0
            and sorted(tour[:-1]) == list(range(n)))


# ---------------------------------------------------------------- instances
def city_instance(g, stops: Sequence[int]) -> Matrix:
    """Asymmetric metric closure over the chosen stops (|stops| Dijkstras)."""
    from .pathfinding import dijkstra_all

    D = []
    for s in stops:
        dist, _, _ = dijkstra_all(g, s)
        D.append([dist[t] for t in stops])
    return D


def symmetric_metric_instance(D: Matrix) -> Matrix:
    n = len(D)
    return [[(D[i][j] + D[j][i]) / 2.0 for j in range(n)] for i in range(n)]


def euclidean_instance(n: int, seed: int = 0) -> Matrix:
    rng = random.Random(seed)
    pts = [(rng.uniform(0, 10), rng.uniform(0, 10)) for _ in range(n)]
    return [[math.dist(p, q) for q in pts] for p in pts]


def is_symmetric(D: Matrix, eps: float = 1e-9) -> bool:
    n = len(D)
    return all(abs(D[i][j] - D[j][i]) <= eps for i in range(n) for j in range(n))


def satisfies_triangle(D: Matrix, eps: float = 1e-9) -> bool:
    n = len(D)
    return all(D[i][k] <= D[i][j] + D[j][k] + eps
               for i in range(n) for j in range(n) for k in range(n))


# -------------------------------------------------------------------- exact
def brute_force(D: Matrix) -> TourResult:
    n = len(D)
    if n == 1:
        return TourResult([0, 0], 0.0)
    best, arg = INF, None
    for perm in itertools.permutations(range(1, n)):
        t = (0, *perm, 0)
        c = tour_cost(D, t)
        if c < best:
            best, arg = c, list(t)
    return TourResult(arg, best)


def held_karp(D: Matrix) -> TourResult:
    """C(S, j) = min cost of a path from 0 visiting set S (0 not in S), ending at j in S.
    C({j}, j) = D[0][j];  C(S, j) = min_{i in S-{j}} C(S-{j}, i) + D[i][j]."""
    n = len(D)
    if n == 1:
        return TourResult([0, 0], 0.0)
    full = 1 << (n - 1)
    C = [[INF] * n for _ in range(full)]
    P = [[-1] * n for _ in range(full)]
    for j in range(1, n):
        C[1 << (j - 1)][j] = D[0][j]
    for S in range(1, full):
        for j in range(1, n):
            bj = 1 << (j - 1)
            if not S & bj or C[S][j] == INF:
                continue
            base = C[S][j]
            for k in range(1, n):
                bk = 1 << (k - 1)
                if S & bk:
                    continue
                T = S | bk
                v = base + D[j][k]
                if v < C[T][k]:
                    C[T][k], P[T][k] = v, j
    S = full - 1
    best, last = min((C[S][j] + D[j][0], j) for j in range(1, n))
    tour = [0]
    while last != -1 and S:
        tour.append(last)
        prev = P[S][last]
        S &= ~(1 << (last - 1))
        last = prev
    tour.append(0)
    tour.reverse()
    return TourResult(tour, best)


def branch_and_bound(D: Matrix, upper: float | None = None) -> TourResult:
    """Depth-first branch-and-bound.

    Lower bound for a partial path 0 -> ... -> u with unvisited set U:
        cost(path) + min_out(u, U ∪ {0})  +  sum_{x in U} min_out(x, U ∪ {0} - {x})
    i.e. every node that still has to be left (u and each x in U) must use at
    least its cheapest remaining outgoing arc.  It never overestimates, so
    pruning when bound >= best is safe.  Initial incumbent: nearest neighbour.
    """
    n = len(D)
    if n <= 2:
        return brute_force(D)
    nn = nearest_neighbor(D)
    best = nn.cost if upper is None else min(upper, nn.cost)
    best_tour = list(nn.tour)
    # neighbours of each node sorted by cost (explore cheap arcs first)
    order = [sorted((j for j in range(n) if j != i), key=lambda j: D[i][j]) for i in range(n)]
    visited = [False] * n
    visited[0] = True
    path = [0]
    nodes = 0

    def min_out(x: int, allowed: List[int]) -> float:
        m = INF
        for y in allowed:
            if y != x and D[x][y] < m:
                m = D[x][y]
        return m

    def lower_bound(u: int, cost: float) -> float:
        U = [x for x in range(n) if not visited[x]]
        allowed = U + [0]
        lb = cost + min_out(u, allowed)
        for x in U:
            lb += min_out(x, allowed)
        return lb

    def dfs(u: int, cost: float, depth: int) -> None:
        nonlocal best, best_tour, nodes
        nodes += 1
        if depth == n:
            total = cost + D[u][0]
            if total < best:
                best, best_tour = total, path + [0]
            return
        if lower_bound(u, cost) >= best:
            return
        for v in order[u]:
            if visited[v]:
                continue
            nc = cost + D[u][v]
            if nc >= best:
                continue
            visited[v] = True
            path.append(v)
            dfs(v, nc, depth + 1)
            path.pop()
            visited[v] = False

    dfs(0, 0.0, 1)
    return TourResult(best_tour, best, nodes)


# ------------------------------------------------------------ approximation
def nearest_neighbor(D: Matrix, start: int = 0) -> TourResult:
    n = len(D)
    seen = [False] * n
    seen[start] = True
    tour = [start]
    u = start
    for _ in range(n - 1):
        v = min((j for j in range(n) if not seen[j]), key=lambda j: D[u][j])
        seen[v] = True
        tour.append(v)
        u = v
    tour.append(start)
    if start != 0:  # rotate so that the tour starts at 0
        i = tour.index(0)
        tour = tour[i:-1] + tour[:i] + [0]
    return TourResult(tour, tour_cost(D, tour))


def _prim_mst(D: Matrix) -> List[tuple]:
    n = len(D)
    in_tree = [False] * n
    key = [INF] * n
    par = [-1] * n
    key[0] = 0.0
    edges = []
    for _ in range(n):
        u = min((i for i in range(n) if not in_tree[i]), key=lambda i: key[i])
        in_tree[u] = True
        if par[u] != -1:
            edges.append((par[u], u))
        for v in range(n):
            if not in_tree[v] and D[u][v] < key[v]:
                key[v], par[v] = D[u][v], u
    return edges


def _min_weight_perfect_matching(D: Matrix, nodes: List[int]) -> List[tuple]:
    """Exact minimum-weight perfect matching on the odd-degree nodes
    (Edmonds' blossom algorithm from networkx)."""
    import networkx as nx

    G = nx.Graph()
    for a, b in itertools.combinations(nodes, 2):
        G.add_edge(a, b, weight=D[a][b])
    return list(nx.min_weight_matching(G, weight="weight"))


def _euler_circuit(n: int, edges: List[tuple], start: int = 0) -> List[int]:
    """Hierholzer's algorithm on an undirected multigraph."""
    adj = [[] for _ in range(n)]
    for idx, (a, b) in enumerate(edges):
        adj[a].append((b, idx))
        adj[b].append((a, idx))
    used = [False] * len(edges)
    ptr = [0] * n
    stack, circuit = [start], []
    while stack:
        u = stack[-1]
        while ptr[u] < len(adj[u]) and used[adj[u][ptr[u]][1]]:
            ptr[u] += 1
        if ptr[u] == len(adj[u]):
            circuit.append(stack.pop())
        else:
            v, idx = adj[u][ptr[u]]
            used[idx] = True
            stack.append(v)
    return circuit[::-1]


def christofides(D: Matrix) -> TourResult:
    """Christofides (1976): MST + min-weight perfect matching on odd-degree
    vertices + Euler circuit + shortcutting.  Requires a symmetric metric."""
    n = len(D)
    if n <= 3:
        return brute_force(D)
    if not is_symmetric(D):
        raise ValueError("Christofides requires a symmetric (undirected) metric instance")
    mst = _prim_mst(D)
    deg = [0] * n
    for a, b in mst:
        deg[a] += 1
        deg[b] += 1
    odd = [v for v in range(n) if deg[v] % 2 == 1]
    matching = _min_weight_perfect_matching(D, odd)
    circuit = _euler_circuit(n, mst + matching, 0)
    seen, tour = set(), []
    for v in circuit:  # shortcut repeated vertices (triangle inequality)
        if v not in seen:
            seen.add(v)
            tour.append(v)
    tour.append(0)
    return TourResult(tour, tour_cost(D, tour))


def mst_lower_bound(D: Matrix) -> float:
    """Weight of an MST is a lower bound on the optimal tour (symmetric case)."""
    return sum(D[a][b] for a, b in _prim_mst(D))
