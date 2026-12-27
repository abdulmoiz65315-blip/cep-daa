# VIVA NOTES — Smart City Transportation Optimizer

Simple Roman Urdu mein har algorithm ki explanation, aur har section ke baad viva ke likely sawal-jawab.
Neeche ke tamam numbers `results/` folder se hain. Yeh `benchmarks/run_benchmarks.py` ke full run se aaye hain
(5 repeats, Python 3.15, Windows 11, Intel laptop). Agar aap benchmark dobara chalayein to timing thori badal sakti hai.

---

## 0. Project ek line mein

City ko **weighted directed graph** banaya hai: intersection = node, road = edge, weight = travel time (minutes).
Phir chaar kaam kiye:
1. **Route** dhoondna (Dijkstra, A*; BFS/DFS sirf comparison ke liye)
2. **Traffic** badle to route jaldi theek karna (Dynamic Programming repair)
3. **Buses** ko routes par baantna (Greedy vs DP vs Branch-and-Bound)
4. **Service vehicle** ka tour, jo har bus hub par jaye (TSP: exact vs approximation)

Yeh sab `src/scto/optimizer.py` mein ek pipeline mein jude hue hain: traffic → naye routes → naye bus round-trip
times → nayi allocation → naya TSP tour.

**Sawal: Graph directed kyun hai?**
Jawab: One-way streets ki wajah se. A se B jana mumkin hai par B se A shayad nahi, ya cost alag hai.

**Sawal: Weight negative ho sakta hai?**
Jawab: Nahi. Travel time negative nahi hota, aur Dijkstra ko non-negative weights chahiye.

**Sawal: Sabse important modelling constraint kya hai?**
Jawab: `w(u,v) ≥ euclid(u,v)`. Matlab road ka time kam se kam us ki seedhi lambai jitna hai, kyunke traffic
road ko sirf slow karti hai, tez nahi. Isi wajah se A* ka heuristic admissible rehta hai.

**Sawal: City generator kaise kaam karta hai?**
Jawab: √n × √n grid par nodes rakhe, thora random jitter diya. Padosi nodes ko roads se joda; 25% roads
one-way hain, 15% diagonal shortcuts hain. Ek "snake" path hamesha two-way rakha, is liye graph **strongly
connected** hai (test networkx se check karta hai). Same seed dene se same city banti hai.

---

## 1. Dijkstra

**Idea:** Source se shuru karo. Har dafa woh node uthao jis ki distance sab se kam hai (min-heap se), us ko
"final" kar do, phir us ke padosiyon ki distance update karo (relax).

**Loop invariant:** Jo node settle (final) ho chuka hai, us ki distance bilkul sahi hai: `d[u] = δ(s,u)`.

**Proof ka idea:** Farz karo extract hua node u galat hai. To us ke asli shortest path par pehla unsettled node
y hoga jis ki distance u se kam ya barabar hai (weights non-negative hain). Phir heap ne u ki jagah y nikalna
tha. Yeh contradiction hai.

**Complexity:** `O((V + E) log V)` time (binary heap), `O(V + E)` space.

**Sawal: Negative edge ho to?**
Jawab: Dijkstra fail ho sakta hai. Phir Bellman-Ford use karte hain: `O(VE)`.

**Sawal: "Lazy deletion" kya hai?**
Jawab: Heap mein decrease-key ki jagah naya entry daal dete hain. Purani entry nikle to `if done: continue`.

---

## 2. A* (A-star)

**Idea:** Dijkstra jaisa hi hai, lekin heap mein `f = g + h` hota hai. `g` = ab tak ki cost, `h` = target tak ka
andaza. Hamara `h(v)` = target tak ki seedhi (Euclidean) doori.

**Admissible:** `h` kabhi asli cost se zyada nahi hota, kyunke har road `w ≥ euclid` hai aur seedhi line sab se
chhoti hoti hai (triangle inequality).
**Consistent:** `h(u) ≤ w(u,v) + h(v)`. Is se A* optimal hai aur har node zyada se zyada ek baar expand hota hai.

**Result:** V = 25,600 par A* ne Dijkstra se **70% kam nodes** expand kiye, aur har query par cost bilkul
optimal thi.

**Sawal: Agar heuristic admissible na ho?**
Jawab: A* galat (non-optimal) path de sakta hai.

**Sawal: h = 0 ho to?**
Jawab: A* bilkul Dijkstra ban jata hai.

**Sawal: Traffic update ke baad bhi heuristic theek hai?**
Jawab: Haan. Traffic weight ko sirf base cost ya us se zyada karti hai, aur base cost ≥ euclid hai. Test isay
check karta hai.

---

## 3. BFS aur DFS (yeh weighted shortest path NAHI dete)

- **BFS:** Level by level chalta hai aur **sab se kam roads (hops)** wala path deta hai. Weights ko ignore karta hai.
- **DFS:** Ek raste mein gehra jata hai aur **koi bhi** path de deta hai.
- Dono `O(V + E)`.

**Chhota example:** 0→2 direct road ki cost 10 hai; 0→1→2 ki cost 1+1 = 2 hai. BFS 0→2 dega (cost 10).
Dijkstra 0→1→2 dega (cost 2).

**Result:** V = 25,600 par BFS ka path average **12.5% zyada time** leta tha, aur DFS ka path optimal se
**84 guna** mehnga tha.

**Sawal: BFS kab sahi shortest path deta hai?**
Jawab: Jab saare weights barabar hon (unweighted graph).

---

## 4. Dynamic traffic routing (Dynamic Programming repair)

**Problem:** Traffic se ek road ka weight badla. Kya poora Dijkstra dobara chalayen? Woh mehnga hai.

**DP view (Bellman recurrence):**
`d(s) = 0`, `d(v) = min over (u,v) of d(u) + w(u,v)`.
Har `d(v)` ek sub-problem hai. Hum `d[]` (values) aur `parent[]` (choice) yaad rakhte hain, yani memoization.
`parent` se shortest-path tree banta hai.

**Repair ke 3 cases:**
1. **Road tez hui (decrease):** Agar `d[a] + w_new < d[b]`, to b behtar hua. b se aage Dijkstra jaisa
   propagate karo.
2. **Road slow hui aur woh tree edge thi (`parent[b] == a`):** Sirf b ka **subtree** kharab ho sakta hai.
   Subtree ki distance subtree ke bahar wale nodes se dobara nikalo, phir sirf subtree mein Dijkstra chalao.
3. **Road slow hui lekin tree mein nahi thi:** Kuch nahi karna, kyunke kisi shortest path ne yeh road use hi
   nahi ki.

**Complexity:** `O(|Δ| log |Δ|)`, jahan Δ = affected nodes/edges. Worst case mein Dijkstra jitna hi.

**Result:** V = 25,600 par ek update ki repair **0.083 ms** mein hui, jabke Dijkstra dobara chalane mein
**48.4 ms** lage, yani **582× tez**. 20/20 runs mein answer fresh Dijkstra ke bilkul barabar tha.

**Sawal: Yeh DP kaise hai?**
Jawab: Optimal substructure hai (shortest path ka prefix bhi shortest hota hai). Overlapping sub-problems hain
(har `d(u)` kai nodes use karte hain). Hum stored answers reuse karte hain aur sirf woh sub-problems dobara
hal karte hain jin ki stored choice badli hui road par depend karti thi.

**Sawal: Subtree ke bahar wale nodes sahi kyun rehte hain?**
Jawab: Un ka tree path badli hui road use nahi karta, to us ki cost wahi hai. Koi weight kam bhi nahi hua,
is liye koi naya chhota path bhi nahi bana.

**Sawal: Divide & Conquer kyun nahi?**
Jawab: City ko districts mein todna mumkin tha, lekin exact rehne ke liye boundary-distance tables chahiye.
DP repair bina kisi preprocessing ke exact hai.

---

## 5. Bus allocation: Greedy vs DP vs Branch-and-Bound

**Problem:** B buses aur R routes hain. Route r ko k buses dene se `f_r(k)` passengers/hour serve hote hain.
`Σ f_r(k_r)` maximize karna hai, shart yeh ke `Σ k_r ≤ B`.

**Real constraint:** Agar headway (round-trip ÷ buses) 30 minute se zyada ho to koi us route ko use nahi
karta. Is liye `f_r` **non-concave** ho jata hai.

### Greedy
Har step par woh route chuno jahan "per bus gain" sab se zyada ho, aur faisla wapas nahi lo.
- Concave (diminishing returns) case mein yeh **optimal** hai (exchange argument: yeh B sab se bade
  marginal gains le leta hai).
- **Counter-example:** 2 buses. Feeder: 1 bus = 50, 2 buses = 60. Express: 1 bus = 0, 2 buses = 90.
  Greedy: 50/1 > 90/2, to feeder ko bus di, phir feeder ko doosri bhi. Total **60**. Optimal: dono express
  par = **90**.
- Result: 30 random instances mein se **2** mein greedy ne kam passengers diye (worst 0.974× optimal).

### Dynamic Programming
`best[r][b] = max over k of best[r-1][b-k] + f_r(k)`.
Proof: induction on r (cut-and-paste argument). Time `Θ(R·B·C) = O(R·B²)`, space `Θ(R·B)`. Hamesha optimal.

### Branch-and-Bound
Routes par DFS karo, har route ke liye k choose karo. **Bound:** baqi har route ko saari bachi hui buses mil
jayen, aisa maan lo (relaxation). Yeh asli answer se kabhi kam nahi hota, is liye prune karna safe hai.
Worst case exponential. Result: hamesha DP ke barabar, lekin B = 40 par ~518 ms, jabke DP ~1.3 ms.

**Sawal: Greedy kab fail hota hai?**
Jawab: Jab benefit non-concave ho, yani threshold ho (minimum buses chahiye).

**Sawal: DP aur B&B mein farq?**
Jawab: DP polynomial (pseudo-polynomial in B) hai aur har cell ek baar compute karta hai. B&B search tree ko
bound se prune karta hai. Chhote B par tez hai, lekin worst case mein exponential hai.

**Sawal: Yeh kaunsa classic problem hai?**
Jawab: Grouped (multiple-choice) knapsack / resource allocation.

---

## 6. TSP (Traveling Salesman Problem)

**Problem:** Service vehicle depot se nikle, har bus hub par ek baar jaye, aur wapas aaye. Minimum cost chahiye.

### NP-completeness (decision-TSP)
- **NP mein hai:** Certificate = cities ka order. Check karo ke yeh permutation hai aur cost ≤ K. Yeh `O(n)`
  mein hota hai.
- **NP-hard hai:** HAM-CYCLE ≤p TSP. Graph G se complete graph banao: edge ho to cost 1, warna 2. K = n.
  - G mein Hamiltonian cycle hai ⇒ tour ki cost n.
  - Tour ki cost ≤ n ⇒ har edge ki cost 1 hai ⇒ saare edges G mein hain ⇒ Hamiltonian cycle.
- Code (`np_reduction.py`) 40 random graphs par yeh check karta hai.

### Exact methods
- **Held–Karp DP:** `C(S, j) = min over i of C(S−{j}, i) + D[i][j]`. Time `Θ(n² 2ⁿ)`, space `Θ(n 2ⁿ)`.
- **Branch-and-Bound:** DFS. Lower bound = ab tak ki cost + har bache hue node ki sasti outgoing edge.
  Nearest neighbour se initial best liya. Worst case `O(n!)`, space `O(n)`.
- **Brute force:** `O(n!)`, sirf testing ke liye.

### Approximation
- **Nearest neighbour:** Hamesha sab se qareeb wale unvisited stop par jao. `O(n²)`, koi guarantee nahi.
- **Christofides:** MST → odd-degree nodes ka minimum perfect matching → Euler circuit → repeat nodes skip
  (shortcut). **≤ 1.5 × OPT**, lekin sirf **symmetric metric** par.

**Christofides ke liye alag instance kyun?**
City mein one-way roads hain, is liye `D[i][j] ≠ D[j][i]` (asymmetric). Christofides ka MST, matching aur
Euler tour sab undirected (symmetric) costs maante hain. Is liye `D' = (D + Dᵀ)/2` banaya. Yeh symmetric hai
aur triangle inequality bhi follow karta hai (do triangle inequalities ko jor kar proof). Plan D' par kiya,
cost asli roads D par naapi.

**Results:**
- Symmetric (Euclidean) instances par Christofides worst **1.168× OPT** (bound 1.5); mean 1.042×.
  Nearest neighbour ka mean 1.078×.
- Asymmetric city par Christofides mean 1.064×, nearest neighbour 1.113×.
- Held–Karp har extra city par ~**2.25×** slow hua (theory 2.56×).

**Sawal: 1.5 ka proof?**
Jawab: MST ≤ OPT (tour se ek edge hatao to spanning tree ban jata hai). Matching ≤ OPT/2 (odd nodes par
shortcut kiya hua optimal tour do matchings mein toot jata hai; chhoti wali ≤ half). Shortcut cost nahi
barhata (triangle inequality). Total ≤ 1.5 OPT.

**Sawal: Metric TSP bhi NP-hard hai?**
Jawab: Haan. Reduction mein costs 1 aur 2 hain, jo triangle inequality follow karti hain.

---

## 7. Theory vs measurement (kaise compare kiya)

log(time) vs log(size) ki line fit ki; slope = measured exponent.
- Full Dijkstra: predicted ~1.15, measured ~1.00
- BFS: predicted ~1.01, measured ~0.90 (early exit)
- Allocation DP vs B: predicted 2, measured ~1.52 (chhote B par Python overhead)
- Nearest neighbour: predicted 2, measured ~1.70; Christofides: predicted 3, measured ~2.54
- DP repair: ~0.35 (sirf affected region par depend karta hai, jo dheere barhta hai)

**Sawal: Measured exponent theory se kam kyun?**
Jawab: (1) Point-to-point search target milte hi ruk jati hai. (2) Chhote inputs par Python ka fixed overhead
hai. (3) Big-O worst case hai, aur average case behtar hota hai.

**Sawal: Memory kaise naapi?**
Jawab: Python ka `tracemalloc`, peak memory, alag run mein.

**Sawal: Har cheez kitni dafa chalayi?**
Jawab: Har size par 5 alag cities/instances. Graphs median aur IQR band dikhate hain.

---

## 8. Testing (kaise pata chala ke code sahi hai)

- Dijkstra/A* ka answer **networkx** se match kiya.
- TSP exact methods ko **brute force** se match kiya (n = 2…8).
- Allocation DP/B&B ko brute force se match kiya.
- Dynamic repair ko **har update ke baad** fresh Dijkstra se compare kiya.
- NP reduction 40 random graphs par check kiya.
- Streamlit app ka automated test (button click karke).
- Total: **214 tests pass**.

---

## 9. Demo (Streamlit)

`.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py`
1. Sidebar mein V = 256, seed = 7.
2. Map: square = depot, triangles = bus hubs, blue = best route.
3. "Compare algorithm" mein BFS chuno. Path mein roads kam hain lekin cost zyada hai.
4. **Jam my route** dabao. Roads orange ho jati hain, route badal jata hai, aur purana route dashed dikhta hai.
5. Green box: DP repair ka time vs Dijkstra from scratch ka time, aur "Same distances: True".
6. Bus allocation aur service tour tables bhi update ho jati hain.
7. **Clear all traffic** dabane se sab wapas normal ho jata hai.

---

## 10. CLO / PLO

- **CLO 1:** Proofs (loop invariant, recurrences, bounds) aur complexity → report sections 3–6 aur 9
- **CLO 2:** Saare algorithms ka implementation → `src/scto/`
- **CLO 3:** Paradigms ka comparison, NP-completeness, trade-offs → sections 5, 6, 10
- **PLO 2:** Real constraints (one-way, traffic, headway, fleet limit) → section 1
- **PLO 3:** Integrated optimizer + demo → section 2
- **PLO 5:** Tools: Python, pytest, networkx, tracemalloc, matplotlib, Streamlit → sections 7–9

---

## 11. Pakistan city-to-city route finder (naya feature)

**Kya hai:** App kholte hi **Pakistan Routes** page aata hai (doosra page: Smart City Demo). Wahan 70 cities mein se koi bhi do chuno
(saare provinces, GB, AJK), jaise Quetta → Karachi. System best route batata hai: map par, total km,
time, beech ke shehar, highways, aur leg-by-leg table.

**Data kahan se aaya (invent nahi kiya):**
- City coordinates: **OpenStreetMap Nominatim**
- Har highway segment ki road distance (km) aur driving time: **OSRM** (OpenStreetMap routing)
- Road ki asli shakal (map par curve): OSRM geometry
- Yeh sab ek dafa download karke `data/` folder mein CSV/JSON mein save kiya. Is liye routing bina
  internet ke chalti hai; sirf background map ko internet chahiye.
- Kaunsa shehar kis shehar se kis highway (M-2, N-5, N-25, N-55...) se juda hai, yeh list maine NHA
  network ke mutabiq banayi. Numbers OSRM se aaye.

**Algorithm:** Wahi hamara apna A* aur Dijkstra. Graph: city = node, highway segment = edge, aur
weight = km (shortest) ya hours (fastest).
- **Distance ka heuristic:** great-circle (zameen par seedhi) doori. Koi road is se chhoti nahi ho sakti,
  is liye yeh admissible hai.
- **Time ka heuristic:** great-circle ÷ V_MAX. V_MAX = data mein sab se tez "seedhi-line speed"
  (≈ 82 km/h). Is se heuristic kabhi asli time se zyada nahi hota.

**Example (measured):** Quetta → Karachi = **696 km, 8.6 ghante**, N-25 se (Kalat, Khuzdar, Uthal, Hub).
OSRM ka apna route: 688 km, 8.3 h. A* ne sirf **8** cities expand kiye, Dijkstra ne **31**.

**Road band karo (flood/accident):** "Close roads" mein Quetta – Kalat band karo. DP repair se naya route
aata hai: **880 km** via Sibi, Jacobabad, Sukkur, Khairpur, Nawabshah, Hyderabad. Saath mein DP repair ka
time vs full Dijkstra ka time, aur "Same distances: True" bhi dikhta hai.

**Accuracy check:** 20 city pairs par hamara fastest route OSRM ke fastest door-to-door route se compare
kiya. Average **+10.4%** zyada time, aur worst **+32.5%** (lambi pahari/registani roads). Wajah: hamara
network shehar ke center se center tak highway segments jorta hai, jabke OSRM har chhoti road use kar
sakta hai.

**Sawal: Kya yeh Google Maps jaisa hai?**
Jawab: Nahi. Yeh highway-level network hai (70 cities, 106 segments) aur live traffic nahi hai. Lekin
algorithm wahi hai jo navigation apps mein hota hai (A*/Dijkstra), aur data real OpenStreetMap ka hai.

**Sawal: BFS yahan kya dega?**
Jawab: Sab se kam segments wala route. Zaroori nahi ke woh sab se chhota ho; comparison table mein
"optimal? no" dikhega.

**Sawal: Mam koi bhi shehar search karein jo list mein nahi?**
Jawab: Abhi 70 bade shehar hain. Naya shehar add karna ho to `data/build_pakistan_dataset.py` mein city
aur us ke highway segments likho aur script chalao. Woh coordinates aur km khud OpenStreetMap se le aayega.

## 12. SRS aur diagrams

`docs/SRS.docx` (IEEE 830 format) mein yeh sab hai: purpose, scope, users, functional requirements
(FR-1…FR-21), non-functional requirements (measured numbers ke saath), use case descriptions, aur
diagrams: **use case, class, 3 sequence, activity, state, component, deployment, DFD level 0 aur 1,
ERD**, data dictionary, aur traceability matrix (har requirement → code → test).
Diagrams ka source `docs/diagrams/*.puml` (PlantUML) mein hai.

**Sawal: ERD kyun, jab database hi nahi?**
Jawab: Data CSV files aur memory mein hai. ERD **logical data model** dikhata hai: City, Road Segment,
Highway, Route Query, Route Leg, Traffic Event, Bus Route, Allocation, Tour waghera, aur un ke relations.
