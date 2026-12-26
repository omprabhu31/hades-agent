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
# units (10% and 90%), 353 at the 98th percentile. The second row is for a bank
# that has no place for all of these: half of them end between 292 and 310.
LANDINGS = (280.0, 300.0, 320.0, 350.0), (290.0, 300.0, 310.0)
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
            ends = [(point[0] + dx * far, point[1] + dy * far) for far in LANDINGS[loose]]
            if (all(planner.cell_at(*end) in floor for end in ends)
                    and planner.RoomGrid.zones_clear(ends[0], ends[-1], zones, tight=True)):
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
        frontier, seen, best, count = [(left(start), 0, 0, start, None)], set(), None, 0
        while frontier and len(seen) < MAX_STEPS:
            _, _, steps, point, first = heapq.heappop(frontier)
            key = round(point[0] / 12), round(point[1] / 12)
            if key in seen:
                continue
            seen.add(key)
            if first is not None:
                if self._launch(point, there, loose, zones) is not None:
                    return move(first), False
                if best is None or left(point) < best[0]:
                    best = left(point), first
            for sector in range(SECTORS):
                dx, dy = combat_direction(sector)
                end = point[0] + dx * STEP, point[1] + dy * STEP
                if grid.terrain_step_clear(point, end) and grid.zones_clear(point, end, zones, escape=True, tight=True):
                    count += 1
                    heapq.heappush(frontier, ((steps + 1) * STEP + left(end), count, steps + 1, end,
                                              sector if first is None else first))
        return (move(best[1]), False) if best else None
