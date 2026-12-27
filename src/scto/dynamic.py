"""Dynamic traffic routing: keep single-source shortest paths correct while
edge weights change, without recomputing everything.

Dynamic-programming view
------------------------
Shortest-path distances are the unique solution of the Bellman optimality
recurrence (non-negative weights, every node reachable from s):

    d(s) = 0,     d(v) = min over (u, v) in E of  d(u) + w(u, v)

Each d(v) is a sub-problem whose optimal value is stored (memoised) together
with the choice that achieved it (parent[v]).  When one weight w(a, b)
changes, only sub-problems whose optimal choice *depends* on that edge can
change.  We recompute exactly those and reuse every other stored value:

* Decrease of w(a,b): if d(a) + w' < d(b), b improves and the improvement
  propagates forward.  A Dijkstra pass seeded only with b fixes it.
* Increase of a tree edge (parent[b] == a): only nodes in the subtree of b in
  the shortest-path tree (set A) can get worse.  Every node outside A keeps its
  tree path and its value (weights only grew, so it is still optimal).  For each
  x in A we re-evaluate the recurrence using predecessors outside A, then run a
  Dijkstra pass restricted to A.
* Increase of a non-tree edge: no stored optimum used it, so nothing changes.

This is the classical dynamic SSSP repair (Ramalingam & Reps 1996).  The
cost is O(|delta| log |delta|) where delta are the affected nodes and edges,
instead of O((V + E) log V) for a fresh Dijkstra.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Iterable, List, Set, Tuple

from .graph import CityGraph
from .pathfinding import dijkstra_all, reconstruct

INF = math.inf


@dataclass
class UpdateStats:
    kind: str          # "decrease", "increase-tree", "increase-nontree", "noop"
    affected: int      # nodes whose distance was re-evaluated
    pops: int          # heap pops in the repair pass


class DynamicSSSP:
    def __init__(self, g: CityGraph, source: int):
        self.g = g
        self.s = source
        self.dist, self.parent, _ = dijkstra_all(g, source)
        self.children: List[Set[int]] = [set() for _ in range(g.n)]
        for v, p in enumerate(self.parent):
            if p != -1:
                self.children[p].add(v)

    # -------------------------------------------------------------- helpers
    def _set_parent(self, v: int, p: int) -> None:
        old = self.parent[v]
        if old == p:
            return
        if old != -1:
            self.children[old].discard(v)
        self.parent[v] = p
        if p != -1:
            self.children[p].add(v)

    def _propagate(self, pq: list, allowed: Set[int] | None = None) -> int:
        """Dijkstra pass from the given heap; returns number of pops."""
        dist, adj = self.dist, self.g.adj
        pops = 0
        while pq:
            d, x = heapq.heappop(pq)
            if d > dist[x]:
                continue  # stale
            pops += 1
            for y, w in adj[x].items():
                if allowed is not None and y not in allowed:
                    continue
                nd = d + w
                if nd < dist[y]:
                    dist[y] = nd
                    self._set_parent(y, x)
                    heapq.heappush(pq, (nd, y))
        return pops

    def _subtree(self, root: int) -> Set[int]:
        out, stack = set(), [root]
        while stack:
            x = stack.pop()
            out.add(x)
            stack.extend(self.children[x])
        return out

    # --------------------------------------------------------------- update
    def update(self, a: int, b: int, w_new: float) -> UpdateStats:
        """Set w(a, b) = w_new in the graph and repair this tree."""
        old = self.g.set_weight(a, b, w_new)
        return self.repair(a, b, old, w_new)

    def repair(self, a: int, b: int, old: float, w_new: float) -> UpdateStats:
        """Repair after w(a, b) changed from `old` to `w_new` (the graph has
        already been updated).  Lets several trees share one graph."""
        dist = self.dist
        if w_new < old:
            if dist[a] + w_new < dist[b]:
                dist[b] = dist[a] + w_new
                self._set_parent(b, a)
                pops = self._propagate([(dist[b], b)])
                return UpdateStats("decrease", pops, pops)
            return UpdateStats("decrease", 0, 0)
        if w_new > old:
            if self.parent[b] != a:
                return UpdateStats("increase-nontree", 0, 0)
            A = self._subtree(b)
            for x in A:
                dist[x] = INF
            pq = []
            radj = self.g.radj
            for x in A:  # re-evaluate recurrence from predecessors outside A
                best, bp = INF, -1
                for y, w in radj[x].items():
                    if y not in A and dist[y] + w < best:
                        best, bp = dist[y] + w, y
                dist[x] = best
                self._set_parent(x, bp)
                if best < INF:
                    heapq.heappush(pq, (best, x))
            pops = self._propagate(pq, allowed=A)
            return UpdateStats("increase-tree", len(A), pops)
        return UpdateStats("noop", 0, 0)

    def apply(self, updates: Iterable[Tuple[int, int, float]]) -> List[UpdateStats]:
        return [self.update(a, b, w) for a, b, w in updates]

    def route(self, t: int) -> List[int]:
        return reconstruct(self.parent, self.s, t)


def recompute_from_scratch(g: CityGraph, source: int, updates) -> List[float]:
    """Baseline: apply every update and rerun full Dijkstra after each one."""
    dist = None
    for a, b, w in updates:
        g.set_weight(a, b, w)
        dist, _, _ = dijkstra_all(g, source)
    return dist
