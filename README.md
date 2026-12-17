# Smart Parking Allocation and Navigation System

AI Semester Project - Option 10 (Artificial Intelligence course)
Educational prototype on a small fictional parking lot with synthetic data. It is not a certified operational system.

```
pip install pygame
python main.py            # interactive window (pygame)
python main.py --demo     # console demo: allocation + explanation + route comparison
python main.py --tests    # 27 unit tests
python main.py --bench    # performance comparison -> results/benchmark_results.md
```

## 1. What the guideline asks for (Option 10) and where it is implemented

| Guideline requirement (Option 10) | Technique | File |
|---|---|---|
| Python collections | dict, set, list, deque, heapq, dataclass | `parking/model.py`, `search.py` |
| BFS | FIFO queue, fewest moves | `search.py: bfs` |
| (course outline) DFS, IDDFS | LIFO stack, iterative deepening | `search.py: dfs, iddfs` |
| UCS | priority queue on g(n) | `search.py: ucs` |
| A* | priority queue on g(n)+h(n), Manhattan h | `search.py: astar` |
| (extra) Greedy best-first | priority queue on h(n) | `search.py: greedy` |
| CSP for compatible space under reservation/size constraints | backtracking + MRV + forward checking | `parking/csp.py` |
| Hill Climbing **or** GA for a global allocation objective | steepest-ascent HC, HC with random restarts, **and** GA | `parking/optimizer.py` |
| Expert System rules | forward-chaining rule engine + explanation trace | `parking/expert.py` |
| Vehicle sizes, reserved spaces, occupancy, walking distance | Bike/Car/Van, disabled/staff bays, occupied/held sets, BFS walking distance to the door | `parking/model.py` |
| Update occupancy after parking or departure | `park()` / `depart()`, click an occupied slot in the GUI | `model.py`, `gui.py` |
| Separate allocation from navigation | `ParkingSystem.allocate()` vs `ParkingSystem.navigate()` | `parking/system.py` |
| Explain why each space was selected | per-vehicle explanation + expert-system trace | `system.py: _explain`, `expert.py` |
| Test cases: no compatible space, reserved, sizes, blocked routes, multiple vehicles | TC-01 ... TC-27 | `tests/test_all.py` |
| Performance comparison | 3 benchmark tables | `benchmark.py`, `results/` |

Not used on purpose: Prolog (the guideline lists it only for knowledge-base projects; the rule base here is a Python rule engine, which Option 10 allows as "Expert System rules").

## 2. Problem formulation

**Users / inputs / outputs.** Vehicles (size, optional permit) arrive at the entrance E. Output: a slot for each vehicle, a route to it, and an explanation.

**Assumptions.** Grid road network, 4-connected moves; traffic cell = cost 5, normal road = cost 1; a closed road cell cannot be entered; people walk at cost 1 per cell and ignore car traffic; one lot, one entrance, one building door D; synthetic data only.

### 2.1 Navigation as a state-space search problem
- State: grid cell (row, col).  Initial state: entrance.  Goal: the allocated slot.
- Actions: up/down/left/right; closed cells are removed; a slot cell can be entered only as the goal.
- Step cost: 1 or 5 (traffic).  Solution: a path; optimal = minimum total cost.
- Heuristic for A*: Manhattan distance. It is admissible and consistent because every step costs at least 1.

### 2.2 Allocation as a CSP
- Variables: one per arriving vehicle.  Domain of vehicle v: all parking slots.
- Hard constraints: C1 slot is free (not occupied/held) - C2 vehicle size <= slot size - C3 reserved slot needs the matching permit - C4 slot reachable from entrance and door (no closed road) - C5 all-different.
- C1-C4 are unary (they shrink the domain = node consistency); C5 is binary and is handled by backtracking with forward checking.

### 2.3 Optimisation objective (soft constraints)
```
J = sum_v [ w_drive*drive(v) + w_walk(v)*walk(v) + w_waste(v)*(slot_size - vehicle_size) ]  +  w_cong * sum_aisles C(n_aisle, 2)
```
drive = traffic-aware cost entrance->slot, walk = distance slot->door, waste = size mismatch, cong = pairs of vehicles sent to the same aisle.
The congestion term makes J **non-separable**: the best slot for each vehicle separately is not necessarily the best joint allocation, which is why a global search is meaningful.

### 2.4 Knowledge base (expert system)
14 IF-THEN rules in `expert.py`, e.g.
`R2: IF traffic cells exist THEN navigation = A*` - `R4/R5: IF occupancy >= 80% THEN scarce; IF scarce THEN waste weight x2` (rule chaining) -
`V1: IF permit = disabled THEN walk weight = 5` - `V6: IF no compatible slot THEN REJECT`.
Every fired rule is stored in a trace, which is the explanation facility.

## 3. Pipeline

```
arriving vehicles
   |  1. Expert System (batch rules)  -> navigation algorithm, optimiser, weights, alerts
   |  2. Node consistency             -> domains + reasons why slots were rejected
   |  3. Expert System (vehicle rules)-> per-vehicle weights, REJECT -> waiting list
   |  4. CSP backtracking (MRV + FC)  -> a VALID joint assignment
   |  5. Hill Climbing / HC restarts / GA -> improve J inside the valid space
   |  6. Explanation per vehicle
   v
allocated slots  ---->  NAVIGATION (BFS / DFS / IDDFS / UCS / A* / Greedy)  ---->  car drives, occupancy updated
```
If a batch is jointly infeasible the latest arrivals go to a waiting list, one by one, until the rest is feasible (first come, first served).

## 4. Algorithm justification

| Task | Chosen | Why | Why an alternative is less suitable |
|---|---|---|---|
| Route with equal costs | BFS | optimal in number of moves, cheapest | on weighted roads it ignores traffic (71% optimal in the benchmark) |
| Route with traffic | UCS / A* | optimal for additive cost; A* expands ~40% fewer nodes with the same cost | Greedy is fast but only 66% optimal; DFS only 33% optimal and takes long detours |
| Memory-bounded search | IDDFS | optimal in moves with O(depth) memory | re-expands nodes: ~9x more expansions than BFS here, no benefit on a small map |
| Valid allocation | CSP backtracking + MRV | hard constraints are naturally variables/domains/constraints | a plain loop over vehicles can strand a van that needs the only big bay |
| Improve J | Hill Climbing | cheap, large improvement from the first valid CSP solution | can stop in a local optimum -> restarts and GA are provided and compared |
| Policy / explanation | Expert System | transparent rules the user can read | a learned model could not justify each decision |

## 5. Test cases (27, all passing)

| ID | Category | What is checked |
|---|---|---|
| TC-01 | normal | all six algorithms find a route entrance -> slot |
| TC-02 | normal | UCS and A* cost = independent Dijkstra cost on 40 random lots with traffic; other algorithms never cheaper |
| TC-03 | normal | BFS and IDDFS give the minimum number of moves |
| TC-04 | normal | A* expands fewer nodes than UCS (40 lots) |
| TC-05 | failure | slot with all entrances closed: every algorithm returns "not found"; slot not in domain |
| TC-06 | boundary | start = goal gives cost 0, path of length 1 |
| TC-07 | normal | closed road forces a more expensive detour |
| TC-08 | normal | van's domain contains only large bays |
| TC-09 | normal | reserved bays only for matching permit (disabled vs staff) |
| TC-10 | failure | no compatible slot -> waiting list with explanation |
| TC-11 | normal | 10 arriving cars get 10 distinct valid slots |
| TC-12 | boundary/failure | more vans than van bays -> CSP infeasible, explanation produced |
| TC-13 | evaluation | MRV + FC need no more backtracking than plain backtracking |
| TC-14 | normal | closed road removes slot from the domain, rejection reason counted |
| TC-15 | normal | Hill Climbing is never worse than its start and stays valid |
| TC-16 | boundary | restarting HC from its result performs 0 moves (local optimum) |
| TC-17 | normal | HC+restarts and GA return valid, no-worse solutions |
| TC-18 | normal | disabled driver gets (almost) the shortest walk available |
| TC-19 | normal | expert system: no traffic -> BFS, traffic -> A* |
| TC-20 | normal | expert system: batch size 1 / 4 / 9 -> HC / HC-RR / GA |
| TC-21 | boundary | occupancy 79% vs 80%: rule chaining doubles waste weight only at 80% |
| TC-22 | failure | empty domain -> REJECT rule fires |
| TC-23 | normal | mixed batch (bike, car, van, staff, disabled): distinct, compatible slots + explanations |
| TC-24 | normal | held while driving, occupied after parking, free again after departure |
| TC-25 | normal | allocation cost equals the real navigation route cost |
| TC-26 | failure | 4 vehicles but 2 free slots -> 2 allocated, 2 waiting |
| TC-27 | failure | entrance sealed by closed roads -> nothing reachable, vehicle waits |

Sanity check on the tests themselves: injecting three bugs (inadmissible heuristic, removed reservation constraint, hill climbing that never moves) made TC-02, TC-09/TC-23 and TC-18 fail respectively.

## 6. Results (`python benchmark.py`, fixed seeds)

**Navigation** (300 random lots, 0-25 traffic cells, 0-2 closed roads)

| Algorithm | Optimal routes | Avg cost | Avg nodes expanded | Avg ms |
|---|---|---|---|---|
| BFS | 71% | 18.2 | 47.0 | 0.054 |
| DFS | 33% | 47.5 | 83.5 | 0.099 |
| IDDFS | 84% | 15.9 | 435.3 | 0.571 |
| UCS | 100% | 14.8 | 48.3 | 0.099 |
| A* | 100% | 14.8 | 28.9 | 0.063 |
| Greedy | 66% | 19.4 | 16.4 | 0.033 |

**CSP** - plain backtracking vs MRV: on feasible batches of 9 vehicles 307.8 -> 9.0 assignments; on infeasible batches 3,616,642 -> 49,467. Forward checking gave **no extra gain** here: the domains are nested by vehicle size and the only binary constraint is all-different, so MRV already avoids almost all dead ends. FC costs a little overhead (see `results/benchmark_results.md`).

**Optimisers** (J lower is better, 25 random batches per size)

| Batch | CSP only | Hill Climbing | HC + restarts | Genetic Algorithm |
|---|---|---|---|---|
| 3 | 102.7 | 85.8 (-16.5%) | 85.7 | 85.8 |
| 6 | 233.8 | 183.3 (-21.6%) | 182.8 | 183.1 |
| 10 | 422.8 | 330.0 (-21.9%) | 329.5 | 329.8 |

Interpretation: optimisation lowers J by 16-22% compared with the first valid CSP solution. A single Hill Climbing run already gets within 0.3% of the best value found by any method; restarts and the GA improve it by at most ~0.3% but cost roughly 14-100x more time. "Best found" is the best among these four methods, not a proven optimum. On this small problem HC is the sensible default; GA is kept for larger batches, where the expert system selects it.

## 7. Limitations and ethics
- One small fictional lot, synthetic occupancy, no live sensors, no real traffic data.
- Walking distance ignores stairs/lifts; cars never block each other inside a bay.
- Reservations are modelled only as permit types (disabled, staff); no time-based reservations.
- Optimiser quality is compared against the best of four methods, not against a proven optimum.
- The reserved bays for disabled drivers are protected by a hard constraint, never traded off for walking distance.
- Educational simulation: it must not be used to run a real car park.

## 8. Project structure
```
main.py            entry point (GUI / --demo / --tests / --bench)
gui.py             pygame interface
benchmark.py       performance comparison
parking/model.py   map, slots, vehicles, lot state, distances
parking/search.py  BFS DFS IDDFS UCS A* Greedy (navigation)
parking/csp.py     CSP: domains, backtracking, MRV, forward checking
parking/optimizer.py  objective J, Hill Climbing, restarts, Genetic Algorithm
parking/expert.py  rule engine + rules + trace
parking/system.py  allocate() / navigate() / park / depart
tests/test_all.py  27 test cases
legacy/smart_parking_original.py   the first version (BFS, DFS, UCS, A*, Greedy only)
```
