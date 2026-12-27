"""Streamlit page: best route between any two Pakistani cities (real highway data).

Opened from the sidebar of:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import pydeck as pdk
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from scto.pakistan import PakistanNetwork  # noqa: E402
from scto.pakistan_map import build_deck  # noqa: E402
from scto.pathfinding import dijkstra_all  # noqa: E402

st.set_page_config(page_title="Pakistan city-to-city routes", layout="wide")



# Each browser session gets its own network copy (closures are per session)
if "pk_net" not in st.session_state:
    st.session_state.pk_net = PakistanNetwork()
    st.session_state.pk_trees = {}
    st.session_state.pk_last = None
net: PakistanNetwork = st.session_state.pk_net
names = sorted(net.names)

st.title("Pakistan: best route between any two cities")
st.caption(f"{len(net.names)} cities, {len(net.km)} directed highway segments. Coordinates: OpenStreetMap "
           "Nominatim. Road km and driving hours: OSRM (OpenStreetMap). Routing: this project's own "
           "A*, Dijkstra, BFS and DFS, and the DP repair when roads close.")

c1, c2, c3 = st.columns([2, 2, 2])
src = c1.selectbox("From", names, index=names.index("Quetta"))
dst = c2.selectbox("To", names, index=names.index("Karachi"))
metric = c3.radio("Optimise by", ["distance", "time"], horizontal=True,
                  format_func=lambda m: "Shortest distance (km)" if m == "distance" else "Fastest time (hours)")

seg_labels = {f"{a} – {b}  ({hw})": (a, b) for a, b, hw in net.segments()}
closed_now = [lab for lab, (a, b) in seg_labels.items()
              if (min(net.index[a], net.index[b]), max(net.index[a], net.index[b])) in net.closed]
closures = st.multiselect("Close roads (flood, accident, protest): the route is repaired with the DP algorithm",
                          sorted(seg_labels), default=closed_now)

# keep one shortest-path tree per (source, metric); apply closure changes with the DP repair
key = (src, metric)
trees = st.session_state.pk_trees
if key not in trees:
    trees.clear()
    trees[key] = net.tree(src, metric)
tree = trees[key]
want = {seg_labels[l] for l in closures}
have = {(net.names[u], net.names[v]) for u, v in net.closed}
want_keys = {(min(net.index[a], net.index[b]), max(net.index[a], net.index[b])) for a, b in want}
changes = [(a, b, True) for a, b in want if (min(net.index[a], net.index[b]),
                                              max(net.index[a], net.index[b])) not in net.closed]
changes += [(a, b, False) for a, b in have if (min(net.index[a], net.index[b]),
                                                max(net.index[a], net.index[b])) not in want_keys]
if changes:
    before = net.tree_route(tree, dst, metric)
    t0 = time.perf_counter()
    for a, b, closed in changes:
        net.set_closed(a, b, closed, trees=[tree])
    t_dp = time.perf_counter() - t0
    t0 = time.perf_counter()
    ref, _, _ = dijkstra_all(net.graphs[metric], net.index[src])
    t_full = time.perf_counter() - t0
    same = all((math.isinf(x) and math.isinf(y)) or abs(x - y) < 1e-9 for x, y in zip(tree.dist, ref))
    st.session_state.pk_last = dict(before=before, n=len(changes), t_dp=t_dp, t_full=t_full, same=same)

if src == dst:
    st.info("Choose two different cities.")
    st.stop()

best = net.route(src, dst, metric, "astar")
repaired = net.tree_route(tree, dst, metric)

if not best.found:
    st.error(f"No open road from {src} to {dst} with the selected closures.")
else:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Distance", f"{best.km:,.0f} km")
    m2.metric("Driving time", f"{int(best.hours)} h {round((best.hours % 1) * 60):02d} min")
    m3.metric("Cities on the way", len(best.cities) - 2)
    m4.metric("Cities expanded by A*", best.expanded)
    st.markdown("**Route:** " + " → ".join(best.cities))
    st.markdown("**Highways:** " + " → ".join(best.highways))
    if (src, dst) in net.validation and not net.closed:
        km, h = net.validation[(src, dst)]
        val = best.km if metric == "distance" else best.hours
        ref_v = km if metric == "distance" else h
        note = ("" if metric == "time" else " (OSRM minimises time, so a shorter-distance route can be "
                "below it)")
        st.caption(f"Reference: OSRM's own fastest door-to-door route is {km:,.0f} km / {h:.1f} h. "
                   f"Our route is {100 * (val / ref_v - 1):+.1f}% in "
                   f"{'distance' if metric == 'distance' else 'time'} compared to it{note}.")
    last = st.session_state.pk_last
    if last and net.closed:
        msg = (f"{last['n']} road change(s) applied. The DP repair took {last['t_dp'] * 1e3:.3f} ms vs "
               f"{last['t_full'] * 1e3:.3f} ms for Dijkstra from scratch. Same distances: {last['same']}.")
        if last["before"].found and last["before"].cities != repaired.cities:
            msg += (f" The route changed: it was {last['before'].km:,.0f} km / {last['before'].hours:.1f} h "
                    f"via {', '.join(last['before'].cities[1:-1]) or 'direct'}.")
        st.success(msg)
    if repaired.found and abs((repaired.km if metric == "distance" else repaired.hours)
                              - (best.km if metric == "distance" else best.hours)) > 1e-6:
        st.warning("Internal check failed: DP-repaired tree and A* disagree.")

left, right = st.columns([3, 2])
with left:
    view_mode = st.radio("Map style", ["Road map", "Light", "Dark"], horizontal=True,
                         label_visibility="collapsed")
    style = {"Road map": pdk.map_styles.CARTO_ROAD, "Light": pdk.map_styles.CARTO_LIGHT,
             "Dark": pdk.map_styles.CARTO_DARK}[view_mode]
    st.pydeck_chart(build_deck(net, best, src, dst, style), height=640)
    st.caption("Roads follow their real shape (OpenStreetMap via OSRM). Blue = best route, green = start, "
               "red = destination, red road = closed. Hover a road or city for details. The background map "
               "needs internet; the routing does not.")
with right:
    if best.found:
        st.subheader("Leg by leg")
        cum = 0.0
        rows = []
        for leg in best.legs:
            cum += leg.km
            rows.append({"from": leg.src, "to": leg.dst, "highway": leg.highway, "km": round(leg.km, 1),
                         "hours": round(leg.hours, 2), "total km": round(cum)})
        st.dataframe(rows, hide_index=True, width="stretch")
    st.subheader("Algorithm comparison")
    comp = net.compare(src, dst, metric)
    opt = comp["dijkstra"]
    rows = []
    for name, r in comp.items():
        val = r.km if metric == "distance" else r.hours
        ov = opt.km if metric == "distance" else opt.hours
        rows.append({"algorithm": name, "km": round(r.km) if r.found else None,
                     "hours": round(r.hours, 1) if r.found else None, "cities expanded": r.expanded,
                     "optimal?": "yes" if r.found and abs(val - ov) < 1e-6 else "no"})
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("BFS minimises the number of highway segments and DFS returns any path, so they are not "
               "weighted shortest paths. A* uses the great-circle distance (admissible) and always matches "
               "Dijkstra while expanding fewer cities.")
