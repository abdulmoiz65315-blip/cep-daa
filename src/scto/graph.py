"""City model: a weighted directed graph plus a seeded random city generator.

Nodes are intersections (with x, y coordinates in km); edges are one-way or
two-way roads.  The weight of an edge is its *travel cost* (minutes at free-flow
speed of 1 km/min, multiplied by a congestion factor >= 1).

Invariant kept by the generator and by every traffic update in this project:

    w(u, v) >= euclid(u, v)          (congestion can only slow a road down)

This is what makes the straight-line A* heuristic admissible and consistent.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Tuple

Edge = Tuple[int, int, float]


@dataclass
class CityGraph:
    """Adjacency-list weighted directed graph.

    Space: Theta(V + E).  `adj[u]` maps v -> w(u, v); `radj[v]` maps u -> w(u, v)
    (the reverse adjacency is needed by the dynamic shortest-path repair).
    """

    coords: List[Tuple[float, float]]
    adj: List[Dict[int, float]] = field(default_factory=list)
    radj: List[Dict[int, float]] = field(default_factory=list)
    base: Dict[Tuple[int, int], float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.adj:
            self.adj = [dict() for _ in self.coords]
            self.radj = [dict() for _ in self.coords]

    # ------------------------------------------------------------------ basics
    @property
    def n(self) -> int:
        return len(self.coords)

    @property
    def m(self) -> int:
        return sum(len(a) for a in self.adj)

    def add_edge(self, u: int, v: int, w: float) -> None:
        if u == v:
            raise ValueError("self loops are not allowed")
        if w < 0:
            raise ValueError("negative weights are not allowed")
        self.adj[u][v] = w
        self.radj[v][u] = w
        self.base.setdefault((u, v), w)

    def set_weight(self, u: int, v: int, w: float) -> float:
        """Change w(u, v) (the edge must exist). Returns the old weight."""
        if v not in self.adj[u]:
            raise KeyError(f"edge {u}->{v} does not exist")
        if w < 0:
            raise ValueError("negative weights are not allowed")
        old = self.adj[u][v]
        self.adj[u][v] = w
        self.radj[v][u] = w
        return old

    def weight(self, u: int, v: int) -> float:
        return self.adj[u][v]

    def neighbors(self, u: int) -> Iterator[Tuple[int, float]]:
        return iter(self.adj[u].items())

    def edges(self) -> Iterator[Edge]:
        for u, nb in enumerate(self.adj):
            for v, w in nb.items():
                yield u, v, w

    def euclid(self, u: int, v: int) -> float:
        (x1, y1), (x2, y2) = self.coords[u], self.coords[v]
        return math.hypot(x1 - x2, y1 - y2)

    def path_cost(self, path: List[int]) -> float:
        return sum(self.adj[a][b] for a, b in zip(path, path[1:]))

    def copy(self) -> "CityGraph":
        g = CityGraph(list(self.coords))
        for u, v, w in self.edges():
            g.add_edge(u, v, w)
        g.base = dict(self.base)
        return g

    def to_networkx(self):
        import networkx as nx

        G = nx.DiGraph()
        for i, c in enumerate(self.coords):
            G.add_node(i, pos=c)
        for u, v, w in self.edges():
            G.add_edge(u, v, weight=w)
        return G


# ---------------------------------------------------------------- generator
def generate_city(
    n: int,
    seed: int = 0,
    one_way_prob: float = 0.25,
    shortcut_prob: float = 0.15,
    max_congestion: float = 1.6,
) -> CityGraph:
    """Generate a reproducible city with about `n` intersections.

    1. Place nodes on a jittered sqrt(n) x sqrt(n) grid (1 km spacing).
    2. Connect grid neighbours.  A grid road is two-way, except that with
       probability `one_way_prob` it becomes one-way (random direction).
       Removing a direction never disconnects the city because a Hamiltonian
       "snake" of two-way roads is kept (see below), so the graph is strongly
       connected.
    3. Add diagonal one-way shortcuts with probability `shortcut_prob`.
    4. Every weight = euclid(u, v) * congestion, congestion ~ U[1, max_congestion].
    """
    if n < 2:
        raise ValueError("need at least 2 intersections")
    rng = random.Random(seed)
    cols = max(2, int(math.ceil(math.sqrt(n))))
    coords: List[Tuple[float, float]] = []
    for i in range(n):
        r, c = divmod(i, cols)
        coords.append((c + rng.uniform(-0.3, 0.3), r + rng.uniform(-0.3, 0.3)))
    g = CityGraph(coords)

    def cost(u: int, v: int) -> float:
        return g.euclid(u, v) * rng.uniform(1.0, max_congestion)

    # snake order (boustrophedon): keeps strong connectivity
    snake = set()
    rows = (n + cols - 1) // cols
    order: List[int] = []
    for r in range(rows):
        row = [r * cols + c for c in range(cols) if r * cols + c < n]
        order.extend(row if r % 2 == 0 else reversed(row))
    for a, b in zip(order, order[1:]):
        snake.add((min(a, b), max(a, b)))

    for i in range(n):
        r, c = divmod(i, cols)
        for j in (i + 1 if c + 1 < cols else -1, i + cols):
            if j < 0 or j >= n:
                continue
            key = (min(i, j), max(i, j))
            if key not in snake and rng.random() < one_way_prob:
                a, b = (i, j) if rng.random() < 0.5 else (j, i)
                g.add_edge(a, b, cost(a, b))
            else:
                g.add_edge(i, j, cost(i, j))
                g.add_edge(j, i, cost(j, i))
        # diagonal one-way shortcut
        j = i + cols + 1
        if c + 1 < cols and j < n and rng.random() < shortcut_prob:
            a, b = (i, j) if rng.random() < 0.5 else (j, i)
            g.add_edge(a, b, cost(a, b))
    # snake edges between rows may be "vertical" pairs already handled; make
    # sure every snake pair is two-way.
    for a, b in snake:
        if b not in g.adj[a]:
            g.add_edge(a, b, cost(a, b))
        if a not in g.adj[b]:
            g.add_edge(b, a, cost(b, a))
    return g


def random_traffic_updates(
    g: CityGraph, k: int, seed: int = 0, max_factor: float = 4.0, clear_prob: float = 0.3
) -> List[Edge]:
    """k random updates (u, v, new_weight). Each either worsens the road
    (factor in [1, max_factor] of its base cost) or clears it back to base.
    All new weights stay >= base >= euclid, so A* stays admissible."""
    rng = random.Random(seed)
    edges = [(u, v) for u, v, _ in g.edges()]
    out: List[Edge] = []
    for _ in range(k):
        u, v = rng.choice(edges)
        base = g.base[(u, v)]
        if rng.random() < clear_prob:
            out.append((u, v, base))
        else:
            out.append((u, v, base * rng.uniform(1.0, max_factor)))
    return out
