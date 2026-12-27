"""Benchmarks: runtime, peak memory and solution quality across input sizes.

Every configuration is repeated REPEATS times with different seeds.  Raw
measurements go to results/*.csv, aggregated plots to results/figures/*.png,
and a theoretical-vs-measured exponent table to results/complexity_fit.csv.

Run:      python benchmarks/run_benchmarks.py           (full, a few minutes)
          python benchmarks/run_benchmarks.py --quick   (small sizes, smoke test)
"""
from __future__ import annotations

import argparse
import gc
import math
import platform
import random
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from scto import allocation as AL  # noqa: E402
from scto import tsp as T  # noqa: E402
from scto.dynamic import DynamicSSSP  # noqa: E402
from scto.graph import generate_city, random_traffic_updates  # noqa: E402
from scto.pathfinding import ALGORITHMS, dijkstra_all  # noqa: E402

RES = ROOT / "results"
FIG = RES / "figures"


def timed(fn, *a):
    gc.collect()
    t0 = time.perf_counter()
    out = fn(*a)
    return out, time.perf_counter() - t0


def peak_kib(fn, *a):
    gc.collect()
    tracemalloc.start()
    fn(*a)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak / 1024


# ------------------------------------------------------------- pathfinding
def bench_pathfinding(sizes, repeats, queries):
    rows = []
    for n in sizes:
        for rep in range(repeats):
            g = generate_city(n, seed=1000 + rep)
            rng = random.Random(rep)
            pairs = [(rng.randrange(g.n), rng.randrange(g.n)) for _ in range(queries)]
            _, t_all = timed(dijkstra_all, g, pairs[0][0])
            rows.append(dict(n=n, m=g.m, rep=rep, algo="dijkstra_sssp", time_s=t_all,
                             expanded=g.n, cost_ratio=1.0, hops=np.nan))
            for s, t in pairs:
                opt = None
                for name, fn in ALGORITHMS.items():
                    r, dt = timed(fn, g, s, t)
                    if name == "dijkstra":
                        opt = r.cost
                    rows.append(dict(n=n, m=g.m, rep=rep, algo=name, time_s=dt, expanded=r.expanded,
                                     cost_ratio=(r.cost / opt) if opt else 1.0, hops=len(r.path) - 1))
        print(f"  pathfinding n={n} done", flush=True)
    df = pd.DataFrame(rows)
    mem = []
    for n in sizes:
        g = generate_city(n, seed=1000)
        s, t = 0, g.n - 1
        for name, fn in ALGORITHMS.items():
            mem.append(dict(n=n, algo=name, peak_kib=peak_kib(fn, g, s, t)))
        mem.append(dict(n=n, algo="dijkstra_sssp", peak_kib=peak_kib(dijkstra_all, g, 0)))
    return df, pd.DataFrame(mem)


# ---------------------------------------------------------------- dynamic
def bench_dynamic(sizes, repeats, n_updates):
    rows = []
    for n in sizes:
        for rep in range(repeats):
            g = generate_city(n, seed=2000 + rep)
            src = random.Random(rep).randrange(g.n)
            ups = random_traffic_updates(g, n_updates, seed=rep)
            shadow = g.copy()
            dyn = DynamicSSSP(g, src)
            t_dyn = 0.0
            affected = 0
            for a, b, w in ups:
                st, dt = timed(dyn.update, a, b, w)
                t_dyn += dt
                affected += st.affected
            t_full = 0.0
            for a, b, w in ups:
                shadow.set_weight(a, b, w)
                ref, dt = timed(dijkstra_all, shadow, src)
                t_full += dt
            ok = all(abs(x - y) < 1e-9 for x, y in zip(dyn.dist, ref[0]))
            rows.append(dict(n=n, m=g.m, rep=rep, updates=n_updates,
                             dyn_per_update_s=t_dyn / n_updates, full_per_update_s=t_full / n_updates,
                             avg_affected=affected / n_updates, identical=ok))
        print(f"  dynamic n={n} done", flush=True)
    df = pd.DataFrame(rows)
    mem = []
    for n in sizes:
        g = generate_city(n, seed=2000)
        ups = random_traffic_updates(g, n_updates, seed=0)
        dyn = DynamicSSSP(g, 0)
        mem.append(dict(n=n, method="dp_repair_per_update", peak_kib=peak_kib(dyn.apply, ups[:20]) / 20))
        mem.append(dict(n=n, method="full_dijkstra", peak_kib=peak_kib(dijkstra_all, g, 0)))
    return df, pd.DataFrame(mem)


# ------------------------------------------------------------- allocation
def bench_allocation(budgets, routes, repeats, bnb_max_budget):
    rows = []
    for B in budgets:
        for rep in range(repeats):
            tables = AL.random_instance(routes, B, seed=3000 + rep)
            res = {}
            for name, fn in (("greedy", AL.greedy), ("dp", AL.dynamic_programming),
                             ("bnb", AL.branch_and_bound)):
                if name == "bnb" and B > bnb_max_budget:
                    continue
                r, dt = timed(fn, tables, B)
                res[name] = r
                rows.append(dict(B=B, R=routes, rep=rep, method=name, time_s=dt, value=r.value,
                                 work=r.nodes))
            opt = res["dp"].value
            for row in rows[-len(res):]:
                row["quality"] = row["value"] / opt if opt else 1.0
        print(f"  allocation B={B} done", flush=True)
    return pd.DataFrame(rows)


# -------------------------------------------------------------------- TSP
def bench_tsp_exact(sizes, repeats, bf_max):
    rows = []
    for n in sizes:
        for rep in range(repeats):
            g = generate_city(144, seed=4000 + rep)
            stops = random.Random(rep).sample(range(g.n), n)
            for kind, D in (("euclidean", T.euclidean_instance(n, seed=rep)),
                            ("city_asymmetric", T.city_instance(g, stops))):
                algos = [("bnb", T.branch_and_bound), ("held_karp", T.held_karp)]
                if n <= bf_max:
                    algos.append(("brute_force", T.brute_force))
                costs = {}
                for name, fn in algos:
                    r, dt = timed(fn, D)
                    costs[name] = r.cost
                    rows.append(dict(n=n, rep=rep, instance=kind, method=name, time_s=dt, cost=r.cost,
                                     nodes=r.nodes))
                opt = costs["held_karp"]
                for name, fn in (("nearest_neighbor", T.nearest_neighbor), ("christofides", T.christofides)):
                    if name == "christofides" and kind == "city_asymmetric":
                        D2 = T.symmetric_metric_instance(D)
                        r, dt = timed(fn, D2)
                        real = T.tour_cost(D, r.tour)   # Christofides tour evaluated on true roads
                    else:
                        r, dt = timed(fn, D)
                        real = r.cost
                    rows.append(dict(n=n, rep=rep, instance=kind, method=name, time_s=dt, cost=real,
                                     nodes=0, ratio_to_opt=real / opt))
                for row in rows:
                    if row["n"] == n and row["rep"] == rep and row["instance"] == kind:
                        row.setdefault("ratio_to_opt", row["cost"] / opt)
        print(f"  tsp exact n={n} done", flush=True)
    return pd.DataFrame(rows)


def bench_tsp_approx(sizes, repeats):
    rows = []
    for n in sizes:
        for rep in range(repeats):
            D = T.euclidean_instance(n, seed=5000 + rep)
            lb = T.mst_lower_bound(D)
            for name, fn in (("nearest_neighbor", T.nearest_neighbor), ("christofides", T.christofides)):
                r, dt = timed(fn, D)
                rows.append(dict(n=n, rep=rep, method=name, time_s=dt, cost=r.cost, ratio_to_mst=r.cost / lb))
        print(f"  tsp approx n={n} done", flush=True)
    df = pd.DataFrame(rows)
    mem = []
    for n in sizes:
        D = T.euclidean_instance(n, seed=5000)
        for name, fn in (("nearest_neighbor", T.nearest_neighbor), ("christofides", T.christofides)):
            mem.append(dict(n=n, method=name, peak_kib=peak_kib(fn, D)))
    for n in (8, 10, 12):
        D = T.euclidean_instance(n, seed=5000)
        mem.append(dict(n=n, method="held_karp", peak_kib=peak_kib(T.held_karp, D)))
        mem.append(dict(n=n, method="bnb", peak_kib=peak_kib(T.branch_and_bound, D)))
    return df, pd.DataFrame(mem)


# ---------------------------------------------------------- complexity fit
def slope(x, y):
    lx, ly = np.log(np.asarray(x, float)), np.log(np.asarray(y, float))
    k, _ = np.polyfit(lx, ly, 1)
    return k


def complexity_fit(pf, dyn, al, tx, ta):
    out = []

    def add(name, theory, theory_exp, measured, note=""):
        out.append(dict(algorithm=name, theory=theory, predicted_exponent=theory_exp,
                        measured_exponent=round(measured, 3), note=note))

    g = pf.groupby(["algo", "n"]).agg(time_s=("time_s", "median"), m=("m", "mean")).reset_index()
    for algo, th in (("dijkstra_sssp", "O((V+E) log V)"), ("bfs", "O(V+E)"), ("dfs", "O(V+E)"),
                     ("dijkstra", "O((V+E) log V)"), ("astar", "O((V+E) log V) worst")):
        s = g[g.algo == algo]
        ns = s.n.values
        pred = slope(ns, (s.m.values + ns) * (np.log2(ns) if "log" in th else 1))
        add(algo, th + "  vs n", round(pred, 3), slope(ns, s.time_s.values),
            "point-to-point query, early exit" if algo in ("dijkstra", "astar", "bfs", "dfs") else "full SSSP")
    d = dyn.groupby("n").median(numeric_only=True).reset_index()
    add("full Dijkstra per update", "O((V+E) log V) vs n",
        round(slope(d.n, (d.m + d.n) * np.log2(d.n)), 3), slope(d.n, d.full_per_update_s))
    add("DP repair per update", "O(|delta| log |delta|) vs n", float("nan"), slope(d.n, d.dyn_per_update_s),
        "depends on affected region, not on n")
    a = al.groupby(["method", "B"]).median(numeric_only=True).reset_index()
    for m_, th, e in (("dp", "O(R B^2) vs B", 2.0), ("greedy", "O(B R C) vs B (C ~ threshold)", 1.0)):
        s = a[a.method == m_]
        add(f"allocation {m_}", th, e, slope(s.B, s.time_s))
    hk = tx[(tx.method == "held_karp") & (tx.instance == "euclidean")].groupby("n").time_s.median()
    ns = hk.index.values
    pred_ratio = np.exp(np.polyfit(ns, np.log(ns ** 2 * 2.0 ** ns), 1)[0])
    meas_ratio = np.exp(np.polyfit(ns, np.log(hk.values), 1)[0])
    add("Held-Karp", "O(n^2 2^n): growth factor per +1 city", round(pred_ratio, 3), meas_ratio,
        "exponent column = multiplicative growth per extra city")
    bb = tx[(tx.method == "bnb") & (tx.instance == "euclidean")].groupby("n").time_s.median()
    add("TSP branch&bound", "O(n!) worst: growth per +1 city", float("nan"),
        np.exp(np.polyfit(bb.index.values, np.log(bb.values), 1)[0]), "pruning keeps it far below n!")
    for m_, th, e in (("nearest_neighbor", "O(n^2)", 2.0), ("christofides", "O(n^3)", 3.0)):
        s = ta[ta.method == m_].groupby("n").time_s.median()
        add(f"TSP {m_}", th, e, slope(s.index.values, s.values),
            "matching via networkx blossom" if m_ == "christofides" else "")
    return pd.DataFrame(out)


# ------------------------------------------------------------------ plots
def plots(pf, pfm, dyn, al, tx, ta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    C = {"dijkstra": "#257de0", "astar": "#f47230", "bfs": "#00b894", "dfs": "#f2a600",
         "dijkstra_sssp": "#6a4ce2", "greedy": "#f47230", "dp": "#257de0", "bnb": "#00b894",
         "nearest_neighbor": "#f47230", "christofides": "#257de0", "held_karp": "#6a4ce2",
         "brute_force": "#ec4647", "dyn": "#257de0", "full": "#f47230"}
    MK = {"dijkstra": "o", "astar": "s", "bfs": "^", "dfs": "D", "dijkstra_sssp": "v", "greedy": "s",
          "dp": "o", "bnb": "^", "nearest_neighbor": "s", "christofides": "o", "held_karp": "v",
          "brute_force": "D"}
    LABEL = {"dijkstra": "Dijkstra (s→t)", "astar": "A* (s→t)", "bfs": "BFS", "dfs": "DFS",
             "dijkstra_sssp": "Dijkstra (all nodes)", "greedy": "Greedy", "dp": "Dynamic programming",
             "bnb": "Branch & bound", "nearest_neighbor": "Nearest neighbour",
             "christofides": "Christofides", "held_karp": "Held–Karp DP", "brute_force": "Brute force"}
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#999999", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666", "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6",
                         "grid.linewidth": 0.8, "legend.frameon": False, "figure.dpi": 150,
                         "lines.linewidth": 2, "lines.markersize": 6})

    def line(ax, df, x, y, key, keys):
        for k in keys:
            s = df[df[key] == k].groupby(x)[y]
            med = s.median()
            lo, hi = s.quantile(0.25), s.quantile(0.75)
            ax.plot(med.index, med.values, marker=MK.get(k, "o"), color=C[k], label=LABEL.get(k, k),
                    markeredgecolor="white", markeredgewidth=1.2)
            ax.fill_between(med.index, lo.values, hi.values, color=C[k], alpha=0.15, linewidth=0)

    def save(fig, name, note):
        fig.text(0.01, 0.005, note, fontsize=7, color="#666666")
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(FIG / name)
        plt.close(fig)

    reps = pf.rep.nunique()
    # 1 pathfinding runtime
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    line(ax, pf, "n", "time_s", "algo", ["dijkstra_sssp", "dijkstra", "astar", "bfs", "dfs"])
    ax.set(xscale="log", yscale="log", xlabel="intersections V (log)", ylabel="time per query, s (log)",
           title="Pathfinding runtime vs city size")
    ax.legend(fontsize=8)
    save(fig, "pathfinding_runtime.png", f"median, band = IQR; {reps} cities per size x queries per city")
    # 2 nodes expanded
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    line(ax, pf, "n", "expanded", "algo", ["dijkstra", "astar", "bfs", "dfs"])
    ax.set(xscale="log", yscale="log", xlabel="intersections V (log)", ylabel="nodes expanded (log)",
           title="Search effort: A* expands fewer nodes than Dijkstra")
    ax.legend(fontsize=8)
    save(fig, "pathfinding_expanded.png", "median over all queries, band = IQR")
    # 3 cost ratio
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    line(ax, pf, "n", "cost_ratio", "algo", ["astar", "bfs", "dfs"])
    ax.set(xscale="log", yscale="log", xlabel="intersections V (log)",
           ylabel="path cost / optimal (log)", title="BFS/DFS are not weighted shortest paths")
    ax.axhline(1, color="#191919", lw=0.8)
    ax.legend(fontsize=8)
    save(fig, "pathfinding_quality.png", "ratio 1.0 = optimal (Dijkstra); A* coincides with 1.0")
    # 4 memory
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    line(ax, pfm.assign(rep=0), "n", "peak_kib", "algo", ["dijkstra_sssp", "dijkstra", "astar", "bfs", "dfs"])
    ax.set(xscale="log", yscale="log", xlabel="intersections V (log)", ylabel="peak extra memory, KiB (log)",
           title="Pathfinding peak memory (tracemalloc)")
    ax.legend(fontsize=8)
    save(fig, "pathfinding_memory.png", "one traced run per algorithm and size, query 0 → V-1")
    # 5 dynamic
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    d = dyn.melt(id_vars=["n", "rep"], value_vars=["dyn_per_update_s", "full_per_update_s"],
                 var_name="method", value_name="t")
    d["method"] = d.method.map({"dyn_per_update_s": "dyn", "full_per_update_s": "full"})
    LABEL.update(dyn="DP repair of shortest-path tree", full="Dijkstra from scratch")
    MK.update(dyn="o", full="s")
    line(ax, d, "n", "t", "method", ["full", "dyn"])
    ax.set(xscale="log", yscale="log", xlabel="intersections V (log)", ylabel="time per traffic update, s (log)",
           title="Dynamic re-routing after one weight change")
    ax.legend(fontsize=8)
    save(fig, "dynamic_runtime.png", f"median over {dyn.rep.nunique()} cities, band = IQR")
    # 6 allocation runtime + quality
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.9))
    line(a1, al, "B", "time_s", "method", ["bnb", "dp", "greedy"])
    a1.set(xscale="log", yscale="log", xlabel="buses B (log)", ylabel="time, s (log)",
           title="Allocation runtime")
    a1.legend(fontsize=8)
    q = al[al.method == "greedy"].groupby("B").quality
    a2.plot(q.mean().index, q.mean().values, marker="s", color=C["greedy"], label="Greedy (mean)",
            markeredgecolor="white")
    a2.plot(q.min().index, q.min().values, marker="v", color="#666666", lw=1.2, label="Greedy (worst)",
            markeredgecolor="white")
    a2.axhline(1, color="#191919", lw=0.8)
    a2.set(xscale="log", xlabel="buses B (log)", ylabel="value / optimal (DP)",
           title="Greedy solution quality")
    a2.legend(fontsize=8)
    save(fig, "allocation.png", f"R = {al.R.iloc[0]} routes, {al.rep.nunique()} random instances per B")
    # 7 TSP exact runtime
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    line(ax, tx[tx.instance == "euclidean"], "n", "time_s", "method",
         ["brute_force", "held_karp", "bnb", "christofides", "nearest_neighbor"])
    ax.set(yscale="log", xlabel="stops n", ylabel="time, s (log)", title="TSP: exact vs approximate runtime")
    ax.legend(fontsize=8)
    save(fig, "tsp_exact_runtime.png", "Euclidean instances, median, band = IQR")
    # 8 TSP quality small
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.9), sharey=True)
    for ax, kind, title in ((a1, "euclidean", "Euclidean (symmetric)"),
                            (a2, "city_asymmetric", "City roads (asymmetric)")):
        s = tx[(tx.instance == kind) & tx.method.isin(["nearest_neighbor", "christofides"])]
        line(ax, s, "n", "ratio_to_opt", "method", ["nearest_neighbor", "christofides"])
        ax.axhline(1, color="#191919", lw=0.8)
        ax.axhline(1.5, color="#999999", lw=0.8, ls="--")
        ax.text(s.n.min(), 1.5, " 1.5 bound (symmetric metric only)", fontsize=7, color="#666666", va="bottom")
        ax.set(xlabel="stops n", title=title)
    a1.set_ylabel("tour cost / optimal")
    a1.legend(fontsize=8)
    save(fig, "tsp_quality_small.png", "optimal = Held-Karp; city Christofides planned on symmetrised metric, "
         "costed on real one-way roads")
    # 9 TSP approx large
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.9))
    line(a1, ta, "n", "time_s", "method", ["christofides", "nearest_neighbor"])
    a1.set(xscale="log", yscale="log", xlabel="stops n (log)", ylabel="time, s (log)",
           title="Approximation runtime")
    a1.legend(fontsize=8)
    line(a2, ta, "n", "ratio_to_mst", "method", ["christofides", "nearest_neighbor"])
    a2.set(xscale="log", xlabel="stops n (log)", ylabel="tour cost / MST weight",
           title="Quality vs MST lower bound")
    save(fig, "tsp_approx_large.png", "Euclidean instances; OPT >= MST, so ratio is an upper bound on cost/OPT")


def reroute_figure():
    """Before/after map for the report and slides (same logic as the demo)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection

    g = generate_city(400, 7)
    rng = random.Random(3)
    s, t = 21, 378
    dyn = DynamicSSSP(g, s)
    before = dyn.route(t)
    c_before = dyn.dist[t]
    jam = [(a, b, g.base[(a, b)] * 6.0) for a, b in zip(before, before[1:]) if rng.random() < 0.6]
    stats = dyn.apply(jam)
    after = dyn.route(t)
    ref, _, _ = dijkstra_all(g, s)
    assert abs(ref[t] - dyn.dist[t]) < 1e-9
    fig, axes = plt.subplots(1, 2, figsize=(10, 5.8))
    for ax, path, title, jammed in ((axes[0], before, f"Before: best route {c_before:.1f} min", False),
                                    (axes[1], after, f"After jam on {len(jam)} roads: re-routed, "
                                     f"{dyn.dist[t]:.1f} min", True)):
        segs, cols, lw = [], [], []
        for u, v, w in g.edges():
            segs.append([g.coords[u], g.coords[v]])
            hot = jammed and w / g.base[(u, v)] > 3
            cols.append("#b8461a" if hot else "#d9d9d9")
            lw.append(5.0 if hot else 0.6)
        ax.add_collection(LineCollection(segs, colors=cols, linewidths=lw))
        if jammed:
            xs, ys = zip(*(g.coords[p] for p in before))
            ax.plot(xs, ys, color="#191919", ls=(0, (2, 2)), lw=1.0)
        xs, ys = zip(*(g.coords[p] for p in path))
        ax.plot(xs, ys, color="#257de0", lw=3, solid_capstyle="round")
        ax.scatter(*g.coords[s], s=80, color="#00b894", edgecolor="white", zorder=4)
        ax.scatter(*g.coords[t], s=80, color="#191919", edgecolor="white", zorder=4)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(title, fontsize=11, pad=8)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], color="#257de0", lw=3, label="best route"),
               Line2D([], [], color="#191919", ls=(0, (2, 2)), lw=1.0, label="route before the jam"),
               Line2D([], [], color="#b8461a", lw=5, label="jammed road (6x base cost)"),
               Line2D([], [], marker="o", ls="", color="#00b894", markersize=8, label="from"),
               Line2D([], [], marker="o", ls="", color="#191919", markersize=8, label="to")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.045), ncol=5, fontsize=9,
               frameon=False)
    fig.text(0.01, 0.01, f"Seed 7, V = 400. The DP repair re-evaluated {sum(x.affected for x in stats)} "
             "node-distances in total; result checked against Dijkstra from scratch.",
             fontsize=7, color="#666666")
    fig.tight_layout(rect=(0, 0.1, 1, 0.97))
    fig.savefig(FIG / "reroute_demo.png", dpi=150)
    plt.close(fig)
    return dict(before=c_before, after=dyn.dist[t], jammed=len(jam))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small sizes, 2 repeats (smoke test)")
    a = ap.parse_args()
    RES.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    if a.quick:
        cfg = dict(ps=[100, 400, 1600], rep=2, q=4, ds=[400, 1600], du=20, ab=[8, 16, 32], bnbmax=16,
                   te=[5, 6, 7, 8], bf=7, ta=[20, 40, 80])
    else:
        cfg = dict(ps=[100, 400, 1600, 6400, 25600], rep=5, q=10, ds=[400, 1600, 6400, 25600], du=50,
                   ab=[5, 10, 20, 40, 80, 160], bnbmax=40, te=[5, 6, 7, 8, 9, 10, 11, 12], bf=9,
                   ta=[25, 50, 100, 200, 400])
    t0 = time.time()
    print("pathfinding ...", flush=True)
    pf, pfm = bench_pathfinding(cfg["ps"], cfg["rep"], cfg["q"])
    print("dynamic ...", flush=True)
    dyn, dynm = bench_dynamic(cfg["ds"], cfg["rep"], cfg["du"])
    print("allocation ...", flush=True)
    al = bench_allocation(cfg["ab"], 10, cfg["rep"], cfg["bnbmax"])
    print("tsp ...", flush=True)
    tx = bench_tsp_exact(cfg["te"], cfg["rep"], cfg["bf"])
    ta, tm = bench_tsp_approx(cfg["ta"], cfg["rep"])
    fit = complexity_fit(pf, dyn, al, tx, ta)
    for name, df in (("pathfinding", pf), ("pathfinding_memory", pfm), ("dynamic", dyn),
                     ("dynamic_memory", dynm), ("allocation", al), ("tsp_exact", tx),
                     ("tsp_approx", ta), ("tsp_memory", tm), ("complexity_fit", fit)):
        df.to_csv(RES / f"{name}.csv", index=False)
    plots(pf, pfm, dyn, al, tx, ta)
    demo = reroute_figure()
    (RES / "environment.txt").write_text(
        f"python {sys.version.split()[0]} | {platform.platform()} | {platform.processor()}\n"
        f"mode={'quick' if a.quick else 'full'} repeats={cfg['rep']} total_wall_s={time.time() - t0:.1f}\n"
        f"reroute_demo before={demo['before']:.3f} after={demo['after']:.3f} jammed={demo['jammed']}\n",
        encoding="utf-8")
    print(fit.to_string(index=False))
    print(f"done in {time.time() - t0:.1f}s -> {RES}")


if __name__ == "__main__":
    main()
