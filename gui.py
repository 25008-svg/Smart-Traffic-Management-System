"""
gui.py  -  pygame visualisation of the Smart Parking Allocation and Navigation System.
    pip install pygame      ->      python main.py

Controls
    B / C / V        add a Bike / Car / Van to the arrival queue
    D / S            add a Car with a DISABLED / STAFF permit        N = random vehicle
    A                allocate every waiting vehicle together (Expert System -> CSP -> optimiser)
    SPACE            drive the next allocated vehicle to its slot (allocates first if needed)
    1-7              navigation algorithm: BFS DFS IDDFS UCS A* Greedy Auto(expert decides)
    O                cycle allocation optimiser: AUTO / CSP only / HC / HC-RR / GA
    M                toggle bottom panel: allocation explanation  <->  algorithm comparison
    Left click       toggle a slot occupied/free (click an occupied slot = vehicle departs)
    Right click      toggle TRAFFIC on a road cell (cost 5);   Shift + Right click = close road
    R                reset lot
"""
import random
import sys

import pygame

from parking.model import COLS, DOOR, ENTRANCE, MAP, ROWS, SIZE_NAME, SLOT_LETTER, Vehicle, random_vehicle
from parking.search import ALGORITHMS, compare_all
from parking.system import OPTIMIZERS, ParkingSystem

S, GW, GH, SIDE, BOTTOM = 36, COLS * 36, ROWS * 36, 460, 190
W, H = GW + SIDE, GH + BOTTOM
NAV = list(ALGORITHMS) + ["Auto"]
OPT_NAMES = {"AUTO": "AUTO (expert decides)", "CSP": "CSP only (no optimiser)", "HC": "Hill Climbing",
             "HC-RR": "Hill Climbing + restarts", "GA": "Genetic Algorithm"}

BG, WALL, ROAD = (20, 22, 28), (35, 38, 48), (75, 80, 92)
FREE, OCC, HELD, TRAFFIC, BLOCKED, EXPLORED = (60, 180, 100), (200, 60, 60), (240, 185, 60), (215, 140, 60), (120, 30, 40), (90, 150, 220)
RES_COL = {"disabled": (60, 200, 230), "staff": (175, 115, 235)}
WHITE, GREY, LGREY, YELLOW = (255, 255, 255), (140, 145, 160), (200, 200, 210), (250, 220, 70)


class App:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Smart Parking Allocation and Navigation System")
        self.clock = pygame.time.Clock()
        names = "arial,liberationsans,dejavusans,freesans"
        self.f1, self.f2, self.f3 = (pygame.font.SysFont(names, 20, True), pygame.font.SysFont(names, 14),
                                     pygame.font.SysFont(names, 13))
        self.mono = pygame.font.SysFont("dejavusansmono,couriernew,liberationmono,monospace", 13)
        self.system = ParkingSystem(seed=random.randrange(10 ** 6))
        self.rng = random.Random()
        self.nav_i, self.opt_i, self.mode = 4, 0, "alloc"
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self):
        self.system.lot.randomize(0.55, 10, 0)
        self.queue, self.counter = [], 0
        self.phase, self.res, self.cur, self.ei, self.pi, self.tick, self.step = "idle", None, None, 0, 0, 0, 2
        self.report, self.compare, self.goal, self.used_algo = None, [], None, "-"
        self.msg = "Add vehicles with B / C / V / D / S / N, then press A (allocate) and SPACE (drive)."

    def add_vehicle(self, size, permit=None, random_one=False):
        if len(self.queue) >= 7:
            self.msg = "Queue is full (7)."; return
        self.counter += 1
        vid = f"V{self.counter}"
        v = random_vehicle(self.rng, vid) if random_one else Vehicle(vid, size, permit)
        self.queue.append(dict(v=v, status="waiting", slot=None))
        self.msg = f"{v.label} joined the arrival queue."

    def allocate_waiting(self):
        waiting = [q for q in self.queue if q["status"] == "waiting"]
        if not waiting:
            self.msg = "No waiting vehicles."; return False
        self.report = self.system.allocate([q["v"] for q in waiting], OPTIMIZERS[self.opt_i])
        for q in waiting:
            if q["v"].vid in self.report.assignments:
                q["status"], q["slot"] = "allocated", self.report.assignments[q["v"].vid]
        n_ok, n_w = len(self.report.assignments), len(self.report.waiting)
        self.msg = f"Allocated {n_ok} vehicle(s) with {self.report.optimizer}" + (f", {n_w} on waiting list" if n_w else "") + "."
        self.mode = "alloc"
        return n_ok > 0

    def start_drive(self):
        if self.phase != "idle":
            return
        pick = lambda: next((q for q in self.queue if q["status"] == "allocated"), None)
        nxt = pick()
        if nxt is None:
            if self.allocate_waiting():
                nxt = pick()
            if nxt is None:
                return
        algo = self.system.recommend_nav() if NAV[self.nav_i] == "Auto" else NAV[self.nav_i]
        self.used_algo = algo
        res = self.system.navigate(nxt["slot"], algo)
        if not res.found:
            self.system.lot.held.pop(nxt["slot"], None)
            nxt["status"], nxt["slot"] = "waiting", None
            self.msg = f"{nxt['v'].vid}: no route to the slot ({algo}) - released, back to waiting."; return
        self.cur, self.res, self.goal = nxt, res, nxt["slot"]
        self.compare = compare_all(self.system.lot, ENTRANCE, self.goal)
        self.ei, self.pi, self.phase = 0, 0, "explore"
        self.step = max(1, len(res.expanded) // 100)
        self.msg = f"{nxt['v'].label} -> slot {self.goal}: {algo} exploring ({res.n_expanded} nodes)..."

    def edit_lot(self, e):
        p = (e.pos[1] // S, e.pos[0] // S)
        lot, ch = self.system.lot, MAP[p[0]][p[1]]
        if e.button == 1 and p in lot.slots and p not in lot.held:
            if p in lot.occupied:
                who = self.system.depart(p); self.msg = f"{who} left slot {p} - slot is free again."
            else:
                lot.occupied[p] = "X"; self.msg = f"Slot {p} marked occupied."
        elif e.button == 3 and ch == "." and p != ENTRANCE:
            if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                lot.blocked ^= {p}; lot.traffic.discard(p); self.msg = f"Road {p} {'closed' if p in lot.blocked else 'reopened'}."
            else:
                lot.traffic ^= {p}; lot.blocked.discard(p); self.msg = f"Traffic {'added' if p in lot.traffic else 'removed'} at {p}."
        self.res, self.goal = None, None

    # ------------------------------------------------------------------ loop
    def update(self):
        self.tick += 1
        if self.phase == "explore":
            self.ei += self.step
            if self.ei >= self.res.n_expanded:
                self.ei, self.phase, self.pi = self.res.n_expanded, "drive", 0
                self.msg = f"Route found by {self.used_algo}: cost {self.res.cost}, {self.res.hops} moves. Driving..."
        elif self.phase == "drive" and self.tick % 6 == 0:
            self.pi += 1
            if self.pi >= len(self.res.path) - 1:
                self.pi = len(self.res.path) - 1
                self.system.confirm_parked(self.cur["v"].vid, self.goal)
                self.msg = f"{self.cur['v'].vid} parked in slot {self.goal}. (SPACE = next vehicle)"
                self.queue.remove(self.cur); self.cur, self.phase = None, "idle"

    def events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if self.phase != "idle":
                continue
            if e.type == pygame.KEYDOWN:
                k = e.key
                if k == pygame.K_SPACE: self.start_drive()
                elif k == pygame.K_a: self.allocate_waiting()
                elif k == pygame.K_r: self.reset()
                elif k == pygame.K_m: self.mode = "cmp" if self.mode == "alloc" else "alloc"
                elif k == pygame.K_o: self.opt_i = (self.opt_i + 1) % len(OPTIMIZERS)
                elif k == pygame.K_b: self.add_vehicle(1)
                elif k == pygame.K_c: self.add_vehicle(2)
                elif k == pygame.K_v: self.add_vehicle(3)
                elif k == pygame.K_d: self.add_vehicle(2, "disabled")
                elif k == pygame.K_s: self.add_vehicle(2, "staff")
                elif k == pygame.K_n: self.add_vehicle(0, random_one=True)
                elif pygame.K_1 <= k <= pygame.K_7: self.nav_i = k - pygame.K_1
            if e.type == pygame.MOUSEBUTTONDOWN and e.pos[0] < GW and e.pos[1] < GH:
                self.edit_lot(e)

    # ------------------------------------------------------------------ drawing
    def text(self, font, s, col, x, y, maxw=None):
        if maxw:
            while font.size(s)[0] > maxw and len(s) > 4:
                s = s[:-4] + "..."
        self.screen.blit(font.render(s, True, col), (x, y))

    def rect(self, p, shrink=0):
        return pygame.Rect(p[1] * S, p[0] * S, S, S).inflate(-shrink, -shrink)

    def draw_grid(self):
        lot = self.system.lot
        explored = set(self.res.expanded[:self.ei]) if self.res else set()
        for r in range(ROWS):
            for c in range(COLS):
                p, ch = (r, c), MAP[r][c]
                if ch == "#": col = WALL
                elif ch == "P":
                    col = HELD if p in lot.held else OCC if p in lot.occupied else FREE
                elif ch == "D": col = (40, 150, 150)
                else:
                    col = BLOCKED if p in lot.blocked else TRAFFIC if p in lot.traffic else ROAD
                    if p in explored and p not in lot.blocked: col = EXPLORED
                pygame.draw.rect(self.screen, col, self.rect(p, 2), border_radius=6)
                if ch == "P":
                    slot = lot.slots[p]
                    if slot.reserved:
                        pygame.draw.rect(self.screen, RES_COL[slot.reserved], self.rect(p, 2), 3, border_radius=6)
                    if p in lot.held:
                        self.text(self.f3, lot.held[p], (30, 30, 30), p[1] * S + 6, p[0] * S + 10)
                    elif p in lot.occupied:
                        self.text(self.f3, lot.occupied[p] if lot.occupied[p] != "X" else "", WHITE, p[1] * S + 6, p[0] * S + 10)
                    else:
                        self.text(self.f2, SLOT_LETTER[slot.size], (15, 60, 35), p[1] * S + 13, p[0] * S + 9)
                if p in lot.blocked:
                    pygame.draw.line(self.screen, WHITE, self.rect(p, 12).topleft, self.rect(p, 12).bottomright, 3)
                    pygame.draw.line(self.screen, WHITE, self.rect(p, 12).topright, self.rect(p, 12).bottomleft, 3)
        self.text(self.f1, "E", WHITE, ENTRANCE[1] * S + 12, ENTRANCE[0] * S + 7)
        self.text(self.f1, "D", WHITE, DOOR[1] * S + 12, DOOR[0] * S + 7)
        if self.res and self.phase != "explore":
            for p in self.res.path:
                pygame.draw.rect(self.screen, YELLOW, self.rect(p, 22), border_radius=6)
        if self.goal and self.res:
            pygame.draw.rect(self.screen, WHITE, self.rect(self.goal), 3, border_radius=6)
        if self.res and self.phase == "drive":
            car = self.rect(self.res.path[self.pi], 10)
            pygame.draw.rect(self.screen, (40, 120, 255), car, border_radius=8)
            pygame.draw.rect(self.screen, WHITE, car, 2, border_radius=8)

    def draw_side(self):
        pygame.draw.rect(self.screen, (28, 30, 38), (GW, 0, SIDE, H))
        x0, x1, lot = GW + 14, GW + 14 + 232, self.system.lot
        y = 8
        self.text(self.f1, "Smart Parking AI", WHITE, x0, y); y += 30
        self.text(self.f2, "Navigation algorithm  [1-7]", GREY, x0, y); y += 19
        for i, a in enumerate(NAV):
            lab = a if a != "Auto" else "Auto (expert decides)"
            self.text(self.f2, f"[{i + 1}] {lab}", YELLOW if i == self.nav_i else LGREY, x0 + 6, y); y += 18
        y += 6
        self.text(self.f2, "Allocation optimiser  [O]", GREY, x0, y); y += 19
        for i, o in enumerate(OPTIMIZERS):
            self.text(self.f2, OPT_NAMES[o], YELLOW if i == self.opt_i else LGREY, x0 + 6, y); y += 18
        y += 6
        r = self.res
        free = len(lot.free_slots())
        for line in [f"Last route by : {self.used_algo}", f"Free slots    : {free}/{len(lot.slots)}",
                     f"Nodes explored: {min(self.ei, r.n_expanded) if r else 0}/{r.n_expanded if r else 0}",
                     f"Path moves    : {r.hops if r else 0}", f"Path cost     : {r.cost if r else 0}",
                     f"Runtime       : {r.runtime_ms:.3f} ms" if r else "Runtime       : -",
                     f"Objective J   : {self.report.initial_cost:.1f} -> {self.report.final_cost:.1f}" if self.report and self.report.assignments else "Objective J   : -"]:
            self.text(self.f2, line, (230, 230, 235), x0, y, 232); y += 18
        # right column
        y = 40
        self.text(self.f2, "Arrival queue", GREY, x1, y); y += 19
        for q in self.queue[:7]:
            st = f"-> {q['slot']}" if q["slot"] else "waiting"
            self.text(self.f2, f"{q['v'].label} {st}", YELLOW if q is self.cur else LGREY, x1 + 4, y, 214); y += 18
        y = 40 + 19 + 7 * 18 + 10
        self.text(self.f2, "Legend", GREY, x1, y); y += 19
        for col, name in [(FREE, "Free (B/C/V = bay size)"), (OCC, "Occupied"), (HELD, "Allocated (car coming)"),
                          (TRAFFIC, "Traffic (cost 5)"), (BLOCKED, "Closed road"), (EXPLORED, "Explored node"), (YELLOW, "Final path")]:
            pygame.draw.rect(self.screen, col, (x1, y + 2, 13, 13), border_radius=3)
            self.text(self.f3, name, LGREY, x1 + 20, y + 1); y += 17
        for col, name in [(RES_COL["disabled"], "border = disabled-reserved"), (RES_COL["staff"], "border = staff-reserved")]:
            pygame.draw.rect(self.screen, col, (x1, y + 2, 13, 13), 2, border_radius=3)
            self.text(self.f3, name, LGREY, x1 + 20, y + 1); y += 17
        self.draw_help(x0, GH + 8)

    def draw_help(self, x, y):
        self.text(self.f2, "Controls", GREY, x, y); y += 19
        for line in ["B / C / V / D / S / N  : add Bike / Car / Van / Disabled / Staff / random",
                     "A : allocate all waiting      SPACE : drive next vehicle      R : reset",
                     "M : explanation <-> algorithm comparison panel",
                     "Left click slot : occupy / vehicle leaves (slot freed)",
                     "Right click road : traffic (cost 5)     Shift + Right click : close road"]:
            self.text(self.f3, line, LGREY, x, y, SIDE - 28); y += 17

    def draw_bottom(self):
        pygame.draw.rect(self.screen, (26, 28, 36), (0, GH, GW, BOTTOM))
        self.text(self.f1, self.msg, WHITE, 12, GH + 6, GW - 24)
        y = GH + 36
        if self.mode == "cmp":
            self.text(self.f2, "Algorithm comparison for the current route (same start, same goal)", YELLOW, 12, y, GW - 24); y += 20
            hdr = f"{'Algorithm':<10}{'found':<8}{'cost':<7}{'moves':<8}{'expanded':<10}{'frontier':<10}{'ms':<8}"
            self.text(self.mono, hdr, GREY, 12, y); y += 17
            best = min((r.cost for r in self.compare if r.found), default=None)
            for r in self.compare:
                line = f"{r.algo:<10}{str(r.found):<8}{r.cost:<7}{r.hops:<8}{r.n_expanded:<10}{r.max_frontier:<10}{r.runtime_ms:<8.3f}"
                self.text(self.mono, line,
                          (110, 230, 140) if r.found and r.cost == best else LGREY, 12, y); y += 16
            if not self.compare:
                self.text(self.f2, "Drive a vehicle first (SPACE) to see the comparison.", GREY, 12, y)
        elif self.report:
            lines = self.report.summary_lines()
            for i, ln in enumerate(lines[:9]):
                self.text(self.f3, ln, YELLOW if i == 0 else LGREY if not ln.startswith("ALERT") else (255, 140, 120), 12, y, GW - 24); y += 16
            if len(lines) > 9:
                self.text(self.f3, f"... {len(lines) - 9} more (run: python main.py --demo for the full explanation)", GREY, 12, y)
        else:
            self.text(self.f2, "Allocation explanations appear here after pressing A.", GREY, 12, y)

    def run(self):
        while True:
            self.events(); self.update()
            self.screen.fill(BG)
            self.draw_grid(); self.draw_side(); self.draw_bottom()
            pygame.display.flip()
            self.clock.tick(60)


def main():
    App().run()


if __name__ == "__main__":
    main()
