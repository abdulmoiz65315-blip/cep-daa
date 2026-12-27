# Smart City Transportation Optimizer

Design and Analysis of Algorithms — Complex Engineering Project.
A multi-algorithm optimizer for traffic routing and transport resource allocation, in Python 3.

| Task (from the project brief) | Where |
|---|---|
| City as a weighted directed graph + seeded generator | `src/scto/graph.py` |
| Dijkstra, A* (admissible heuristic), BFS, DFS + comparison | `src/scto/pathfinding.py` |
| Dynamic traffic: DP repair of the shortest-path tree vs Dijkstra from scratch | `src/scto/dynamic.py` |
| Bus/taxi allocation: Greedy vs Dynamic Programming vs Branch-and-Bound | `src/scto/allocation.py` |
| TSP: exact (Branch-and-Bound, Held–Karp, brute force) vs Nearest Neighbour and Christofides | `src/scto/tsp.py` |
| NP-completeness: HAM-CYCLE ≤p decision-TSP (code + proof) | `src/scto/np_reduction.py` |
| Integrated optimizer | `src/scto/optimizer.py` |
| **Pakistan city-to-city route finder** (real OpenStreetMap data, 70 cities) | `src/scto/pakistan.py`, `data/`, `app/pakistan_routes.py` |
| SRS with UML diagrams (use case, class, sequence, activity, state, component, deployment, DFD, ERD) | `docs/SRS.docx`, `docs/diagrams/` |
| Streamlit demo (map + live re-routing) | `app/streamlit_app.py` |
| Tests (vs networkx and brute force) | `tests/` |
| Benchmarks (runtime, memory, quality; CSVs + graphs) | `benchmarks/run_benchmarks.py` → `results/` |
| Report (.docx) / Presentation (.pptx) | `report/` / `presentation/` |
| Viva preparation (Roman Urdu) | `VIVA_NOTES.md` |

> BFS and DFS ignore edge weights. BFS gives the path with the fewest roads and DFS gives *a* path.
> Neither one gives a weighted shortest path. Only Dijkstra and A* do.

## Setup (Windows, PowerShell)

```powershell
cd smart-city-transport-optimizer
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install -e .
```

Linux/macOS: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/pip install -e .`
(then use `.venv/bin/python` in place of `.venv\Scripts\python.exe` below).

## Run

```powershell
# 1. tests
.venv\Scripts\python.exe -m pytest

# 2. integrated optimizer scenario (routing -> traffic -> allocation -> TSP), prints JSON
.venv\Scripts\python.exe -m scto.optimizer --n 400 --seed 7

# 3. benchmarks -> results/*.csv and results/figures/*.png
.venv\Scripts\python.exe benchmarks\run_benchmarks.py          # full run (several minutes)
.venv\Scripts\python.exe benchmarks\run_benchmarks.py --quick  # small smoke run

# 4. report and slides (read results/, so run the benchmarks first)
.venv\Scripts\python.exe report\build_report.py               # -> report/Report.docx
.venv\Scripts\python.exe presentation\build_slides.py         # -> presentation/Presentation.pptx

# 5. demo (two pages: synthetic city, and "Pakistan Routes" in the sidebar)
.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py

# 6. Pakistan route from the command line
.venv\Scripts\python.exe -m scto.pakistan Quetta Karachi
.venv\Scripts\python.exe -m scto.pakistan Peshawar Gwadar --by time

# 7. SRS document (renders the UML diagrams with PlantUML, needs Java 8+)
.venv\Scripts\python.exe docs\build_srs.py                    # -> docs/SRS.docx
```

## Pakistan route finder

On the **Pakistan Routes** page, pick any two of the 70 cities (all provinces, Gilgit-Baltistan and AJK),
then choose **shortest distance** or **fastest time**. The page shows the best route on a map, the highways
it uses, a table of each leg and a comparison of the algorithms. You can also close roads (for example a
flooded highway) and the route is repaired with the DP algorithm.

- City coordinates come from OpenStreetMap Nominatim. Road km and driving hours for each highway segment
  come from OSRM (OpenStreetMap). Both were fetched once by `data/build_pakistan_dataset.py` and saved in
  `data/*.csv`, so routing works offline. Only the background map needs internet.
- The routing itself uses this project's own A* (with a great-circle heuristic, which is admissible) and Dijkstra.
- Accuracy is checked against OSRM's own door-to-door fastest route for 20 city pairs. The numbers are in
  `docs/SRS.docx` (NFR-5). Our network links cities centre to centre along main highways, so its routes are
  on average a little slower than OSRM's.

**Synthetic city page:** choose a city size and trip in the sidebar, then press **Jam my route**.
The road colours change and the route is repaired with the DP algorithm. The app also shows
the repair time next to the time for Dijkstra run from scratch, plus the new bus allocation and service tour.

## Layout

```
src/scto/        algorithms (package "scto")
tests/           pytest suite
benchmarks/      benchmark script
results/         generated CSVs, figures, environment.txt
app/             Streamlit app: streamlit_app.py (menu), pakistan_routes.py (opens first), city_demo.py
data/            Pakistan cities, highway segments, OSRM validation routes (+ builder script)
docs/            SRS builder, SRS.docx, diagrams/*.puml (+ rendered png)
report/          report builder + Report.docx
presentation/    slide builder + Presentation.pptx (demo script in speaker notes)
```

## Notes on results

All numbers in `results/`, the report and the slides come from `benchmarks/run_benchmarks.py`
on the machine listed in `results/environment.txt`. Timings change from one machine to another.
Correctness claims are checked by the test suite.
