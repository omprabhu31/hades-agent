"""Snakestones that hang over a pit, out of the sword's reach (handoff 380).

A blow of his own pushes a crystal out over a pit, up to 300 units past the
edge. The approach knows only the way to a place to swing from, finds none and
walks him up and down the edge, under the beams. While nothing else is left in
the fight, he goes to a place from which a throw gets there, then to the stones
that lie on his floor, and with none to be had to where no beam reaches him.

All places are in map orientation. `grid.cells` are the cells he can NOT stand on.
"""

import heapq
import math

from agent.env.navigation import COMBAT_WALK_STEP
from agent.macro import planner, styx
from agent.policy.snakestones import HALF, REACH, SIDES

# From where the policy swings (`attack_range`). As the approach does, this asks for a cell so near:
# cells keep up to 38 units off an edge, and leaning on it he may get a little nearer than they say.
SWORD = 240.0
APPROACH = SWORD - COMBAT_WALK_STEP  # the ordinary approach looks only for places so near an enemy
SCRAP = 200  # cells
LEAK = 200.0  # so far from where the map had a hole he looks again
STAY = 150.0  # another crystal must be so much nearer to turn him round
STAND_OFF = 20.0  # a throw's place lies so far inside its range: he cannot stop on the spot
PICKUP = 60.0  # of the 85 to 100 units from which he picks a stone up
PACE = 250.0  # units a second on the way with its dodges: live139 had 225 to 290
PATIENCE = 1.5  # seconds on the way without getting nearer
NEARER = 24.0
REST = 6.0  # then the ordinary approach has its turn
PAUSE = 0.25  # no decision takes so long: a dodge came in between
WAIT = 45.0  # a stone sticks in a crystal for about 15 s and lies for 25: longer is no use
_STEPS = [(i, j, math.hypot(i, j)) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]


class FarCrystals:
    def __init__(self):
        self._visit = self._grid = None
        self._floor: frozenset = frozenset()
        self._leaks = None  # where he stood when the map had a hole: finding that out takes 0.1 s
        self._off: set = set()  # the ids of the Brimstones off his floor
        self._known: dict = {}  # what the walls do between a cell and a crystal
        self._goal = None  # (what for, cell)
        self._walk = None  # least way left, when that was, when he was last asked
        self._rest = self._no_fetching = -math.inf
        self._waits = None  # since when he has waited for a stone
        self.chosen = None  # the id of the crystal he goes for past one out of reach

    def out_of_reach(self, visit, grid, start, enemies) -> bool:
        """Whether nothing but Snakestones is left and he can walk to none of them."""
        if not enemies or any(enemy.get("name") not in SIDES for enemy, _ in enemies):
            return False
        self._stand(visit, grid, start)
        return bool(self._floor) and not any(self._around(place, SWORD) for _, place in enemies)

    def off_floor(self, visit, grid, start, ident, place) -> bool:
        """Whether no place on his floor lets him swing at a crystal (handoff 404). Once it is so, it has
        to come as near as the ordinary approach asks before he turns back: they drift to and fro."""
        self._stand(visit, grid, start)
        near = APPROACH if ident in self._off else SWORD
        off = bool(self._floor) and not any(self.line(cell, place) for cell in self._around(place, near))
        (self._off.add if off else self._off.discard)(ident)
        return off

    def goal(self, visit, grid, start, places, nearest):
        """Which of several crystals to go for ({its id: place}): one he can swing at from his
        floor, where another is out of reach. The nearest such one, but he does not waver between
        two about as far away. `nearest` if there is no such choice."""
        self._stand(visit, grid, start)
        near = {ident: math.dist(start, place) for ident, place in places.items()
                if any(self.line(cell, place) for cell in self._around(place, SWORD))}
        if not near or len(near) == len(places):
            self.chosen = None
            return nearest
        self.chosen = min(near, key=lambda ident: near[ident] - STAY * (ident == self.chosen))
        return self.chosen

    def _stand(self, visit, grid, start):
        if visit != self._visit or grid is not self._grid:
            self.__init__()
            self._visit, self._grid = visit, grid
        if (self._leaks is None or math.dist(self._leaks, start) > LEAK) and self._cell(start) is None:
            self._floor = self._joined(start)

    def _joined(self, start):
        """The floor he can walk on. Leaning on an edge he can be nearest to a scrap of a
        few cells, as behind the pillar of D_Combat02: that is not where he is."""
        x, y = planner.cell_at(*start)
        near = sorted(((x + i, y + j) for i in range(-6, 7) for j in range(-6, 7) if (x + i, y + j) not in self._grid.cells),
                      key=lambda cell: math.dist(planner.centre(cell), start))
        best = frozenset()
        for cell in near:
            if cell not in best:
                cells = frozenset(styx.reachable_cells(self._grid.cells, planner.centre(cell)))
                if len(cells) >= styx.MAX_FLOOD_CELLS:  # the map leaks
                    self._leaks = start
                    return frozenset()
                best = max(best, cells, key=len)
                if len(best) >= SCRAP:
                    break
        return best

    def way(self, now, start, crystals, ammo, stones, cast, zones=()):
        """(what for, the way there as places); None to leave it to the ordinary approach.

        `crystals`: their places. `stones`: those on the floor as (place, seconds until the
        game gives it back). `cast`: the least and the greatest range of a throw. An empty
        way: he is there."""
        if ammo:
            jobs = [("throw", lambda cell: any(
                cast[0] + STAND_OFF < math.dist(planner.centre(cell), place) <= cast[1] - STAND_OFF
                and self.line(cell, place) for place in crystals), None)]
        else:
            near = {cell: left for place, left in stones for cell in self._around(place, PICKUP)}
            jobs = [("fetch", near.__contains__, near), ("hide", lambda cell: self._shelter(cell, crystals), None)]
        return self._first(now, start, crystals, jobs, zones)

    def swing(self, now, start, ident, place, zones=()):
        """The same to a place to swing at the chosen crystal from, where the ordinary approach finds none."""
        if ident != self.chosen:
            return None
        return self.to_swing(now, start, place, zones)

    def to_swing(self, now, start, place, zones=()):
        """The same for any crystal."""
        if any(self.line(cell, place) for cell in self._around(place, APPROACH)):
            return None
        return self._first(now, start, (), [("swing", lambda cell: math.dist(planner.centre(cell), place) <= SWORD
                                             and self.line(cell, place), None)], zones)

    def _first(self, now, start, crystals, jobs, zones):
        """The way for the first of the jobs that has one."""
        start = self._cell(start)
        if now < self._rest or start is None:
            return None
        shut = {cell for zone in zones for cell in self._inside(zone)}
        for what, fits, near in jobs:
            if near == {} or what == "fetch" and now < self._no_fetching:
                continue
            way = [start] if what == "hide" and start not in shut and self._covered(start, crystals) else None
            if way is None and self._goal is not None and self._goal[0] == what and fits(self._goal[1]):
                goal = self._goal[1]
                way = self._search(start, goal.__eq__, shut, goal, limit=near)
            if way is None:
                way = self._search(start, fits, shut, limit=near)
            if way is None:
                continue
            if self._goal != (what, way[-1]):
                self._goal, self._walk = (what, way[-1]), None
            left = planner.CELL * (len(way) - 1)
            if what == "hide" and self._overdue(now) or (left or what != "hide") and self._stuck(now, left):
                self._goal = self._walk = None
                if what == "fetch":  # out of the beams, then, rather than up and down under them
                    self._no_fetching = now + REST
                    continue
                self._rest = now + REST
                return None
            if what != "hide":
                self._waits = None
            return what, [planner.centre(cell) for cell in way[1:]]
        self._goal = self._walk = None
        return None

    def line(self, start, place) -> bool:
        """Whether a throw from a cell gets to a crystal. 112 of 135 recorded ones hit where
        the map says so, 4 of 31 where it does not (`runtime/analysis/380/throws.py`)."""
        return self._ask("line", start, place, lambda point: self._grid.attack_clear(point, place))

    def _shelter(self, cell, crystals):
        """Covered with some floor about it: his steps of 54 units do not end on a given cell."""
        x, y = cell
        return all(other in self._floor and self._covered(other, crystals)
                   for other in (cell, (x + 2, y), (x - 2, y), (x, y + 2), (x, y - 2)))

    def _covered(self, cell, crystals):
        """Out of every crystal's beams: beyond their reach, or his whole width behind what stops them."""
        def stopped(point, place):
            away = math.dist(point, place)
            aside = ((point[1] - place[1]) * HALF / away, (place[0] - point[0]) * HALF / away)
            return all(self._grid.beam_stopped(place, (point[0] + side * aside[0], point[1] + side * aside[1]))
                       for side in (0, 1, -1))
        return all(math.dist(planner.centre(cell), place) > REACH + 2 * HALF
                   or self._ask("beam", cell, place, lambda point, place=place: stopped(point, place))
                   for place in crystals)

    def _ask(self, what, cell, place, answer):
        key = what, cell, round(place[0] / 10), round(place[1] / 10)
        if key not in self._known:
            if len(self._known) > 40000:
                self._known.clear()
            self._known[key] = answer(planner.centre(cell))
        return self._known[key]

    def _around(self, place, radius):
        x, y = planner.cell_at(*place)
        span = int(radius // planner.CELL) + 1
        return [cell for i in range(-span, span + 1) for j in range(-span, span + 1)
                if (cell := (x + i, y + j)) in self._floor and math.dist(planner.centre(cell), place) <= radius]

    def _inside(self, zone):
        x, y, size, *end = zone
        far = size + (math.dist((x, y), end) if len(end) == 2 else 0.0)
        return [cell for cell in self._around((x, y), far)
                if planner.zone_gap(zone, planner.centre(cell), planner.centre(cell)) <= size]

    def _cell(self, point):
        """The cell of his floor he stands on, or beside when he leans on an edge."""
        return min(self._around(point, 6 * planner.CELL),
                   key=lambda cell: math.dist(planner.centre(cell), point), default=None)

    def _search(self, start, fits, shut, goal=None, limit=None):
        """The shortest way over the floor to a cell that fits. `limit`: seconds left for each of them."""
        def rest(cell):
            return math.dist(cell, goal) if goal else 0.0

        queue, before, cost = [(rest(start), start)], {start: None}, {start: 0.0}
        done = set()
        while queue:
            _, cell = heapq.heappop(queue)
            if cell in done:
                continue
            done.add(cell)
            if cell not in shut and fits(cell) and (
                    limit is None or cost[cell] * planner.CELL <= PACE * limit[cell]):
                way = [cell]
                while before[way[-1]] is not None:
                    way.append(before[way[-1]])
                return way[::-1]
            for i, j, length in _STEPS:
                other = cell[0] + i, cell[1] + j
                spent = cost[cell] + length
                if (other in self._floor and other not in done and spent < cost.get(other, math.inf)
                        # Out of a trap's zone he may walk, not into one.
                        and (other not in shut or cell in shut)
                        and (not (i and j) or (cell[0] + i, cell[1]) in self._floor
                             and (cell[0], cell[1] + j) in self._floor)):
                    cost[other], before[other] = spent, cell
                    heapq.heappush(queue, (spent + rest(other), other))
        return None

    def _stuck(self, now, left):
        """Whether he has got no nearer for too long. A dodge in between does not count."""
        if self._walk is None:
            self._walk = left, now, now
            return False
        best, since, asked = self._walk
        if now - asked > PAUSE:
            best, since = left, since + now - asked
        if left <= best - NEARER:
            best, since = left, now
        self._walk = best, since, now
        return now - since > PATIENCE

    def _overdue(self, now):
        self._waits = now if self._waits is None else self._waits
        if now - self._waits <= WAIT:
            return False
        self._waits = None
        return True
