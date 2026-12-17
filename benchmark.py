"""
benchmark.py  -  performance comparison (guideline: "Evaluation" + "performance comparison").
    python benchmark.py            -> prints 3 tables and saves results/benchmark_results.md

Table 1  navigation algorithms   : optimality, path cost, nodes expanded, runtime, frontier size
Table 2  CSP solver variants     : plain backtracking vs +MRV vs +MRV+forward checking
Table 3  allocation optimisers   : CSP-only vs Hill Climbing vs HC+restarts vs Genetic Algorithm
All experiments use fixed random seeds, so the numbers are reproducible.
"""
import os
import random
import statistics as st

from parking import csp
from parking.model import ENTRANCE, ParkingLot, Vehicle, random_vehicle
from parking.optimizer import Objective, Weights, genetic, hill_climb, hill_climb_restarts
from parking.search import ALGORITHMS, run_search


def table(title, header, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "| " + " | ".join(str(x).ljust(w) for x, w in zip(r, widths)) + " |"
    out = [f"### {title}", "", line(header), "|" + "|".join("-" * (w + 2) for w in widths) + "|"]
    out += [line(r) for r in rows]
    return "\n".join(out) + "\n"


def nav_table(n=300):
    rng = random.Random(42)
    acc = {a: dict(cost=[], opt=0, exp=[], ms=[], fr=[], fail=0) for a in ALGORITHMS}
    done = 0
    while done < n:
        lot = ParkingLot(rng.random()); lot.randomize(rng.uniform(0.3, 0.7), rng.randint(0, 25), rng.randint(0, 2))
        met = lot.slot_metrics()
        free = [p for p in lot.free_slots() if p in met]
        if not free:
            continue
        slot = rng.choice(free); best = met[slot][0]; done += 1
        for a in ALGORITHMS:
            r = run_search(lot, a, ENTRANCE, slot)
            d = acc[a]
            if not r.found:
                d["fail"] += 1; continue
            d["cost"].append(r.cost); d["exp"].append(r.n_expanded); d["ms"].append(r.runtime_ms); d["fr"].append(r.max_frontier)
            d["opt"] += r.cost == best
    rows = []
    for a, d in acc.items():
        rows.append([a, f"{100 * d['opt'] / n:.0f}%", f"{st.mean(d['cost']):.1f}", f"{st.mean(d['exp']):.1f}",
                     f"{st.mean(d['ms']):.3f}", f"{st.mean(d['fr']):.1f}", d["fail"]])
    return table(f"Table 1 - Navigation algorithms ({n} random lots, traffic 0-25 cells, 0-2 closed roads)",
                 ["Algorithm", "Optimal routes", "Avg path cost", "Avg nodes expanded", "Avg runtime (ms)", "Avg max frontier", "Failures"], rows)


def csp_table(trials=40):
    modes = {"Backtracking": dict(mrv=False, forward_checking=False),
             "+ MRV": dict(mrv=True, forward_checking=False),
             "+ MRV + Forward checking": dict(mrv=True, forward_checking=True)}

    def run(make_batch, count, label):
        rng = random.Random(7)
        acc = {m: dict(nodes=[], bt=[], ms=[]) for m in modes}
        done = 0
        while done < count:
            lot = ParkingLot(rng.random()); lot.randomize(0.6 if label == "feasible" else 0.5, 8, 0)
            vs = make_batch(lot, rng)
            d, _ = csp.build_domains(lot, vs, lot.slot_metrics())
            sols = {m: csp.solve(vs, d, **kw) for m, kw in modes.items()}
            if (sols["+ MRV + Forward checking"][0] is not None) != (label == "feasible"):
                continue
            done += 1
            for m, (_, s) in sols.items():
                acc[m]["nodes"].append(s.nodes); acc[m]["bt"].append(s.backtracks); acc[m]["ms"].append(s.runtime_ms)
        return [[m, f"{st.mean(a['nodes']):.1f}", f"{st.mean(a['bt']):.1f}", f"{st.mean(a['ms']):.3f}"] for m, a in acc.items()]

    def feasible_batch(lot, rng):      # small vehicles listed first = deliberately unhelpful variable order
        return sorted([random_vehicle(rng, f"V{i}") for i in range(9)], key=lambda v: v.size)

    def infeasible_batch(lot, rng):    # one more van than free (unreserved) van bays -> solver must PROVE "no solution"
        nvan = len([p for p in lot.free_slots() if lot.slots[p].size == 3 and not lot.slots[p].reserved])
        return [Vehicle(f"C{i}", 2) for i in range(2)] + [Vehicle(f"V{i}", 3) for i in range(nvan + 1)]

    hdr = ["Solver", "Avg assignments tried", "Avg backtracks", "Avg runtime (ms)"]
    t2a = table(f"Table 2a - CSP solver variants, FEASIBLE batches ({trials} batches of 9 vehicles, lot 60% full)", hdr,
                run(feasible_batch, trials, "feasible"))
    t2b = table("Table 2b - CSP solver variants, INFEASIBLE batches (20 batches: 2 cars + one van more than free van bays)", hdr,
                run(infeasible_batch, 20, "infeasible"))
    return t2a + "\n" + t2b


def opt_table(sizes=(3, 6, 10), trials=25):
    rows = []
    for n in sizes:
        rng = random.Random(100 + n)
        acc = {k: dict(J=[], ms=[], ev=[]) for k in ("CSP only", "Hill Climbing", "HC + restarts", "Genetic Algorithm")}
        best_gap = {k: [] for k in acc}
        done = 0
        while done < trials:
            lot = ParkingLot(rng.random()); lot.randomize(0.4, 8, 0)
            vs = [random_vehicle(rng, f"V{i}") for i in range(n)]
            met = lot.slot_metrics()
            d, _ = csp.build_domains(lot, vs, met)
            a0, _ = csp.solve(vs, d)
            if a0 is None:
                continue
            done += 1
            obj = Objective(lot, vs, met)
            r_rng = random.Random(done)
            res = {"CSP only": (obj.total(a0), 0.0, 1)}
            for name, fn in (("Hill Climbing", lambda: hill_climb(obj, d, a0)),
                             ("HC + restarts", lambda: hill_climb_restarts(obj, d, a0,
                                  lambda: csp.solve(vs, d, value_order="random", rng=r_rng)[0], restarts=15)),
                             ("Genetic Algorithm", lambda: genetic(obj, d, a0, rng=random.Random(done)))):
                r = fn(); res[name] = (r.cost, r.runtime_ms, r.evaluations)
            best = min(v[0] for v in res.values())
            for k, (J, ms, ev) in res.items():
                acc[k]["J"].append(J); acc[k]["ms"].append(ms); acc[k]["ev"].append(ev)
                best_gap[k].append(100 * (J - best) / best)
        base = st.mean(acc["CSP only"]["J"])
        for k, a in acc.items():
            rows.append([n, k, f"{st.mean(a['J']):.1f}", f"{100 * (base - st.mean(a['J'])) / base:.1f}%",
                         f"{st.mean(best_gap[k]):.1f}%", f"{st.mean(a['ms']):.1f}", f"{st.mean(a['ev']):.0f}"])
    return table(f"Table 3 - Allocation optimisers (objective J, lower is better; {trials} random batches per size)",
                 ["Batch", "Method", "Avg J", "Improvement vs CSP-only", "Gap to best found", "Avg runtime (ms)", "Avg evaluations"], rows)


if __name__ == "__main__":
    out = "# Benchmark results (generated by benchmark.py)\n\n" + nav_table() + "\n" + csp_table() + "\n" + opt_table()
    print(out)
    os.makedirs("results", exist_ok=True)
    with open("results/benchmark_results.md", "w", encoding="utf-8") as f:
        f.write(out)
    print("saved -> results/benchmark_results.md")
