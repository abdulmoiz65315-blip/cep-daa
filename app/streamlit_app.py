"""Streamlit demo: city map + live re-routing when traffic changes.

Run:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import matplotlib.pyplot as plt
import streamlit as st
from matplotlib.collections import LineCollection

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scto.dynamic import DynamicSSSP  # noqa: E402
from scto.graph import generate_city, random_traffic_updates  # noqa: E402
from scto.optimizer import SmartCityOptimizer  # noqa: E402
from scto.pathfinding import ALGORITHMS, dijkstra_all  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"
JAM_SEQ = ["#d9d9d9", "#f8b48f", "#f47230", "#b8461a"]   # one-hue (orange) light->dark

st.set_page_config(page_title="Smart City Transport Optimizer", layout="wide")


# ------------------------------------------------------------------ state
def build(n: int, seed: int) -> None:
    g = generate_city(n, seed)
    opt = SmartCityOptimizer(g, n_routes=6, fleet=16, seed=seed)
    rng = random.Random(seed)
    s, t = rng.randrange(g.n), rng.randrange(g.n)
    st.session_state.update(
        key=(n, seed), opt=opt, src=s, dst=t, tree=DynamicSSSP(g, s),
        prev_route=None, log=[], event=None,
    )


def apply_updates(updates) -> dict:
    """Apply traffic updates once to the graph, then repair *both* trees
    (commuter tree from src and the optimizer's depot tree) with the DP
    repair, and time a fresh Dijkstra after every update for comparison."""
    opt, tree = st.session_state.opt, st.session_state.tree
    g = opt.g
    shadow = g.copy()
    t0 = time.perf_counter()
    for a, b, w in updates:
        old = g.set_weight(a, b, w)
        tree.repair(a, b, old, w)
        opt.dyn.repair(a, b, old, w)
    t_dyn = time.perf_counter() - t0
    t0 = time.perf_counter()
    for a, b, w in updates:
        shadow.set_weight(a, b, w)
        ref, _, _ = dijkstra_all(shadow, tree.s)
    t_full = time.perf_counter() - t0
    opt.refresh_routes()
    ok = all(abs(x - y) < 1e-9 for x, y in zip(tree.dist, ref))
    return {"n": len(updates), "dyn_ms": t_dyn * 1e3, "full_ms": t_full * 1e3, "ok": ok}


# ---------------------------------------------------------------- sidebar
st.sidebar.header("City")
n = st.sidebar.select_slider("Intersections", [64, 144, 256, 400, 625, 900], value=256)
seed = st.sidebar.number_input("Seed", 0, 10_000, 7)
if st.session_state.get("key") != (n, seed):
    build(n, seed)
S = st.session_state
g = S.opt.g

st.sidebar.header("Trip")
src = st.sidebar.number_input("From intersection", 0, g.n - 1, S.src)
dst = st.sidebar.number_input("To intersection", 0, g.n - 1, S.dst)
if src != S.src:
    S.src, S.tree, S.prev_route = src, DynamicSSSP(g, src), None
S.dst = dst
algo = st.sidebar.radio("Compare algorithm", list(ALGORITHMS), index=1,
                        help="BFS/DFS ignore weights: they are NOT weighted shortest paths.")

st.sidebar.header("Traffic")
c1, c2 = st.sidebar.columns(2)
if c1.button("Jam my route", use_container_width=True):
    S.prev_route = S.tree.route(dst)
    rng = random.Random(len(S.log) + 1)
    path = S.prev_route
    ups = [(a, b, g.base[(a, b)] * rng.uniform(4, 8)) for a, b in zip(path, path[1:])
           if rng.random() < 0.6] or [(path[0], path[1], g.base[(path[0], path[1])] * 6)]
    S.event = apply_updates(ups)
    S.log.append(f"Jam on {len(ups)} road(s) of the current route")
if c2.button("Random traffic", use_container_width=True):
    S.prev_route = S.tree.route(dst)
    S.event = apply_updates(random_traffic_updates(g, 50, seed=len(S.log) + 100))
    S.log.append("50 random traffic changes")
if st.sidebar.button("Clear all traffic", use_container_width=True):
    S.prev_route = S.tree.route(dst)
    ups = [(u, v, g.base[(u, v)]) for u, v, w in g.edges() if w != g.base[(u, v)]]
    S.event = apply_updates(ups)
    S.log.append(f"Cleared {len(ups)} road(s)")

# ---------------------------------------------------------------- main
st.title("Smart City Transportation Optimizer")
st.caption("Weighted directed city graph · A*/Dijkstra routing · DP repair of the shortest-path "
           "tree on traffic changes · bus allocation · TSP service tour")

route = S.tree.route(dst)
cost = S.tree.dist[dst]
res = ALGORITHMS[algo](g, src, dst)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Current best route (min)", f"{cost:.2f}",
          None if S.prev_route is None else f"{cost - g.path_cost(S.prev_route):+.2f} vs old path, new weights")
m2.metric("Roads on route", len(route) - 1)
m3.metric(f"{algo.upper()} cost / nodes expanded", f"{res.cost:.2f}", f"{res.expanded} expanded",
          delta_color="off")
if S.event:
    m4.metric("DP repair vs full Dijkstra", f"{S.event['dyn_ms']:.2f} ms",
              f"full: {S.event['full_ms']:.2f} ms", delta_color="off")

left, right = st.columns([3, 2])
with left:
    fig, ax = plt.subplots(figsize=(8, 8))
    segs, cols, widths = [], [], []
    for u, v, w in g.edges():
        r = w / g.base[(u, v)]
        segs.append([g.coords[u], g.coords[v]])
        level = 0 if r < 1.5 else 1 if r < 3 else 2 if r < 5 else 3
        cols.append(JAM_SEQ[level])
        widths.append(0.6 if level == 0 else 1.6)
    ax.add_collection(LineCollection(segs, colors=cols, linewidths=widths, zorder=1))

    def draw(path, color, lw, label, ls="-"):
        if len(path) > 1:
            xs, ys = zip(*(g.coords[p] for p in path))
            ax.plot(xs, ys, color=color, lw=lw, ls=ls, label=label, zorder=3,
                    solid_capstyle="round")

    if S.prev_route and S.prev_route != route:
        draw(S.prev_route, INK2, 2, "Route before traffic change", ls="--")
    if algo in ("bfs", "dfs"):
        draw(res.path, YELLOW, 2, f"{algo.upper()} path (not weighted-optimal)")
    draw(route, BLUE, 3, "Best route now (DP-repaired)")
    sx, sy = g.coords[src]
    tx, ty = g.coords[dst]
    ax.scatter([sx], [sy], s=90, color=AQUA, edgecolor="white", linewidth=2, zorder=4, label="From")
    ax.scatter([tx], [ty], s=90, color=INK, edgecolor="white", linewidth=2, zorder=4, label="To")
    dx, dy = g.coords[S.opt.depot]
    ax.scatter([dx], [dy], s=120, marker="s", color=ORANGE, edgecolor="white", linewidth=2,
               zorder=4, label="Bus depot")
    hubs = [r.hub for r in S.opt.routes]
    ax.scatter([g.coords[h][0] for h in hubs], [g.coords[h][1] for h in hubs], s=60, marker="^",
               color=ORANGE, edgecolor="white", linewidth=1.5, zorder=4, label="Bus hubs")
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=3, frameon=False, fontsize=9,
              labelcolor=INK2)
    ax.set_title("Road colour = congestion (grey free-flow → dark orange ≥5× slower)",
                 fontsize=9, color=INK2, loc="left")
    st.pyplot(fig, clear_figure=True)

with right:
    st.subheader("All four algorithms on this trip")
    rows = []
    for name, fn in ALGORITHMS.items():
        r = fn(g, src, dst)
        rows.append({"algorithm": name, "cost (min)": round(r.cost, 2), "hops": len(r.path) - 1,
                     "nodes expanded": r.expanded,
                     "weighted-optimal?": "yes" if abs(r.cost - cost) < 1e-9 else "no"})
    st.dataframe(rows, hide_index=True, use_container_width=True)
    st.caption("BFS minimises hops and DFS returns any path, so neither guarantees the cheapest "
               "weighted route. Dijkstra and A* (admissible straight-line heuristic) always do.")

    if S.event:
        st.success(f"Last change: {S.log[-1]}. Re-routed with the DP repair in "
                   f"{S.event['dyn_ms']:.2f} ms vs {S.event['full_ms']:.2f} ms for Dijkstra from "
                   f"scratch after each update. Same distances: {S.event['ok']}.")

    st.subheader("Bus allocation (16 buses)")
    alloc = S.opt.allocate()
    st.dataframe([{"route → hub": f"R{i} → {r.hub}", "round trip (min)": round(r.round_trip_min, 1),
                   "demand (pax/h)": r.demand, "greedy": alloc["greedy"].alloc[i],
                   "DP": alloc["dp"].alloc[i], "B&B": alloc["bnb"].alloc[i]}
                  for i, r in enumerate(S.opt.routes)], hide_index=True, use_container_width=True)
    st.write(f"Passengers/hour: greedy **{alloc['greedy'].value:.0f}**, DP **{alloc['dp'].value:.0f}**, "
             f"B&B **{alloc['bnb'].value:.0f}**")

    st.subheader("Service-vehicle tour (depot + hubs)")
    tour = S.opt.service_tour()
    trow = [{"method": "Exact B&B (asymmetric roads)", "cost (min)": round(tour["exact_bnb"][1], 2)},
            {"method": "Nearest neighbour", "cost (min)": round(tour["nearest_neighbor"][1], 2)},
            {"method": "Christofides (planned on symmetric metric)",
             "cost (min)": round(tour["christofides_tour_real_cost"], 2)}]
    st.dataframe(trow, hide_index=True, use_container_width=True)

    if S.log:
        st.caption("Event log: " + " · ".join(S.log[-6:]))
