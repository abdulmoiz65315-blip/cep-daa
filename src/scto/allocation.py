"""Vehicle (bus/taxi) allocation to routes.

Problem
-------
We have B identical vehicles and R routes.  Giving k vehicles to route r
yields benefit f_r(k) (passengers served per hour), with f_r(0) = 0 and
f_r non-decreasing.  Choose k_1..k_R >= 0 with sum k_r <= B maximising
sum f_r(k_r).  (A resource-allocation / grouped-knapsack problem.)

Three methods
-------------
* Greedy (`greedy`): repeatedly commit vehicles to the route with the best
  gain per vehicle for its next useful step.  O(B * R * C).  (The plain
  one-vehicle-at-a-time `greedy_unit`, O(B log R), is also given.)  Optimal when
  every f_r is concave (diminishing returns) but NOT in general: a route that
  only becomes useful after a minimum number of buses (a "frequency
  threshold") has a non-concave f_r and fools greedy.
* Dynamic programming: best[r][b] = max over k <= b of best[r-1][b-k] + f_r(k).
  O(R * B^2) time, O(R * B) space (for reconstruction).  Always optimal.
* Branch-and-bound: depth-first over routes, choosing k_r; prune with the
  upper bound  current + sum over remaining routes of f_r(min(cap_r, left))
  (it ignores that the remaining routes share `left` vehicles, so it is a
  valid relaxation).  Exponential worst case, fast in practice.
"""
from __future__ import annotations

import heapq
import itertools
import math
import random
from dataclasses import dataclass
from typing import List, Sequence, Tuple

Benefit = Sequence[float]  # Benefit[k] = f_r(k), k = 0..cap_r


@dataclass
class AllocationResult:
    alloc: List[int]
    value: float
    nodes: int = 0  # B&B nodes explored / DP cells / greedy steps


def _f(table: Benefit, k: int) -> float:
    return table[min(k, len(table) - 1)]


def validate(tables: Sequence[Benefit]) -> None:
    for t in tables:
        if t[0] != 0:
            raise ValueError("f_r(0) must be 0")
        if any(b < a for a, b in zip(t, t[1:])):
            raise ValueError("benefit must be non-decreasing")


def value_of(tables: Sequence[Benefit], alloc: Sequence[int]) -> float:
    return sum(_f(t, k) for t, k in zip(tables, alloc))


# -------------------------------------------------------------------- greedy
def greedy_unit(tables: Sequence[Benefit], B: int) -> AllocationResult:
    """Plain marginal-gain greedy: one vehicle at a time to the route with the
    largest f_r(k+1) - f_r(k) (binary heap, O(R + B log R)).  Stops when no
    single vehicle helps, so on threshold routes it can allocate nothing."""
    R = len(tables)
    alloc = [0] * R
    heap = [(-(_f(t, 1) - _f(t, 0)), r) for r, t in enumerate(tables) if len(t) > 1]
    heapq.heapify(heap)
    steps = 0
    for _ in range(B):
        if not heap:
            break
        neg_gain, r = heapq.heappop(heap)
        if -neg_gain <= 0:
            break
        alloc[r] += 1
        steps += 1
        t = tables[r]
        if alloc[r] + 1 < len(t):
            heapq.heappush(heap, (-(t[alloc[r] + 1] - t[alloc[r]]), r))
    return AllocationResult(alloc, value_of(tables, alloc), steps)


def greedy(tables: Sequence[Benefit], B: int) -> AllocationResult:
    """Greedy by best gain per vehicle (the version used everywhere).

    Repeat while vehicles are left: for every route r with k_r vehicles, find
    the smallest j >= 1 (j <= vehicles left) with f_r(k_r + j) > f_r(k_r) and
    its rate (f_r(k_r + j) - f_r(k_r)) / j.  Commit the j vehicles of the route
    with the best rate.  The choice is never revisited (greedy).
    For concave f_r we always have j = 1, so this equals greedy_unit and is
    optimal; with thresholds it is fast but can be sub-optimal.
    Time O(B * R * C) worst case, C = max table length; O(R) extra space.
    """
    R = len(tables)
    alloc = [0] * R
    left = B
    steps = 0
    while left > 0:
        best_rate, best_r, best_j = 0.0, -1, 0
        for r, t in enumerate(tables):
            k = alloc[r]
            cur = _f(t, k)
            for j in range(1, min(left, len(t) - 1 - k) + 1):
                steps += 1
                gain = t[k + j] - cur
                if gain > 0:
                    rate = gain / j
                    if rate > best_rate:
                        best_rate, best_r, best_j = rate, r, j
                    break
        if best_r < 0:
            break
        alloc[best_r] += best_j
        left -= best_j
    return AllocationResult(alloc, value_of(tables, alloc), steps)


# ------------------------------------------------------------------------ DP
def dynamic_programming(tables: Sequence[Benefit], B: int) -> AllocationResult:
    R = len(tables)
    best = [[0.0] * (B + 1) for _ in range(R + 1)]
    choice = [[0] * (B + 1) for _ in range(R + 1)]
    cells = 0
    for r in range(1, R + 1):
        t = tables[r - 1]
        cap = len(t) - 1
        prev, cur, ch = best[r - 1], best[r], choice[r]
        for b in range(B + 1):
            bv, bk = -math.inf, 0
            for k in range(min(b, cap) + 1):
                cells += 1
                v = prev[b - k] + t[k]
                if v > bv:
                    bv, bk = v, k
            cur[b], ch[b] = bv, bk
    alloc = [0] * R
    b = B
    for r in range(R, 0, -1):
        k = choice[r][b]
        alloc[r - 1] = k
        b -= k
    return AllocationResult(alloc, best[R][B], cells)


# ----------------------------------------------------------- branch & bound
def branch_and_bound(tables: Sequence[Benefit], B: int) -> AllocationResult:
    R = len(tables)
    # Sort routes by their best possible benefit (strong routes first gives
    # good incumbents early); remember the permutation.
    order = sorted(range(R), key=lambda r: -tables[r][-1])
    T = [tables[r] for r in order]
    inc = greedy(T, B)  # incumbent (lower bound)
    best_val, best_alloc = inc.value, list(inc.alloc)
    cur = [0] * R
    nodes = 0

    def bound(i: int, left: int) -> float:
        return sum(_f(T[j], left) for j in range(i, R))

    def dfs(i: int, left: int, val: float) -> None:
        nonlocal best_val, best_alloc, nodes
        nodes += 1
        if i == R:
            if val > best_val:
                best_val, best_alloc = val, list(cur)
            return
        if val + bound(i, left) <= best_val:
            return  # prune: cannot beat incumbent
        cap = len(T[i]) - 1
        for k in range(min(cap, left), -1, -1):
            cur[i] = k
            dfs(i + 1, left - k, val + T[i][k])
        cur[i] = 0

    dfs(0, B, 0.0)
    alloc = [0] * R
    for pos, r in enumerate(order):
        alloc[r] = best_alloc[pos]
    return AllocationResult(alloc, best_val, nodes)


def brute_force(tables: Sequence[Benefit], B: int) -> AllocationResult:
    best, arg = -math.inf, None
    for combo in itertools.product(*[range(len(t)) for t in tables]):
        if sum(combo) <= B:
            v = value_of(tables, combo)
            if v > best:
                best, arg = v, list(combo)
    return AllocationResult(arg, best)


# ---------------------------------------------------------------- instances
def greedy_counterexample() -> Tuple[List[List[float]], int]:
    """Two routes, two buses.
    Route 0 (feeder): 1 bus serves 50 pax/h, a 2nd bus adds only 10.
    Route 1 (express): needs >= 2 buses to keep a usable 10-min headway;
    1 bus serves 0 (nobody waits 20 min), 2 buses serve 90.
    Greedy: 1st bus -> route 0 (gain 50 > 0), 2nd bus -> route 0 (gain 10 > 0)
    total 60.  Optimal: both buses on route 1, total 90."""
    return [[0, 50, 60], [0, 0, 90]], 2


def random_instance(R: int, B: int, seed: int = 0, threshold_prob: float = 0.4,
                    cap: int | None = None) -> List[List[float]]:
    """Random benefit tables built from a demand model.

    Each route has demand D_r (pax/h) and a bus carries c pax/h.  Served =
    min(D_r, c * k).  With probability `threshold_prob` the route needs at
    least m_r >= 2 buses before anyone uses it (headway threshold), which
    makes f_r non-concave.
    """
    rng = random.Random(seed)
    cap = cap if cap is not None else B
    tables = []
    for _ in range(R):
        demand = rng.randint(40, 400)
        per_bus = rng.randint(30, 80)
        m = rng.randint(2, 4) if rng.random() < threshold_prob else 1
        t = [0.0]
        for k in range(1, cap + 1):
            t.append(float(min(demand, per_bus * k)) if k >= m else 0.0)
        tables.append(t)
    return tables


def concave_instance(R: int, B: int, seed: int = 0) -> List[List[float]]:
    return random_instance(R, B, seed, threshold_prob=0.0)
