"""Build report/Report.docx from the measured results in results/.

Every number in the Results section is read from results/*.csv at build time.
Run after benchmarks:  python report/build_report.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
RES, FIG = ROOT / "results", ROOT / "results" / "figures"
sys.path.insert(0, str(ROOT / "src"))

INK, INK2, ACCENT = RGBColor(0x19, 0x19, 0x19), RGBColor(0x66, 0x66, 0x66), RGBColor(0x1B, 0x64, 0xBE)

# --------------------------------------------------------------- results
pf = pd.read_csv(RES / "pathfinding.csv")
pfm = pd.read_csv(RES / "pathfinding_memory.csv")
dyn = pd.read_csv(RES / "dynamic.csv")
dynm = pd.read_csv(RES / "dynamic_memory.csv")
al = pd.read_csv(RES / "allocation.csv")
tx = pd.read_csv(RES / "tsp_exact.csv")
ta = pd.read_csv(RES / "tsp_approx.csv")
tm = pd.read_csv(RES / "tsp_memory.csv")
fit = pd.read_csv(RES / "complexity_fit.csv")
env = (RES / "environment.txt").read_text(encoding="utf-8").splitlines()

REPS = int(pf.rep.nunique())
from scto.graph import generate_city  # noqa: E402
_g = generate_city(6400, 0)
_deg = _g.m / _g.n
SIZES = sorted(pf.n.unique())
NMAX = max(SIZES)


def ms(x):
    return f"{x * 1e3:.2f}"


# ----------------------------------------------------------- docx helpers
doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(2.3))
sec.top_margin = sec.bottom_margin = Cm(2.2)

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(5)
st["Normal"].paragraph_format.line_spacing = 1.12
for lvl, size, before in ((1, 15, 14), (2, 12.5, 10), (3, 11, 8)):
    h = st[f"Heading {lvl}"]
    h.font.name, h.font.size, h.font.bold = "Calibri", Pt(size), True
    h.font.color.rgb = ACCENT if lvl == 1 else INK
    h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(before), Pt(4)
    h.paragraph_format.keep_with_next = True
    rpr = h.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(a), "Calibri")


def para(text="", bold_lead=None, italic=False, size=None, align=None, color=None, after=None):
    p = doc.add_paragraph()
    if bold_lead:
        r = p.add_run(bold_lead)
        r.bold = True
    _rich(p, text, italic=italic, size=size, color=color)
    if align:
        p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def _rich(p, text, italic=False, size=None, color=None):
    """**bold** segments supported."""
    parts = text.split("**")
    for i, part in enumerate(parts):
        if not part:
            continue
        r = p.add_run(part)
        r.bold = i % 2 == 1
        r.italic = italic
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color


def bullet(text, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    _rich(p, text)
    p.paragraph_format.space_after = Pt(2)
    return p


def numbered(text):
    p = doc.add_paragraph(style="List Number")
    _rich(p, text)
    p.paragraph_format.space_after = Pt(2)


_PPR_AFTER_SHD = ("tabs", "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct", "topLinePunct",
                  "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind",
                  "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
                  "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr",
                  "pPrChange")
_TCPR_AFTER_SHD = ("noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark")


def shade(pr, fill):
    """Insert <w:shd> at its schema position inside pPr or tcPr."""
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    after = _TCPR_AFTER_SHD if pr.tag == qn("w:tcPr") else _PPR_AFTER_SHD
    for child in pr:
        if child.tag in {qn(f"w:{t}") for t in after}:
            child.addprevious(shd)
            return
    pr.append(shd)


def code(text):
    """Pseudocode block: monospace, light shading."""
    for i, line in enumerate(text.strip("\n").splitlines()):
        p = doc.add_paragraph()
        pf_ = p.paragraph_format
        pf_.space_after = Pt(0)
        pf_.space_before = Pt(4) if i == 0 else Pt(0)
        pf_.line_spacing = 1.0
        pf_.left_indent = Cm(0.4)
        pf_.keep_with_next = True
        r = p.add_run(line if line else " ")
        r.font.name = "Consolas"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        r.font.size = Pt(9)
        shade(p._p.get_or_add_pPr(), "F2F2F2")
    doc.paragraphs[-1].paragraph_format.keep_with_next = False
    doc.paragraphs[-1].paragraph_format.space_after = Pt(6)


def table(header, rows, widths=None, size=9):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h))
        r.bold = True
        r.font.size = Pt(size)
        shade(c._tc.get_or_add_tcPr(), "DCE9F8")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v))
            r.font.size = Pt(size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    for row in t.rows:
        for c in row.cells:
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


FIGNO = [0]
TABNO = [0]


def caption_table(text):
    TABNO[0] += 1
    p = para(f"Table {TABNO[0]}. {text}", size=9, color=INK2, after=2)
    p.paragraph_format.keep_with_next = True


def figure(name, text, width=15.5):
    FIGNO[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(FIG / name), width=Cm(width))
    para(f"Figure {FIGNO[0]}. {text}", size=9, color=INK2, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)


def h(text, lvl=1):
    doc.add_heading(text, level=lvl)


def clo(text):
    p = para(text, italic=True, size=9, color=INK2, after=4)
    return p


# ============================================================ TITLE PAGE
for _ in range(3):
    para("")
para("Complex Engineering Problem (Mini Project)", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, color=INK2)
para("Design and Analysis of Algorithms", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, color=INK2, after=24)
p = para("Smart City Transportation Optimizer", size=24, align=WD_ALIGN_PARAGRAPH.CENTER)
p.runs[0].bold = True
para("A Multi-Algorithm Approach to Traffic Routing and Resource Allocation", size=14,
     align=WD_ALIGN_PARAGRAPH.CENTER, after=40)
for label in ("Author name", "Roll number", "University", "Department", "Instructor", "Date of submission"):
    para("_" * 38, bold_lead=f"{label}:  ", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
para("")
para("Codebase: Python 3 (src/scto), tests: pytest, benchmarks: benchmarks/run_benchmarks.py. "
     "All results in this report were produced by that code on the machine described in Section 7.",
     size=9, color=INK2, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ================================================================ CONTENTS
h("Contents")
for line in ("1  Problem formulation", "2  Integrated system design", "3  Graph search: Dijkstra, A*, BFS, DFS",
             "4  Dynamic traffic routing (dynamic programming)", "5  Vehicle allocation: greedy, DP, branch-and-bound",
             "6  TSP: NP-completeness, exact and approximate algorithms", "7  Experimental setup",
             "8  Results", "9  Theoretical vs measured complexity", "10  Trade-offs",
             "11  Conclusion", "12  CLO / PLO mapping", "References"):
    para(line, after=1)
para("")
para("Summary. ", italic=False)
doc.paragraphs[-1].runs[0].bold = True
_rich(doc.paragraphs[-1],
      "The city is modelled as a weighted directed graph. Point-to-point routes are found with Dijkstra and A*; "
      "BFS and DFS are included for comparison and shown not to give weighted shortest paths. When traffic "
      "changes edge weights, a dynamic-programming repair of the shortest-path tree recomputes only the "
      "affected sub-problems. A fleet of buses is allocated to routes with greedy, dynamic programming and "
      "branch-and-bound; greedy is optimal for diminishing returns but provably not in general. A service "
      "vehicle visiting all bus hubs is a TSP instance, solved exactly (branch-and-bound, Held–Karp) and "
      "approximately (nearest neighbour, Christofides). Every algorithm is proved correct, analysed "
      "asymptotically and measured on cities from "
      f"{SIZES[0]} to {NMAX:,} intersections with {REPS} repetitions per size.")
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ============================================================== SECTION 1
h("1  Problem formulation")
clo("Maps to CLO 3 and PLO 2 (identifying and analysing real-world constraints).")
para("**City model.** The city is a weighted directed graph G = (V, E, w). Each vertex v ∈ V is an intersection "
     "with planar coordinates (x_v, y_v) in km. Each arc (u, v) ∈ E is a road segment that can be driven from u "
     "to v; a two-way street is two arcs, a one-way street is one arc. The weight w(u, v) ≥ 0 is the travel "
     "time in minutes. With free-flow speed 1 km/min, w(u, v) = ‖u − v‖ · c(u, v), where c(u, v) ≥ 1 is the "
     "congestion factor. Hence the key modelling constraint")
para("w(u, v) ≥ euclid(u, v) for every arc (congestion can only slow a road down),", italic=True,
     align=WD_ALIGN_PARAGRAPH.CENTER)
para("which is what later makes the A* heuristic admissible. The graph is stored as adjacency lists "
     "(Θ(V + E) space) plus reverse adjacency lists needed by the dynamic algorithm.")
para("**Generator.** generate_city(n, seed) places n nodes on a jittered √n × √n grid, links grid neighbours "
     "as two-way roads (25 % become one-way), adds diagonal one-way shortcuts (15 %) and draws "
     "c ~ U[1, 1.6]. A boustrophedon 'snake' of two-way roads is always kept, so the city is strongly "
     "connected (verified by a test against networkx). Measured average out-degree is "
     f"{_deg:.2f} (V = 6,400, seed 0), so E = Θ(V), as in real road networks. The generator is fully reproducible from its seed.")
para("**Real-world constraints captured.** (i) one-way streets → asymmetric distances; (ii) non-negative, "
     "time-varying weights (traffic events multiply a road's base cost by up to 4–8× or clear it); "
     "(iii) limited fleet of B buses; (iv) a bus route is only used if its headway (round-trip time / buses) "
     "is at most 30 minutes, a threshold effect that makes benefit functions non-concave; (v) a service vehicle "
     "must visit every bus hub and return (TSP), which is NP-hard.")
para("**Sub-problems.** P1 shortest path s → t; P2 maintaining shortest paths under weight updates; "
     "P3 allocating B vehicles to R routes to maximise passengers served; P4 minimum-cost tour through k stops.")

# ============================================================== SECTION 2
h("2  Integrated system design")
clo("Maps to PLO 3 (design/development of a complex integrated solution) and CLO 3.")
para("The optimizer (src/scto/optimizer.py) connects the four sub-problems so that the output of one feeds "
     "the next. A traffic event therefore changes routes, which changes bus round-trip times, which changes "
     "the benefit tables and hence the optimal allocation, and also changes the TSP distance matrix.")
table(["Step", "Module", "Algorithm(s)", "Input → output"], [
    ["1 City", "graph.py", "seeded generator", "n, seed → G(V, E, w)"],
    ["2 Route", "pathfinding.py", "A*, Dijkstra (BFS/DFS baseline)", "s, t → best path"],
    ["3 Traffic", "dynamic.py", "DP shortest-path-tree repair", "Δw → repaired dist / parent from depot"],
    ["4 Fleet", "allocation.py", "Greedy, DP, Branch-and-bound", "round trips, demand, B → buses per route"],
    ["5 Tour", "tsp.py, np_reduction.py", "B&B, Held–Karp, NN, Christofides", "depot + hubs → service tour"],
    ["Demo", "app/streamlit_app.py", "all of the above", "map; 'jam my route' → re-route live"],
], widths=[1.8, 3.4, 4.6, 6.0])
caption_table("Pipeline of the integrated optimizer.")
para("Bus model used in step 4: round_trip_r = 3·(d(depot, hub_r) + d(hub_r, depot)) + 6 min (buses are 3× "
     "slower than the free-flow unit, 6 min terminal time); k buses carry k · 60 · 60 / round_trip_r passengers "
     "per hour, capped by the route's demand, and serve nobody if round_trip_r / k > 30 min. "
     "Running `python -m scto.optimizer --n 400 --seed 7` executes the full scenario and prints all stages.")

# ============================================================== SECTION 3
h("3  Graph search: Dijkstra, A*, BFS, DFS")
clo("Maps to CLO 1 (correctness, asymptotics) and CLO 2 (implementation).")
h("3.1  Dijkstra's algorithm", 2)
code("""
DIJKSTRA(G, s):
  for v in V: d[v] <- INF; parent[v] <- NIL
  d[s] <- 0;  Q <- min-heap {(0, s)};  S <- {}
  while Q not empty:
      (k, u) <- EXTRACT-MIN(Q)
      if u in S: continue                 # stale entry (lazy deletion)
      S <- S + {u}
      for (u, v) in E:
          if d[u] + w(u,v) < d[v]:
              d[v] <- d[u] + w(u,v); parent[v] <- u; INSERT(Q, (d[v], v))
""")
para("**Loop invariant.** At the start of each iteration, (I1) for every u ∈ S, d[u] = δ(s, u); (I2) for every "
     "v ∉ S, d[v] is the length of a shortest path from s to v whose internal vertices all lie in S.")
para("**Initialisation:** S = ∅ and only d[s] = 0 is finite: both hold. **Maintenance:** let u be the vertex "
     "extracted with minimum key and suppose d[u] > δ(s, u). Take a shortest path P to u and let y be the first "
     "vertex on P outside S, with predecessor x ∈ S. By (I2), d[y] ≤ δ(s, x) + w(x, y) = δ(s, y) ≤ δ(s, u) < d[u] "
     "(non-negative weights make the prefix no longer than the whole path), contradicting the choice of u. "
     "So d[u] = δ(s, u) and (I1) holds after adding u; relaxing u's out-arcs restores (I2). "
     "**Termination:** the heap empties after at most E insertions; S then contains all reachable vertices, "
     "so (I1) gives correct distances everywhere.")
para("**Complexity.** Each vertex is settled once and each arc relaxed once; each relaxation may push a heap "
     "entry, so the heap holds O(E) items and each operation costs O(log E) = O(log V). Time "
     "**Θ((V + E) log V)**, space **Θ(V + E)**. The point-to-point version stops when t is settled "
     "(same worst case, smaller average).")
h("3.2  A* search and the admissible heuristic", 2)
code("""
A*(G, s, t, h):          # identical to Dijkstra but keyed by f(v) = g(v) + h(v)
  g[s] <- 0; Q <- {(h(s), s)}
  while Q not empty:
      u <- EXTRACT-MIN(Q) by f;  if u = t: return path
      if u closed: continue; close u
      for (u, v) in E: if g[u] + w(u,v) < g[v]: g[v] <- g[u]+w(u,v); parent[v] <- u; INSERT(Q, (g[v]+h(v), v))
""")
para("We use h(v) = euclid(v, t). **Admissible:** for any path v = p0, …, pk = t, its cost is Σ w(p_i, p_{i+1}) "
     "≥ Σ euclid(p_i, p_{i+1}) ≥ euclid(v, t) (constraint of Section 1, then the triangle inequality), so "
     "h(v) ≤ δ(v, t). **Consistent:** h(u) ≤ euclid(u, v) + h(v) ≤ w(u, v) + h(v). With a consistent heuristic "
     "the reduced weights w'(u, v) = w(u, v) − h(u) + h(v) are non-negative and A* is exactly Dijkstra on w', "
     "so the Dijkstra invariant proves A* optimal and each node is expanded at most once. Worst case equals "
     "Dijkstra, Θ((V + E) log V); in practice the heuristic focuses the search toward t. Tests check "
     "admissibility and consistency on every node and arc of a 200-node city.")
h("3.3  BFS and DFS — not weighted shortest paths", 2)
para("BFS explores in order of number of edges, so it returns a path with the **fewest hops**; DFS returns "
     "**some** path. Both are Θ(V + E) time and space and ignore weights, so **neither computes a weighted "
     "shortest path**. Concrete counter-example (tested): arcs 0→2 of cost 10 and 0→1→2 of cost 1 + 1. BFS "
     "returns 0→2 (cost 10); Dijkstra returns 0→1→2 (cost 2). BFS is still optimal when all weights are equal, "
     "and BFS invariant: vertices leave the queue in non-decreasing hop distance from s.")

# ============================================================== SECTION 4
h("4  Dynamic traffic routing (dynamic programming)")
clo("Maps to CLO 1, CLO 2 and CLO 3 (applying the DP paradigm).")
para("Traffic changes one arc weight at a time. Rerunning Dijkstra costs Θ((V + E) log V) per change. "
     "Instead we treat shortest-path distances as the solution of the **Bellman optimality recurrence**")
para("d(s) = 0,   d(v) = min_{(u,v) ∈ E} [ d(u) + w(u, v) ]   for v ≠ s,", italic=True,
     align=WD_ALIGN_PARAGRAPH.CENTER)
para("which has optimal substructure (a prefix of a shortest path is shortest) and overlapping sub-problems "
     "(each d(u) is reused by every out-neighbour). The memo table is d[·] together with the arg-min choice "
     "parent[·], which forms the shortest-path tree T. When w(a, b) changes, only sub-problems whose stored "
     "optimum depends on that arc must be recomputed; all others are reused (Ramalingam & Reps).")
code("""
UPDATE(a, b, w_new):              # old weight w_old
  if w_new < w_old:                                   # road got faster
      if d[a] + w_new < d[b]:
          d[b] <- d[a] + w_new; parent[b] <- a
          DIJKSTRA-PASS(heap = {(d[b], b)})             # propagate improvement forward
  else if w_new > w_old and parent[b] = a:            # slower, and arc is in tree T
      A <- SUBTREE_T(b)                               # only these can get worse
      for x in A: d[x] <- min_{(y,x) in E, y not in A} d[y] + w(y,x)   # re-evaluate recurrence
      DIJKSTRA-PASS(heap = A, restricted to A)
  # slower non-tree arc: no stored optimum used it -> nothing to do
""")
para("**Correctness.** *Decrease:* distances can only go down, and any new shortest path that improves must "
     "use (a, b); seeding the heap with b and relaxing forward is Dijkstra on the improved region, so its "
     "invariant holds. *Increase on a tree arc:* for x ∉ A the tree path to x avoids (a, b), keeps its cost, "
     "and since no weight decreased it is still optimal — so d[x] is final. Every x ∈ A must enter A through an "
     "arc (y, x) with y ∉ A, so the initial keys are valid upper bounds and the restricted Dijkstra pass over A "
     "(whose sources are exactly those boundary arcs) satisfies the Dijkstra invariant. *Increase on a non-tree "
     "arc:* T is still a tree of shortest paths. The test suite compares d[·] with a fresh Dijkstra after **every** "
     "one of 150 random updates on four city sizes.")
para("**Complexity.** Let Δ be the affected vertices plus their incident arcs. The repair is "
     "O(|Δ| log |Δ|) time and O(|Δ|) extra space, versus Θ((V + E) log V) for recomputation; in the worst case "
     "(an arc near the source carrying the whole tree) |Δ| = Θ(V + E) and the two coincide. A divide-and-conquer "
     "alternative was considered (partition the city into districts and recompute only the district containing "
     "the change) but it needs boundary-distance tables to stay exact; the DP repair is exact with no extra "
     "pre-processing, so it was chosen.")

# ============================================================== SECTION 5
h("5  Vehicle allocation: greedy, dynamic programming, branch-and-bound")
clo("Maps to CLO 1, CLO 2 and CLO 3 (greedy vs DP vs B&B, trade-offs).")
para("**Formulation.** B identical buses, R routes, benefit tables f_r(k) (passengers/hour with k buses), "
     "f_r(0) = 0, non-decreasing. Maximise Σ_r f_r(k_r) subject to Σ_r k_r ≤ B, k_r ∈ ℕ. This is a grouped "
     "(multiple-choice) knapsack problem.")
h("5.1  Greedy", 2)
code("""
GREEDY(f, B):  k[r] <- 0 for all r; left <- B
  while left > 0:
      for each route r: j_r <- smallest j <= left with f_r(k_r + j) > f_r(k_r); rate_r <- gain / j_r
      if no route has positive gain: break
      r* <- argmax rate_r;  k[r*] += j_r*;  left -= j_r*
""")
para("**Optimal for concave f_r (diminishing returns).** Then j_r = 1 always and greedy picks the B largest "
     "marginal gains. Exchange argument: the multiset of marginal gains of any feasible allocation consists of "
     "prefixes of each route's non-increasing gain sequence; the greedy set is the B largest gains overall, "
     "and it is feasible because concavity makes every route's chosen gains a prefix. Any optimal solution can "
     "be transformed into greedy's by swapping a smaller gain for a larger unchosen one without loss.")
para("**Not optimal in general (counter-example, tested).** Two routes, B = 2. Feeder: f₀ = (0, 50, 60). Express "
     "needs ≥ 2 buses for a usable headway: f₁ = (0, 0, 90). Greedy rates: feeder 50/1, express 90/2 = 45 → feeder; "
     "then 1 bus left, express cannot be reached → feeder again: 60 passengers/h. Optimal: both on express, "
     "90 passengers/h (greedy reaches only 67 %). The plain one-bus-at-a-time greedy is even worse on "
     "threshold routes: when every route needs ≥ 2 buses, no single bus has positive gain and it allocates "
     "nothing. Time O(B · R · C), C = table length; O(R) space.")
h("5.2  Dynamic programming", 2)
para("best[r][b] = max_{0 ≤ k ≤ min(b, cap_r)} ( best[r−1][b−k] + f_r(k) ),  best[0][b] = 0.", italic=True,
     align=WD_ALIGN_PARAGRAPH.CENTER)
para("**Proof (induction on r).** best[r][b] is the optimum using routes 1..r and at most b buses: any optimal "
     "allocation gives some k buses to route r and must be optimal for routes 1..r−1 with b−k buses (cut and "
     "paste), and the max tries every k. Time **Θ(R · B · C)** = O(R B²), space Θ(R · B) (table kept for "
     "reconstructing the argmax choices).")
h("5.3  Branch-and-bound", 2)
para("Depth-first over routes (sorted by best benefit), branching on k_r from large to small. Bound for a node "
     "at route i with `left` buses: val + Σ_{j ≥ i} f_j(min(cap_j, left)). It relaxes the coupling constraint "
     "(each remaining route may use all `left` buses), so it is ≥ every completion: pruning when bound ≤ best "
     "never discards an optimum. Incumbent initialised with greedy. Worst case O(Π_r (cap_r + 1)), exponential; "
     "space O(R) recursion. Tests check DP = B&B = brute force on 40 random instances.")

# ============================================================== SECTION 6
h("6  TSP: NP-completeness, exact and approximate algorithms")
clo("Maps to CLO 1 and CLO 3 (NP-complete problems, exact vs approximation).")
para("**Instance.** The service vehicle starts at the depot, visits every bus hub once and returns. With the "
     "metric closure D[i][j] = δ(stop_i, stop_j) (one Dijkstra per stop), the triangle inequality holds but D is "
     "**asymmetric** because of one-way streets.")
h("6.1  Decision-TSP is NP-complete", 2)
para("TSP-DEC: given costs c and K, is there a Hamiltonian tour of cost ≤ K? **In NP:** a certificate is a vertex "
     "order; verify_certificate checks it is a permutation and sums n costs, O(n). **NP-hard by HAM-CYCLE ≤p "
     "TSP-DEC:** from undirected G = (V, E), |V| = n, build the complete graph with c(i, j) = 1 if {i, j} ∈ E else "
     "2, and K = n (O(n²) time). (⇒) a Hamiltonian cycle of G is a tour of cost n. (⇐) a tour has n edges each "
     "costing ≥ 1, so cost ≤ n forces every edge to cost 1, i.e. to lie in E: it is a Hamiltonian cycle. Since "
     "HAM-CYCLE is NP-complete (Karp 1972), TSP-DEC is NP-complete. Costs 1 and 2 obey the triangle inequality, "
     "so even **metric** TSP is NP-hard. The reduction is implemented in np_reduction.py and verified on 40 "
     "random graphs: brute-force HAM-CYCLE answer = (Held–Karp optimum ≤ n).")
h("6.2  Exact algorithms", 2)
para("**Held–Karp DP:** C(S, j) = min_{i ∈ S∖{j}} C(S∖{j}, i) + D[i][j], C({j}, j) = D[0][j]; answer "
     "min_j C(V∖{0}, j) + D[j][0]. Correct by optimal substructure of path prefixes; Θ(n² 2ⁿ) time, Θ(n 2ⁿ) space.")
code("""
BNB(u, cost, visited):                     # incumbent 'best' starts at nearest-neighbour tour
  if all visited: best <- min(best, cost + D[u][0]); return
  LB <- cost + minout(u, U+{0}) + sum_{x in U} minout(x, U+{0}-{x})      # U = unvisited
  if LB >= best: return                     # prune
  for v in U in increasing D[u][v]: BNB(v, cost + D[u][v], visited+{v})
""")
para("**Bound validity:** every completion leaves u once and each x ∈ U once, along arcs inside U ∪ {0}; each such "
     "departure costs at least the cheapest allowed out-arc, so LB never exceeds the best completion and pruning "
     "is safe. Worst case O(n!), space O(n). Both exact methods are checked against brute force for n = 2…8 on "
     "Euclidean and asymmetric city instances.")
h("6.3  Approximation algorithms", 2)
para("**Nearest neighbour** — always go to the closest unvisited stop: Θ(n²), no constant-factor guarantee "
     "(Θ(log n) worst-case ratio on metric instances).")
para("**Christofides** — MST T (Prim, Θ(n²)); O = odd-degree vertices of T; minimum-weight perfect matching M on O "
     "(Edmonds' blossom, O(n³)); Euler circuit of T ∪ M (Hierholzer); shortcut repeated vertices. "
     "**1.5-approximation:** w(T) ≤ OPT (delete one tour edge → spanning tree); the optimal tour shortcut to O "
     "splits into two perfect matchings, so w(M) ≤ OPT/2; shortcuts never increase cost by the triangle "
     "inequality. Total ≤ 1.5 · OPT. The proof needs an **undirected (symmetric) metric**: the MST, the "
     "matching and the Euler-circuit argument all assume c(i, j) = c(j, i). The city closure is asymmetric, so a "
     "separate instance is built: D'(i, j) = (D(i, j) + D(j, i)) / 2, which is symmetric and still metric "
     "(D'(i, k) ≤ D'(i, j) + D'(j, k) follows from adding the two triangle inequalities). Christofides plans on D' "
     "and the tour is then costed on the real one-way roads D, where the 1.5 guarantee no longer applies. "
     "Pure Euclidean instances (symmetric metrics) are used to test the guarantee directly.")

# ============================================================== SECTION 7
h("7  Experimental setup")
clo("Maps to PLO 5 (modern tool usage: simulation and testing).")
for e in env:
    bullet(e)
bullet(f"Pathfinding: V ∈ {{{', '.join(f'{s:,}' for s in SIZES)}}}, {REPS} random cities per size, "
       f"{int(len(pf[pf.algo == 'dijkstra']) / (len(SIZES) * REPS))} random s→t queries per city; plus one full SSSP per city.")
bullet(f"Dynamic routing: V ∈ {{{', '.join(f'{s:,}' for s in sorted(dyn.n.unique()))}}}, {dyn.rep.nunique()} "
       f"cities, {int(dyn.updates.iloc[0])} random traffic updates per city, each followed by a full Dijkstra "
       f"for the baseline.")
bullet(f"Allocation: R = {int(al.R.iloc[0])} routes, B ∈ {{{', '.join(str(b) for b in sorted(al.B.unique()))}}}, "
       f"{al.rep.nunique()} random instances per B (40 % threshold routes); B&B run up to "
       f"B = {int(al[al.method == 'bnb'].B.max())}.")
bullet(f"TSP exact: n = {tx.n.min()}…{tx.n.max()} stops, {tx.rep.nunique()} instances each of Euclidean and "
       f"city-asymmetric type; approximation on Euclidean n up to {ta.n.max()}.")
bullet("Time: time.perf_counter around each call (after gc.collect); memory: tracemalloc peak of a separate run; "
       "quality: cost relative to the optimum (or to the MST lower bound when the optimum is unknown). "
       "Plots show the median and inter-quartile band.")
bullet("Correctness: pytest suite (tests/) — shortest paths vs networkx, TSP vs brute force, allocation vs brute "
       "force, the NP reduction on random graphs, the integrated scenario and the Streamlit app.")

# ============================================================== SECTION 8
h("8  Results")
h("8.1  Pathfinding", 2)
g = pf.groupby(["algo", "n"]).agg(t=("time_s", "median"), e=("expanded", "median"),
                                    q=("cost_ratio", "mean"), qmax=("cost_ratio", "max")).reset_index()
rows = []
for n in SIZES:
    r = {a: g[(g.algo == a) & (g.n == n)].iloc[0] for a in ("dijkstra", "astar", "bfs", "dfs")}
    rows.append([f"{n:,}", ms(r["dijkstra"].t), ms(r["astar"].t), ms(r["bfs"].t), ms(r["dfs"].t),
                 f"{r['dijkstra'].e:.0f} / {r['astar'].e:.0f}",
                 f"{r['bfs'].q:.3f}", f"{r['dfs'].q:.2f}"])
table(["V", "Dijkstra ms", "A* ms", "BFS ms", "DFS ms", "expanded Dij / A*", "BFS cost/opt", "DFS cost/opt"],
      rows, widths=[1.6, 1.9, 1.6, 1.6, 1.6, 2.8, 2.1, 2.1])
caption_table("Median query time, median nodes expanded and mean cost ratio (1 = optimal). Source: "
              "results/pathfinding.csv.")
big = g[g.n == NMAX].set_index("algo")
astar_ok = (pf[pf.algo == "astar"].cost_ratio - 1).abs().max()
para(f"A* returned the optimal cost on every query (max deviation {astar_ok:.1e}) while expanding a median "
     f"{big.loc['astar'].e:.0f} nodes against {big.loc['dijkstra'].e:.0f} for Dijkstra at V = {NMAX:,} "
     f"({100 * (1 - big.loc['astar'].e / big.loc['dijkstra'].e):.0f} % fewer), making it "
     f"{big.loc['dijkstra'].t / big.loc['astar'].t:.1f}× faster in median. BFS paths cost on average "
     f"{100 * (big.loc['bfs'].q - 1):.1f} % more than optimal at this size (worst query {big.loc['bfs'].qmax:.2f}×) "
     f"and DFS paths {big.loc['dfs'].q:.1f}× the optimum, confirming that they are not weighted shortest paths.")
figure("pathfinding_runtime.png", "Pathfinding runtime vs city size (log–log).", 13)
figure("pathfinding_expanded.png", "Nodes expanded per query: the heuristic focuses A*.", 12)
figure("pathfinding_quality.png", "Weighted cost of the returned path relative to the optimum.", 12)
mem_big = pfm[pfm.n == NMAX].set_index("algo").peak_kib
para(f"Peak extra memory grows linearly with V (Figure {FIGNO[0] + 1}): at V = {NMAX:,} the full SSSP needs "
     f"{mem_big['dijkstra_sssp']:.0f} KiB (distance, parent and heap arrays), point-to-point Dijkstra "
     f"{mem_big['dijkstra']:.0f} KiB, A* {mem_big['astar']:.0f} KiB, BFS {mem_big['bfs']:.0f} KiB and DFS "
     f"{mem_big['dfs']:.0f} KiB.")
figure("pathfinding_memory.png", "Peak memory of one query (tracemalloc).", 12)

h("8.2  Dynamic re-routing", 2)
d = dyn.groupby("n").median(numeric_only=True)
rows = [[f"{n:,}", ms(r.dyn_per_update_s), ms(r.full_per_update_s),
         f"{r.full_per_update_s / r.dyn_per_update_s:.0f}×", f"{r.avg_affected:.1f}"] for n, r in d.iterrows()]
table(["V", "DP repair ms/update", "Full Dijkstra ms/update", "Speed-up", "Avg affected nodes"], rows,
      widths=[2.2, 3.6, 3.8, 2.4, 3.4])
caption_table("Median over cities; every repaired distance array was identical to the recomputed one "
              f"({int(dyn.identical.sum())}/{len(dyn)} runs). Source: results/dynamic.csv.")
_dfit = fit.set_index("algorithm").loc["DP repair per update", "measured_exponent"]
para(f"The repair cost grows much more slowly than recomputation (fitted exponent {_dfit:.2f} vs ≈ 1): it is "
     f"driven by the affected region, which grew only from {d.avg_affected.iloc[0]:.1f} to "
     f"{d.avg_affected.iloc[-1]:.1f} nodes per update across the sizes tested, while recomputation is linear-"
     f"logarithmic in V. The speed-up reaches "
     f"{(d.full_per_update_s / d.dyn_per_update_s).iloc[-1]:.0f}× at V = {d.index[-1]:,}. "
     "Figure " + str(FIGNO[0] + 2) + " shows a real re-route after a jam (same logic as the demo).")
figure("dynamic_runtime.png", "Time per traffic update: DP repair vs Dijkstra from scratch.", 12)
figure("reroute_demo.png", "Re-routing after a traffic jam on the current route (same logic as the demo).", 15.5)

h("8.3  Vehicle allocation", 2)
a = al.groupby(["method", "B"]).agg(t=("time_s", "median"), q=("quality", "mean"),
                                     qmin=("quality", "min"), w=("work", "median")).reset_index()
rows = []
for B in sorted(al.B.unique()):
    row = [B]
    for m_ in ("greedy", "dp", "bnb"):
        s = a[(a.method == m_) & (a.B == B)]
        row.append(ms(s.t.iloc[0]) if len(s) else "—")
    s = a[(a.method == "greedy") & (a.B == B)].iloc[0]
    row += [f"{s.q:.3f}", f"{s.qmin:.3f}"]
    rows.append(row)
table(["B", "Greedy ms", "DP ms", "B&B ms", "Greedy value / opt (mean)", "(worst)"], rows,
      widths=[1.2, 2.2, 2.2, 2.2, 4.0, 2.0])
caption_table("Median runtime and greedy quality. Source: results/allocation.csv.")
gq = al[al.method == "greedy"]
nsub = int((gq.quality < 1 - 1e-9).sum())
bb = al[al.method == "bnb"]
bb_ok = (bb.quality - 1).abs().max()
para(f"Greedy was sub-optimal on {nsub} of {len(gq)} random instances (worst {gq.quality.min():.3f} of optimal); "
     f"B&B always matched DP (max deviation {bb_ok:.1e}). Greedy is the fastest; DP grows with B², and B&B "
     "is fast for small fleets but grows quickly with B because its relaxation bound weakens as more buses "
     "are shared.")
figure("allocation.png", "Allocation runtime (left) and greedy quality relative to DP (right).", 15.5)

h("8.4  TSP: exact vs approximation", 2)
e = tx[tx.instance == "euclidean"].groupby(["method", "n"]).agg(t=("time_s", "median"),
                                                                 r=("ratio_to_opt", "mean")).reset_index()
rows = []
for n in sorted(tx.n.unique()):
    row = [n]
    for m_ in ("brute_force", "held_karp", "bnb", "nearest_neighbor", "christofides"):
        s = e[(e.method == m_) & (e.n == n)]
        row.append(ms(s.t.iloc[0]) if len(s) else "—")
    for m_ in ("nearest_neighbor", "christofides"):
        row.append(f"{e[(e.method == m_) & (e.n == n)].r.iloc[0]:.3f}")
    rows.append(row)
table(["n", "Brute ms", "Held–Karp ms", "B&B ms", "NN ms", "Christ. ms", "NN/opt", "Christ./opt"], rows,
      widths=[0.9, 1.9, 2.3, 1.9, 1.6, 1.9, 1.7, 2.0])
caption_table("Euclidean instances, median time and mean ratio to the optimum. Source: results/tsp_exact.csv.")
cx = tx[(tx.method == "christofides") & (tx.instance == "euclidean")]
cc = tx[(tx.method == "christofides") & (tx.instance == "city_asymmetric")]
nn_c = tx[(tx.method == "nearest_neighbor") & (tx.instance == "city_asymmetric")]
para(f"On symmetric Euclidean instances Christofides never exceeded {cx.ratio_to_opt.max():.3f}× the optimum "
     f"(bound 1.5). On the asymmetric city instances, the tour planned on the symmetrised metric and costed on "
     f"real roads averaged {cc.ratio_to_opt.mean():.3f}× (worst {cc.ratio_to_opt.max():.3f}×), and nearest "
     f"neighbour {nn_c.ratio_to_opt.mean():.3f}× (worst {nn_c.ratio_to_opt.max():.3f}×). The exact methods "
     "grow exponentially (Figure " + str(FIGNO[0] + 1) + ").")
figure("tsp_exact_runtime.png", "TSP runtime: exact methods grow exponentially, heuristics polynomially.", 12.5)
figure("tsp_quality_small.png", "Tour cost relative to the optimum on small instances.", 15.5)
tl = ta.groupby(["method", "n"]).agg(t=("time_s", "median"), r=("ratio_to_mst", "mean")).reset_index()
tN = ta.n.max()
cN = tl[(tl.method == "christofides") & (tl.n == tN)].iloc[0]
nN = tl[(tl.method == "nearest_neighbor") & (tl.n == tN)].iloc[0]
para(f"For large n the optimum is out of reach, so quality is reported against the MST lower bound (OPT ≥ MST). "
     f"At n = {tN}, Christofides took {ms(cN.t)} ms with cost/MST = {cN.r:.3f}; nearest neighbour took "
     f"{ms(nN.t)} ms with cost/MST = {nN.r:.3f}.")
figure("tsp_approx_large.png", "Approximation algorithms on larger instances.", 15.5)

# ============================================================== SECTION 9
h("9  Theoretical vs measured complexity")
clo("Maps to CLO 1 (asymptotic analysis) and PLO 5.")
para("For polynomial algorithms we fit log(time) = k · log(size) + c over the measured medians and compare k "
     "with the exponent predicted by the cost model evaluated on the same sizes (for Θ((V + E) log V) that is the "
     "slope of (V + E) log V, slightly above 1). For exponential algorithms we fit log(time) linearly in n and "
     "report the growth factor per extra city.")
rows = [[r.algorithm, r.theory, "—" if pd.isna(r.predicted_exponent) else f"{r.predicted_exponent:.2f}",
         f"{r.measured_exponent:.2f}", "" if pd.isna(r.note) else r.note] for r in fit.itertuples()]
table(["Algorithm", "Theory", "Predicted", "Measured", "Note"], rows, widths=[3.6, 4.4, 1.7, 1.7, 4.4], size=8)
caption_table("Theoretical vs measured growth. Source: results/complexity_fit.csv.")
para("**Discussion.** Where measured and predicted exponents differ, the reasons are visible in the data: "
     "(i) point-to-point searches stop early, so they explore only part of the graph and grow more slowly than "
     "the full-graph bound; (ii) at small sizes Python's constant per-call overhead dominates, flattening the "
     "curve; (iii) allocation DP is Θ(R · B · min(B, cap)) and greedy's inner scan stops at the first useful j, "
     "so their practical growth is below the worst case; (iv) Christofides' O(n³) is a worst-case bound for the "
     "blossom matching, which behaves much better on random Euclidean points; (v) branch-and-bound's growth per "
     "city is far below the n! worst case because of pruning, but it is still exponential. The DP repair is "
     "O(|Δ| log |Δ|): its small positive exponent comes from |Δ| itself growing slowly with V (longer trees give "
     "larger subtrees under a changed arc), not from a dependence on the whole graph.")

# ============================================================== SECTION 10
h("10  Trade-offs")
_cm = tx[tx.method == "christofides"].ratio_to_opt.mean()
_nm = tx[tx.method == "nearest_neighbor"].ratio_to_opt.mean()
bullet("**Time vs space.** Held–Karp is exponentially faster than brute force (Θ(n² 2ⁿ) vs Θ(n!)) but pays "
       "Θ(n 2ⁿ) memory; branch-and-bound uses only O(n) memory but its time is unpredictable. The dynamic "
       "router stores the shortest-path tree and child lists (Θ(V) extra) to buy per-update repair instead of "
       "full recomputation. The allocation DP keeps an R × B table only for reconstruction.")
bullet("**Exact vs approximation.** Exact TSP is practical up to roughly a dozen stops in Python; beyond that "
       "only heuristics scale. Christofides costs more time than nearest neighbour but gives a proven 1.5 "
       f"bound on symmetric metrics; in our measurements its mean ratio to the optimum was {_cm:.3f} vs "
       f"{_nm:.3f} for nearest neighbour, which has no guarantee.")
bullet("**Greedy vs optimal.** Greedy allocation is fastest and optimal under diminishing returns, but threshold "
       "effects (minimum headway) break concavity and greedy then loses passengers; DP is the reliable choice "
       "for fleet sizes in the hundreds.")
bullet("**Heuristic search.** A* needs coordinates and an admissible heuristic; the constraint w ≥ euclid had to "
       "be maintained by every traffic update for it to stay correct.")

# ============================================================== SECTION 11
h("11  Conclusion")
para("We designed, proved correct, implemented and measured a complete transport optimizer. The weighted directed "
     "graph model with the w ≥ euclid constraint supports both Dijkstra and an admissible A*, while BFS/DFS "
     "serve only as unweighted baselines. Treating shortest paths as a dynamic-programming table allows exact "
     "re-routing after traffic changes at a fraction of the cost of recomputation. Fleet allocation shows the "
     "classic greedy-vs-DP gap whenever benefits are non-concave, and the service tour illustrates "
     "NP-completeness in practice: exact methods are exponential, and approximation (with a guarantee on "
     "symmetric metrics) is required at scale. All claims are backed by the automated tests and by measured "
     "results generated by the repository's benchmark script. Possible extensions: time-dependent weights, "
     "multi-depot VRP with capacities, and contraction hierarchies for faster queries.")

# ============================================================== SECTION 12
h("12  CLO / PLO mapping")
table(["Outcome", "Description", "Where addressed"], [
    ["CLO 1", "Analyse asymptotic performance & correctness proofs",
     "§3 loop invariant (Dijkstra), A* admissibility; §4 DP repair proof; §5 exchange argument, DP induction, "
     "B&B bound; §6 Held–Karp recurrence, B&B bound, 1.5-approx proof; §9 theory vs measured"],
    ["CLO 2", "Implement major algorithms (graph, greedy, DP, approximation)",
     "src/scto: Dijkstra, A*, BFS, DFS, dynamic SSSP, greedy, DP, B&B, Held–Karp, NN, Christofides; tests/"],
    ["CLO 3", "Apply paradigms, explore NP-complete problems, evaluate trade-offs",
     "§2 integration; §5 greedy vs DP vs B&B; §6 NP-completeness reduction (code + proof); §10 trade-offs"],
    ["PLO 2", "Identifying and analysing real-world constraints",
     "§1 one-way streets, w ≥ euclid, dynamic weights, fleet limit, headway threshold"],
    ["PLO 3", "Designing a complex integrated optimizer",
     "§2 pipeline, optimizer.py, Streamlit demo re-routing live"],
    ["PLO 5", "Using software tools to simulate and test",
     "§7–§9 Python, networkx (validation), pytest, tracemalloc, matplotlib, Streamlit"],
], widths=[1.6, 5.0, 9.2])
caption_table("Mapping of report sections and code to course outcomes.")

h("References")
for ref in (
    "T. H. Cormen, C. E. Leiserson, R. L. Rivest, C. Stein, Introduction to Algorithms, 4th ed., MIT Press, 2022.",
    "E. W. Dijkstra, \"A note on two problems in connexion with graphs,\" Numerische Mathematik 1, 1959.",
    "P. E. Hart, N. J. Nilsson, B. Raphael, \"A formal basis for the heuristic determination of minimum cost "
    "paths,\" IEEE Trans. SSC 4(2), 1968.",
    "G. Ramalingam, T. Reps, \"An incremental algorithm for a generalization of the shortest-path problem,\" "
    "J. Algorithms 21, 1996.",
    "M. Held, R. M. Karp, \"A dynamic programming approach to sequencing problems,\" J. SIAM 10(1), 1962.",
    "N. Christofides, \"Worst-case analysis of a new heuristic for the travelling salesman problem,\" CMU, 1976.",
    "R. M. Karp, \"Reducibility among combinatorial problems,\" Complexity of Computer Computations, 1972.",
    "A. Hagberg, D. Schult, P. Swart, \"Exploring network structure, dynamics, and function using NetworkX,\" "
    "SciPy 2008.",
):
    numbered(ref)

# footer page numbers
for s in doc.sections:
    p = s.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        r = p.add_run()
        if kind:
            fc = OxmlElement("w:fldChar")
            fc.set(qn("w:fldCharType"), kind)
            r._r.append(fc)
        else:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = txt
            r._r.append(it)
        r.font.size = Pt(9)

zoom = doc.settings.element.find(qn("w:zoom"))
if zoom is not None and zoom.get(qn("w:percent")) is None:
    zoom.set(qn("w:percent"), "100")

out = ROOT / "report" / "Report.docx"
doc.save(out)
print(f"wrote {out}")
