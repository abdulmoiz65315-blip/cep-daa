"""Build the pydeck map of the Pakistan network (shared by the Streamlit page and tests)."""
from __future__ import annotations

import math

import pydeck as pdk

from .pakistan import PakistanNetwork, Route

BIG_CITIES = {"Karachi", "Lahore", "Islamabad", "Peshawar", "Quetta", "Multan", "Faisalabad", "Hyderabad",
              "Gilgit", "Gwadar", "Sukkur", "Muzaffarabad"}


def build_deck(net: PakistanNetwork, best: Route, src: str, dst: str,
               style: str = pdk.map_styles.CARTO_ROAD) -> pdk.Deck:
    seg_rows = []
    for a, b, hw in net.segments():
        u, v = net.index[a], net.index[b]
        is_closed = (min(u, v), max(u, v)) in net.closed
        seg_rows.append({"path": net.shape(a, b),
                         "color": [220, 60, 40] if is_closed else [120, 120, 120, 150],
                         "w": 5 if is_closed else 2.5,
                         "name": f"{a} – {b} ({hw}){' — CLOSED' if is_closed else ''}"})
    # sizes are given in metres and clamped in pixels, so they look the same at every zoom level
    layers = [pdk.Layer("PathLayer", seg_rows, get_path="path", get_color="color", get_width="w * 1000",
                        width_min_pixels=1.5, width_max_pixels=5, joint_rounded=True, cap_rounded=True,
                        pickable=True)]
    if best.found:
        path = net.route_shape(best.cities)
        name = f"Best route {src} → {dst}: {best.km:,.0f} km, {best.hours:.1f} h"
        # white casing under a blue line, like a navigation app
        layers.append(pdk.Layer("PathLayer", [{"path": path, "name": name}], get_path="path",
                                get_color=[255, 255, 255], get_width=9000, width_min_pixels=9,
                                width_max_pixels=11, joint_rounded=True, cap_rounded=True))
        layers.append(pdk.Layer("PathLayer", [{"path": path, "name": name}], get_path="path",
                                get_color=[26, 115, 232], get_width=5000, width_min_pixels=5,
                                width_max_pixels=7, joint_rounded=True, cap_rounded=True, pickable=True))
    on_route = set(best.cities)
    big = BIG_CITIES
    pts = []
    for n, (lat, lon) in zip(net.names, net.latlon):
        if n == src:
            color, r = [15, 157, 88], 9
        elif n == dst:
            color, r = [219, 68, 55], 9
        elif n in on_route:
            color, r = [26, 115, 232], 6
        else:
            color, r = [255, 255, 255], 4
        pts.append({"lon": lon, "lat": lat, "name": f"{n} ({net.province[n]})", "label": n, "r": r,
                    "color": color})
    layers.append(pdk.Layer("ScatterplotLayer", pts, get_position="[lon, lat]", get_fill_color="color",
                            get_line_color=[60, 60, 60], line_width_min_pixels=1, stroked=True,
                            get_radius="r * 2500", radius_min_pixels=3, radius_max_pixels=11,
                            pickable=True))
    labels = [p for p in pts if p["label"] in on_route or p["label"] in big]
    layers.append(pdk.Layer("TextLayer", labels, get_position="[lon, lat]", get_text="label",
                            get_size=13, get_color=[30, 30, 30], outline_width=3,
                            outline_color=[255, 255, 255], font_settings={"sdf": True},
                            font_weight=600,
                            get_alignment_baseline="'bottom'", get_pixel_offset=[0, -9]))
    # zoom the view to the route
    if best.found:
        lons = [p[0] for p in path]
        lats = [p[1] for p in path]
    else:
        lons, lats = [61, 77.5], [24, 37]
    span = max(max(lons) - min(lons), (max(lats) - min(lats)) * 1.3, 1.0)
    zoom = max(4.6, min(9.0, math.log2(360 / span) - 0.7))
    view = pdk.ViewState(latitude=(max(lats) + min(lats)) / 2, longitude=(max(lons) + min(lons)) / 2,
                         zoom=zoom, pitch=0)
    return pdk.Deck(layers=layers, initial_view_state=view, map_provider="carto", map_style=style,
                    tooltip={"text": "{name}"})
