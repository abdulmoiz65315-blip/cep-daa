"""Integrated Smart City Transportation Optimizer.

Pipeline (each step uses one module, and the output of one step feeds the next):

  1. City model          graph.generate_city            weighted digraph
  2. Routing             pathfinding.astar / dijkstra   commuter routes
  3. Live traffic        dynamic.DynamicSSSP            repair routes from the depot
  4. Fleet allocation    allocation.greedy / dp / bb    buses per route; the benefit
                         tables are built from the *current* route travel
                         times, so traffic changes the allocation
  5. Service tour        tsp.branch_and_bound / NN /    maintenance / inspection vehicle
                         christofides                   visiting all bus hubs, on the
                                                        current shortest-path costs

Run:  python -m scto.optimizer --n 400 --seed 7
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from . import allocation, tsp
from .dynamic import DynamicSSSP
from .graph import CityGraph, generate_city, random_traffic_updates
from .pathfinding import ALGORITHMS, dijkstra, dijkstra_all

BUS_MIN_PER_UNIT = 3.0     # a bus is 3x slower than free-flow units (1 unit = 1 min by car)
DWELL_MIN = 6.0            # terminal time per round trip
MAX_HEADWAY_MIN = 30.0     # riders ignore a route with a longer headway
BUS_CAPACITY = 60          # passengers per trip


@dataclass
class BusRoute:
    hub: int
    demand: int                         # passengers per hour wanting this route
    round_trip_min: float = 0.0
    path_out: List[int] = field(default_factory=list)


class SmartCityOptimizer:
    def __init__(self, city: CityGraph, depot: int | None = None, n_routes: int = 6,
                 fleet: int = 16, seed: int = 0):
        self.g = city
        self.rng = random.Random(seed)
        self.depot = depot if depot is not None else self._central_node()
        self.fleet = fleet
        self.dyn = DynamicSSSP(self.g, self.depot)
        candidates = [v for v in range(self.g.n) if v != self.depot]
        hubs = self.rng.sample(candidates, min(n_routes, len(candidates)))
        self.routes = [BusRoute(h, self.rng.randint(150, 900)) for h in hubs]
        self.refresh_routes()

    # ---------------------------------------------------------------- utils
    def _central_node(self) -> int:
        xs = [c[0] for c in self.g.coords]
        ys = [c[1] for c in self.g.coords]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        return min(range(self.g.n), key=lambda v: math.hypot(self.g.coords[v][0] - cx,
                                                             self.g.coords[v][1] - cy))

    def refresh_routes(self) -> None:
        """Recompute bus round-trip times from the current (repaired) distances."""
        for r in self.routes:
            out = self.dyn.dist[r.hub]
            back = dijkstra(self.g, r.hub, self.depot).cost
            r.round_trip_min = BUS_MIN_PER_UNIT * (out + back) + DWELL_MIN
            r.path_out = self.dyn.route(r.hub)

    # -------------------------------------------------------------- routing
    def route(self, s: int, t: int, algo: str = "astar"):
        return ALGORITHMS[algo](self.g, s, t)

    def traffic_event(self, updates: Sequence[Tuple[int, int, float]]) -> Dict:
        """Apply updates with the DP repair and time it against a full
        Dijkstra from scratch after every update (on a copy of the graph)."""
        shadow = self.g.copy()
        t0 = time.perf_counter()
        stats = self.dyn.apply(updates)
        t_dyn = time.perf_counter() - t0
        t0 = time.perf_counter()
        for a, b, w in updates:
            shadow.set_weight(a, b, w)
            ref, _, _ = dijkstra_all(shadow, self.depot)
        t_full = time.perf_counter() - t0
        same = all(abs(x - y) < 1e-9 or (math.isinf(x) and math.isinf(y))
                   for x, y in zip(self.dyn.dist, ref))
        self.refresh_routes()
        return {"updates": len(updates), "dynamic_s": t_dyn, "full_recompute_s": t_full,
                "speedup": t_full / t_dyn if t_dyn > 0 else math.inf,
                "affected_nodes": sum(s.affected for s in stats), "results_identical": same}

    # ----------------------------------------------------------- allocation
    def benefit_tables(self) -> List[List[float]]:
        """f_r(k) = passengers/hour served by k buses on route r.
        Capacity per hour = k * BUS_CAPACITY * 60 / round_trip; the route is
        only used when its headway round_trip / k <= MAX_HEADWAY_MIN
        (this threshold makes f_r non-concave, the case where greedy fails)."""
        tables = []
        for r in self.routes:
            t = [0.0]
            for k in range(1, self.fleet + 1):
                headway = r.round_trip_min / k
                cap = k * BUS_CAPACITY * 60.0 / r.round_trip_min
                t.append(float(min(r.demand, round(cap))) if headway <= MAX_HEADWAY_MIN else 0.0)
            # keep the table non-decreasing (more buses never hurt)
            for k in range(1, len(t)):
                t[k] = max(t[k], t[k - 1])
            tables.append(t)
        return tables

    def allocate(self) -> Dict[str, allocation.AllocationResult]:
        T = self.benefit_tables()
        return {"greedy": allocation.greedy(T, self.fleet),
                "dp": allocation.dynamic_programming(T, self.fleet),
                "bnb": allocation.branch_and_bound(T, self.fleet)}

    # ------------------------------------------------------------------ TSP
    def service_tour(self, exact_limit: int = 11) -> Dict:
        stops = [self.depot] + [r.hub for r in self.routes]
        D = tsp.city_instance(self.g, stops)
        S = tsp.symmetric_metric_instance(D)
        out = {"stops": stops}
        nn = tsp.nearest_neighbor(D)
        out["nearest_neighbor"] = (nn.tour, nn.cost)
        ch = tsp.christofides(S)  # planned on the symmetric metric
        out["christofides_on_symmetric"] = (ch.tour, ch.cost)
        out["christofides_tour_real_cost"] = tsp.tour_cost(D, ch.tour)
        if len(stops) <= exact_limit:
            ex = tsp.branch_and_bound(D)
            out["exact_bnb"] = (ex.tour, ex.cost)
        return out

    # -------------------------------------------------------------- scenario
    def run_scenario(self, n_updates: int = 40, seed: int = 1) -> Dict:
        report: Dict = {"city": {"nodes": self.g.n, "edges": self.g.m, "depot": self.depot}}
        rng = random.Random(seed)
        s, t = rng.randrange(self.g.n), rng.randrange(self.g.n)
        report["commute"] = {name: {"cost": r.cost, "hops": len(r.path) - 1, "expanded": r.expanded}
                             for name, r in ((k, f(self.g, s, t)) for k, f in ALGORITHMS.items())}
        report["before"] = self._snapshot()
        # traffic jam: congest edges on the bus routes plus random roads
        jam = []
        for r in self.routes:
            for a, b in zip(r.path_out, r.path_out[1:]):
                if rng.random() < 0.5:
                    jam.append((a, b, self.g.base[(a, b)] * rng.uniform(2.5, 5.0)))
        jam += random_traffic_updates(self.g, n_updates, seed=seed)
        report["traffic"] = self.traffic_event(jam)
        report["after"] = self._snapshot()
        return report

    def _snapshot(self) -> Dict:
        alloc = self.allocate()
        tour = self.service_tour()
        return {
            "round_trips_min": [round(r.round_trip_min, 1) for r in self.routes],
            "allocation": {k: {"alloc": v.alloc, "pax_per_hour": v.value} for k, v in alloc.items()},
            "tour": {k: (v if not isinstance(v, tuple) else {"tour": v[0], "cost": round(v[1], 2)})
                     for k, v in tour.items()},
        }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Run the integrated optimizer scenario")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--routes", type=int, default=6)
    ap.add_argument("--fleet", type=int, default=16)
    a = ap.parse_args(argv)
    opt = SmartCityOptimizer(generate_city(a.n, a.seed), n_routes=a.routes, fleet=a.fleet, seed=a.seed)
    print(json.dumps(opt.run_scenario(seed=a.seed), indent=2, default=str))


if __name__ == "__main__":
    main()
