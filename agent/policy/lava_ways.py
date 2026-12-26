"""A map-only fallback between Asphodel's dry banks (handoff 262)."""
from collections import defaultdict, deque
from functools import lru_cache
from heapq import heappop, heappush, nsmallest
from itertools import count
import math
from time import perf_counter

from agent.env.navigation import (
    BANK_PULSE_STEP, COMBAT_GUARD_STEP, COMBAT_WALK_STEP, LAVA_WALK_CLEARANCE,
    LavaView, combat_direction,
)
from agent.macro import planner

_DIRECTIONS = tuple(combat_direction(sector) for sector in range(8))
_NEAR, _, _FAR = (planner.LAVA_DASH_DISTANCE * fraction for fraction in planner.LAVA_DASH_FRACTIONS)
_DASH = planner.LAVA_DASH_DISTANCE
# Use the planner's fine takeoff spacing, also across the heading so a
# narrow window can lie between two raster rows (handoff 206).
_SAMPLE = planner.FINE_TAKEOFF_STEP
_SCAN_SECONDS = 0.004
_WALK_SECONDS = 0.005
_WALK_GOALS = 12


def _advance(point, move, distance):
    dx, dy = _DIRECTIONS[move - 1]
    return point[0] + dx * distance, point[1] + dy * distance


def _launch_candidates(intervals, spacing):
    """Distances along a ray that can clear one or more wet intervals."""
    for index, (enter, _) in enumerate(intervals):
        before = intervals[index - 1][1] if index else -math.inf
        for finish in range(index, len(intervals)):
            leave = intervals[finish][1]
            first = max(before + LAVA_WALK_CLEARANCE, leave + planner.HERO_RADIUS - _NEAR)
            if first > enter - LAVA_WALK_CLEARANCE:
                break
            after = intervals[finish + 1][0] if finish + 1 < len(intervals) else math.inf
            last = min(enter - LAVA_WALK_CLEARANCE, after - planner.HERO_RADIUS - _FAR)
            if first <= last:
                samples = math.ceil((last - first) / spacing) + 1
                for sample in range(samples):
                    yield first + (last - first) * (sample + 0.5) / samples


class LavaWays:
    """Static directed links, discovered in slices and shared for a loaded map."""

    def __init__(self, grid):
        self.grid = grid
        self.links = defaultdict(lambda: defaultdict(dict))
        self._scan = None
        self.complete = False

    def bank(self, point):
        cell = planner.cell_at(*point)
        ground = self.grid._dry_regions.get(cell)
        if ground is None:
            ground = self.grid.dry_ground(point)
        if not ground:
            return None
        return id(ground)

    def _scan_links(self, origin):
        grid = self.grid
        lava = LavaView({}, grid)
        vertices = [v for row in grid.geometry.get("lava_polygons", ()) for v in row["vertices"]]
        if not vertices:
            return
        # Find broad crossings first. The finer pass covers windows between
        # raster rows and adds alternate places along the same shore.
        axes = []
        for move, (dx, dy) in enumerate(_DIRECTIONS[:4], 1):
            along = [x * dx + y * dy for x, y in vertices]
            across = [-x * dy + y * dx for x, y in vertices]
            axes.append((move, dx, dy, min(along) - _FAR, max(along) + _FAR, min(across), max(across)))

        for spacing in (planner.CELL, _SAMPLE):
            rays = []
            for move, dx, dy, low, high, left, right in axes:
                for index in range(math.ceil(left / spacing), math.floor(right / spacing) + 1):
                    side = index * spacing
                    rays.append((abs(side - (-origin[0] * dy + origin[1] * dx)), move,
                                 (low * dx - side * dy, low * dy + side * dx),
                                 (high * dx - side * dy, high * dy + side * dx), high - low))
            for _, move, a, b, length in sorted(rays):
                wet = [(enter * length, leave * length) for enter, leave in lava.intervals(a, b)]
                reverse = [(length - hi, length - lo) for lo, hi in reversed(wet)]
                for ray_start, heading, intervals in ((a, move, wet), (b, move + 4, reverse)):
                    for distance in _launch_candidates(intervals, spacing):
                        point = _advance(ray_start, heading, distance)
                        near, far = (_advance(point, heading, reach) for reach in (_NEAR, _FAR))
                        if (grid.lava_clearance(point, point, LAVA_WALK_CLEARANCE) >= LAVA_WALK_CLEARANCE
                                and grid.lava_dash_clear(point, near, far)):
                            here, there = self.bank(point), self.bank(_advance(point, heading, _DASH))
                            if here is not None and there is not None and here != there:
                                key = planner.cell_at(*point), heading
                                self.links[here][there].setdefault(key, point)
                        yield
                yield

    def scan(self, origin, seconds=_SCAN_SECONDS):
        if self.complete:
            return
        if self._scan is None:
            self._scan = self._scan_links(origin)
        until = perf_counter() + seconds
        while perf_counter() < until:
            if next(self._scan, False) is False:
                self.complete = True
                self._scan = None
                return

    def hops_to(self, goal):
        """Dash count to the goal from each bank along the discovered links."""
        reverse = defaultdict(list)
        for source, neighbours in self.links.items():
            for destination in neighbours:
                reverse[destination].append(source)
        hops, pending = {goal: 0}, deque([goal])
        while pending:
            bank = pending.popleft()
            for source in reverse[bank]:
                if source not in hops:
                    hops[source] = hops[bank] + 1
                    pending.append(source)
        return hops

    def step(self, view, position, goal, zones, bank_guard, blocked=(), first_clear=None):
        """Return (move, dash, short pulse) from the actual observed pose."""
        grid, mirror = self.grid, view.mirror
        start, goal = (planner.transform(point, mirror) for point in (position, goal))
        here, there = self.bank(start), self.bank(goal)
        if here is None or there is None or here == there or view.intervals(position, position):
            return None

        self.scan(start)
        hops = self.hops_to(there)
        if here not in hops:
            return None
        closer = {bank for bank in self.links[here] if hops.get(bank, math.inf) < hops[here]}

        def world_move(move):
            return ((4 - (move - 1)) % 8 + 1) if mirror is not None else move

        def launch_clear(point, near, far):
            return (grid.zones_clear(point, far, zones, escape=True, tight=True)
                    and grid.zones_clear(near, far, zones, tight=True)
                    and not view.intervals(planner.transform(near, mirror), planner.transform(far, mirror),
                                           live_only=True, live_margin=planner.HERO_RADIUS))

        def launch_from(point):
            for move in range(1, 9):
                if point == start and first_clear is not None and not first_clear(world_move(move), True):
                    continue
                landing = _advance(point, move, _DASH)
                # The cached ground label is a cheap reject. A landing off
                # the raster can still be valid when it snaps to the bank.
                label = grid._dry_regions.get(planner.cell_at(*landing))
                if label is not None and id(label) not in closer:
                    continue
                near, far = (_advance(point, move, reach) for reach in (_NEAR, _FAR))
                if (any(grid.lava_intervals(point, near)) and launch_clear(point, near, far)
                        and grid.lava_dash_clear(point, near, far) and self.bank(landing) in closer):
                    return move
            return None

        move = launch_from(start)
        if move is not None:
            return world_move(move), True, False

        # Inspect the closest launches first. Group by cell and heading
        # so a single long strip does not crowd out other ways across.
        nearby = nsmallest(_WALK_GOALS * 8, (
            (math.dist(start, point), point, heading)
            for bank in closer for (_, heading), point in self.links[here][bank].items()
        ))
        goals = []
        for _, point, heading in nearby:
            near, far = (_advance(point, heading, reach) for reach in (_NEAR, _FAR))
            if launch_clear(point, near, far):
                goals.append(point)
                if len(goals) == _WALK_GOALS:
                    break
        if not goals:
            return None

        def left(point):
            return min(math.dist(point, goal) for goal in goals)

        # Use actual controller strides, including the shorter guarded press
        # near a bank. The next observation will validate the actual launch.
        def candidates(point):
            for move in range(1, 9):
                if point == start and (world_move(move) in blocked
                                       or first_clear is not None and not first_clear(world_move(move), False)):
                    continue
                for short, stride, guard in strides:
                    end = _advance(point, move, stride)
                    yield end, move, short, guard

        strides = [(False, COMBAT_WALK_STEP, COMBAT_GUARD_STEP)]
        if bank_guard is not None:
            strides.append((True, BANK_PULSE_STEP, bank_guard))
        until = perf_counter() + _WALK_SECONDS
        serial = count()
        frontier, seen, best = [], set(), None

        def extend(point, cost, first):
            for end, move, short, guard in candidates(point):
                distance = left(end)
                spent = cost + COMBAT_WALK_STEP * (2 if short else 1)
                heappush(frontier, (spent + distance, next(serial), spent, distance,
                                    point, end, move, guard, first or (move, short)))

        initial_distance = left(start)
        extend(start, 0, None)
        while frontier and perf_counter() < until:
            _, _, cost, distance, point, end, move, guard, first = heappop(frontier)
            key = round(end[0] / _SAMPLE), round(end[1] / _SAMPLE)
            if key in seen:
                continue
            limit = _advance(point, move, guard)
            if (not grid.zones_clear(point, limit, zones, tight=True)
                    or not grid.terrain_step_clear(point, limit, include_lava=False)
                    or not view.walk_clear(*(planner.transform(p, mirror) for p in (point, end, limit)))):
                continue
            seen.add(key)
            if distance <= COMBAT_WALK_STEP and launch_from(end) is not None:
                return world_move(first[0]), False, first[1]
            if distance < initial_distance and (best is None or distance < best[0]):
                best = distance, first
            extend(end, cost, first)
        if best is not None:
            move, short = best[1]
            return world_move(move), False, short
        return None


@lru_cache(maxsize=12)
def for_grid(grid):
    return LavaWays(grid)
