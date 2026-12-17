"""
Smart Parking Allocation and Navigation System  -  entry point

    python main.py            open the pygame window
    python main.py --demo     console demo (no window): allocation + explanation + route comparison
    python main.py --tests    run the unit tests
    python main.py --bench    run the benchmark (saves results/benchmark_results.md)
"""
import argparse
import random
import subprocess
import sys


def demo(seed: int = 3):
    from parking.expert import format_trace
    from parking.model import ENTRANCE, Vehicle
    from parking.search import compare_all
    from parking.system import ParkingSystem

    system = ParkingSystem(seed=seed)
    system.lot.randomize(0.55, 10, 1)
    vehicles = [Vehicle("V1", 2), Vehicle("V2", 3), Vehicle("V3", 1), Vehicle("V4", 2, "disabled"), Vehicle("V5", 2, "staff")]
    print(f"Lot: {len(system.lot.free_slots())} free of {len(system.lot.slots)} slots, "
          f"{len(system.lot.traffic)} traffic cells, {len(system.lot.blocked)} closed road cell(s)\n")
    print("Arriving together:", ", ".join(v.label for v in vehicles), "\n")
    rep = system.allocate(vehicles)
    print("=== EXPERT SYSTEM TRACE (rules that fired) ===")
    print("\n".join(rep.trace))
    print(f"\n=== ALLOCATION  (CSP: {rep.csp_stats.nodes} assignments, {rep.csp_stats.backtracks} backtracks; "
          f"optimiser: {rep.opt.method}) ===")
    print(f"objective J: {rep.initial_cost:.1f} (first valid CSP solution) -> {rep.final_cost:.1f} (after optimisation)\n")
    for vid, lines in rep.explanations.items():
        print("\n".join(("  " if i else "") + l for i, l in enumerate(lines))); print()
    for vid, why in rep.waiting.items():
        print(f"{vid} WAITING: {why}")
    if rep.assignments:
        vid, slot = next(iter(rep.assignments.items()))
        print(f"=== NAVIGATION for {vid} to slot {slot}: all algorithms ===")
        print(f"{'algo':<8}{'found':<7}{'cost':<6}{'moves':<7}{'expanded':<10}{'ms':<8}")
        for r in compare_all(system.lot, ENTRANCE, slot):
            print(f"{r.algo:<8}{str(r.found):<7}{r.cost:<6}{r.hops:<7}{r.n_expanded:<10}{r.runtime_ms:<8.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true"); ap.add_argument("--tests", action="store_true")
    ap.add_argument("--bench", action="store_true")
    a = ap.parse_args()
    if a.demo: demo()
    elif a.tests: sys.exit(subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]))
    elif a.bench: sys.exit(subprocess.call([sys.executable, "benchmark.py"]))
    else:
        import gui
        gui.main()
