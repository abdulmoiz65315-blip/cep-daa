"""Pathfinding on the city graph: Dijkstra, A*, BFS, DFS.

IMPORTANT: BFS and DFS ignore edge weights.  BFS returns a path with the
fewest *edges* (hops), DFS returns *some* path.  Neither is a weighted
shortest path in general; we report their weighted cost only to show how far
from optimal they are.  Only Dijkstra and A* (with an admissible heuristic)
are correct for weighted shortest paths with non-negative weights.

Every function returns a `SearchResult` with the path, its weighted cost and
the number of nodes expanded (popped/settled), which is used in benchmarks.
"""
from __future__ import annotations

import heapq
import math
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .graph import CityGraph

INF = math.inf


@dataclass
class SearchResult:
    path: List[int]
    cost: float
    expanded: int

    @property
    def found(self) -> bool:
        return bool(self.path)


def reconstruct(parent: Dict[int, int] | List[int], s: int, t: int) -> List[int]:
    if s == t:
        return [s]
    get = parent.get if isinstance(parent, dict) else (lambda x: parent[x])
    if get(t) in (None, -1):
        return []
    path = [t]
    while path[-1] != s:
        p = get(path[-1])
        if p in (None, -1):
            return []
        path.append(p)
    path.reverse()
    return path


# ----------------------------------------------------------------- Dijkstra
def dijkstra_all(g: CityGraph, s: int):
    """Single-source shortest paths from s to every node.

    Returns (dist, parent, expanded).  Binary heap with lazy deletion:
    O((V + E) log V) time, O(V + E) space (heap may hold up to E entries).
    """
    dist = [INF] * g.n
    parent = [-1] * g.n
    dist[s] = 0.0
    done = [False] * g.n
    pq = [(0.0, s)]
    expanded = 0
    while pq:
        d, u = heapq.heappop(pq)
        if done[u]:
            continue  # stale entry
        done[u] = True
        expanded += 1
        # Loop invariant: for every settled node x, dist[x] = delta(s, x).
        for v, w in g.adj[u].items():
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                parent[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, parent, expanded


def dijkstra(g: CityGraph, s: int, t: int) -> SearchResult:
    """Point-to-point Dijkstra with early exit when t is settled."""
    dist = {s: 0.0}
    parent: Dict[int, int] = {}
    done = set()
    pq = [(0.0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue
        done.add(u)
        if u == t:
            return SearchResult(reconstruct(parent, s, t), d, len(done))
        for v, w in g.adj[u].items():
            nd = d + w
            if nd < dist.get(v, INF):
                dist[v] = nd
                parent[v] = u
                heapq.heappush(pq, (nd, v))
    return SearchResult([], INF, len(done))


# ----------------------------------------------------------------------- A*
def euclid_heuristic(g: CityGraph, t: int) -> Callable[[int], float]:
    """h(v) = straight-line distance to t.

    Admissible because every edge satisfies w(u,v) >= euclid(u,v), so any
    path from v to t costs >= the sum of its segment lengths >= euclid(v,t)
    (triangle inequality).  It is also consistent:
    h(u) <= euclid(u,v) + h(v) <= w(u,v) + h(v).
    """
    tx, ty = g.coords[t]
    coords = g.coords
    return lambda v: math.hypot(coords[v][0] - tx, coords[v][1] - ty)


def astar(g: CityGraph, s: int, t: int, h: Optional[Callable[[int], float]] = None) -> SearchResult:
    """A* search.  With a consistent heuristic each node is expanded at most
    once and the result is optimal.  Worst case O((V + E) log V) like Dijkstra
    (h = 0 turns A* into Dijkstra); in practice it expands fewer nodes."""
    if h is None:
        h = euclid_heuristic(g, t)
    gscore = {s: 0.0}
    parent: Dict[int, int] = {}
    closed = set()
    pq = [(h(s), 0.0, s)]
    while pq:
        f, d, u = heapq.heappop(pq)
        if u in closed:
            continue
        closed.add(u)
        if u == t:
            return SearchResult(reconstruct(parent, s, t), d, len(closed))
        for v, w in g.adj[u].items():
            nd = d + w
            if nd < gscore.get(v, INF):
                gscore[v] = nd
                parent[v] = u
                heapq.heappush(pq, (nd + h(v), nd, v))
    return SearchResult([], INF, len(closed))


# ------------------------------------------------------------------ BFS/DFS
def bfs(g: CityGraph, s: int, t: int) -> SearchResult:
    """Breadth-first search: fewest-hops path, NOT a weighted shortest path.
    O(V + E) time and space."""
    parent = {s: -1}
    q = deque([s])
    expanded = 0
    while q:
        u = q.popleft()
        expanded += 1
        if u == t:
            p = reconstruct(parent, s, t)
            return SearchResult(p, g.path_cost(p), expanded)
        for v, w in g.adj[u].items():
            if v not in parent and w != INF:   # INF weight = closed road
                parent[v] = u
                q.append(v)
    return SearchResult([], INF, expanded)


def dfs(g: CityGraph, s: int, t: int) -> SearchResult:
    """Iterative depth-first search: returns *a* path (often long), NOT a
    shortest path of any kind.  O(V + E) time and space."""
    parent = {s: -1}
    stack = [s]
    expanded = 0
    while stack:
        u = stack.pop()
        expanded += 1
        if u == t:
            p = reconstruct(parent, s, t)
            return SearchResult(p, g.path_cost(p), expanded)
        for v, w in g.adj[u].items():
            if v not in parent and w != INF:   # INF weight = closed road
                parent[v] = u
                stack.append(v)
    return SearchResult([], INF, expanded)


ALGORITHMS = {"dijkstra": dijkstra, "astar": astar, "bfs": bfs, "dfs": dfs}


def compare(g: CityGraph, s: int, t: int) -> Dict[str, SearchResult]:
    return {name: fn(g, s, t) for name, fn in ALGORITHMS.items()}
