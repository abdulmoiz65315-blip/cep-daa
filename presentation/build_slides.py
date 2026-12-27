"""Build presentation/Presentation.pptx from results/ (native charts + demo script in notes).

Run after the benchmarks:  python presentation/build_slides.py
"""
from __future__ import annotations

import copy
from pathlib import Path

import pandas as pd
from lxml import etree
from pptx import Presentation
from pptx.chart.data import XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_AXIS_CROSSES, XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
RES, FIG = ROOT / "results", ROOT / "results" / "figures"

# palette: deep "night city" navy dominant, signal-amber accent (traffic light), road grey
NAVY = RGBColor(0x14, 0x21, 0x3D)
NAVY2 = RGBColor(0x22, 0x35, 0x5E)
AMBER = RGBColor(0xF4, 0x72, 0x30)
TEAL = RGBColor(0x00, 0xB8, 0x94)
BLUE = RGBColor(0x25, 0x7D, 0xE0)
INK = RGBColor(0x19, 0x19, 0x19)
INK2 = RGBColor(0x5A, 0x5A, 0x5A)
TINT = RGBColor(0xEE, 0xF2, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEAD, BODY = "Cambria", "Calibri"

pf = pd.read_csv(RES / "pathfinding.csv")
dyn = pd.read_csv(RES / "dynamic.csv")
al = pd.read_csv(RES / "allocation.csv")
tx = pd.read_csv(RES / "tsp_exact.csv")
ta = pd.read_csv(RES / "tsp_approx.csv")
fit = pd.read_csv(RES / "complexity_fit.csv")
NMAX = int(pf.n.max())
REPS = int(pf.rep.nunique())

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height
COUNT = [0]


# ------------------------------------------------------------------ helpers
def slide(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = NAVY if dark else WHITE
    COUNT[0] += 1
    if COUNT[0] > 1:
        text(s, f"{COUNT[0]}", W - Inches(0.9), H - Inches(0.5), Inches(0.5), Inches(0.3), 10,
             color=(RGBColor(0xB0, 0xBC, 0xD4) if dark else INK2), align=PP_ALIGN.RIGHT)
    return s


def text(s, t, x, y, w, h, size=16, bold=False, color=INK, font=BODY, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False):
    tb = s.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    lines = t if isinstance(t, list) else [t]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.italic = Pt(size), bold, italic
        r.font.color.rgb = color
        r.font.name = font
    return tb


def bullets(s, items, x, y, w, h, size=16, color=INK, gap=8):
    tb = s.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Emu(Inches(0.25))))
        pPr.set("indent", str(-Emu(Inches(0.25))))
        bu = etree.SubElement(pPr, qn("a:buChar"))
        bu.set("char", "•")
        parts = it.split("**")
        for j, part in enumerate(parts):
            if part:
                r = p.add_run()
                r.text = part
                r.font.size, r.font.bold, r.font.name = Pt(size), j % 2 == 1, BODY
                r.font.color.rgb = color
    return tb


def title(s, t, dark=False, sub=None):
    text(s, t, Inches(0.6), Inches(0.45), Inches(12.1), Inches(0.8), 34, True,
         WHITE if dark else NAVY, HEAD)
    if sub:
        text(s, sub, Inches(0.6), Inches(1.2), Inches(12.1), Inches(0.45), 15, False,
             RGBColor(0xB0, 0xBC, 0xD4) if dark else INK2, italic=True)


def card(s, x, y, w, h, fill=TINT):
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    c.adjustments[0] = 0.08
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    return c


def badge(s, x, y, label, fill=AMBER, d=Inches(0.55)):
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, x, y, d, d)
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.name = Pt(15), True, BODY
    r.font.color.rgb = WHITE
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return c


def stat(s, x, y, w, big, small, color=AMBER, dark=False):
    text(s, big, x, y, w, Inches(0.9), 44, True, color, HEAD)
    text(s, small, x, y + Inches(0.9), w, Inches(0.8), 13, False,
         RGBColor(0xD0, 0xD8, 0xE8) if dark else INK2)


def notes(s, t):
    s.notes_slide.notes_text_frame.text = t


def _log_axis(axis):
    scaling = axis._element.find(qn("c:scaling"))
    lb = etree.SubElement(scaling, qn("c:logBase"))
    lb.set("val", "10")
    scaling.remove(lb)
    scaling.insert(0, lb)


def xy_chart(s, series, x, y, w, h, xlab, ylab, logx=True, logy=True, colors=None, ttl=None,
             xr=None, yr=None):
    cd = XyChartData()
    for name, xs, ys in series:
        se = cd.add_series(name)
        for a, b in zip(xs, ys):
            se.add_data_point(float(a), float(b))
    gf = s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER_LINES, x, y, w, h, cd)
    ch = gf.chart
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(12)
    ch.legend.font.color.rgb = INK2
    if ttl:
        ch.has_title = True
        ch.chart_title.text_frame.text = ttl
        tp = ch.chart_title.text_frame.paragraphs[0]
        tp.runs[0].font.size = Pt(14)
        tp.runs[0].font.bold = True
        tp.runs[0].font.color.rgb = INK
    else:
        ch.has_title = False
    colors = colors or [BLUE, AMBER, TEAL, RGBColor(0xF2, 0xA6, 0x00), RGBColor(0x6A, 0x4C, 0xE2)]
    markers = [XL_MARKER_STYLE.CIRCLE, XL_MARKER_STYLE.SQUARE, XL_MARKER_STYLE.TRIANGLE,
               XL_MARKER_STYLE.DIAMOND, XL_MARKER_STYLE.CIRCLE]
    for i, ser in enumerate(ch.series):
        ser.smooth = False
        ser.format.line.color.rgb = colors[i % len(colors)]
        ser.format.line.width = Pt(2.25)
        ser.marker.style = markers[i % len(markers)]
        ser.marker.size = 8
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = colors[i % len(colors)]
        ser.marker.format.line.color.rgb = WHITE
    xa, ya = ch.category_axis, ch.value_axis
    for ax, lab, lg in ((xa, xlab, logx), (ya, ylab, logy)):
        ax.has_major_gridlines = ax is ya
        if ax is ya:
            ax.major_gridlines.format.line.color.rgb = RGBColor(0xE3, 0xE3, 0xE3)
        ax.tick_labels.font.size = Pt(11)
        ax.tick_labels.font.color.rgb = INK2
        ax.format.line.color.rgb = RGBColor(0xB0, 0xB0, 0xB0)
        ax.has_title = True
        ax.axis_title.text_frame.text = lab
        r = ax.axis_title.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.bold = Pt(12), False
        r.font.color.rgb = INK2
        if lg:
            _log_axis(ax)
        rng = xr if ax is xa else yr
        if rng:
            ax.minimum_scale, ax.maximum_scale = rng
        ax.crosses = XL_AXIS_CROSSES.MINIMUM
    return ch


def med(df, key, val, x="n"):
    g = df.groupby([key, x])[val].median().reset_index()
    return {k: (g[g[key] == k][x].values, g[g[key] == k][val].values) for k in g[key].unique()}


# ======================================================== 1 title (dark)
s = slide(dark=True)
text(s, "DESIGN AND ANALYSIS OF ALGORITHMS · COMPLEX ENGINEERING PROJECT", Inches(0.8), Inches(1.3),
     Inches(11.5), Inches(0.4), 13, True, AMBER)
text(s, "Smart City Transportation Optimizer", Inches(0.8), Inches(1.9), Inches(11.5), Inches(1.2), 48,
     True, WHITE, HEAD)
text(s, "A multi-algorithm approach to traffic routing and resource allocation", Inches(0.8),
     Inches(3.05), Inches(11.5), Inches(0.6), 20, False, RGBColor(0xD0, 0xD8, 0xE8), italic=True)
for i, lab in enumerate(("Name", "Roll No.", "University", "Instructor")):
    text(s, f"{lab}:  ______________________", Inches(0.8 + (i % 2) * 5.8), Inches(4.6 + (i // 2) * 0.6),
         Inches(5.5), Inches(0.4), 16, False, WHITE)
notes(s, "Introduce yourself, the course and the problem: congestion and inefficient public transport. "
         "We model the city as a graph and combine several algorithm paradigms into one optimizer.")

# ======================================================== 2 problem
s = slide()
title(s, "The city as a weighted directed graph",
      sub="Nodes are intersections, arcs are one-way or two-way roads, and weights are travel times")
cards = [("1", "Route", "Shortest path s → t with Dijkstra and A*; BFS/DFS shown as baselines"),
         ("2", "React", "Traffic changes weights → repair routes without starting over"),
         ("3", "Allocate", "B buses to R routes, maximise passengers/hour"),
         ("4", "Tour", "Service vehicle visits every bus hub once: TSP (NP-hard)")]
for i, (n_, head, body) in enumerate(cards):
    x = Inches(0.6 + i * 3.1)
    card(s, x, Inches(2.0), Inches(2.85), Inches(2.6))
    badge(s, x + Inches(0.25), Inches(2.25), n_)
    text(s, head, x + Inches(0.95), Inches(2.3), Inches(1.8), Inches(0.5), 20, True, NAVY, HEAD)
    text(s, body, x + Inches(0.25), Inches(3.05), Inches(2.4), Inches(1.5), 14, False, INK)
bullets(s, ["**Constraint that makes A* correct:** w(u,v) ≥ straight-line length (traffic only slows roads)",
            "**One-way streets** → distances are asymmetric (this matters for Christofides)",
            "**Headway threshold:** a bus route is used only if a bus comes every ≤ 30 min (non-concave benefit)",
            f"**Seeded generator:** reproducible cities from 100 to {NMAX:,} intersections, always strongly connected"],
        Inches(0.6), Inches(5.0), Inches(12.1), Inches(2.0), 15)
notes(s, "PLO 2: these are the real-world constraints. Stress that w >= euclid is enforced by the generator "
         "and by every traffic update, so the A* heuristic stays admissible.")

# ======================================================== 3 pipeline
s = slide()
title(s, "One integrated optimizer: each stage feeds the next",
      sub="src/scto/optimizer.py · python -m scto.optimizer --n 400 --seed 7")
steps = [("City", "seeded graph"), ("Route", "A* / Dijkstra"), ("Traffic", "DP tree repair"),
         ("Fleet", "Greedy · DP · B&B"), ("Tour", "B&B · NN · Christofides")]
for i, (a, b) in enumerate(steps):
    x = Inches(0.6 + i * 2.5)
    c = card(s, x, Inches(2.4), Inches(2.1), Inches(1.5), fill=NAVY if i != 2 else AMBER)
    text(s, a, x, Inches(2.6), Inches(2.1), Inches(0.5), 22, True, WHITE, HEAD, PP_ALIGN.CENTER)
    text(s, b, x, Inches(3.2), Inches(2.1), Inches(0.5), 13, False, WHITE, align=PP_ALIGN.CENTER)
    if i < len(steps) - 1:
        ar = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, x + Inches(2.13), Inches(2.95), Inches(0.34),
                                Inches(0.4))
        ar.fill.solid()
        ar.fill.fore_color.rgb = RGBColor(0xB0, 0xB0, 0xB0)
        ar.line.fill.background()
bullets(s, ["A jam raises arc weights → the DP repair updates distances from the depot",
            "New distances → new bus round-trip times → new benefit tables → **a different optimal allocation**",
            "New distances → new TSP matrix → the service tour is planned again",
            "Streamlit demo runs the same pipeline live: **app/streamlit_app.py**"],
        Inches(0.6), Inches(4.5), Inches(12.1), Inches(2.4), 16)
notes(s, "PLO 3: the design. Explain the data flow. Traffic is the trigger, and everything after it is "
         "recomputed using the best algorithm for that sub-problem.")

# ======================================================== 4 pathfinding
s = slide()
title(s, "A* is exact and focused; BFS/DFS are not weighted",
      sub=f"Median over {REPS} cities per size and 10 random trips per city · results/pathfinding.csv")
e = med(pf[pf.algo.isin(["dijkstra", "astar", "bfs", "dfs"])], "algo", "expanded")
xy_chart(s, [("Dijkstra", *e["dijkstra"]), ("A*", *e["astar"]), ("BFS", *e["bfs"]), ("DFS", *e["dfs"])],
         Inches(0.5), Inches(1.8), Inches(7.4), Inches(5.2), "intersections V (log)",
         "nodes expanded per query (log)", ttl="Search effort vs city size",
         xr=(50, 50000), yr=(10, 100000))
g = pf[pf.n == NMAX].groupby("algo")
ea, ed = g.expanded.median()["astar"], g.expanded.median()["dijkstra"]
stat(s, Inches(8.4), Inches(1.9), Inches(4.4), f"{100 * (1 - ea / ed):.0f}% fewer",
     f"nodes expanded by A* than by Dijkstra at V = {NMAX:,}, with the same optimal cost on every query")
stat(s, Inches(8.4), Inches(3.6), Inches(4.4), f"+{100 * (g.cost_ratio.mean()['bfs'] - 1):.1f}%",
     "average extra travel time of the BFS path (fewest roads ≠ fastest)", color=TEAL)
stat(s, Inches(8.4), Inches(5.3), Inches(4.4), f"{g.cost_ratio.mean()['dfs']:.1f}×",
     "DFS path cost relative to the optimum (any path, not a short one)", color=BLUE)
notes(s, "Dijkstra: loop invariant, settled nodes have final distances; O((V+E) log V). A*: h = straight-line "
         "distance, which is admissible and consistent because w >= euclid. BFS gives the fewest hops, DFS "
         "gives any path. Neither is a weighted shortest path.")

# ======================================================== 5 proofs
s = slide()
title(s, "Why they are correct", sub="Loop invariants and recurrences (full proofs are in the report)")
cols = [("Dijkstra", "Invariant: every settled u has d[u] = δ(s,u). If the extracted u were wrong, the first "
         "unsettled y on its shortest path would have a smaller key, which is a contradiction. Θ((V+E) log V)."),
        ("A*", "h(v) = euclid(v,t) ≤ δ(v,t) (admissible) and h(u) ≤ w(u,v) + h(v) (consistent), so A* is Dijkstra "
         "on non-negative reduced weights and is optimal."),
        ("DP repair", "Bellman: d(v) = min d(u) + w(u,v). Increase on a tree arc: only the subtree of b can "
         "change. Decrease: propagate from b. Cost O(|Δ| log |Δ|)."),
        ("Allocation DP", "best[r][b] = max_k best[r−1][b−k] + f_r(k). Proof by induction on r using cut-and-"
         "paste. Θ(R·B·C) time.")]
for i, (h_, b_) in enumerate(cols):
    x, y = Inches(0.6 + (i % 2) * 6.15), Inches(1.95 + (i // 2) * 2.6)
    card(s, x, y, Inches(5.9), Inches(2.35))
    badge(s, x + Inches(0.25), y + Inches(0.25), "✓", fill=TEAL if i % 3 == 0 else BLUE)
    text(s, h_, x + Inches(0.95), y + Inches(0.3), Inches(4.7), Inches(0.5), 20, True, NAVY, HEAD)
    text(s, b_, x + Inches(0.3), y + Inches(0.95), Inches(5.3), Inches(1.4), 14, False, INK)
notes(s, "CLO 1. Walk through the Dijkstra invariant (initialisation, maintenance, termination). For the DP "
         "repair, stress that nodes outside the affected subtree keep a valid path whose cost did not change, "
         "and no weight decreased, so those distances are still optimal.")

# ======================================================== 6 dynamic
s = slide()
title(s, "Dynamic traffic: repair the tree instead of starting over",
      sub=f"{int(dyn.updates.iloc[0])} random updates per city, {dyn.rep.nunique()} cities per size · "
          "results/dynamic.csv")
d = dyn.groupby("n").median(numeric_only=True)
xy_chart(s, [("Dijkstra from scratch", d.index, d.full_per_update_s * 1e3),
             ("DP repair", d.index, d.dyn_per_update_s * 1e3)],
         Inches(0.5), Inches(1.8), Inches(7.4), Inches(5.2), "intersections V (log)",
         "ms per traffic update (log)", colors=[AMBER, BLUE], ttl="Time per traffic update",
         xr=(200, 50000), yr=(0.01, 100))
sp = (d.full_per_update_s / d.dyn_per_update_s)
stat(s, Inches(8.4), Inches(1.9), Inches(4.4), f"{sp.iloc[-1]:.0f}× faster",
     f"median at V = {d.index[-1]:,} ({d.dyn_per_update_s.iloc[-1] * 1e3:.3f} ms vs "
     f"{d.full_per_update_s.iloc[-1] * 1e3:.1f} ms)")
stat(s, Inches(8.4), Inches(3.6), Inches(4.4), f"{int(dyn.identical.sum())}/{len(dyn)}",
     "runs in which the repaired distances were identical to a fresh Dijkstra", color=TEAL)
stat(s, Inches(8.4), Inches(5.3), Inches(4.4), f"{d.avg_affected.iloc[-1]:.0f} nodes",
     f"re-evaluated per update at V = {d.index[-1]:,} (vs {d.avg_affected.iloc[0]:.1f} at V = {d.index[0]:,}): "
     "cost follows the affected region", color=BLUE)
notes(s, "Bellman recurrence = DP table. Only sub-problems whose stored choice used the changed arc are "
         "recomputed. Worst case is the same as Dijkstra; typical cost is tiny.")

# ======================================================== 7 demo map
s = slide()
title(s, "Demo: the optimizer re-routes when a jam appears",
      sub="streamlit run app/streamlit_app.py · press 'Jam my route'")
pic = s.shapes.add_picture(str(FIG / "reroute_demo.png"), Inches(0.6), Inches(1.75), height=Inches(5.3))
bullets(s, ["Grey dashed: route before the jam", "Dark orange: jammed roads (6× slower)",
            "Blue: new best route from the DP repair", "Checked against Dijkstra from scratch"],
        pic.left + pic.width + Inches(0.4), Inches(2.2), W - (pic.left + pic.width) - Inches(1.0),
        Inches(4.5), 15)
notes(s, "DEMO SCRIPT (3 min): 1) Run: .venv\\Scripts\\python.exe -m streamlit run app\\streamlit_app.py. "
         "2) Sidebar: V = 256, seed 7. Point out the depot (square), the bus hubs (triangles) and the blue route. "
         "3) Choose BFS in 'Compare algorithm'. The yellow path has fewer roads but costs more; show the table. "
         "4) Press 'Jam my route'. The roads turn orange, the route switches and the dashed old route is shown. "
         "Read the green box: DP repair time vs full Dijkstra, and 'Same distances: True'. "
         "5) Scroll to Bus allocation. Round trips changed, so the DP/B&B allocation may change; greedy can be "
         "worse. 6) Service tour table: exact vs NN vs Christofides. 7) Press 'Clear all traffic' to restore. "
         "Backup if the app fails: show this slide and run python -m scto.optimizer --n 400 --seed 7.")

# ======================================================== 8 allocation
s = slide()
title(s, "Fleet allocation: greedy is fast but not always optimal",
      sub=f"R = {int(al.R.iloc[0])} routes, {al.rep.nunique()} random instances per fleet size · "
          "results/allocation.csv")
card(s, Inches(0.6), Inches(1.9), Inches(5.6), Inches(4.9))
text(s, "Counter-example (2 buses)", Inches(0.9), Inches(2.1), Inches(5.0), Inches(0.5), 20, True, NAVY, HEAD)
tbl = s.shapes.add_table(3, 4, Inches(0.9), Inches(2.75), Inches(5.0), Inches(1.3)).table
for r_, row in enumerate([["route", "1 bus", "2 buses", ""], ["Feeder", "50", "60", "greedy ✗"],
                          ["Express", "0", "90", "optimal ✓"]]):
    for c_, v in enumerate(row):
        cell = tbl.cell(r_, c_)
        cell.text = v or " "
        p = cell.text_frame.paragraphs[0]
        p.runs[0].font.size = Pt(14)
        p.runs[0].font.bold = r_ == 0
        p.runs[0].font.color.rgb = WHITE if r_ == 0 else INK
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r_ == 0 else WHITE
text(s, ["Greedy: rate 50/1 > 90/2 → feeder, then feeder again = 60 pax/h.",
         "DP and B&B: both buses on express = 90 pax/h.",
         "Express is useless with 1 bus (40-min headway), so its benefit is non-concave."],
     Inches(0.9), Inches(4.3), Inches(5.0), Inches(2.4), 14)
gq = al[al.method == "greedy"]
nsub = int((gq.quality < 1 - 1e-9).sum())
stat(s, Inches(6.8), Inches(1.9), Inches(6.0), f"{nsub} of {len(gq)}",
     "random instances where greedy lost passengers; DP and branch-and-bound were always optimal")
stat(s, Inches(6.8), Inches(3.6), Inches(6.0), f"{gq.quality.min():.2f}× optimal",
     "worst greedy result measured", color=TEAL)
text(s, ["Greedy  O(B·R·C) · optimal when benefits are concave",
         "DP  Θ(R·B·C) = O(R·B²) · always optimal",
         "B&B  exponential worst case · optimal · relaxation bound"],
     Inches(6.8), Inches(5.35), Inches(6.0), Inches(1.4), 15, color=INK)
notes(s, "Exchange argument: with concave benefits greedy takes the B largest marginal gains, which is optimal. "
         "The headway threshold breaks concavity. B&B bound: every remaining route may use all remaining buses, "
         "a relaxation, so it never prunes the optimum.")

# ======================================================== 9 TSP
s = slide()
title(s, "TSP: exact when small, approximate at scale",
      sub="Euclidean instances, median time · results/tsp_exact.csv, results/tsp_approx.csv")
e = med(tx[tx.instance == "euclidean"], "method", "time_s")
xy_chart(s, [("Brute force", e["brute_force"][0], e["brute_force"][1] * 1e3),
             ("Held–Karp DP", e["held_karp"][0], e["held_karp"][1] * 1e3),
             ("Branch & bound", e["bnb"][0], e["bnb"][1] * 1e3),
             ("Christofides", e["christofides"][0], e["christofides"][1] * 1e3),
             ("Nearest neighbour", e["nearest_neighbor"][0], e["nearest_neighbor"][1] * 1e3)],
         Inches(0.5), Inches(1.8), Inches(6.9), Inches(5.2), "stops n", "time, ms (log)", logx=False,
         colors=[RGBColor(0xEC, 0x46, 0x47), RGBColor(0x6A, 0x4C, 0xE2), TEAL, BLUE, AMBER],
         ttl="Exact (exponential) vs approximate", xr=(4, 13), yr=(0.01, 1000))
card(s, Inches(7.8), Inches(1.9), Inches(5.0), Inches(2.6))
text(s, "HAM-CYCLE ≤p TSP-decision", Inches(8.05), Inches(2.05), Inches(4.6), Inches(0.5), 18, True, NAVY, HEAD)
text(s, ["c(i,j) = 1 if {i,j} ∈ E, else 2;  K = n.", "Hamiltonian cycle ⇔ tour of cost ≤ n.",
         "Certificate (a tour) is checked in O(n) → in NP.", "Verified in code on 40 random graphs."],
     Inches(8.05), Inches(2.6), Inches(4.6), Inches(1.8), 14)
cx = tx[(tx.method == "christofides") & (tx.instance == "euclidean")]
cc = tx[(tx.method == "christofides") & (tx.instance == "city_asymmetric")]
stat(s, Inches(7.8), Inches(4.75), Inches(5.0), f"≤ {cx.ratio_to_opt.max():.3f}× OPT",
     f"Christofides worst case measured on symmetric instances (bound 1.5); "
     f"{cc.ratio_to_opt.mean():.3f}× on average on one-way city roads", color=BLUE)
notes(s, "Christofides needs a symmetric metric: the MST, the perfect matching and the Euler circuit assume "
         "c(i,j) = c(j,i). One-way streets break symmetry, so we build D' = (D + D^T)/2, which is symmetric and "
         "still metric. We plan on D' and then measure the tour on the real roads. Held-Karp is "
         "Θ(n² 2ⁿ) time and Θ(n 2ⁿ) space; B&B uses O(n) space with an O(n!) worst case.")

# ======================================================== 10 theory vs measured
s = slide()
title(s, "Theory vs measurement", sub="Fitted growth on the measured medians · results/complexity_fit.csv")
keep = fit[fit.algorithm.isin(["dijkstra_sssp", "bfs", "full Dijkstra per update", "DP repair per update",
                               "allocation dp", "Held-Karp", "TSP branch&bound", "TSP nearest_neighbor",
                               "TSP christofides"])]
rows = [["Algorithm", "Theory", "Predicted", "Measured"]] + [
    [r.algorithm.replace("_", " "), r.theory, "—" if pd.isna(r.predicted_exponent) else f"{r.predicted_exponent:.2f}",
     f"{r.measured_exponent:.2f}"] for r in keep.itertuples()]
tbl = s.shapes.add_table(len(rows), 4, Inches(0.6), Inches(1.8), Inches(12.1), Inches(4.6)).table
for c_, wd in enumerate((3.2, 5.5, 1.7, 1.7)):
    tbl.columns[c_].width = Inches(wd)
for r_, row in enumerate(rows):
    for c_, v in enumerate(row):
        cell = tbl.cell(r_, c_)
        cell.text = str(v)
        run = cell.text_frame.paragraphs[0].runs[0]
        run.font.size = Pt(14)
        run.font.bold = r_ == 0
        run.font.color.rgb = WHITE if r_ == 0 else INK
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r_ == 0 else (TINT if r_ % 2 else WHITE)
text(s, "Exponent = slope of log(time) vs log(size); for Held–Karp and B&B it is the growth factor per extra "
        "stop. Early exit, Python overhead at small sizes and average-case behaviour explain the gaps.",
     Inches(0.6), Inches(6.55), Inches(12.1), Inches(0.6), 12, color=INK2, italic=True)
notes(s, "CLO 1 + PLO 5. Explain how the exponent is fitted. A full Dijkstra grows close to the "
         "(V+E) log V prediction; the DP repair grows only slowly with V because the affected region grows slowly; Held-Karp grows by a constant factor "
         "per extra city, as Θ(n² 2ⁿ) predicts; B&B grows exponentially but far below n!.")

# ======================================================== 11 conclusion (dark)
s = slide(dark=True)
title(s, "Trade-offs and conclusion", dark=True)
items = [("Time vs space", "Held–Karp beats brute force but needs Θ(n·2ⁿ) memory; B&B needs O(n) memory "
          "but its runtime is unpredictable; the dynamic router stores the tree to save time"),
         ("Exact vs approximate", "Exact TSP is feasible to about a dozen stops; Christofides has a proven 1.5 "
          "bound on symmetric metrics, while NN is fast but has no guarantee"),
         ("Greedy vs DP", "Greedy is optimal only with diminishing returns; a headway threshold breaks it"),
         ("Result", "One tested pipeline: route → react → allocate → tour, with every number measured")]
for i, (h_, b_) in enumerate(items):
    y = Inches(1.6 + i * 1.35)
    badge(s, Inches(0.6), y + Inches(0.05), str(i + 1), fill=AMBER if i < 3 else TEAL)
    text(s, h_, Inches(1.4), y, Inches(3.4), Inches(0.6), 20, True, WHITE, HEAD)
    text(s, b_, Inches(4.8), y + Inches(0.03), Inches(7.9), Inches(1.2), 15, False, RGBColor(0xD0, 0xD8, 0xE8))
notes(s, "Summarise the CLOs: CLO1 proofs and complexity, CLO2 implementations, CLO3 paradigms and "
         "NP-completeness. Then invite questions.")

# ======================================================== 12 demo script
s = slide()
title(s, "Demo script (3 minutes)", sub="Backup: python -m scto.optimizer --n 400 --seed 7 prints every stage")
steps = ["Start: streamlit run app/streamlit_app.py; choose V = 256, seed 7",
         "Show the map: depot (square), bus hubs (triangles), blue best route",
         "Pick BFS: fewer roads but a higher cost; the table shows which algorithms are optimal",
         "Press 'Jam my route': roads turn orange and the route switches",
         "Read the green box: DP repair time vs Dijkstra from scratch, same distances = True",
         "Bus allocation: round trips changed; compare greedy, DP and B&B",
         "Service tour: exact B&B vs nearest neighbour vs Christofides; then 'Clear all traffic'"]
for i, st_ in enumerate(steps):
    y = Inches(1.85 + i * 0.73)
    badge(s, Inches(0.6), y, str(i + 1), fill=NAVY if i % 2 == 0 else NAVY2, d=Inches(0.5))
    text(s, st_, Inches(1.35), y + Inches(0.08), Inches(11.3), Inches(0.5), 16)
notes(s, "Rehearse once before the viva. If the browser is slow, use V = 144.")

out = ROOT / "presentation" / "Presentation.pptx"
prs.save(out)
print(f"wrote {out} ({COUNT[0]} slides)")
