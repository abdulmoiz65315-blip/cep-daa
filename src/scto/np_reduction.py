"""NP-completeness of decision-TSP, as executable code.

TSP-DECISION:  given a complete graph with costs c(i, j) >= 0 and a number K,
               is there a Hamiltonian tour of total cost <= K ?

(1) TSP-DECISION is in NP.
    Certificate = a sequence of n vertices.  `verify_certificate` checks in
    O(n) time (after O(n) set build) that it is a permutation and that its
    tour cost is <= K.

(2) HAM-CYCLE <=_p TSP-DECISION   (HAM-CYCLE is NP-complete, Karp 1972).
    Given an undirected graph G = (V, E) with n = |V|, build the complete
    graph on V with
        c(i, j) = 1 if {i, j} in E,   2 otherwise,         K = n.
    The construction takes O(n^2) time.

    Claim: G has a Hamiltonian cycle  <=>  the TSP instance has a tour <= n.
    (=>) The Hamiltonian cycle uses n edges of E, each cost 1: tour cost n.
    (<=) Any tour has exactly n edges, each cost >= 1, so cost <= n forces
         every edge to cost exactly 1, i.e. to be in E: it is a Hamiltonian
         cycle of G.
    Together (1) + (2) give: TSP-DECISION is NP-complete.  Since the
    instance is metric (costs 1 and 2 satisfy the triangle inequality), even
    metric TSP is NP-hard, which justifies exact exponential algorithms for
    small n and approximation (Christofides) for large n.
"""
from __future__ import annotations

import itertools
from typing import List, Sequence, Set, Tuple

from .tsp import held_karp

UEdge = Tuple[int, int]


def ham_cycle_to_tsp(n: int, edges: Sequence[UEdge]) -> Tuple[List[List[float]], float]:
    E: Set[frozenset] = {frozenset(e) for e in edges}
    D = [[0.0 if i == j else (1.0 if frozenset((i, j)) in E else 2.0)
          for j in range(n)] for i in range(n)]
    return D, float(n)


def verify_certificate(D: Sequence[Sequence[float]], K: float, cert: Sequence[int]) -> bool:
    n = len(D)
    if len(cert) != n or set(cert) != set(range(n)):
        return False
    cost = sum(D[cert[i]][cert[(i + 1) % n]] for i in range(n))
    return cost <= K


def tsp_decision(D: Sequence[Sequence[float]], K: float) -> bool:
    """Exact decision procedure (via Held-Karp, exponential)."""
    return held_karp([list(r) for r in D]).cost <= K + 1e-9


def has_ham_cycle_brute(n: int, edges: Sequence[UEdge]) -> bool:
    if n < 3:
        return False
    E = {frozenset(e) for e in edges}
    for perm in itertools.permutations(range(1, n)):
        cyc = (0, *perm)
        if all(frozenset((cyc[i], cyc[(i + 1) % n])) in E for i in range(n)):
            return True
    return False
