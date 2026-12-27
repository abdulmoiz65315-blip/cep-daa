"""Build docs/SRS.docx (IEEE 830-style Software Requirements Specification) with UML diagrams.

1. Renders docs/diagrams/*.puml to PNG with PlantUML (downloads the jar into tools/ if missing; needs Java).
2. Measures the numbers quoted in the performance requirements (routing time, validation gap, tests).
3. Writes docs/SRS.docx.

Run:  python docs/build_srs.py
"""
from __future__ import annotations

import csv
import statistics
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT / "docs" / "diagrams"
PNG = DIAG / "png"
JAR = ROOT / "tools" / "plantuml.jar"
JAR_URL = "https://repo1.maven.org/maven2/net/sourceforge/plantuml/plantuml/1.2023.13/plantuml-1.2023.13.jar"
sys.path.insert(0, str(ROOT / "src"))

from scto.pakistan import PakistanNetwork  # noqa: E402
from scto.pathfinding import dijkstra_all  # noqa: E402


# ------------------------------------------------------------- diagrams
def render_diagrams() -> None:
    if not JAR.exists():
        JAR.parent.mkdir(exist_ok=True)
        print("downloading PlantUML ...")
        urllib.request.urlretrieve(JAR_URL, JAR)
    subprocess.run(["java", "-jar", str(JAR), "-tpng", "-o", "png", "*.puml"], cwd=DIAG, check=True)


# ------------------------------------------------------------- measurements
def measure():
    net = PakistanNetwork()
    m = {"cities": len(net.names), "arcs": len(net.km), "segments": len(net.segments()),
         "provinces": Counter(net.province.values())}
    pairs = [(a, b) for a in net.names for b in net.names if a != b]
    m["pairs"] = len(pairs)
    for metric in ("distance", "time"):
        t0 = time.perf_counter()
        exp_a = [net.route(a, b, metric, "astar").expanded for a, b in pairs]
        ta = (time.perf_counter() - t0) / len(pairs)
        t0 = time.perf_counter()
        exp_d = [net.route(a, b, metric, "dijkstra").expanded for a, b in pairs]
        td = (time.perf_counter() - t0) / len(pairs)
        m[metric] = dict(astar_ms=ta * 1e3, dijkstra_ms=td * 1e3, astar_exp=statistics.mean(exp_a),
                         dijkstra_exp=statistics.mean(exp_d))
    gaps_km, gaps_h = [], []
    for (a, b), (km, h) in net.validation.items():
        gaps_km.append(net.route(a, b, "distance").km / km - 1)
        gaps_h.append(net.route(a, b, "time").hours / h - 1)
    m["val_n"] = len(gaps_km)
    m["gap_km_mean"], m["gap_km_max"] = statistics.mean(gaps_km) * 100, max(gaps_km) * 100
    m["gap_h_mean"], m["gap_h_max"] = statistics.mean(gaps_h) * 100, max(gaps_h) * 100
    qk = net.route("Quetta", "Karachi", "distance")
    qt = net.route("Quetta", "Karachi", "time")
    m["qk"] = qk
    m["qt"] = qt
    m["qk_ref"] = net.validation.get(("Quetta", "Karachi"))
    # closure: close the first leg of the Quetta-Karachi route and time DP repair vs full Dijkstra
    tr = net.tree("Quetta", "distance")
    a, b = qk.cities[1], qk.cities[2]
    t0 = time.perf_counter()
    net.set_closed(qk.cities[0], qk.cities[1], True, trees=[tr])
    m["repair_ms"] = (time.perf_counter() - t0) * 1e3
    t0 = time.perf_counter()
    dijkstra_all(net.graphs["distance"], net.index["Quetta"])
    m["full_ms"] = (time.perf_counter() - t0) * 1e3
    m["closed_leg"] = (qk.cities[0], qk.cities[1])
    m["qk_closed"] = net.route("Quetta", "Karachi", "distance")
    del a, b
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT,
                         capture_output=True, text=True)
    m["tests"] = sum(1 for line in out.stdout.splitlines() if "::" in line)
    return m


# ----------------------------------------------------------------- docx kit
ACCENT, INK2 = RGBColor(0x1B, 0x64, 0xBE), RGBColor(0x66, 0x66, 0x66)
doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
sec.left_margin = sec.right_margin = Cm(2.3)
sec.top_margin = sec.bottom_margin = Cm(2.2)
doc.styles["Normal"].font.name = "Calibri"
doc.styles["Normal"].font.size = Pt(11)
doc.styles["Normal"].paragraph_format.space_after = Pt(5)
for lvl, size in ((1, 15), (2, 12.5), (3, 11)):
    h = doc.styles[f"Heading {lvl}"]
    h.font.name, h.font.size, h.font.bold = "Calibri", Pt(size), True
    h.font.color.rgb = ACCENT if lvl == 1 else RGBColor(0x19, 0x19, 0x19)
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(12 if lvl == 1 else 8), Pt(4)
    rpr = h.element.get_or_add_rPr()
    f = rpr.find(qn("w:rFonts"))
    if f is None:
        f = OxmlElement("w:rFonts")
        rpr.append(f)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        f.set(qn(a), "Calibri")

_TC_AFTER = {qn(f"w:{t}") for t in ("noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark")}


def shade(tcpr, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    for child in tcpr:
        if child.tag in _TC_AFTER:
            child.addprevious(shd)
            return
    tcpr.append(shd)


def rich(p, text, size=None, italic=False, color=None):
    for i, part in enumerate(text.split("**")):
        if part:
            r = p.add_run(part)
            r.bold = i % 2 == 1
            r.italic = italic
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color


def para(text="", size=None, italic=False, color=None, align=None, after=None):
    p = doc.add_paragraph()
    rich(p, text, size, italic, color)
    if align is not None:
        p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def bullet(text):
    p = doc.add_paragraph(style="List Bullet")
    rich(p, text)
    p.paragraph_format.space_after = Pt(2)


def h(text, lvl=1):
    doc.add_heading(text, level=lvl)


TAB = [0]
FIG = [0]


def table(header, rows, widths, size=9, caption=None):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, x in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(x))
        r.bold, r.font.size = True, Pt(size)
        shade(c._tc.get_or_add_tcPr(), "DCE9F8")
    for row in rows:
        cells = t.add_row().cells
        for i, x in enumerate(row):
            cells[i].text = ""
            rich(cells[i].paragraphs[0], str(x), size)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
            row.cells[i].paragraphs[0].paragraph_format.space_after = Pt(0)
    if caption:
        TAB[0] += 1
        para(f"Table {TAB[0]}. {caption}", 9, color=INK2, after=8)
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)


def figure(name, caption, width=16.0):
    FIG[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    from PIL import Image

    with Image.open(PNG / name) as im:
        w_px, h_px = im.size
    max_h = 21.0  # cm: keep every figure on one A4 page together with its caption
    if width * h_px / w_px > max_h:
        width = max_h * w_px / h_px
    p.add_run().add_picture(str(PNG / name), width=Cm(width))
    para(f"Figure {FIG[0]}. {caption}", 9, color=INK2, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)


def pagebreak():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def use_case(uc_id, name, actor, pre, main, alt, post, reqs):
    h(f"{uc_id}  {name}", 3)
    table(["Field", "Description"], [
        ["Primary actor", actor], ["Preconditions", pre],
        ["Main flow", "\n".join(f"{i + 1}. {s}" for i, s in enumerate(main))],
        ["Alternate flows", "\n".join(alt)], ["Postconditions", post], ["Requirements", reqs]],
        [3.2, 13.2])


# ======================================================================
def build(m):
    # ---------------------------------------------------------- title page
    for _ in range(3):
        para("")
    para("Software Requirements Specification", 13, color=INK2, align=WD_ALIGN_PARAGRAPH.CENTER)
    p = para("Smart City Transportation Optimizer", 24, align=WD_ALIGN_PARAGRAPH.CENTER)
    p.runs[0].bold = True
    para("including Pakistan inter-city route finder", 14, align=WD_ALIGN_PARAGRAPH.CENTER, after=30)
    para("Version 1.1  ·  IEEE 830 / ISO/IEC/IEEE 29148 structure", 11, color=INK2,
         align=WD_ALIGN_PARAGRAPH.CENTER, after=30)
    para("**Prepared by**", 12, align=WD_ALIGN_PARAGRAPH.CENTER, after=4)
    table(["Name", "Roll number"],
          [["Abdul Moiz", "65315"], ["Znaira Khan", " "], ["Aqsa", " "]], [7.0, 5.0], size=11)
    for lab, val in (("Course", "Design and Analysis of Algorithms (DAA)"),
                     ("Instructor", "Ma'am Imra"),
                     ("University", "_" * 30),
                     ("Date", "28 December 2026")):
        para(f"**{lab}:**  {val}", 12, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
    pagebreak()
    h("Revision history")
    table(["Version", "Change"], [["1.0", "Algorithms, integrated optimizer, synthetic city demo"],
                                  ["1.1", "Pakistan inter-city route finder (real OpenStreetMap data), road "
                                          "closures, SRS with UML diagrams"]], [2.5, 13.9])
    h("Contents")
    for line in ("1 Introduction", "2 Overall description", "3 External interface requirements",
                 "4 Functional requirements", "5 Non-functional requirements", "6 Use case model",
                 "7 System models (UML, DFD, ERD)", "8 Data dictionary", "9 Requirements traceability",
                 "Appendix A: Pakistan dataset"):
        para(line, after=1)
    pagebreak()

    # ------------------------------------------------------------- 1
    h("1  Introduction")
    h("1.1  Purpose", 2)
    para("This document specifies the requirements of the Smart City Transportation Optimizer. It is written for "
         "the course instructor and evaluators, for the developer, and for anyone who will extend the system. "
         "It defines what the system does, under which constraints, and how each requirement is verified.")
    h("1.2  Scope", 2)
    para("The system (a) finds best routes on a road network with Dijkstra and A*, with BFS and DFS as "
         "baselines; (b) keeps routes optimal when traffic changes or roads close, using a dynamic-programming "
         "repair of the shortest-path tree; (c) allocates buses to routes with greedy, dynamic programming and "
         "branch-and-bound; (d) plans a service-vehicle tour (TSP) exactly and approximately; and (e) answers "
         f"route queries between **{m['cities']} Pakistani cities**, for example Quetta to Karachi, on real "
         "OpenStreetMap road data. It runs locally on a laptop; it is not a live navigation service and does "
         "not use live traffic feeds.")
    h("1.3  Definitions and acronyms", 2)
    table(["Term", "Meaning"], [
        ["A*", "Best-first search ordered by f = g + h, with heuristic h"],
        ["Admissible heuristic", "h(v) never exceeds the true remaining cost to the target"],
        ["Arc / segment", "Directed road between two nodes; a two-way road is two arcs"],
        ["DP repair", "Dynamic-programming update of shortest-path distances after a weight change"],
        ["Great-circle distance", "Shortest distance over the Earth's surface between two coordinates"],
        ["OSRM", "Open Source Routing Machine, a routing engine on OpenStreetMap data"],
        ["Nominatim", "OpenStreetMap geocoder (place name → coordinates)"],
        ["SSSP", "Single-source shortest paths"],
        ["TSP", "Travelling Salesman Problem"],
        ["UC / FR / NFR", "Use case / functional requirement / non-functional requirement"]], [4.2, 12.2])
    h("1.4  References", 2)
    for r in ("IEEE Std 830-1998, Recommended Practice for Software Requirements Specifications; ISO/IEC/IEEE "
              "29148:2018.", "Project brief: Complex Engineering Problem, Design and Analysis of Algorithms.",
              "Project report (report/Report.docx): algorithm design, proofs and measured results.",
              "OpenStreetMap contributors; Nominatim; OSRM (project-osrm.org).",
              "Cormen et al., Introduction to Algorithms, 4th ed., MIT Press, 2022."):
        bullet(r)
    h("1.5  Overview", 2)
    para("Section 2 describes the product and its users; sections 3–5 list the requirements; section 6 gives "
         "the use cases; section 7 gives the UML, DFD and ER models; sections 8–9 give the data dictionary and "
         "the traceability matrix from requirements to code and tests.")

    # ------------------------------------------------------------- 2
    h("2  Overall description")
    h("2.1  Product perspective", 2)
    para("The product is a self-contained Python package (scto) with a Streamlit web interface, command-line "
         "tools, a test suite and a benchmark suite. The only external systems are OpenStreetMap services, used "
         "once to build the Pakistan dataset, and an optional map-tile server for the background map. "
         "Figure 1 shows the context.")
    figure("dfd0.png", "Context diagram (DFD level 0).", 15.5)
    h("2.2  Product functions", 2)
    for f_ in ("Find the best route between any two of the supported Pakistani cities, by shortest distance or "
               "fastest time, and show it on a map with a leg-by-leg table.",
               "Compare A*, Dijkstra, BFS and DFS on the same query.",
               "Close or reopen roads and re-route with the DP repair; report repair time against recomputation.",
               "Generate seeded synthetic cities, simulate traffic jams and re-route live.",
               "Allocate a bus fleet to routes (greedy, DP, branch-and-bound) using current travel times.",
               "Plan a service-vehicle tour (branch-and-bound, Held–Karp, nearest neighbour, Christofides).",
               "Run benchmarks and regenerate the report and slides from measured data."):
        bullet(f_)
    h("2.3  User classes and characteristics", 2)
    table(["User class", "Description", "Main use cases"], [
        ["Commuter / traveller", "Any user; no technical knowledge needed", "UC-1, UC-2, UC-3, UC-4"],
        ["Traffic controller", "Reports road closures and congestion", "UC-5, UC-6, UC-8"],
        ["Transport planner", "Plans fleet and service tours", "UC-7, UC-9, UC-10"],
        ["Evaluator / instructor", "Checks correctness and performance", "UC-4, UC-11, UC-12"]],
        [3.6, 7.0, 5.8], caption="User classes.")
    h("2.4  Operating environment", 2)
    para("Windows 10/11, Linux or macOS; Python 3.10 or later in a virtual environment; dependencies in "
         "requirements.txt (networkx, numpy, pandas, matplotlib, streamlit, pydeck, pytest, python-docx, "
         "python-pptx); a modern web browser. Java 8+ is needed only to re-render the UML diagrams.")
    h("2.5  Design and implementation constraints", 2)
    for c in ("All edge weights are non-negative (travel time or distance).",
              "For the A* heuristic to be admissible, every arc must satisfy w(u, v) ≥ straight-line or "
              "great-circle distance (distance metric), or hours(u, v) ≥ great-circle(u, v) / V_MAX (time metric).",
              "Christofides' guarantee needs a symmetric metric; the asymmetric road matrix is symmetrised first.",
              "The routing algorithms are implemented by the project; networkx is used only to verify results "
              "and for the minimum-weight matching step in Christofides.",
              "No result may be invented: all reported numbers come from running the code."):
        bullet(c)
    h("2.6  Assumptions and dependencies", 2)
    for a in ("The Pakistan network includes the main national highways and motorways between the supported "
              "cities; smaller roads are represented only through the OSRM distance of each segment.",
              "Road km and driving hours are OSRM estimates for normal conditions, not live traffic.",
              "The background map needs internet; routing works offline from the CSV files."):
        bullet(a)

    # ------------------------------------------------------------- 3
    h("3  External interface requirements")
    h("3.1  User interfaces", 2)
    table(["Screen", "Elements"], [
        ["Synthetic city (main page)", "Sidebar: city size, seed, from/to node, algorithm, 'Jam my route', "
         "'Random traffic', 'Clear all traffic'. Main: map, metrics, algorithm table, bus allocation, "
         "service tour"],
        ["Pakistan routes page", "From and To drop-downs (all cities), criterion (distance / time), road "
         "closure multi-select; map with route, metrics (km, time, cities on the way, cities expanded), "
         "highways used, leg table, algorithm comparison, OSRM reference"],
        ["Command line", "python -m scto.pakistan <from> <to> --by distance|time; "
         "python -m scto.optimizer; benchmarks/run_benchmarks.py"]], [4.2, 12.2])
    h("3.2  Software interfaces", 2)
    table(["Interface", "Direction", "Use"], [
        ["Nominatim HTTP API", "out (one-time)", "City coordinates, max 1 request/s"],
        ["OSRM route API", "out (one-time)", "Road km and hours per segment and validation routes"],
        ["CSV files in data/", "in", "Offline dataset used at run time"],
        ["Map tiles (Carto via pydeck)", "out (optional)", "Background map only"]], [5.0, 3.4, 8.0])
    h("3.3  Hardware and communication interfaces", 2)
    para("Any laptop able to run Python 3; no special hardware. The Streamlit server listens on "
         "http://localhost:8501 (HTTP).")

    # ------------------------------------------------------------- 4
    h("4  Functional requirements")
    para("Priority: H = must have, M = should have. Verification: T = automated test, D = demonstration, "
         "I = inspection.")
    fr = [
        ("FR-1", "Represent a road network as a weighted directed graph (adjacency lists).", "H", "T"),
        ("FR-2", "Generate a reproducible, strongly connected synthetic city from (n, seed).", "H", "T"),
        ("FR-3", "Compute shortest paths with Dijkstra (point-to-point and single-source).", "H", "T"),
        ("FR-4", "Compute shortest paths with A* using an admissible, consistent heuristic.", "H", "T"),
        ("FR-5", "Provide BFS and DFS paths and label them as not weighted-optimal.", "H", "T"),
        ("FR-6", "Load the Pakistan dataset (cities, highway segments) from CSV.", "H", "T"),
        ("FR-7", "Let the user select any source and destination city from the full list.", "H", "D"),
        ("FR-8", "Optimise a Pakistan route by distance (km) or by driving time (hours).", "H", "T"),
        ("FR-9", "Show the route on a map with total km, hours, cities on the way and highways used.", "H", "D"),
        ("FR-10", "Show a leg-by-leg table (from, to, highway, km, hours, cumulative km).", "M", "D"),
        ("FR-11", "Compare A*, Dijkstra, BFS and DFS for the selected query.", "M", "T"),
        ("FR-12", "Close and reopen road segments; closed roads must not be used by any algorithm.", "H", "T"),
        ("FR-13", "Re-route after weight changes with the DP repair and verify against full Dijkstra.", "H", "T"),
        ("FR-14", "Report the OSRM reference route for validation pairs.", "M", "T"),
        ("FR-15", "Simulate traffic jams on the synthetic city and re-route live.", "H", "T"),
        ("FR-16", "Allocate B buses to R routes with greedy, DP and branch-and-bound.", "H", "T"),
        ("FR-17", "Plan a service tour exactly (B&B, Held–Karp) and approximately (NN, Christofides).", "H", "T"),
        ("FR-18", "Demonstrate HAM-CYCLE ≤p decision-TSP in code.", "M", "T"),
        ("FR-19", "Integrate routing, traffic, allocation and tour planning in one optimizer.", "H", "T"),
        ("FR-20", "Benchmark runtime, memory and quality across sizes; save CSVs and figures.", "H", "I"),
        ("FR-21", "Regenerate the report, slides and this SRS from measured results.", "M", "I"),
    ]
    table(["ID", "Requirement", "Pri.", "Ver."], fr, [1.4, 12.6, 1.1, 1.3], caption="Functional requirements.")

    # ------------------------------------------------------------- 5
    h("5  Non-functional requirements")
    d, t = m["distance"], m["time"]
    nfr = [
        ("NFR-1 Performance", f"A Pakistan route query shall answer in under 50 ms. Measured over all "
         f"{m['pairs']:,} ordered city pairs: A* {d['astar_ms']:.2f} ms (distance) and {t['astar_ms']:.2f} ms "
         f"(time) on average; Dijkstra {d['dijkstra_ms']:.2f} ms and {t['dijkstra_ms']:.2f} ms."),
        ("NFR-2 Efficiency", f"A* shall expand fewer cities than Dijkstra on average. Measured: "
         f"{d['astar_exp']:.1f} vs {d['dijkstra_exp']:.1f} (distance), {t['astar_exp']:.1f} vs "
         f"{t['dijkstra_exp']:.1f} (time)."),
        ("NFR-3 Re-routing", f"A road closure shall be applied with the DP repair faster than recomputation. "
         f"Measured example (close {m['closed_leg'][0]} – {m['closed_leg'][1]}): repair {m['repair_ms']:.3f} ms "
         f"for 4 arc updates vs {m['full_ms']:.3f} ms for one full Dijkstra."),
        ("NFR-4 Correctness", "Dijkstra and A* results shall equal networkx shortest paths; DP-repaired "
         "distances shall equal a fresh Dijkstra; exact TSP shall equal brute force. "
         f"Verified by the automated suite ({m['tests']} tests)."),
        ("NFR-5 Accuracy of the Pakistan network", f"Our fastest route on the highway network is compared with "
         f"OSRM's own fastest door-to-door route for {m['val_n']} city pairs: mean time gap "
         f"{m['gap_h_mean']:+.1f}% (max {m['gap_h_max']:+.1f}%). Our shortest-distance route differs from OSRM's "
         f"fastest route by {m['gap_km_mean']:+.1f}% in km on average (it can be negative, because OSRM's "
         f"reference minimises time, not distance)."),
        ("NFR-6 Usability", "A first-time user shall get a route with two selections and no typing."),
        ("NFR-7 Portability", "The system shall run from a clean virtual environment with the commands in "
         "README.md on Windows, Linux and macOS."),
        ("NFR-8 Availability offline", "Routing shall work without internet once data/*.csv exist."),
        ("NFR-9 Maintainability", "Algorithms are separated into modules (graph, pathfinding, dynamic, "
         "allocation, tsp, pakistan, optimizer); every module has tests."),
        ("NFR-10 Data provenance", "Every dataset value records its source (Nominatim or OSRM)."),
        ("NFR-11 Privacy", "No personal data is collected or sent; only place names and coordinates are sent "
         "to OpenStreetMap services during the one-time dataset build."),
    ]
    table(["Requirement", "Statement and measured value"], nfr, [3.8, 12.6],
          caption="Non-functional requirements (values measured by docs/build_srs.py).")

    # ------------------------------------------------------------- 6
    h("6  Use case model")
    figure("use_case.png", "Use case diagram.", 16.4)
    qk, qt = m["qk"], m["qt"]
    ref = m["qk_ref"]
    use_case("UC-1", "Find best route between two Pakistani cities", "Commuter",
             "Dataset loaded; the Pakistan Routes page is open.",
             ["User selects From (e.g. Quetta) and To (e.g. Karachi).",
              "User selects the criterion: shortest distance or fastest time (UC-2).",
              "System runs A* with the great-circle heuristic on the corresponding graph.",
              "System shows the route on the map, total km and time, cities on the way, highways and the leg "
              "table (UC-3)."],
             ["A1: From = To → the system asks for two different cities.",
              "A2: no open road (all connections closed) → the system reports that no route exists."],
             f"Route displayed. Example (measured): Quetta → Karachi by distance = {qk.km:,.0f} km, "
             f"{qk.hours:.1f} h via {', '.join(qk.cities[1:-1])}"
             + (f"; OSRM reference {ref[0]:,.0f} km." if ref else "."),
             "FR-6, FR-7, FR-8, FR-9, FR-10")
    use_case("UC-5 / UC-6", "Close a road and re-route", "Traffic controller",
             "A route is displayed.",
             ["Controller selects one or more road segments to close.",
              "System sets their weights to infinity in both directions and both metrics.",
              "System repairs the shortest-path tree with the DP repair and checks it against a full Dijkstra.",
              "System shows the new route, the old route length, and DP vs full timing."],
             ["A1: the closed road is not on any shortest path → the route does not change.",
              "A2: reopening a road restores its weight and repairs again."],
             f"New optimal route shown. Example: closing {m['closed_leg'][0]} – {m['closed_leg'][1]} changes "
             f"Quetta → Karachi to {m['qk_closed'].km:,.0f} km via {', '.join(m['qk_closed'].cities[1:-1])}.",
             "FR-12, FR-13")
    use_case("UC-9", "Allocate buses to routes", "Transport planner",
             "Synthetic city with depot and hubs; fleet size B.",
             ["System computes round-trip times from current (repaired) distances.",
              "System builds benefit tables with the 30-minute headway threshold.",
              "System runs greedy, DP and branch-and-bound and shows all three."],
             ["A1: traffic event → round trips change → allocation recomputed."],
             "Allocation per route and passengers/hour shown for each method.", "FR-16, FR-19")
    use_case("UC-10", "Plan service-vehicle tour", "Transport planner",
             "Depot and hubs known.",
             ["System builds the asymmetric shortest-path distance matrix over the stops.",
              "System runs exact branch-and-bound (≤ 11 stops) and nearest neighbour.",
              "System symmetrises the matrix and runs Christofides; the tour is costed on real roads."],
             ["A1: more than 11 stops → only the approximations are run."],
             "Tours and costs shown for each method.", "FR-17, FR-18")

    # ------------------------------------------------------------- 7
    h("7  System models")
    h("7.1  Class diagram", 2)
    figure("class.png", "Class diagram of the scto package.", 16.4)
    h("7.2  Sequence diagrams", 2)
    figure("seq_route.png", "Sequence: find best route (UC-1).", 15.0)
    figure("seq_closure.png", "Sequence: close a road and re-route (UC-5/UC-6).", 15.5)
    figure("seq_optimizer.png", "Sequence: integrated optimizer after a traffic event.", 14.0)
    h("7.3  Activity diagram", 2)
    figure("activity_route.png", "Activity: route search with A*.", 10.5)
    h("7.4  State diagram", 2)
    figure("state_road.png", "State: a road segment under traffic and closures.", 13.0)
    h("7.5  Component and deployment diagrams", 2)
    figure("component.png", "Component diagram.", 16.0)
    figure("deployment.png", "Deployment diagram.", 14.5)
    h("7.6  Data flow diagram (level 1)", 2)
    figure("dfd1.png", "DFD level 1.", 13.0)
    h("7.7  Entity-relationship diagram", 2)
    para("The system stores its data in CSV files and in memory, not in a database server. The ERD gives the "
         "logical data model: the left part is the Pakistan dataset and route queries, the right part is the "
         "synthetic city, traffic, fleet and tour data.")
    figure("erd.png", "Entity-relationship diagram (crow's-foot notation).", 16.4)

    # ------------------------------------------------------------- 8
    h("8  Data dictionary")
    table(["Entity.attribute", "Type", "Description / source"], [
        ["CITY.name", "text", "City name (unique)"], ["CITY.province_name", "text", "Province or territory"],
        ["CITY.lat, CITY.lon", "real", "WGS-84 degrees, OpenStreetMap Nominatim"],
        ["ROAD_SEGMENT.src/dst", "int", "Directed segment endpoints (both directions stored)"],
        ["ROAD_SEGMENT.highway_label", "text", "National highway / motorway / road name"],
        ["ROAD_SEGMENT.distance_km", "real", "OSRM road distance, max(OSRM km, great-circle km)"],
        ["ROAD_SEGMENT.duration_h", "real", "OSRM driving time in hours"],
        ["ROAD_SEGMENT.is_closed", "bool", "Closure set by the user (weight = ∞ while closed)"],
        ["OSRM_REFERENCE.*", "real", "OSRM door-to-door best route for validation pairs"],
        ["ROUTE_QUERY.criterion", "enum", "distance or time"],
        ["ROAD.base_weight / weight", "real", "Synthetic city: free-flow cost / current cost (≥ base)"],
        ["BUS_ROUTE.demand_pax_h", "int", "Passengers per hour wanting the route"],
        ["ALLOCATION.buses", "int", "Buses given to the route by the method"],
        ["SERVICE_TOUR.cost", "real", "Tour cost on real (asymmetric) roads"]], [4.6, 1.6, 10.2],
        caption="Data dictionary.")

    # ------------------------------------------------------------- 9
    h("9  Requirements traceability matrix")
    table(["Req.", "Module(s)", "Verified by"], [
        ["FR-1, FR-2", "graph.py", "tests/test_graph_pathfinding.py"],
        ["FR-3 – FR-5", "pathfinding.py", "tests/test_graph_pathfinding.py (vs networkx)"],
        ["FR-6 – FR-11, FR-14", "pakistan.py, app/pages/Pakistan_Routes.py", "tests/test_pakistan.py, demo"],
        ["FR-12, FR-13", "dynamic.py, pakistan.py", "tests/test_dynamic.py, tests/test_pakistan.py"],
        ["FR-15", "app/streamlit_app.py", "tests/test_app.py"],
        ["FR-16", "allocation.py", "tests/test_allocation.py (vs brute force)"],
        ["FR-17, FR-18", "tsp.py, np_reduction.py", "tests/test_tsp.py (vs brute force)"],
        ["FR-19", "optimizer.py", "tests/test_optimizer.py"],
        ["FR-20", "benchmarks/run_benchmarks.py", "results/*.csv, results/figures"],
        ["FR-21", "report/, presentation/, docs/build_srs.py", "generated documents"],
        ["NFR-1 – NFR-5", "pakistan.py, dynamic.py", "measured in this document; tests"]],
        [3.4, 6.4, 6.6], caption="Traceability from requirements to code and tests.")

    # ------------------------------------------------------------- appendix
    h("Appendix A: Pakistan dataset")
    para(f"{m['cities']} cities, {m['segments']} highway segments ({m['arcs']} directed arcs). Coordinates from "
         "OpenStreetMap Nominatim; road km and hours from OSRM; built by data/build_pakistan_dataset.py.")
    table(["Province / territory", "Cities"], [[p_, n_] for p_, n_ in sorted(m["provinces"].items())],
          [8.0, 3.0], caption="Cities per province or territory.")
    with open(ROOT / "data" / "pakistan_cities.csv", encoding="utf-8") as f:
        names = [r["name"] for r in csv.DictReader(f)]
    para("Cities: " + ", ".join(sorted(names)) + ".", 9)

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
    zoom = doc.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")
    out = ROOT / "docs" / "SRS.docx"
    doc.save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    render_diagrams()
    build(measure())
