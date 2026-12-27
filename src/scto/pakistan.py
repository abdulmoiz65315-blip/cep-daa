"""Inter-city routing on Pakistan's highway network (real data).

Data (data/*.csv, built by data/build_pakistan_dataset.py):
  cities: OpenStreetMap Nominatim coordinates
  roads : OSRM (OpenStreetMap) road distance and driving time per highway segment, both directions

The routing itself is done by this project's own algorithms (pathfinding.py, dynamic.py):
the network is a CityGraph whose nodes are cities and whose arcs are highway segments.

Two optimisation criteria:
  * distance: w(u,v) = max(road_km, great_circle_km)   (the max only guards against GPS snapping)
  * time    : w(u,v) = driving hours from OSRM

Admissible, consistent A* heuristics:
  * distance: h(v) = great-circle km to the target.  Any road between two points is at least as long
    as the great circle, and w >= great_circle(u, v) holds for every arc by construction.
  * time    : h(v) = great-circle km / V_MAX, where V_MAX = max over arcs of great_circle(u,v) / hours(u,v)
    ("fastest straight-line speed" seen in the data).  Then h(u) <= hours(u,v) + h(v) for every arc.

CLI:  python -m scto.pakistan Quetta Karachi --by time
"""
from __future__ import annotations

import argparse
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .dynamic import DynamicSSSP
from .graph import CityGraph
from .pathfinding import ALGORITHMS, SearchResult, astar

DATA = Path(__file__).resolve().parents[2] / "data"
EARTH_R_KM = 6371.0088


def great_circle_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(min(1.0, math.sqrt(a)))


@dataclass
class Leg:
    src: str
    dst: str
    highway: str
    km: float
    hours: float


@dataclass
class Route:
    cities: List[str]
    legs: List[Leg]
    km: float
    hours: float
    expanded: int
    algorithm: str
    metric: str

    @property
    def found(self) -> bool:
        return bool(self.cities)

    @property
    def highways(self) -> List[str]:
        out: List[str] = []
        for leg in self.legs:
            if not out or out[-1] != leg.highway:
                out.append(leg.highway)
        return out


class PakistanNetwork:
    METRICS = ("distance", "time")

    def __init__(self, data_dir: Path = DATA):
        self.names: List[str] = []
        self.province: Dict[str, str] = {}
        self.latlon: List[Tuple[float, float]] = []
        with open(data_dir / "pakistan_cities.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                self.names.append(r["name"])
                self.province[r["name"]] = r["province"]
                self.latlon.append((float(r["lat"]), float(r["lon"])))
        self.index = {n: i for i, n in enumerate(self.names)}
        self.km: Dict[Tuple[int, int], float] = {}
        self.hours: Dict[Tuple[int, int], float] = {}
        self.highway: Dict[Tuple[int, int], str] = {}
        with open(data_dir / "pakistan_roads.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                u, v = self.index[r["src"]], self.index[r["dst"]]
                gc = self.gc(u, v)
                self.km[(u, v)] = max(float(r["distance_km"]), gc)
                self.hours[(u, v)] = float(r["duration_h"])
                self.highway[(u, v)] = r["highway"]
        self.v_max = max(self.gc(u, v) / h for (u, v), h in self.hours.items())
        self.validation: Dict[Tuple[str, str], Tuple[float, float]] = {}
        vf = data_dir / "osrm_validation.csv"
        if vf.exists():
            with open(vf, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    self.validation[(r["src"], r["dst"])] = (float(r["osrm_distance_km"]),
                                                             float(r["osrm_duration_h"]))
        # real road shapes for drawing (optional file; straight lines are used if it is missing)
        self.shapes: Dict[str, List[List[float]]] = {}
        gf = data_dir / "pakistan_road_geometry.json"
        if gf.exists():
            import json

            self.shapes = json.loads(gf.read_text(encoding="utf-8"))
        self.closed: set = set()
        self.graphs = {m: self._build(m) for m in self.METRICS}

    # ----------------------------------------------------------- helpers
    def gc(self, u: int, v: int) -> float:
        (a, b), (c, d) = self.latlon[u], self.latlon[v]
        return great_circle_km(a, b, c, d)

    def _weight(self, metric: str, u: int, v: int) -> float:
        return self.km[(u, v)] if metric == "distance" else self.hours[(u, v)]

    def _build(self, metric: str) -> CityGraph:
        # coords are (lon, lat) for plotting; the A* heuristic below uses great-circle distance
        g = CityGraph([(lon, lat) for lat, lon in self.latlon])
        for (u, v) in self.km:
            g.add_edge(u, v, self._weight(metric, u, v))
        return g

    def heuristic(self, metric: str, target: int):
        if metric == "distance":
            return lambda v: self.gc(v, target)
        vmax = self.v_max
        return lambda v: self.gc(v, target) / vmax

    def shape(self, a: str, b: str) -> List[List[float]]:
        """[lon, lat] points of the real road from a to b (straight line if no shape is stored)."""
        key = "|".join(sorted((a, b)))
        pts = self.shapes.get(key)
        if not pts:
            (la1, lo1), (la2, lo2) = self.latlon[self.index[a]], self.latlon[self.index[b]]
            return [[lo1, la1], [lo2, la2]]
        return pts if key.split("|")[0] == a else pts[::-1]

    def route_shape(self, cities: List[str]) -> List[List[float]]:
        out: List[List[float]] = []
        for a, b in zip(cities, cities[1:]):
            pts = self.shape(a, b)
            out.extend(pts if not out else pts[1:])
        return out

    def segments(self) -> List[Tuple[str, str, str]]:
        """Undirected list of highway segments (a < b by name order of appearance)."""
        seen, out = set(), []
        for (u, v), hw in self.highway.items():
            key = (min(u, v), max(u, v))
            if key not in seen:
                seen.add(key)
                out.append((self.names[key[0]], self.names[key[1]], hw))
        return out

    # ------------------------------------------------------------ routing
    def route(self, src: str, dst: str, metric: str = "distance", algorithm: str = "astar") -> Route:
        g = self.graphs[metric]
        s, t = self.index[src], self.index[dst]
        if algorithm == "astar":
            res: SearchResult = astar(g, s, t, self.heuristic(metric, t))
        else:
            res = ALGORITHMS[algorithm](g, s, t)
        return self._route_from_path(res.path, res.expanded, algorithm, metric)

    def _route_from_path(self, path: List[int], expanded: int, algorithm: str, metric: str) -> Route:
        if not path or any(math.isinf(self.graphs[metric].adj[a][b]) for a, b in zip(path, path[1:])):
            return Route([], [], math.inf, math.inf, expanded, algorithm, metric)
        legs = [Leg(self.names[a], self.names[b], self.highway[(a, b)], self.km[(a, b)], self.hours[(a, b)])
                for a, b in zip(path, path[1:])]
        return Route([self.names[p] for p in path], legs, sum(l.km for l in legs), sum(l.hours for l in legs),
                      expanded, algorithm, metric)

    def compare(self, src: str, dst: str, metric: str = "distance") -> Dict[str, Route]:
        return {a: self.route(src, dst, metric, a) for a in ("dijkstra", "astar", "bfs", "dfs")}

    # --------------------------------------------------- road closures
    def tree(self, src: str, metric: str) -> DynamicSSSP:
        return DynamicSSSP(self.graphs[metric], self.index[src])

    def set_closed(self, a: str, b: str, closed: bool, trees: Optional[List[DynamicSSSP]] = None) -> None:
        """Close/reopen a highway segment (both directions) in both metric graphs and repair any
        DynamicSSSP trees built on those graphs with the DP repair."""
        u, v = self.index[a], self.index[b]
        trees = trees or []
        for x, y in ((u, v), (v, u)):
            if (x, y) not in self.km:
                continue
            for metric, g in self.graphs.items():
                new = math.inf if closed else self._weight(metric, x, y)
                old = g.set_weight(x, y, new)
                for tr in trees:
                    if tr.g is g:
                        tr.repair(x, y, old, new)
        key = (min(u, v), max(u, v))
        (self.closed.add if closed else self.closed.discard)(key)

    def tree_route(self, tr: DynamicSSSP, dst: str, metric: str) -> Route:
        t = self.index[dst]
        if math.isinf(tr.dist[t]):
            return Route([], [], math.inf, math.inf, 0, "dp-repair", metric)
        return self._route_from_path(tr.route(t), 0, "dp-repair", metric)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Best route between two Pakistani cities")
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--by", choices=PakistanNetwork.METRICS, default="distance")
    ap.add_argument("--algo", choices=("astar", "dijkstra", "bfs", "dfs"), default="astar")
    a = ap.parse_args(argv)
    net = PakistanNetwork()
    for name in (a.src, a.dst):
        if name not in net.index:
            ap.error(f"unknown city {name!r}. Known: {', '.join(sorted(net.names))}")
    r = net.route(a.src, a.dst, a.by, a.algo)
    print(f"{a.src} -> {a.dst}  (optimised by {a.by}, {a.algo}, {r.expanded} cities expanded)")
    print(f"  {r.km:.0f} km, {r.hours:.1f} h driving")
    for leg in r.legs:
        print(f"  {leg.src:>18} -> {leg.dst:<18} {leg.highway:<22} {leg.km:7.1f} km {leg.hours:5.2f} h")
    if (a.src, a.dst) in net.validation:
        km, h = net.validation[(a.src, a.dst)]
        print(f"  OSRM direct route (reference): {km:.0f} km, {h:.1f} h")


if __name__ == "__main__":
    main()
