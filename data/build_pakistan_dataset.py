"""Build the Pakistan inter-city road dataset (run once; needs internet).

Sources
-------
* City coordinates: OpenStreetMap Nominatim geocoder (https://nominatim.org), max 1 request/s.
* Road distance (km) and driving time (h) of each highway segment: OSRM public demo server
  (https://router.project-osrm.org, OpenStreetMap data), fastest driving route between the two
  city points, fetched for BOTH directions (so the graph is directed).

Outputs (committed, so the app works offline):
  data/pakistan_cities.csv   name, province, lat, lon, source
  data/pakistan_roads.csv    src, dst, highway, distance_km, duration_h, source
  data/osrm_validation.csv   OSRM's own best route for sample pairs (used to validate our routes)

The *list of segments* (which neighbouring cities are joined by which highway) is a modelling
choice based on Pakistan's national highway network (NHA: M-1..M-9, N-5, N-25, N-55, ...).
Only the numbers (coordinates, km, hours) are fetched.
"""
from __future__ import annotations

import csv
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "scto-student-project/1.0 (university algorithms course project)"}

# (name, province, geocoder query)
CITIES = [
    # Punjab
    ("Lahore", "Punjab", "Lahore"), ("Faisalabad", "Punjab", "Faisalabad"),
    ("Rawalpindi", "Punjab", "Rawalpindi"), ("Multan", "Punjab", "Multan"),
    ("Gujranwala", "Punjab", "Gujranwala"), ("Sialkot", "Punjab", "Sialkot"),
    ("Sargodha", "Punjab", "Sargodha"), ("Bahawalpur", "Punjab", "Bahawalpur"),
    ("Rahim Yar Khan", "Punjab", "Rahim Yar Khan"), ("Sahiwal", "Punjab", "Sahiwal"),
    ("Okara", "Punjab", "Okara"), ("Sheikhupura", "Punjab", "Sheikhupura"),
    ("Kasur", "Punjab", "Kasur"), ("Jhelum", "Punjab", "Jhelum"), ("Gujrat", "Punjab", "Gujrat"),
    ("Chakwal", "Punjab", "Chakwal"), ("Attock", "Punjab", "Attock"),
    ("Mianwali", "Punjab", "Mianwali"), ("Bhakkar", "Punjab", "Bhakkar"),
    ("Layyah", "Punjab", "Layyah"), ("Jhang", "Punjab", "Jhang"),
    ("Khanewal", "Punjab", "Khanewal"), ("Vehari", "Punjab", "Vehari"),
    ("Muzaffargarh", "Punjab", "Muzaffargarh"), ("Dera Ghazi Khan", "Punjab", "Dera Ghazi Khan"),
    ("Rajanpur", "Punjab", "Rajanpur"),
    # Islamabad Capital Territory
    ("Islamabad", "Islamabad", "Islamabad"),
    # Sindh
    ("Karachi", "Sindh", "Karachi"), ("Hyderabad", "Sindh", "Hyderabad, Sindh"),
    ("Sukkur", "Sindh", "Sukkur"), ("Larkana", "Sindh", "Larkana"),
    ("Nawabshah", "Sindh", "Nawabshah"), ("Mirpur Khas", "Sindh", "Mirpur Khas"),
    ("Thatta", "Sindh", "Thatta"), ("Badin", "Sindh", "Badin"), ("Jacobabad", "Sindh", "Jacobabad"),
    ("Dadu", "Sindh", "Dadu"), ("Khairpur", "Sindh", "Khairpur"), ("Ghotki", "Sindh", "Ghotki"),
    # Khyber Pakhtunkhwa
    ("Peshawar", "Khyber Pakhtunkhwa", "Peshawar"), ("Mardan", "Khyber Pakhtunkhwa", "Mardan"),
    ("Nowshera", "Khyber Pakhtunkhwa", "Nowshera"), ("Abbottabad", "Khyber Pakhtunkhwa", "Abbottabad"),
    ("Mansehra", "Khyber Pakhtunkhwa", "Mansehra"), ("Mingora (Swat)", "Khyber Pakhtunkhwa", "Mingora"),
    ("Chitral", "Khyber Pakhtunkhwa", "Chitral"), ("Kohat", "Khyber Pakhtunkhwa", "Kohat"),
    ("Bannu", "Khyber Pakhtunkhwa", "Bannu"), ("Dera Ismail Khan", "Khyber Pakhtunkhwa", "Dera Ismail Khan"),
    # Balochistan
    ("Quetta", "Balochistan", "Quetta"), ("Gwadar", "Balochistan", "Gwadar"),
    ("Turbat", "Balochistan", "Turbat"), ("Khuzdar", "Balochistan", "Khuzdar"),
    ("Kalat", "Balochistan", "Kalat, Balochistan"), ("Sibi", "Balochistan", "Sibi"),
    ("Zhob", "Balochistan", "Zhob"), ("Loralai", "Balochistan", "Loralai"),
    ("Chaman", "Balochistan", "Chaman"), ("Panjgur", "Balochistan", "Panjgur"),
    ("Nushki", "Balochistan", "Nushki"), ("Dalbandin", "Balochistan", "Dalbandin"),
    ("Taftan", "Balochistan", "Taftan"), ("Hub", "Balochistan", "Hub, Balochistan"),
    ("Uthal", "Balochistan", "Uthal"), ("Ormara", "Balochistan", "Ormara"), ("Pasni", "Balochistan", "Pasni"),
    # Gilgit-Baltistan and Azad Jammu & Kashmir
    ("Gilgit", "Gilgit-Baltistan", "Gilgit"), ("Skardu", "Gilgit-Baltistan", "Skardu"),
    ("Muzaffarabad", "Azad Kashmir", "Muzaffarabad"), ("Mirpur (AJK)", "Azad Kashmir", "Mirpur, Azad Kashmir"),
]

# (city A, city B, highway label) — each segment is fetched in both directions
SEGMENTS = [
    # M-9 / N-5 Karachi - Hyderabad - Sukkur - Multan - Lahore - Islamabad - Peshawar
    ("Karachi", "Hyderabad", "M-9"), ("Karachi", "Thatta", "N-5"), ("Thatta", "Hyderabad", "N-5"),
    ("Hyderabad", "Nawabshah", "N-5"), ("Nawabshah", "Khairpur", "N-5"), ("Khairpur", "Sukkur", "N-5"),
    ("Sukkur", "Ghotki", "N-5"), ("Ghotki", "Rahim Yar Khan", "N-5"), ("Rahim Yar Khan", "Bahawalpur", "N-5"),
    ("Bahawalpur", "Multan", "N-5"), ("Multan", "Khanewal", "N-5"), ("Khanewal", "Sahiwal", "N-5"),
    ("Sahiwal", "Okara", "N-5"), ("Okara", "Lahore", "N-5"), ("Lahore", "Gujranwala", "N-5"),
    ("Gujranwala", "Gujrat", "N-5"), ("Gujrat", "Jhelum", "N-5"), ("Jhelum", "Rawalpindi", "N-5"),
    ("Rawalpindi", "Islamabad", "N-5"), ("Rawalpindi", "Attock", "N-5"), ("Attock", "Nowshera", "N-5"),
    ("Nowshera", "Peshawar", "N-5"),
    # Motorways
    ("Islamabad", "Lahore", "M-2"), ("Islamabad", "Peshawar", "M-1"), ("Multan", "Sukkur", "M-5"),
    ("Faisalabad", "Multan", "M-4"), ("Lahore", "Faisalabad", "M-3"), ("Lahore", "Sialkot", "M-11"),
    ("Islamabad", "Sargodha", "M-2 (Bhera)"),
    # Punjab links
    ("Sialkot", "Gujranwala", "Sialkot-Gujranwala Rd"), ("Lahore", "Kasur", "N-5 (Ferozepur Rd)"),
    ("Lahore", "Sheikhupura", "N-60"), ("Sheikhupura", "Faisalabad", "Faisalabad Rd"),
    ("Faisalabad", "Sargodha", "Sargodha Rd"), ("Faisalabad", "Jhang", "N-70 / Jhang Rd"),
    ("Jhang", "Bhakkar", "Jhang-Bhakkar Rd"), ("Sargodha", "Mianwali", "Mianwali Rd"),
    ("Rawalpindi", "Chakwal", "Chakwal Rd"), ("Chakwal", "Mianwali", "Talagang-Mianwali Rd"),
    ("Mianwali", "Bhakkar", "N-135 MM Rd"), ("Bhakkar", "Layyah", "MM Rd"),
    ("Layyah", "Muzaffargarh", "MM Rd"), ("Multan", "Muzaffargarh", "N-70"),
    ("Muzaffargarh", "Dera Ghazi Khan", "N-70"), ("Dera Ghazi Khan", "Rajanpur", "N-55"),
    ("Multan", "Vehari", "Vehari Rd"), ("Vehari", "Bahawalpur", "Vehari-Bahawalpur Rd"),
    ("Sahiwal", "Faisalabad", "Faisalabad-Sahiwal Rd"),
    # N-55 Indus Highway
    ("Hyderabad", "Dadu", "N-55"), ("Dadu", "Larkana", "N-55"), ("Larkana", "Sukkur", "N-55 / Larkana Rd"),
    ("Larkana", "Jacobabad", "N-55"), ("Jacobabad", "Rajanpur", "N-55 (Kashmore)"),
    ("Dera Ghazi Khan", "Dera Ismail Khan", "N-55"), ("Dera Ismail Khan", "Bannu", "N-55"),
    ("Bannu", "Kohat", "N-55"), ("Kohat", "Peshawar", "N-55"), ("Bhakkar", "Dera Ismail Khan", "DI Khan bridge Rd"),
    ("Mianwali", "Bannu", "Mianwali-Bannu Rd"), ("Mianwali", "Kohat", "Mianwali-Kohat Rd"),
    # Sindh links
    ("Sukkur", "Jacobabad", "N-65"), ("Hyderabad", "Mirpur Khas", "Mirpur Khas Rd"),
    ("Hyderabad", "Badin", "Badin Rd"), ("Thatta", "Badin", "Thatta-Badin Rd"),
    ("Mirpur Khas", "Nawabshah", "Sanghar Rd"), ("Khairpur", "Larkana", "Khairpur-Larkana Rd"),
    # Balochistan
    ("Jacobabad", "Sibi", "N-65"), ("Sibi", "Quetta", "N-65"), ("Quetta", "Chaman", "N-25"),
    ("Quetta", "Kalat", "N-25"), ("Kalat", "Khuzdar", "N-25"), ("Khuzdar", "Uthal", "N-25"),
    ("Uthal", "Hub", "N-25"), ("Hub", "Karachi", "N-25"), ("Quetta", "Nushki", "N-40"),
    ("Nushki", "Dalbandin", "N-40"), ("Dalbandin", "Taftan", "N-40"), ("Quetta", "Loralai", "N-70"),
    ("Loralai", "Dera Ghazi Khan", "N-70"), ("Quetta", "Zhob", "N-50"), ("Zhob", "Dera Ismail Khan", "N-50"),
    ("Loralai", "Zhob", "Loralai-Zhob Rd"), ("Khuzdar", "Larkana", "M-8 (Ratodero)"),
    ("Hub", "Ormara", "N-10 Coastal Hwy"), ("Ormara", "Pasni", "N-10 Coastal Hwy"),
    ("Pasni", "Gwadar", "N-10 Coastal Hwy"), ("Gwadar", "Turbat", "M-8"), ("Turbat", "Panjgur", "M-8 / N-85"),
    ("Panjgur", "Kalat", "N-85 (Surab)"),
    # Khyber Pakhtunkhwa north, Gilgit-Baltistan, AJK
    ("Peshawar", "Mardan", "Mardan Rd"), ("Nowshera", "Mardan", "Nowshera-Mardan Rd"),
    ("Mardan", "Mingora (Swat)", "N-45 (Malakand)"), ("Mingora (Swat)", "Chitral", "N-45 (Lowari)"),
    ("Islamabad", "Abbottabad", "E-35 / N-35"), ("Abbottabad", "Mansehra", "N-35"),
    ("Mansehra", "Gilgit", "N-35 Karakoram Hwy"), ("Gilgit", "Skardu", "S-1"),
    ("Islamabad", "Muzaffarabad", "Murree Rd"), ("Mansehra", "Muzaffarabad", "Mansehra-Muzaffarabad Rd"),
    ("Jhelum", "Mirpur (AJK)", "Mirpur Rd"), ("Mirpur (AJK)", "Rawalpindi", "Mirpur-Rawalpindi Rd"),
    ("Mardan", "Abbottabad", "Swabi-Haripur Rd"),
    # direct links added after validation against OSRM showed they were missing
    ("Mingora (Swat)", "Islamabad", "Swat Expressway + M-1"), ("Hyderabad", "Sukkur", "N-5 (via Moro)"),
    ("Lahore", "Multan", "M-3 + M-4"), ("Faisalabad", "Islamabad", "M-4 + M-2 (Pindi Bhattian)"),
]

# pairs used to validate our highway-graph routes against OSRM's own best route
VALIDATION_PAIRS = [
    ("Quetta", "Karachi"), ("Karachi", "Lahore"), ("Karachi", "Islamabad"), ("Peshawar", "Karachi"),
    ("Gwadar", "Lahore"), ("Quetta", "Islamabad"), ("Multan", "Peshawar"), ("Sukkur", "Gilgit"),
    ("Faisalabad", "Quetta"), ("Hyderabad", "Rawalpindi"), ("Bahawalpur", "Peshawar"),
    ("Dera Ismail Khan", "Karachi"), ("Turbat", "Quetta"), ("Lahore", "Muzaffarabad"),
    ("Sialkot", "Multan"), ("Larkana", "Lahore"), ("Chitral", "Islamabad"), ("Zhob", "Lahore"),
    ("Taftan", "Karachi"), ("Skardu", "Lahore"),
]


def get_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(query: str):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": f"{query}, Pakistan", "format": "json", "limit": 1, "countrycodes": "pk"})
    res = get_json(url)
    if not res:
        raise RuntimeError(f"no geocode result for {query}")
    return float(res[0]["lat"]), float(res[0]["lon"])


def osrm(a, b):
    url = (f"https://router.project-osrm.org/route/v1/driving/{a[1]:.6f},{a[0]:.6f};{b[1]:.6f},{b[0]:.6f}"
           "?overview=false")
    for attempt in range(4):
        try:
            res = get_json(url)
            if res.get("code") == "Ok":
                r = res["routes"][0]
                return r["distance"] / 1000.0, r["duration"] / 3600.0
        except Exception as exc:  # network hiccup: back off and retry
            print("   retry", attempt + 1, exc)
        time.sleep(2 + 2 * attempt)
    raise RuntimeError(f"OSRM failed for {a} -> {b}")


def main():
    names = [c[0] for c in CITIES]
    assert len(set(names)) == len(names)
    for a, b, _ in SEGMENTS:
        assert a in names and b in names, (a, b)
    cities_csv = HERE / "pakistan_cities.csv"
    coords = {}
    if cities_csv.exists():  # resume: keep coordinates already fetched
        with open(cities_csv, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                coords[r["name"]] = (float(r["lat"]), float(r["lon"]))
    for name, prov, q in CITIES:
        if name not in coords:
            coords[name] = geocode(q)
            print(f"geocoded {name}: {coords[name]}")
            time.sleep(1.1)
    with open(cities_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "province", "lat", "lon", "source"])
        for name, prov, _ in CITIES:
            w.writerow([name, prov, f"{coords[name][0]:.6f}", f"{coords[name][1]:.6f}",
                        "OpenStreetMap Nominatim"])
    cache = {}
    roads_csv = HERE / "pakistan_roads.csv"
    if roads_csv.exists():  # resume: reuse segments already fetched
        with open(roads_csv, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                cache[(r["src"], r["dst"])] = (float(r["distance_km"]), float(r["duration_h"]))
    rows = []
    for a, b, hw in SEGMENTS:
        for s, t in ((a, b), (b, a)):
            if (s, t) in cache:
                km, h = cache[(s, t)]
                rows.append([s, t, hw, f"{km:.2f}", f"{h:.3f}", "OSRM (OpenStreetMap)"])
                continue
            km, h = osrm(coords[s], coords[t])
            rows.append([s, t, hw, f"{km:.2f}", f"{h:.3f}", "OSRM (OpenStreetMap)"])
            print(f"{s} -> {t} [{hw}]: {km:.1f} km, {h:.2f} h")
            time.sleep(1.0)
    with open(HERE / "pakistan_roads.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst", "highway", "distance_km", "duration_h", "source"])
        w.writerows(rows)
    vcache = {}
    vf = HERE / "osrm_validation.csv"
    if vf.exists():
        with open(vf, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                vcache[(r["src"], r["dst"])] = (float(r["osrm_distance_km"]), float(r["osrm_duration_h"]))
    val = []
    for a, b in VALIDATION_PAIRS:
        if (a, b) in vcache:
            km, h = vcache[(a, b)]
            val.append([a, b, f"{km:.2f}", f"{h:.3f}"])
            continue
        km, h = osrm(coords[a], coords[b])
        val.append([a, b, f"{km:.2f}", f"{h:.3f}"])
        print(f"validation {a} -> {b}: {km:.1f} km, {h:.2f} h")
        time.sleep(1.0)
    with open(HERE / "osrm_validation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst", "osrm_distance_km", "osrm_duration_h"])
        w.writerows(val)
    print(f"{len(CITIES)} cities, {len(rows)} directed road segments, {len(val)} validation routes")


if __name__ == "__main__":
    main()
