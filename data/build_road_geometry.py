"""Fetch the real road shape of every highway segment (run once; needs internet).

For each undirected segment in data/pakistan_roads.csv, ask OSRM (OpenStreetMap) for the driving route
between the two cities with its geometry (simplified polyline, GeoJSON). Saved to
data/pakistan_road_geometry.json as {"A|B": [[lon, lat], ...]} so the map can draw roads as they really
run instead of straight lines. Used for drawing only; routing still uses data/pakistan_roads.csv.
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "pakistan_road_geometry.json"
UA = {"User-Agent": "scto-student-project/1.0 (university algorithms course project)"}


def main():
    coords = {}
    with open(HERE / "pakistan_cities.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            coords[r["name"]] = (float(r["lat"]), float(r["lon"]))
    segs = []
    with open(HERE / "pakistan_roads.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = "|".join(sorted((r["src"], r["dst"])))
            if key not in segs:
                segs.append(key)
    geo = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    for key in segs:
        if key in geo:
            continue
        a, b = key.split("|")
        (la1, lo1), (la2, lo2) = coords[a], coords[b]
        url = (f"https://router.project-osrm.org/route/v1/driving/{lo1:.6f},{la1:.6f};{lo2:.6f},{la2:.6f}"
               "?overview=simplified&geometries=geojson")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                pts = res["routes"][0]["geometry"]["coordinates"]
                geo[key] = [[round(x, 4), round(y, 4)] for x, y in pts]
                print(f"{key}: {len(pts)} points")
                break
            except Exception as exc:
                print("  retry", attempt + 1, exc)
                time.sleep(2 + 2 * attempt)
        time.sleep(1.0)
        OUT.write_text(json.dumps(geo, separators=(",", ":")), encoding="utf-8")
    print(f"{len(geo)} segment shapes -> {OUT}")


if __name__ == "__main__":
    main()
