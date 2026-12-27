"""A map-only fallback between Asphodel's dry banks (handoff 262)."""
from collections import defaultdict, deque
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
import json
import math
from time import perf_counter

import numpy as np

from agent.env.navigation import (
    BANK_PLAN_SLACK, BANK_PULSE_STEP, COMBAT_GUARD_STEP, COMBAT_WALK_STEP, LAVA_WALK_CLEARANCE,
    LavaView, NARROW_BANK_GUARD, WADE, combat_direction,
)
from agent.macro import planner

_DIRECTIONS = tuple(combat_direction(sector) for sector in range(8))
_NEAR, _, _FAR = (planner.LAVA_DASH_DISTANCE * fraction for fraction in planner.LAVA_DASH_FRACTIONS)
_DASH = planner.LAVA_DASH_DISTANCE
# Use the planner's fine takeoff spacing, also across the heading so a
# narrow window can lie between two raster rows (handoff 206).
_SAMPLE = planner.FINE_TAKEOFF_STEP
_WALK_SECONDS = 0.0035
_CACHE_VERSION = 1
_RUN_UP = 5 * BANK_PULSE_STEP
_MAX_RUN_UP = _RUN_UP + 3 * COMBAT_WALK_STEP
_MAX_TAP_FAILURES = 2
_SKIP = 60  # decisions a launch that failed is left out, twice as long each time
_CROWD_WAIT = 6
_FIELDS = 32
# A landing this far short of the bank costs 2 to 4 HP: lava burns every 0.2 s for
# 1, 1, 2, 2, 3 HP and so on, and he walks out at half speed (handoff 277).
_WET = WADE
_WET_STEP = 20.0
_LANDINGS = tuple(_NEAR + (_FAR - _NEAR) * part / 6 for part in range(7))
_SOFT_STALL = 40  # calls without getting nearer to a wet launch before he gives them up for now
_OFF_FIELD = 1000.0
_NEIGHBOURS = tuple((dx, dy, math.hypot(dx, dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
_AROUND = ((0, 0), *((dx, dy) for dx, dy, _ in _NEIGHBOURS))
_FURTHER = tuple((dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if max(abs(dx), abs(dy)) == 2)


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
    """Precomputed dry-bank labels and crossings for one loaded map."""

    def __init__(self, grid, rows, links):
        self.grid = grid
        self.rows = {int(x): runs for x, runs in rows.items()}
        self.links = {int(bank): tuple((to, tuple(point), move) for to, point, move in launches)
                      for bank, launches in links.items()}
        self._fields = {}
        self._around = None

    def _soft_landing(self, point, move, here, closer):
        """How far he has to wade at worst after a dash from here to a nearer bank, or None."""
        dx, dy = _DIRECTIONS[move - 1]
        worst = 0.0
        for reach in _LANDINGS:
            wade = 0.0
            while wade <= _WET:
                ahead = self._label(planner.cell_at(*_advance(point, move, reach + wade)))
                if ahead in closer:
                    break
                if ahead == here or wade and self._label(
                        planner.cell_at(*_advance(point, move, reach - wade))) == here:
                    return None  # his own bank is the nearer one
                wade += _WET_STEP
            else:
                return None
            if wade and not self._way_out(_advance(point, move, reach), move, wade, here, closer):
                return None
            worst = max(worst, wade)
        if not self.grid.terrain_step_clear(point, _advance(point, move, _FAR + worst), include_lava=False):
            return None
        return worst

    def _way_out(self, landing, move, wade, here, closer):
        """Whether the walk out of the lava leads on: `LavaView.escapes` takes the
        nearest shore and leaves out a strip that ends within its next step."""
        beyond = wade
        while beyond < COMBAT_GUARD_STEP:
            beyond += _WET_STEP
            if self._label(planner.cell_at(*_advance(landing, move, beyond))) not in closer:
                return False
        return not any(self._label(planner.cell_at(*_advance(landing, side, step * _WET_STEP))) == here
                       for side in range(1, 9) for step in range(1, round(wade / _WET_STEP) + 2))

    def _soft_field(self, here, closer):
        """Steps from each cell of a bank to the nearest place for such a dash (once for each bank)."""
        key = "soft", here, frozenset(closer)
        if key not in self._fields:
            cells = np.array([(x, y) for x, runs in self.rows.items() for lo, hi, label in runs if label == here
                              for y in range(lo, hi + 1)])
            reach = math.ceil((_FAR + _WET) / planner.CELL) + 1
            low = cells.min(axis=0) - reach
            banks = np.full(cells.max(axis=0) - low + reach + 1, -1)
            for x, runs in self.rows.items():
                for lo, hi, label in runs:
                    if 0 <= x - low[0] < len(banks) and label is not None:
                        banks[x - low[0], max(lo - low[1], 0):max(hi + 1 - low[1], 0)] = label
            nearer = np.isin(banks, list(closer))
            sources = set()
            for move in range(1, 9):
                possible = np.ones(len(cells), bool)
                for landing in _LANDINGS:
                    reached = np.zeros(len(cells), bool)
                    for wade in np.arange(0, _WET + 1, _WET_STEP):
                        x, y = _advance((0, 0), move, landing + wade)
                        ahead = cells - low + (round(x / planner.CELL), round(y / planner.CELL))
                        reached |= nearer[ahead[:, 0], ahead[:, 1]]
                    possible &= reached
                sources.update(cell for cell in map(tuple, cells[possible].tolist())
                               if cell not in sources
                               and self._soft_landing(planner.centre(cell), move, here, closer) is not None)
            self._keep(key, self._spread(dict.fromkeys(sources, 0.0), here))
        return self._fields[key]

    def _keep(self, key, field):
        if len(self._fields) >= _FIELDS:
            self._fields.pop(next(iter(self._fields)))
        self._fields[key] = field

    def _spread(self, sources, bank):
        """Steps from each cell of a bank to the nearest source, which has some of its own."""
        dry = {(x, y) for x, runs in self.rows.items() for lo, hi, label in runs if label == bank
               for y in range(lo, hi + 1)}
        steps, pending = dict(sources), sorted((spent, cell) for cell, spent in sources.items())
        while pending:
            spent, (x, y) = heappop(pending)
            if spent > steps[x, y]:
                continue
            for dx, dy, stride in _NEIGHBOURS:
                cell, total = (x + dx, y + dy), spent + stride
                if cell in dry and total < steps.get(cell, math.inf):
                    steps[cell] = total
                    heappush(pending, (total, cell))
        return steps

    def _field(self, point, bank):
        """Steps from each cell of a bank to the cell of `point` (about 5 ms, then kept)."""
        source = planner.cell_at(*point)
        if (source, bank) not in self._fields:
            # A launch at the very shore lies in a cell without a bank.
            x, y = source
            self._keep((source, bank), self._spread(
                {cell: math.dist(point, planner.centre(cell)) / planner.CELL
                 for cell in ((x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3))
                 if self._label(cell) == bank}, bank))
        return self._fields[source, bank]

    @staticmethod
    def _walk_left(field, point):
        """How far it still is to walk along the bank, `inf` where the field does not reach."""
        x, y = planner.cell_at(*point)
        for around in (_AROUND, _FURTHER):  # a bank reaches two cells beyond its labelled ones
            left = min((field[cell] * planner.CELL + math.dist(point, planner.centre(cell))
                        for cell in ((x + dx, y + dy) for dx, dy in around) if cell in field), default=math.inf)
            if left < math.inf:
                break
        return left

    def _way_left(self, launch, bank, point):
        """The same to a launch. Straight for the last steps, where cells are too coarse."""
        straight = math.dist(point, launch)
        if straight <= 2 * COMBAT_WALK_STEP:
            return straight
        walk = self._walk_left(self._field(launch, bank), point)
        # A place the field does not know comes after every place it does.
        return max(straight, walk) if walk < math.inf else straight + _OFF_FIELD

    def _label(self, cell):
        x, y = cell
        return next((bank for lo, hi, bank in self.rows.get(x, ()) if lo <= y <= hi), None)

    def bank(self, point):
        cell = planner.cell_at(*point)
        direct = self._label(cell)
        if direct is not None or cell not in self.grid.cells:
            return direct
        x, y = cell
        nearby = sorted((math.dist(point, planner.centre((a, b))), (a, b))
                        for a in range(x - 2, x + 3) for b in range(y - 2, y + 3)
                        if (a, b) not in self.grid.cells)
        for _, other in nearby:
            centre = planner.centre(other)
            if (not any(self.grid.lava_intervals(point, centre))
                    and self.grid.terrain_step_clear(point, centre, include_lava=False)):
                return self._label(other)
        return None

    def hops_to(self, goal):
        """Dash count to the goal from each bank along the discovered links."""
        reverse = defaultdict(list)
        for source, neighbours in self.links.items():
            for destination in {link[0] for link in neighbours}:
                reverse[destination].append(source)
        hops, pending = {goal: 0}, deque([goal])
        while pending:
            bank = pending.popleft()
            for source in reverse[bank]:
                if source not in hops:
                    hops[source] = hops[bank] + 1
                    pending.append(source)
        return hops

    def beside(self, point, reach, banks):
        """The dry place nearest to `point`, within `reach`, on one of these banks."""
        x0, y0 = planner.cell_at(*point)
        span = math.ceil(reach / planner.CELL)
        cells = ((math.dist(point, planner.centre((x, y))), planner.centre((x, y)))
                 for x in range(x0 - span, x0 + span + 1) for y in range(y0 - span, y0 + span + 1)
                 if self._label((x, y)) in banks)
        return min((row for row in cells if row[0] <= reach), default=(0.0, None))[1]

    def step(self, view, position, goal, zones, bank_guard, blocked=(), first_clear=None,
             plan=None, crowded=None, narrow_move=0, deadline=math.inf, wet=False):
        """Return (move, dash, short pulse) from the actual observed pose.

        With `wet` he may land up to `_WET` short of the bank."""
        until = min(deadline, perf_counter() + _WALK_SECONDS)
        grid, mirror = self.grid, view.mirror
        start, goal = (planner.transform(point, mirror) for point in (position, goal))
        here, there = self.bank(start), self.bank(goal)
        if here is None or there is None or here == there or view.intervals(position, position):
            return None

        hops = self.hops_to(there)
        if here not in hops:
            return None
        closer = {bank for bank, _, _ in self.links[here] if hops.get(bank, math.inf) < hops[here]}

        if plan is not None:
            began = perf_counter()
            plan.update(here, there, start, lambda launch: self._way_left(launch, here, start))
            until += perf_counter() - began

        def world_move(move):
            return ((4 - (move - 1)) % 8 + 1) if mirror is not None else move

        def launch_clear(point, near, far):
            return (grid.zones_clear(point, far, zones, escape=True, tight=True)
                    and grid.zones_clear(near, far, zones, tight=True)
                    and not view.intervals(planner.transform(near, mirror), planner.transform(far, mirror),
                                           live_only=True, live_margin=planner.HERO_RADIUS))

        def launch_status(point, move):
            landing = _advance(point, move, _DASH)
            label = self._label(planner.cell_at(*landing))
            if label is not None and label not in closer:
                return None
            near, far = (_advance(point, move, reach) for reach in (_NEAR, _FAR))
            if (any(grid.lava_intervals(point, near)) and launch_clear(point, near, far)
                    and grid.lava_dash_clear(point, near, far) and self.bank(landing) in closer):
                return bool(crowded and crowded(planner.transform(near, mirror), planner.transform(far, mirror)))
            return None

        def launch_from(point):
            risky = None
            for move in range(1, 9):
                if perf_counter() >= until:
                    break
                if point == start and (world_move(move) in blocked or
                                       first_clear is not None and not first_clear(world_move(move), True)):
                    continue
                status = launch_status(point, move)
                if status is False:
                    return move, False
                if status is True:
                    risky = move
            if risky is None and wet and self.bank(point) == here:
                wades = []
                for move in range(1, 9):
                    if point == start and (world_move(move) in blocked or
                                           first_clear is not None and not first_clear(world_move(move), True)):
                        continue
                    wade = self._soft_landing(point, move, here, closer)
                    if wade is None:
                        continue
                    near, far = (_advance(point, move, reach) for reach in (_NEAR, _FAR))
                    if launch_clear(point, near, far) and not (crowded and crowded(
                            planner.transform(near, mirror), planner.transform(far, mirror))):
                        wades.append((wade, move))
                if wades:
                    return min(wades)[1], False
            return risky, risky is not None

        move, risky = launch_from(start)
        if plan is not None:
            plan.crowded_wait = plan.crowded_wait + 1 if risky else 0
        if move is not None and (not risky or plan is not None and plan.crowded_wait >= _CROWD_WAIT):
            if plan is not None:
                plan.stop_taps()
            return world_move(move), True, False

        def walk_clear(point, end, limit):
            return (grid.zones_clear(point, limit, zones, tight=True)
                    and grid.terrain_step_clear(point, limit, include_lava=False)
                    and view.walk_clear(*(planner.transform(p, mirror) for p in (point, end, limit))))

        def first_allowed(move):
            world = world_move(move)
            return world not in blocked and (first_clear is None or first_clear(world, False))

        def search(left):
            # Use actual controller strides, including the shorter guarded press
            # near a bank. The next observation will validate the actual launch.
            def candidates(point):
                for move in range(1, 9):
                    if point == start and not first_allowed(move):
                        continue
                    yield _advance(point, move, COMBAT_WALK_STEP), move, False, COMBAT_GUARD_STEP
                    if bank_guard is not None:
                        narrow = point == start and world_move(move) == narrow_move
                        guard = min(bank_guard, NARROW_BANK_GUARD) if narrow else bank_guard
                        yield _advance(point, move, BANK_PULSE_STEP), move, True, guard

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
                if not walk_clear(point, end, limit):
                    continue
                seen.add(key)
                if distance <= COMBAT_WALK_STEP:
                    found, crowded_end = launch_from(end)
                    if found is not None and not crowded_end:
                        return world_move(first[0]), False, first[1]
                rank = distance + (math.dist(start, end) if distance >= initial_distance else 0)
                if best is None or rank < best[0]:
                    best = rank, first
                extend(end, cost, first)
            if best is not None:
                move, short = best[1]
                return world_move(move), False, short
            return None

        if wet:
            began = perf_counter()
            soft = self._soft_field(here, closer)
            until += perf_counter() - began
            distance = self._walk_left(soft, start)
            if distance < math.inf:
                if plan is not None:
                    plan.stop_taps()
                    if distance < plan.soft_left - _SAMPLE:
                        plan.soft_left, plan.soft_stall = distance, 0
                    else:
                        plan.soft_stall += 1
                return search(lambda point: self._walk_left(soft, point))

        def available(link):
            point, heading = link
            near, far = (_advance(point, heading, reach) for reach in (_NEAR, _FAR))
            return (world_move(heading) not in blocked and launch_clear(point, near, far)
                    and (crowded is None or not crowded(planner.transform(near, mirror), planner.transform(far, mirror))))

        options = [(point, heading) for bank, point, heading in self.links[here] if bank in closer]
        chosen = plan.launch if plan is not None else None
        if chosen not in options or not available(chosen):
            chosen = None
            began = perf_counter()
            # Good enough for the choice until he is 100 units further on.
            if self._around is None or self._around[1] != here or math.dist(start, self._around[0]) > 100:
                self._around = start, here, self._field(start, here)
            field = self._around[2]
            until += perf_counter() - began
            for link in sorted(options, key=lambda link: (self._walk_left(field, link[0]),
                                                          math.dist(start, link[0]))):
                if perf_counter() >= until:
                    break
                if (plan is None or link not in plan.skipped) and available(link):
                    chosen = link
                    break
        if chosen is None:
            return (0, False, False) if risky else None

        goal_point, heading = chosen
        began = perf_counter()
        self._field(goal_point, here)
        until += perf_counter() - began
        if plan is not None:
            if plan.launch != chosen:
                plan.stop_taps()
                plan.launch = chosen
            if bank_guard is not None and (plan.staging or math.dist(start, goal_point) <= COMBAT_WALK_STEP):
                dx, dy = _DIRECTIONS[heading - 1]
                along = (start[0] - goal_point[0]) * dx + (start[1] - goal_point[1]) * dy
                across = abs((start[0] - goal_point[0]) * dy - (start[1] - goal_point[1]) * dx)
                if along < -_MAX_RUN_UP or across > COMBAT_GUARD_STEP or along > BANK_PLAN_SLACK:
                    plan.stop_taps()
                else:
                    retreat = (heading + 3) % 8 + 1
                    guard = min(bank_guard, NARROW_BANK_GUARD) if world_move(heading) == narrow_move else bank_guard
                    if not plan.staging:
                        plan.staging = True
                        plan.stall, plan.distance = 0, math.inf
                    run_up = plan.run_up
                    ready = along <= -run_up + BANK_PLAN_SLACK
                    if across <= BANK_PLAN_SLACK and (ready or plan.tapping):
                        if (first_allowed(heading)
                                and walk_clear(start, _advance(start, heading, BANK_PULSE_STEP),
                                               _advance(start, heading, guard))):
                            if not plan.tapping:
                                plan.tapping = True
                                plan.stall, plan.distance = 0, math.inf
                            return world_move(heading), False, True
                    if plan.tapping and not first_allowed(heading):
                        plan.tapping = False  # a shot or a wave in the way says nothing about the launch
                    elif plan.tapping:
                        plan.fail_tap()
                        if plan.launch is None:
                            return (0, False, False) if risky else None
                        # A full retreat changes the 18-unit landing phase.
                        # Verify the shifted run-up before committing to it.
                        if across <= BANK_PLAN_SLACK and first_allowed(retreat):
                            back = start
                            for retreats in range(1, 4):
                                if perf_counter() >= until:
                                    break
                                end = _advance(back, retreat, COMBAT_WALK_STEP)
                                limit = _advance(back, retreat, COMBAT_GUARD_STEP)
                                if not walk_clear(back, end, limit):
                                    break
                                back = end
                                point = back
                                for taps in range(math.ceil(_MAX_RUN_UP / BANK_PULSE_STEP)):
                                    if perf_counter() >= until:
                                        break
                                    if (math.dist(point, goal_point) <= COMBAT_WALK_STEP
                                            and launch_status(point, heading) is False):
                                        plan.run_up = retreats * COMBAT_WALK_STEP - along
                                        return world_move(retreat), False, False
                                    reach = bank_guard if taps < 3 else min(bank_guard, NARROW_BANK_GUARD)
                                    end = _advance(point, heading, BANK_PULSE_STEP)
                                    if not walk_clear(point, end, _advance(point, heading, reach)):
                                        break
                                    point = end
                    if (across <= BANK_PLAN_SLACK and along > -plan.run_up + BANK_PLAN_SLACK
                            and first_allowed(retreat)):
                        for short, stride, reach in ((False, COMBAT_WALK_STEP, COMBAT_GUARD_STEP),
                                                     (True, BANK_PULSE_STEP, bank_guard)):
                            end = _advance(start, retreat, stride)
                            limit = _advance(start, retreat, reach)
                            if walk_clear(start, end, limit):
                                return world_move(retreat), False, short
                    goal_point = _advance(goal_point, heading, -plan.run_up)

        def left(point):
            straight = math.dist(point, goal_point)
            # Along the bank, not across the lava: the straight line led into dead ends (handoff 276).
            return straight if straight <= 2 * COMBAT_WALK_STEP else self._way_left(chosen[0], here, point)

        return search(left)



class BankPlan:
    """Keep a launch while the hero is gaining ground towards it."""

    def __init__(self):
        self.key = self.launch = None
        self.crowded_wait = 0
        self.skipped = {}  # launch: decisions it is still left out
        self.skips = defaultdict(int)
        self.tap_failures = defaultdict(int)
        self.soft_left, self.soft_stall = math.inf, 0
        self.stop_taps()

    def stop_taps(self):
        self.staging = self.tapping = False
        self.run_up = _RUN_UP
        self.distance, self.stall = math.inf, 0

    def skip_launch(self):
        self.skipped[self.launch] = _SKIP * 2 ** self.skips[self.launch]
        self.skips[self.launch] += 1
        self.tap_failures.pop(self.launch, None)
        self.launch = None
        self.stop_taps()

    def fail_tap(self):
        self.tap_failures[self.launch] += 1
        if self.tap_failures[self.launch] >= _MAX_TAP_FAILURES:
            self.skip_launch()
        else:
            self.tapping = False
            self.distance, self.stall = math.inf, 0

    def update(self, here, there, start, way_left):
        if self.key != (here, there):
            self.__init__()
            self.key = here, there
        self.skipped = {launch: left - 1 for launch, left in self.skipped.items() if left > 1}
        if self.launch is None:
            return
        point, heading = self.launch
        if self.staging:
            distance = math.dist(start, point if self.tapping else _advance(point, heading, -self.run_up))
        else:
            distance = way_left(point)
        if distance < self.distance - _SAMPLE:
            self.distance, self.stall = distance, 0
        else:
            self.stall += 1
        if self.stall >= 6:
            self.skip_launch()


def cache_key(source):
    stamp = source.stat()
    return [_CACHE_VERSION, stamp.st_size, stamp.st_mtime_ns, planner.CELL, planner.HERO_RADIUS,
            LAVA_WALK_CLEARANCE, _SAMPLE, _NEAR, _DASH, _FAR, [list(pair) for pair in _DIRECTIONS]]


@lru_cache(maxsize=12)
def for_grid(grid):
    room = grid.geometry.get("room", "")
    if not room.startswith("B_") or not room.replace("_", "").isalnum():
        return None
    source = planner.GEOMETRY_DIR / f"{room}.json"
    path = planner.GEOMETRY_DIR.parent / "analysis" / "262" / "lava-ways" / source.name
    try:
        payload = json.loads(path.read_bytes())
        if payload["key"] == cache_key(source) and planner.load(room) is grid:
            return LavaWays(grid, payload["rows"], payload["links"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def build_atlas(grid):
    """Build verified static links offline. Keep only enclosed labelled banks."""
    grounds = {}
    extent = grid.room_extent
    if extent is None:
        return {}, {}
    x0, x1, y0, y1 = extent

    def bank(point):
        ground = grid.dry_ground(point)
        if not ground:
            return None
        key = id(ground)
        if key not in grounds:
            exterior = any(x in (x0, x1) or y in (y0, y1) for x, y in ground)
            grounds[key] = (None, ()) if exterior else (len(grounds), ground)
        return grounds[key][0]

    def find_links(grid, bank):
        origin = 0, 0
        links = defaultdict(dict)
        lava = LavaView({}, grid)
        vertices = [v for row in grid.geometry.get("lava_polygons", ()) for v in row["vertices"]]
        if not vertices:
            return links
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
                            here, there = bank(point), bank(_advance(point, heading, _DASH))
                            if here is not None and there is not None and here != there:
                                key = planner.cell_at(*point), heading
                                links[here].setdefault((there, key), (there, point, heading))

        return links

    links = find_links(grid, bank)
    rows = defaultdict(list)
    for label, ground in grounds.values():
        for x, lo, hi in planner.pack_cells(ground):
            rows[x].append((lo, hi, label))
    return rows, {bank: list(group.values()) for bank, group in links.items()}
