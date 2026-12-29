"""Crossing a pit in the middle of a fight (handoff 261).

Two small rooms of the Temple are cut in two by a pit that only a dash
crosses (`styx.PITS`). The runner crosses it after the fight. In live116 two
elite Megagorgons stood on the far bank of D_Mini08: he paced on his own for
230 s, without a swing, until they had killed him.
"""
import heapq
import math

from agent.env.navigation import combat_direction
from agent.macro import planner, styx

SECTORS = 8
# From the decision to the end of a dash 251 of them in live116 went 278 to 320
# units (10% and 90%), 353 at the 98th percentile. On open floor 120 went 259 to
# 283, median 268 (handoff 322), and nine over a pit 257 to 362, all to the far
# side. So every length from about that median on must end on floor. A shorter
# one can end over the last 8 units of the pit's rim as the map has it (his
# width and a cell); the engine set him down beyond it in all nine. The second
# row is for a bank that has no place for all of these.
LANDINGS = (265, 365), (290, 310)
STEP = 54.0  # units he walks from one decision to the next
MAX_STEPS = 400  # places looked at in one decision


class PitCrossing:
    """The way over to the bank an enemy stands on."""

    def __init__(self):
        self._grid = None
        self._banks: list[frozenset] = []
        self._takeoffs: dict[tuple[int, int, bool], list] = {}

    def _bank(self, grid, point):
        """Index of the bank `point` stands on, None off the mapped floor."""
        cell = planner.cell_at(*point)
        for index, bank in enumerate(self._banks):
            if cell in bank:
                return index
        cells = styx.reachable_cells(grid.cells, point)
        if not cells or len(cells) >= styx.MAX_FLOOD_CELLS:
            return None
        for index, bank in enumerate(self._banks):
            if not bank.isdisjoint(cells):
                return index
        self._banks.append(frozenset(cells))
        return len(self._banks) - 1

    def banks(self, grid, *points):
        """The bank of each point, in map orientation."""
        if grid is not self._grid:
            self._grid, self._banks, self._takeoffs = grid, [], {}
        return [self._bank(grid, point) for point in points]

    def _launch(self, point, bank, loose, zones=()):
        """A heading, in map orientation, whose every likely landing is safe floor of that bank."""
        floor = self._banks[bank]
        for sector in range(SECTORS):
            dx, dy = combat_direction(sector)
            near, far = ((point[0] + dx * reach, point[1] + dy * reach) for reach in LANDINGS[loose])
            if (planner.cell_at(*near) in floor and planner.cell_at(*far) in floor
                    and self._grid.terrain_step_clear(near, far)
                    and planner.RoomGrid.zones_clear(near, far, zones, tight=True)):
                return sector
        return None

    def step(self, grid, mirror, position, goal, zones=(), *, loose=False):
        """(movement, whether to dash) towards the goal's bank; None if he is on it or there is no way.

        `zones` are hazards in map orientation (`planner.combat_zones`): he neither lands in one nor walks into it.
        """
        start, goal = planner.transform(position, mirror), planner.transform(goal, mirror)
        here, there = self.banks(grid, start, goal)
        if here is None or there is None or here == there:
            return None

        def move(sector):
            return ((SECTORS // 2 - sector) % SECTORS if mirror is not None else sector) + 1

        launch = self._launch(start, there, loose, zones)
        if launch is not None:
            return move(launch), True
        way = self._walk(grid, start, here, there, loose, zones)
        if not way:
            return None
        ahead = math.atan2(start[1] - way[0][1], way[0][0] - start[0])
        return move(round(ahead / (math.tau / SECTORS)) % SECTORS), False

    def dash(self, grid, mirror, position, goal, zones=()):
        """The movement of a dash from here to the goal's bank, or 0."""
        start, goal = planner.transform(position, mirror), planner.transform(goal, mirror)
        here, there = self.banks(grid, start, goal)
        launch = None if None in (here, there) or here == there else self._launch(start, there, False, zones)
        if launch is None:
            return 0
        return ((SECTORS // 2 - launch) % SECTORS if mirror is not None else launch) + 1

    def route(self, grid, start, goal, zones=()):
        """The steps to a place from which he can dash to the goal's bank, or as near to one
        as he gets; None if there is no such place. All in map orientation."""
        here, there = self.banks(grid, start, goal)
        return self._walk(grid, start, here, there, False, zones)

    def _walk(self, grid, start, here, there, loose, zones):
        if (here, there, loose) not in self._takeoffs:
            self._takeoffs[here, there, loose] = [
                point for point in map(planner.centre, self._banks[here])
                if self._launch(point, there, loose) is not None]
        takeoffs = [point for point in self._takeoffs[here, there, loose]
                    if not zones or self._launch(point, there, loose, zones) is not None]
        if not takeoffs:
            return None

        def left(point):
            return min(math.dist(point, takeoff) for takeoff in takeoffs)

        # He cannot stop between two decisions, so a way ends where one of his
        # steps does: heading for the nearest place alone, he walks to and fro over it.
        frontier, before, best, count = [(left(start), 0, 0, start, None)], {}, None, 0
        while frontier and len(before) < MAX_STEPS:
            _, _, steps, point, last = heapq.heappop(frontier)
            key = round(point[0] / 12), round(point[1] / 12)
            if key in before:
                continue
            before[key] = last, point
            if last is not None:
                there_yet = self._launch(point, there, loose, zones) is not None
                if there_yet or best is None or left(point) < best[0]:
                    best = left(point), key
                if there_yet:
                    break
            for sector in range(SECTORS):
                dx, dy = combat_direction(sector)
                end = point[0] + dx * STEP, point[1] + dy * STEP
                if grid.terrain_step_clear(point, end) and grid.zones_clear(point, end, zones, escape=True, tight=True):
                    count += 1
                    heapq.heappush(frontier, ((steps + 1) * STEP + left(end), count, steps + 1, end, key))
        way, key = [], best and best[1]
        while key and before[key][0] is not None:
            key, point = before[key]
            way.append(point)
        return way[::-1] or None
