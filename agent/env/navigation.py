"""Route combat movement round walls over floor the hero has walked.

Live 2026-11-27 (heuristic-v4-live027): 16% of the heuristic's walking
decisions made under 8 units of progress, with pins of up to 20 decisions
(2 s). Every policy moves in a straight line towards its goal and cannot see
room geometry, and UnstickPolicy only turns 90 degrees after six stalled
decisions before trying the straight line again.

The navigator sits between the policy and the controller. A movement index
keeps its meaning ("go this way"). When a walk that way makes no progress,
the navigator plans a path on the room's walk graph (agent.macro.walkgraph:
cells the hero has stood on, from bridge logs and from this session) towards
a point ahead in the intended direction, and follows it while the policy keeps
asking for roughly that direction. Dashes, standing still and reflex walks of
other directions pass through unchanged.

Positions are the hero's own on-screen path, so this is visible map
knowledge, not hidden state.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Generator
from dataclasses import dataclass, field
import heapq
import itertools
import math

import numpy as np

from agent.macro import planner, walkgraph

from .actions import AIM_SECTORS, DASH, IDLE, SECTOR_ANGLE, aim_sector
from .observations import hazard_class, nearest_units, unit_position, visible_hud

STALL_UNITS = 8.0          # walking covers ~50 units per 0.1 s decision
GOAL_DISTANCES = (400.0, 300.0, 200.0)
GOAL_RADIUS = 150.0
WAYPOINT_SPACING = walkgraph.CELL  # every cell: thinning cut corners the graph routes round (review)
WAYPOINT_REACHED = 30.0
MAX_ROUTE_FACTOR = 4.0     # ignore detours longer than this times the straight distance
TRAIL_GOAL_DISTANCES = (400.0, 700.0, 1000.0)
# Some floor is reached only by dashing over a gap (A_Combat08A's door, and
# A_Combat15's walkway: known floor 250-400 south-east of the platform corner
# with a gap at 150-200). With no walking route, dash where the landing is
# known floor; at most once per dash recharge (0.74 s).
# The blink covers 300-400 (BlinkMaxRange 400); every cell along 250-400,
# both ends included, is checked at 10-unit samples so a diagonal cannot
# cut a cell corner unseen (review).
GAP_DASH_LANDING = tuple(float(d) for d in range(250, 401, 10))
GAP_DASH_FRAMES = 16
TRAIL_GOAL_RADIUS = 250.0
# A press of attack, special, cast or dash locks or carries movement for a
# while; no stall is inferred and no floor learnt until this many bridge
# frames (0.05 s) have passed (review: one decision was not always enough).
LOCK_FRAMES = 8
DEFAULT_FRAME_STEP = 2     # assumed frames per decision when no frame number is given
# After a routed move itself stalls, leave the policy and UnstickPolicy in
# charge for this many decisions instead of re-planning the same blocked move.
SUPPRESS_DECISIONS = 10
HURT_LOCK_FRAMES = 6       # hitstun (a Witch bolt roots for 0.2 s) outlasts one decision
# Where a timed island step keeps its key down while he waits for the next
# frames (the held walk of agent/env/combat.py, handoff 194).
# The rooms with held walks: B_MiniBoss02 first (handoff 194), then Asphodel's
# other fights (226). Not the Hydra's arena, where the heads' magma falls all the
# time, nor the raft (B_Wrapping01), whose lava moves.
HELD_WALK_ROOMS = ("B_Combat", "B_MiniBoss")  # prefixes
STALLS_AFTER_HELD_WALKS = 3  # he decides at once after one, so the pose may not show it yet
STALLS_TO_PLAN = 2         # consecutive clean stalls before a detour (a rooted frame is not a wall)
PASS_DISTANCE = 60.0       # a waypoint counts as passed only with the hero near its segment


def held_walk_room(obs) -> bool:
    """Whether a timed island step may keep its key down in this room."""
    return ((obs.get("room") or {}).get("name") or "").startswith(HELD_WALK_ROOMS)


def _sector_gap(a: int, b: int) -> int:
    gap = abs(a - b) % AIM_SECTORS
    return min(gap, AIM_SECTORS - gap)


def _direction(sector: int) -> tuple[float, float]:
    """World direction (y down) of a 0-based sector."""
    return math.cos(sector * SECTOR_ANGLE), -math.sin(sector * SECTOR_ANGLE)


def combat_direction(sector: int) -> tuple[float, float]:
    # Live032 frames 59805–59925: two-key moves travel two units in X
    # for one in Y. Cardinal moves still follow their world axes.
    x, y = _direction(sector)
    if sector % 2:
        y /= 2
        length = math.hypot(x, y)
        return x / length, y / length
    return x, y


SAFE_STEP = 70.0  # default for callers that supply their own movement pulses
# Default 0.1 s of game time, at 760 u/s with a speed boon. Include one
# 120 Hz update at 3x (19 units) for update phase and 10 units of margin.
COMBAT_GUARD_STEP = 105.0
SPAWN_CLEARANCE = 200.0  # covers the large Styx rat's activation blast
# Task 063 measured LavaTile hits up to 9 units outside the mapped edge.
LAVA_WALK_CLEARANCE = 10.0
GUARD_MARGIN = walkgraph.TRAP_MARGIN  # trap zones carry this margin over the true trigger
MAGMA_RADIUS = 150.0
MAGMA_Y_SCALE = 0.6


WADE = 100.0  # lava costs 1, 1, 2, 2, 3 HP and so on every 0.2 s, and he walks 270 units/s in it


class LavaView:
    """Visible lava footprints in world coordinates for one observation."""

    def __init__(self, obs, grid=None, mirror=None, *, magma=()):
        self.grid = grid
        self.mirror = mirror
        mapped_ids = grid.lava_ids if grid else ()
        self.centres = [(row["x"], row["y"]) for row in planner.visible_lava(obs)
                        if row.get("id") not in mapped_ids]
        self.magma = tuple((x, y, MAGMA_RADIUS, MAGMA_Y_SCALE) for x, y in magma)
        self._walk_clearances = {}

    def intervals(self, start, end, *, live_only=False, live_margin=0, magma_only=False,
                  include_magma=True):
        intervals = []
        if self.grid and not live_only and not magma_only:
            intervals.extend(self.grid.lava_intervals(planner.transform(start, self.mirror),
                                                       planner.transform(end, self.mirror)))
        # A bridge row without a map gives a centre but no scale or orientation.
        # Keep the existing conservative radius for these unmatched tiles.
        zones = [(x, y, walkgraph._LAVA_CLEARANCE, 1.0)
                 for x, y in self.centres] if not magma_only else []
        for x, y, size, scale in (*zones, *(self.magma if include_magma else ())):
            # Elliptical Y coordinates; scaling the margin keeps it at
            # least live_margin world units on the short axis as well.
            radius = size + live_margin / scale
            dx, dy = end[0] - start[0], (end[1] - start[1]) / scale
            length_sq = dx * dx + dy * dy
            sx, sy = start[0] - x, (start[1] - y) / scale
            offset = sx * sx + sy * sy - radius * radius
            if not length_sq:
                if offset <= 0:
                    intervals.append((0.0, 1.0))
                continue
            along = sx * dx + sy * dy
            discriminant = along * along - length_sq * offset
            if discriminant >= 0:
                width = math.sqrt(discriminant)
                entry = max(0.0, (-along - width) / length_sq)
                exit = min(1.0, (-along + width) / length_sq)
                if entry <= exit:
                    intervals.append((entry, exit))
        merged = []
        for entry, exit in sorted(intervals):
            if merged and entry <= merged[-1][1] + 1e-8:
                merged[-1] = merged[-1][0], max(merged[-1][1], exit)
            else:
                merged.append((entry, exit))
        return merged

    @staticmethod
    def end(start, move, reach):
        dx, dy = combat_direction(move - 1)
        return start[0] + dx * reach, start[1] + dy * reach

    def terrain_clear(self, start, end):
        return not self.grid or self.grid.terrain_step_clear(
            planner.transform(start, self.mirror), planner.transform(end, self.mirror), include_lava=False)

    def landing_span(self, start, move, distance):
        near = self.end(start, move, distance * planner.LAVA_DASH_FRACTIONS[0])
        far = self.end(start, move, distance * planner.LAVA_DASH_FRACTIONS[-1])
        return near, far

    def landing_clear(self, near, far):
        if self.intervals(near, far, live_only=True, live_margin=planner.HERO_RADIUS):
            return False
        return not self.grid or self.grid.lava_clearance(
            planner.transform(near, self.mirror), planner.transform(far, self.mirror),
            planner.HERO_RADIUS) >= planner.HERO_RADIUS

    def _walk_clearance(self, start, end):
        # The same start or pulse is checked for several candidate headings.
        # The view owns the visible tiles and lasts for only this observation.
        key = start, end
        if key not in self._walk_clearances:
            mapped = self.grid.lava_clearance(
                planner.transform(start, self.mirror), planner.transform(end, self.mirror),
                LAVA_WALK_CLEARANCE) if self.grid else LAVA_WALK_CLEARANCE
            self._walk_clearances[key] = min(
                mapped, min((_segment_distance(centre, start, end) - walkgraph._LAVA_CLEARANCE
                             for centre in self.centres), default=LAVA_WALK_CLEARANCE),
                min(((planner.zone_gap(zone, start, end) - zone[2]) * zone[3] for zone in self.magma),
                    default=LAVA_WALK_CLEARANCE))
        return self._walk_clearances[key]

    def walk_clear(self, start, pulse_end, guard_end):
        """Keep the centre clear, allowing a dry pose near the edge to retreat."""
        initial = self._walk_clearance(start, start)
        if initial <= 0:
            return False
        along = self._walk_clearance(start, guard_end)
        if along <= 0 or along < initial - 1e-6:
            return False
        return (initial >= LAVA_WALK_CLEARANCE
                or self._walk_clearance(pulse_end, pulse_end) >= min(LAVA_WALK_CLEARANCE, initial + 1e-6))

    def open_walk(self, start, move, zones=()):
        """An ordinary held step keeps its whole guard segment dry and safe."""
        step, end = self.end(start, move, COMBAT_WALK_STEP), self.end(start, move, COMBAT_GUARD_STEP)
        return (self.terrain_clear(start, end) and self.walk_clear(start, step, end)
                and planner.RoomGrid.zones_clear(start, end, zones, escape=True, tight=True))

    def clear_ahead(self, start, move, zones=(), *, least, most, step=20.0):
        """How far ahead the floor is mapped, dry and free of `zones`: from
        `least` to `most` units, or 0 if not even `least` is."""
        if self.grid is None or not self.grid.lava_ids or self.intervals(start, start):
            return 0.0
        clear, reach = 0.0, least
        while clear < most:
            end = self.end(start, move, reach)
            if (self.intervals(start, end) or not self.terrain_clear(start, end)
                    or not self.walk_clear(start, self.end(start, move, COMBAT_WALK_STEP), end)
                    or not planner.RoomGrid.zones_clear(start, end, zones, tight=True)):
                break
            clear, reach = reach, min(most, reach + step)
        return clear

    def dash_clear(self, start, move, distance):
        near, far = self.landing_span(start, move, distance)
        if not self.grid:
            return not self.intervals(start, far, include_magma=False) and self.landing_clear(near, far)
        return (not self.intervals(near, far, live_only=True, live_margin=planner.HERO_RADIUS)
                and self.grid.lava_dash_clear(*(planner.transform(point, self.mirror)
                                                for point in (start, near, far))))

    def wade_clear(self, start, move, distance, zones=()):
        """Whether every landing of this dash is dry or at most `WADE` short of dry ground
        straight on (handoff 277)."""
        near, far = self.landing_span(start, move, distance)
        for part in range(7):
            landing = tuple(a + (b - a) * part / 6 for a, b in zip(near, far))
            wet = sorted(self.intervals(landing, self.end(landing, move, WADE)))
            reached = 0.0
            for enter, leave in wet:
                if enter > reached + 1e-6:
                    break
                reached = max(reached, leave)
            if reached >= 1 - 1e-6:
                return False
        end = self.end(start, move, distance * planner.LAVA_DASH_FRACTIONS[-1])
        return (self.terrain_clear(start, end)
                and not self.intervals(near, far, live_only=True, live_margin=planner.HERO_RADIUS)
                and planner.RoomGrid.zones_clear(start, end, zones, escape=True, tight=True))

    def hop_obstacle(self, start, move, distance, *, zones=()):
        """Units of wall under a safe dash over a small obstacle, else None.

        For leaving a closed ledge only. Dashes carry the hero over a pillar,
        tomb or brazier if he lands past it (handoff 179). A blocked one stops
        in front, so the whole path must be dry, not only the landing.
        """
        if not self.grid or not self.grid.lava_ids:
            return None
        near, far = self.landing_span(start, move, distance)
        a, b, c = (planner.transform(point, self.mirror) for point in (start, near, far))
        # Where he stands may itself be a little under the full margin, and with no step to take he
        # cannot win it back. So the path may come no nearer to the lava than that (live156: 9.6
        # units, three minutes under the Hydra's darts, dead).
        margin, along = min(LAVA_WALK_CLEARANCE, self._walk_clearance(start, start)), self._walk_clearance(start, far)
        if (along <= 0 or along < margin - 1e-6 or not self.landing_clear(near, far)
                or not self.grid.terrain_step_clear(b, c, include_lava=False)
                or any(self.grid._intersecting_polygons(a, c, kind="gap"))
                or not planner.RoomGrid.zones_clear(start, far, zones, escape=True, tight=True)):
            return None
        count = int(math.dist(a, b) / HOP_SAMPLE)
        blocked = 0
        for index in range(1, count + 1):
            point = self.end(start, move, index * HOP_SAMPLE)
            point = planner.transform(point, self.mirror)
            blocked += any(self.grid._intersecting_polygons(point, point, kind="wall"))
        return blocked * HOP_SAMPLE if blocked * HOP_SAMPLE <= MAX_HOP_OBSTACLE else None

    def ledge_exit(self, start, distance, *, zones=(), hop_zones=(), avoid=(), clear=None):
        """The way off a closed ledge: (taps, dash move), else None.

        A ledge is closed if no chain of short taps, each with its own guard,
        leads off it. A full step may still fit inside, so the whole of it is
        searched. Ground that taps can leave is not a ledge: handoff 112's
        narrow check covers that. The nearest certified dash wins, then the
        one with the least obstacle under it. `avoid` holds (point, dash move)
        pairs that already failed. `clear(point, move, near, far)` can refuse
        a dash by its landing span.
        """
        if not self.grid or self.intervals(start, start):
            return None

        def key(point):
            return (round((point[0] - start[0]) / LEDGE_CELL), round((point[1] - start[1]) / LEDGE_CELL))

        moves = range(1, AIM_SECTORS + 1)
        queue = deque([(start, ())])
        seen = {key(start)}
        poses = []
        while queue and len(poses) < MAX_LEDGE_POSES:
            point, path = queue.popleft()
            poses.append((point, path))
            for move in moves:
                after = self.end(point, move, BANK_TAP)
                if key(after) in seen:
                    continue
                guard = self.end(point, move, NARROW_BANK_GUARD)
                if (self.walk_clear(point, guard, guard) and self.terrain_clear(point, guard)
                        and planner.RoomGrid.zones_clear(point, guard, zones, escape=True, tight=True)):
                    seen.add(key(after))
                    queue.append((after, (*path, move)))
        if queue:
            return None
        dashes, hops = [], []
        for point, path in poses:
            for move in moves:
                near, far = self.landing_span(point, move, distance)
                landing = self.end(point, move, distance)
                if (any(move == failed and math.dist(point, origin) < NARROW_BANK_GUARD for origin, failed in avoid)
                        or not planner.RoomGrid.zones_clear(near, far, hop_zones, tight=True)
                        or clear is not None and not clear(point, move, near, far)
                        or not any(self.open_walk(landing, step, zones) for step in moves)):
                    continue
                taps = 2 * len(path) * BANK_TAP  # slower and less certain than the dash
                if self.dash_clear(point, move, distance):
                    dashes.append((taps, path, move))
                elif (obstacle := self.hop_obstacle(point, move, distance, zones=hop_zones)) is not None:
                    hops.append((taps + obstacle, path, move))
        if not (dashes or hops):
            return None
        _, path, move = min(dashes or hops)
        return path, move

    def walk_move(self, start, move, reach, *, zones=()):
        if self.intervals(start, start):
            escape = self.escape(start, reach, zones=zones)
            return escape[1] if escape else move
        return 0 if move and self.intervals(start, self.end(start, move, reach)) else move

    def escapes(self, start, reach, *, zones=()):
        """Shortest exits whose next pulse clears visible hazards."""
        search = 2400.0
        choices = []
        for move in range(1, AIM_SECTORS + 1):
            end = self.end(start, move, search)
            intervals = self.intervals(start, end)
            if not intervals or intervals[0][0] != 0 or intervals[0][1] == 1:
                continue
            # Two pools with a chink between them that he can't stand in are one to him (handoff 277).
            distance, later = intervals[0][1] * search, 1
            while later < len(intervals) and intervals[later][0] * search - distance <= planner.HERO_RADIUS:
                distance = max(distance, intervals[later][1] * search)
                later += 1
            if distance >= search or later < len(intervals) and intervals[later][0] * search <= max(distance + 5, reach):
                continue
            exit_point = self.end(start, move, distance + 5)
            pulse = self.end(start, move, reach)
            if (self.terrain_clear(start, exit_point)
                    and planner.RoomGrid.zones_clear(start, pulse, zones, escape=True, tight=True)):
                choices.append((distance, move))
        return sorted(choices)

    def escape(self, start, reach, *, zones=()):
        return next(iter(self.escapes(start, reach, zones=zones)), None)


def lava_escape_zones(obs):
    """Visible triggers and blast ellipses shared by decision and input guards."""
    return [*((x, y, r - GUARD_MARGIN) for x, y, r in walkgraph.trap_zones(obs)),
            *planner.fuse_zones(obs), *planner._walk_obstacles(obs)]


def spawn_wait_walks(obs, position, circles, intent, lava, radius=SPAWN_CLEARANCE, *, walk_clear=None):
    """Rank guarded spawn-wait pulses, including exits from a hazardous hold."""
    zones = lava_escape_zones(obs)
    wet = bool(lava.intervals(position, position))
    escaping = (not lava.walk_clear(position, position, position)
                or not lava.terrain_clear(position, position)
                or any(planner.zone_gap(zone, position, position) <= zone[2] for zone in zones))
    nearest = circles[0][0] if circles else math.inf
    retreating = nearest < radius
    if not intent and not escaping and not retreating:
        return [0]
    wet_exits = {move for _, move in lava.escapes(position, COMBAT_GUARD_STEP, zones=zones)} if wet else set()
    centres = [(distance, (position[0] + dx, position[1] + dy)) for distance, dx, dy, _ in circles]
    heading = intent - 1 if intent else 0
    safe, fallback = {}, {}
    for turn in (0, 1, -1, 2, -2, 3, -3, 4):
        move = (heading + turn) % AIM_SECTORS + 1
        if walk_clear is not None and not walk_clear(move):
            continue
        end = lava.end(position, move, COMBAT_GUARD_STEP)
        if wet:
            if move not in wet_exits:
                continue
        else:
            pulse = lava.end(position, move, COMBAT_WALK_STEP)
            if (not lava.walk_clear(position, pulse, end) or not lava.terrain_clear(position, end)
                    or not planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)):
                continue
        if any(distance >= radius and _segment_distance(centre, position, end) < radius - 1e-6
               for distance, centre in centres):
            continue
        end_gaps = [(distance, math.dist(centre, end)) for distance, centre in centres]
        clearance = min((gap for _, gap in end_gaps), default=math.inf)
        if retreating and clearance <= nearest + 1e-6:
            continue
        # An overlapping circle can get closer briefly along the chord.
        # Judge the exit by its endpoint, and keep a best-clearance fallback
        # when no direction improves every overlap.
        if any(distance < radius and gap <= distance + 1e-6 for distance, gap in end_gaps):
            fallback[move] = clearance
        else:
            safe[move] = clearance
    if retreating:
        if safe:
            return sorted(safe, key=safe.__getitem__, reverse=True)
        best = max(fallback.values(), default=nearest)
        return [move for move, clearance in fallback.items() if clearance >= best - 1e-6]
    if escaping:
        return list(safe)
    return sorted(safe, key=safe.__getitem__)


def _keep_off_traps(move: int, position: tuple[float, float], zones: list, exit_state: dict | None = None,
                    last_step: float | None = None, step: float = SAFE_STEP, *, preserve_safe=False,
                    terrain_ok=None, direction=_direction) -> int:
    """Last check before input: a walk never ends a step inside an armed
    plate's trigger or an axe's sweep (review: the navigator and unstick act
    after the policy's own filter). Turns by 45 or 90 degrees, else stands."""
    if not move or not zones:
        if exit_state is not None:
            exit_state.clear()  # a stand or an empty view ends any kept way out (review 028)
        return move

    # The true trigger (plate 100, axe 150), not the policy's planning margin:
    # a lane 103 from two plates is passable (review).
    zones = [(tx, ty, radius - GUARD_MARGIN) for tx, ty, radius in zones]

    def inside(sector: int) -> bool:
        # The whole step, not samples along it (review: a trigger edge
        # between two samples was missed).
        dx, dy = direction(sector)
        end = (position[0] + dx * step, position[1] + dy * step)
        return any(_segment_distance((tx, ty), position, end) <= radius for tx, ty, radius in zones)

    holding = [z for z in zones if math.hypot(position[0] - z[0], position[1] - z[1]) <= z[2]]
    if not holding:
        if exit_state is not None:
            exit_state.clear()
    else:
        if preserve_safe:
            dx, dy = direction(move - 1)
            end = position[0] + dx * step, position[1] + dy * step
            for tx, ty, radius in zones:
                centre = tx, ty
                gap = _segment_distance(centre, position, end)
                initial = math.dist(centre, position)
                if gap <= radius and (gap < initial - 1e-6 or math.dist(centre, end) <= initial):
                    break
            else:
                if exit_state is not None:
                    exit_state.clear()
                return move
        # Already inside (a knock onto a plate): the shared step-off rule,
        # the same one the heuristic uses (review 028).
        order = [(move - 1 + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)]
        order = [sector for sector in order if terrain_ok is None or terrain_ok(sector + 1)]
        if not order:
            if exit_state is not None:
                exit_state.clear()
            return 0
        return walkgraph.step_off(position, zones, order, step, exit_state, last_step, direction=direction) + 1
    if not inside(move - 1):
        return move  # a clear step
    for turn in (1, -1, 2, -2):
        sector = (move - 1 + turn) % AIM_SECTORS
        if not inside(sector) and (terrain_ok is None or terrain_ok(sector + 1)):
            return sector + 1
    return 0


def _progress(start: tuple[float, float], end: tuple[float, float], sector: int) -> float:
    """Distance covered from start to end along the 0-based sector's direction."""
    dx, dy = _direction(sector)
    return (end[0] - start[0]) * dx + (end[1] - start[1]) * dy


def _segment_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance from p to the segment a-b."""
    ax, ay = b[0] - a[0], b[1] - a[1]
    length2 = ax * ax + ay * ay
    if not length2:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / length2))
    return math.dist(p, (a[0] + t * ax, a[1] + t * ay))


def _sector_towards(origin: tuple[float, float], point: tuple[float, float]) -> int:
    return aim_sector(math.atan2(-(point[1] - origin[1]), point[0] - origin[0]))


MAX_DETOURS = 6  # headings tried anew on one dry route before it is given up (handoff 257)
DETOUR_PROGRESS = 200.0  # this far from the first of them he has got somewhere
COMBAT_WALK_STEP = 50.0  # nominal travel before an observed walking pulse
COMBAT_PLAN_EXPANSIONS = 384
ISLAND_PLAN_EXPANSIONS = 1536
ISLAND_ESCALATION_EXPANSIONS = 1536
MAX_PENDING_SEARCHES = 4
MAX_SEARCH_HOLDS = 3
MAX_SPEAR_GAP_SEARCH_HOLDS = 12
MAX_ISLAND_SEARCH_SLICES = 64  # cumulative pending slices per enemy in a room visit
# Charge completed searches too, so repeated terminal results and new enemy
# IDs cannot make the total ordinary search work unbounded.
MAX_VISIT_ISLAND_SEARCH_SLICES = 1024
MAX_ISLAND_ESCALATION_SLICES = 128  # per escalation, including frontier restarts
# A blocking zone counts as still present while a visible zone of similar size
# lies this close to it: a lit fuse drifting a fraction of a unit must not
# reopen an exhausted search (review of a37eb0d).
ESCALATION_ZONE_MATCH = 60.0
# Escalation holds are charged per slice when spent, cancelled escalations
# included, and survive same-room retries (review of d46158d). Once spent,
# ordinary island planning keeps its own allowance.
MAX_TARGET_ESCALATION_SLICES = 192  # per target and room visit
MAX_VISIT_ESCALATION_SLICES = 320   # all targets in one room visit
# At most one target can hit 192 before the visit reaches 320. The two
# cutoffs can each hand over at most 127 slices, for at most 574 slices
# from escalation frontiers per visit, alongside the ordinary searches.
MAX_BANK_RECOVERY_SEARCHES = 4
MAX_BANK_RECOVERY_SLICES = 64  # per attempt, including frontier restarts
# A bank shorter than ISLAND_RETRY_DISTANCE can never meet the recovery
# spacing (074 P3, 083: a 117-unit dead-end bank left the hero idle for 1,800
# decisions). After this many capped decisions without a recovery, the next
# one may start from the current pose. It draws on the same
# MAX_BANK_RECOVERY_SEARCHES attempts, so the per-visit bound stays at
# MAX_BANK_RECOVERY_SEARCHES * MAX_BANK_RECOVERY_SLICES = 256 slices, and
# escalation_failed_at still bars repeating a failed search from the same pose.
BANK_RECOVERY_WAIT_DECISIONS = 48
ISLAND_STALL_DECISIONS = 48
# The same for a target whose ordinary searches are spent and that has no
# route: pacing on cannot find one, only the wider search can (handoff 203).
ISLAND_SPENT_STALL_DECISIONS = 12
# Only while the target and the visit have used less than these many wider
# slices, so one unreachable enemy cannot take the share of the next.
SHORT_STALL_TARGET_SLICES = 64
SHORT_STALL_VISIT_SLICES = 160
# A dry strip can be narrower than the worst-case pulse reach (48 units at
# normal speed), so that every heading is refused and the hero stands there
# for good (live078 B_Combat02). Recorded pulses travel 18 units, 95% under 23.
# After this many decisions without progress the check drops to this reach.
# The wait leaves the budgeted searches and bank recovery above their turn.
NARROW_BANK_GUARD = 30.0
NARROW_BANK_IDLE_DECISIONS = 240
# Leaving a closed ledge (handoff 179). Recorded taps travel about 18 units.
BANK_TAP = 18.0
LEDGE_CELL = 9.0
MAX_LEDGE_POSES = 250  # about 280 units square: past this the ground is not a ledge
HOP_SAMPLE = 5.0
# The thickest obstacle a recorded dash cleared was 125 units along its line.
MAX_HOP_OBSTACLE = 125.0
MAX_BANK_APPROACH_DECISIONS = 24
# Dodges in a row after which what they interrupted is given up
# (handoff 203; the longest useful pause in 172's recordings was 19 decisions).
MAX_ROUTE_PAUSE_DECISIONS = 24
# Interrupted crossings taken up again. The narrow-bank check refunds the
# search budgets; these last for the whole room visit.
MAX_TARGET_RESUMES = 192
MAX_VISIT_RESUMES = 320
# Lining up a dash can need a pose closer to the lava than the full tap guard
# allows. After repeated misses, three observed short taps allow the narrow check.
NARROW_BANK_ATTEMPTS = 6
NARROW_BANK_TAP = 24.0  # 570 of 572 recorded taps went under 27 units (live083b, live084)
BANK_PLAN_SLACK = 6.0  # taps vary by about this much, walks by more
BANK_PULSE_STEP = 18.0  # median travel of a 35 ms bank tap (live081, live084)
# Relative real time: a tap settles for about 0.4 s, a timed walk takes 0.2 s.
BANK_PULSE_COST, BANK_WALK_COST = 2, 1
MAX_FAILED_SEARCHES = 32
# Changes large enough to invalidate an ordinary search or failure record.
# These do not replenish the per-visit slice budget.
ISLAND_RETRY_DISTANCE = 150.0
# Lava splashes further off than this are left out of the way to an island
# (handoff 207). Each lasts 6 s; the ways there take longer.
SPLASH_RANGE = 300.0
# A waypoint that begins so many routes in a row and is never reached is a slot
# the step checks will not let him through, though the map has it open (live160's
# B_Combat02: 247 s in front of one, 427 HP, with an open way round it). The next
# searches go round it.
MAX_SLOT_ROUTES = 4
SLOT_RADIUS = 60.0
# Search slices kept for the way through a slot that has to be opened again.
REOPENED_SLOT_SLICES = 16
# Decisions he waits at a takeoff for a splash over the landing to end. He
# stands still, so they come about every 0.1 s.
MAX_SPLASH_WAITS = 80


def _zone_present(zone, zones) -> bool:
    """True while a visible zone of similar size remains near a recorded one."""
    if zone in zones:
        return True
    x, y, size = zone[:3]
    # Hazard radii are fixed per kind, so a match needs the same tuple shape and
    # size: a smashed pot must not be matched by a nearby plate or lane (review).
    return any(len(other) == len(zone) and abs(other[2] - size) <= 1.0
               and math.hypot(other[0] - x, other[1] - y) <= ESCALATION_ZONE_MATCH
               for other in zones)


@dataclass
class _PendingCombatSearch:
    context: tuple
    failure_key: tuple
    search: Generator
    reverse: bool
    handover_slices: int | None = None
    # Set once the padded search has failed and the room-wide one runs.
    widened: list = field(default_factory=list)
    # Every zone the search started with. The context crops zones to the
    # padded box; a room-wide search restarts when a hazard appears anywhere
    # that matches none of these (moving lanes within the match distance
    # do not restart it, and zones_clear still checks every step).
    zones: tuple = ()
    slots: tuple = ()    # the waypoints it goes round,
    circles: tuple = ()  # and the zones that keep it off them


def _without_far_splashes(obs, position):
    """The observation less the lava splashes too far off to matter to a way across.

    A splash is there for 6 s. In live108's B_Combat05 one on the second island,
    900 units off, closed the only way over for that long, again and again.
    """
    rows = obs.get("breakables") or ()
    near = [row for row in rows if row.get("name") != "LavaSplash" or None in (row.get("x"), row.get("y"))
            or math.dist(position, (row["x"], row["y"])) <= SPLASH_RANGE]
    return obs if len(near) == len(rows) else {**obs, "breakables": near}


class CombatApproach:
    """Geometry-based approach shared by live heuristic and BC labelling."""

    def __init__(self) -> None:
        self._view = None
        self.no_route = False
        self.short_bank_pulse = False
        self.route_adopted = False
        self.escalation_started = False
        self.escalation_holding = False
        self._failure_context = None
        self._failed_plans = {}
        self._pending_plans = {}
        self._search_holds = 0
        self._island_visit = None
        self._island_pending = False
        self._island_failures = {}
        self._island_hold_counts = {}
        self._island_search_slices = 0
        self._bank_recovery_poses = []
        self._bank_recovery_wait = 0
        self._island_attempt = None
        self._escalation = None
        self._escalation_slices = 0
        self._failed_escalations = {}
        self._escalation_spent = {}
        self._bank_attempts = {}
        self._escape_key = None
        self._escape_failed = set()
        self._escape_exhausted = False
        self._route_key = None
        self._legs = ()
        self._paused = None  # (route key, legs) of a crossing a dodge interrupted
        self._pauses = 0  # decisions in a row without an ordinary step
        self._resumes = {}  # crossings taken up again this visit, by enemy
        self._retry = 0
        self._last_move = None
        self._last_short = False
        self._bank_plan = None  # (key, expected pose, remaining steps, launch pose)
        # Travel of the latest bank taps. One hit or blocked tap must not
        # change the step length that the next plan counts on.
        self._taps = deque(maxlen=3)
        self._splash_waits = 0
        self._room_taps = deque(maxlen=3)  # the same, not cleared by a walk
        self._paused_stride = None
        self._trail = deque(maxlen=8)
        self._stalls = 0
        self._blocked_walks = {}  # last blocked pose for each heading on the current dry route
        self._detours = 0  # headings left out since the last real progress
        self._detour_pose = None  # where the first of them was
        # By enemy, this visit:
        self._slots = {}  # {waypoint not reached: [routes it began, nearest start]}
        self._shut_slots = {}  # those the searches go round
        self._open_for_good = {}  # shut once, and there was no way round
        self._slots_visit = None
        self._slots_asked = False  # whether this target's ways may leave a slot out
        self.held = False  # the policy's word: a press may still hold him

    def fresh_attempt(self):
        """Reset steering after an episode ends, keeping this visit's search budget."""
        approach = CombatApproach()
        approach._island_visit = self._island_visit
        self._hand_slots_to(approach)
        approach._island_hold_counts.update(self._island_hold_counts)
        approach._island_search_slices = self._island_search_slices
        approach._bank_recovery_poses = self._bank_recovery_poses.copy()
        approach._bank_recovery_wait = self._bank_recovery_wait
        approach._failed_escalations = {key: poses.copy() for key, poses in self._failed_escalations.items()}
        approach._escalation_spent.update(self._escalation_spent)
        approach._resumes.update(self._resumes)
        return approach

    def refunded_attempt(self):
        """Start anew with full search budgets, but without refunding resumes."""
        approach = CombatApproach()
        approach._island_visit = self._island_visit
        self._hand_slots_to(approach)
        approach._resumes.update(self._resumes)
        return approach

    def escalation_failed_at(self, position, enemy, zones):
        key = enemy.get("id"), enemy.get("name")
        failures = self._failed_escalations.get(key, ())
        return any(math.dist(position, pose) < COMBAT_GUARD_STEP
                   and all(_zone_present(zone, zones) for zone in blocked_by)
                   for pose, blocked_by in failures)

    def island_failed_at(self, start, goal, key, strike_range, zones):
        failure = self._island_failures.get(key)
        return (failure is not None and math.dist(start, failure[0]) < ISLAND_RETRY_DISTANCE
                and math.dist(goal, failure[1]) < ISLAND_RETRY_DISTANCE
                and strike_range <= failure[2] and set(failure[3]) <= set(zones))

    def island_search_capped(self, enemy_key) -> bool:
        """Whether the target or visit has spent its ordinary search allowance."""
        return (self._island_hold_counts.get(enemy_key, 0) >= MAX_ISLAND_SEARCH_SLICES
                or self._island_search_slices >= MAX_VISIT_ISLAND_SEARCH_SLICES)

    def island_target_capped(self, enemy_key) -> bool:
        """Whether this target has spent its own search slices (not the visit's)."""
        return self._island_hold_counts.get(enemy_key, 0) >= MAX_ISLAND_SEARCH_SLICES

    def island_searches_spent(self, enemy_key) -> bool:
        """Whether no ordinary or escalated search can start for this target."""
        return self.island_search_capped(enemy_key) and not self._escalation_allowed(enemy_key)

    def stall_decisions(self, enemy) -> int:
        """Decisions without progress towards an island target before a wider search."""
        key = enemy.get("id"), enemy.get("name")
        searching = self._legs or self._paused is not None or self._pending_plans.get(key) is not None
        fair = (self._escalation_spent.get(key, 0) < SHORT_STALL_TARGET_SLICES
                and sum(self._escalation_spent.values()) < SHORT_STALL_VISIT_SLICES)
        return (ISLAND_SPENT_STALL_DECISIONS if fair and self.island_search_capped(key) and not searching
                else ISLAND_STALL_DECISIONS)

    def _escalation_allowed(self, enemy_key) -> bool:
        return (self._escalation_spent.get(enemy_key, 0) < MAX_TARGET_ESCALATION_SLICES
                and sum(self._escalation_spent.values()) < MAX_VISIT_ESCALATION_SLICES)

    def _remember_approach_failure(self, key, pose, zones):
        # Removing a visible obstacle can reopen a failed approach.
        failure = pose, frozenset(zones)
        failures = self._failed_escalations.setdefault(key, [])
        if failure not in failures:
            failures.append(failure)

    def _end_escalation(self, *, failed_in=None):
        if self._escalation is not None:
            key, pose, _ = self._escalation
            if failed_in is not None:
                self._remember_approach_failure(key, pose, failed_in)
            self._pending_plans.pop(key, None)
            self._escalation = None
            self._escalation_slices = 0

    def interrupt(self) -> None:
        # Recheck steering after a reflex. A pending search can still join
        # from the new pose and keeps its cumulative slice budget.
        self._island_pending = False
        self.escalation_holding = False
        self._end_escalation()
        self._island_attempt = None
        self._route_key = None
        self._legs = ()
        self._paused = None
        self._retry = self._stalls = 0
        self._last_move = None
        self._paused_stride = None
        self._trail.clear()
        self._forget_detours()

    def _forget_detours(self) -> None:
        self._blocked_walks.clear()
        self._detours, self._detour_pose = 0, None

    def pause(self) -> None:
        """Interrupt for a dodge, but keep a crossing or the search for one.

        A dodge says nothing about either. Dropping them cost live107 a life:
        with the target's searches spent, each one lost meant 48 more
        decisions under fire before the next search (handoff 203). A search
        kept goes on from the new pose and pays for each slice as before.
        """
        self._pauses += 1
        escalation, slices = self._escalation, self._escalation_slices
        keep = self._pauses <= MAX_ROUTE_PAUSE_DECISIONS
        searching = keep and escalation is not None and self._island_pending and not self._legs
        if searching:
            self._escalation = None  # or interrupt() discards its frontier
        blocked = self._blocked_walks.copy(), self._detours, self._detour_pose
        paused = self._paused
        if self._route_key is not None and any(leg.takeoff is not None for leg in self._legs):
            paused = self._route_key, self._legs
        self.interrupt()
        if searching:
            self._escalation, self._escalation_slices, self._island_pending = escalation, slices, True
        if keep:
            self._paused = paused
            # Nor does a dodge say anything about the wall beside him.
            self._blocked_walks, self._detours, self._detour_pose = blocked

    def _hand_slots_to(self, approach) -> None:
        approach._slots_visit = self._slots_visit
        approach._slots = {key: {slot: seen.copy() for slot, seen in slots.items()} for key, slots in self._slots.items()}
        approach._shut_slots, approach._open_for_good = self._shut_slots.copy(), self._open_for_good.copy()

    def _note_slot(self, legs, enemy_key, start) -> None:
        """Count a new route by the waypoint it begins with, and shut one that keeps coming back."""
        if not self._slots_asked or len(legs) < 2 or legs[0].takeoff is not None:
            return  # the last point moves with the enemy; takeoffs have their own tries
        point, slots = legs[0].point, self._slots.setdefault(enemy_key, {})
        slot = next((seen for seen in slots if math.dist(seen, point) <= SLOT_RADIUS), point)
        seen, gap = slots.setdefault(slot, [0, math.inf]), math.dist(start, slot)
        if gap < seen[1] - COMBAT_WALK_STEP:
            seen[:] = [0, gap]  # he is getting there, whatever ended the last route
        seen[0] += 1
        if seen[0] >= MAX_SLOT_ROUTES:
            self._shut_slot(slot, enemy_key)

    def _shut_slot(self, point, enemy_key) -> bool:
        """Leave this waypoint out of the next searches for this enemy. Once a visit, if there is no way round it."""
        shut, opened = self._shut_slots.get(enemy_key, ()), self._open_for_good.get(enemy_key, ())
        if any(math.dist(point, slot) <= SLOT_RADIUS for slot in (*shut, *opened)):
            return False
        self._shut_slots[enemy_key] = (*shut, point)
        # What failed before did so on the way through it.
        self._failed_escalations.pop(enemy_key, None)
        self._island_failures.pop(enemy_key, None)
        self._failed_plans.clear()
        return True

    def _open_slots(self, enemy_key) -> None:
        """No way round them: the old way again, with some slices left to find it."""
        self._open_for_good[enemy_key] = (*self._open_for_good.get(enemy_key, ()), *self._shut_slots.pop(enemy_key))
        self._slots.pop(enemy_key, None)
        self._island_hold_counts[enemy_key] = min(self._island_hold_counts.get(enemy_key, 0),
                                                  MAX_ISLAND_SEARCH_SLICES - REOPENED_SLOT_SLICES)
        self._island_search_slices = min(self._island_search_slices,
                                         MAX_VISIT_ISLAND_SEARCH_SLICES - REOPENED_SLOT_SLICES)

    @staticmethod
    def _slot_circles(slots, start) -> tuple:
        """Zones round the slots that leave him and the next cell outside: from within one no search can begin.

        One he stands on gets none: what stopped him there is the next point.
        """
        return tuple((*slot, max(1.0, min(SLOT_RADIUS, math.dist(slot, start) - planner.COVER - planner.CELL)))
                     for slot in slots if math.dist(slot, start) > planner.COVER + 1.0)

    def _charge_resume(self, enemy_key) -> bool:
        """Pay one search slice for taking a crossing up again, if any is left.

        Resumes also have a limit of their own that nothing pays back within
        the visit, so dodges cannot hold a crossing for ever.
        """
        resumes = self._resumes.get(enemy_key, 0)
        if resumes >= MAX_TARGET_RESUMES or sum(self._resumes.values()) >= MAX_VISIT_RESUMES:
            return False
        if not self.island_search_capped(enemy_key):
            self._island_hold_counts[enemy_key] = self._island_hold_counts.get(enemy_key, 0) + 1
            self._island_search_slices += 1
        elif self._escalation_allowed(enemy_key):
            self._escalation_spent[enemy_key] = self._escalation_spent.get(enemy_key, 0) + 1
        else:
            return False
        self._resumes[enemy_key] = resumes + 1
        return True

    @staticmethod
    def _rejoin(grid, start, legs, zones, launch_radius):
        """The rest of a route from its furthest waypoint in clear reach, up to the first crossing."""
        crossing = next(index for index, leg in enumerate(legs) if leg.takeoff is not None)
        for index in range(crossing, -1, -1):
            leg = legs[index]
            waypoint = leg.takeoff or leg.point
            if ((index == crossing and not leg.lava_walk and math.dist(start, waypoint) <= launch_radius)
                    or (grid.terrain_step_clear(start, waypoint)
                        and grid.zones_clear(start, waypoint, zones, escape=True, tight=True))):
                return legs[index:]
        return ()

    def abandon_stalled_route(self) -> None:
        """Discard the stalled leg and ordinary searches rooted at the failed pose."""
        self._paused = None
        if self._island_pending and not self._legs:
            # Only a dry pulse sent while the search runs has stalled. That
            # says nothing about the route still being searched (review of 1247ef8).
            return
        self._pending_plans = {key: pending for key, pending in self._pending_plans.items()
                               if pending.handover_slices is not None}
        self._fallback()

    def terrain_view(self, obs):
        room = obs.get("room") or {}
        visit = room.get("name"), room.get("depth")
        if visit != self._island_visit:
            self._island_visit = visit
            self._island_hold_counts.clear()
            self._island_search_slices = 0
            self._bank_recovery_poses.clear()
            self._bank_recovery_wait = 0
            self._failed_escalations.clear()
            self._escalation_spent.clear()
            self._resumes.clear()
            self._paused = None
            if self._escalation is not None:
                self._end_escalation()
                self._island_pending = False
        grid = planner.load(visit[0])
        if grid is None or not grid.cells:
            self._view = None
            return visit, None, (False, None)
        previous = self._view[2] if self._view and self._view[:2] == (visit, grid) else None
        alignment = grid.alignment(obs.get("doors") or (), previous, breakables=obs.get("breakables") or ())
        self._view = visit, grid, alignment
        return self._view

    def move(self, obs, position, enemy, attack_range, can_cast, *, infer_stalls,
             cast_range=0, cast_ok=None, island=False, bank_guard=None, replan=False, magma=(), spear_gap=False):
        self.no_route = False
        self.short_bank_pulse = False
        self.route_adopted = False
        self.escalation_started = False
        self.escalation_holding = False
        self._island_attempt = None
        room = obs.get("room") or {}
        target = (enemy["x"], enemy["y"])
        distance = math.dist(position, target)
        if not room.get("combat") or obs.get("screens"):
            self.interrupt()
            self._view = None
            return None
        visit, grid, (aligned, mirror) = self.terrain_view(obs)
        if not aligned:
            self.interrupt()
            return None
        start, goal = (planner.transform(point, mirror) for point in (position, target))
        route_context = visit, grid, mirror
        enemy_key = enemy.get("id"), enemy.get("name")
        failure_context = route_context, enemy_key, island
        # After a long stretch without progress a new search is due instead.
        if self._paused is not None and (replan or self._paused[0][:2] != failure_context[:2]):
            self._paused = None
        if self._failure_context != failure_context:
            self._end_escalation()
            if self._failure_context is None or self._failure_context[0] != route_context:
                # The ordinary hold allowance spans target switches within a room:
                # two enemies trading places as the nearest reset it every
                # decision and kept the hero still (review of 18e285d). It
                # resets on a found route or a new room only.
                self._search_holds = 0
                self._island_failures.clear()
                self._bank_attempts.clear()
                self._pending_plans.clear()
                # Tap lengths from another room, or before a speed change
                # there, say nothing about the next tap (Grok, 136).
                self._taps.clear()
                self._room_taps.clear()
            self._island_pending = False
            self._failure_context = failure_context
            self._failed_plans.clear()
            if island:
                self._stalls = 0
                self._last_move = self._paused_stride = None
                self._trail.clear()
            else:
                self._pending_plans.clear()
            self._retry = 0
            self._forget_detours()
        if self._route_key is not None and self._route_key[0] != route_context:
            self.interrupt()

        near_obs = _without_far_splashes(obs, position) if island else obs
        routes, hazards = planner.combat_zones(near_obs)
        zones = tuple(sorted(planner.transform_zones((*routes, *magma), mirror)))
        # A dash lands further off than the way is checked for splashes.
        dash_zones = zones if near_obs is obs else tuple(sorted(planner.transform_zones(
            (*planner.combat_zones(obs)[0], *magma), mirror)))
        inside = tuple(sorted(zone for zone in planner.transform_zones(hazards, mirror)
                              if planner.zone_gap(zone, start, start) <= zone[2]))
        inside_zone = bool(inside)
        if self._slots_visit != route_context[::2]:
            self._slots_visit = route_context[::2]
            self._slots, self._shut_slots, self._open_for_good = {}, {}, {}
        self._slots_asked = bool(grid.lava_ids) and not enemy.get("boss")
        self._pauses = self._pauses + 1 if inside_zone else 0
        if self._pauses > MAX_ROUTE_PAUSE_DECISIONS:
            self._paused = None
        if inside_zone and self._escalation is not None and self._island_pending:
            self._end_escalation()
            self._island_pending = False
        escape_key = route_context if inside else None
        if self._escape_key != escape_key:
            self._escape_key = escape_key
            self._escape_failed.clear()
            self._escape_exhausted = False
            self._last_move = None if inside_zone else self._last_move

        if (distance <= attack_range or can_cast) and grid.attack_clear(start, goal):
            self.interrupt()
            return None

        strike_range = max(attack_range, cast_range)
        reach = max(strike_range * 0.75, strike_range - COMBAT_WALK_STEP)
        def goal_ok(point):
            return (math.dist(point, goal) <= attack_range
                    or cast_ok(planner.transform(point, mirror)))

        route_key = route_context, enemy_key, goal, zones, strike_range
        lost_crossing = resumed = False
        if self._paused is not None and not inside_zone:
            old_key, legs = self._paused
            self._paused = None
            if island:
                legs = self._rejoin(grid, start, legs, zones, 2 * COMBAT_GUARD_STEP)
                if legs and self._charge_resume(enemy_key):
                    self._route_key, self._legs, resumed = old_key, legs, True
                else:
                    lost_crossing = not legs
        if self._legs and (route_key != self._route_key or cast_ok is not None):
            endpoint = self._legs[-1].point
            old_enemy, _, old_zones, old_range = self._route_key[1:]
            endpoint_lost = (math.dist(endpoint, goal) > strike_range
                             or (cast_ok is not None and not goal_ok(endpoint))
                             or not grid.attack_clear(endpoint, goal))
            if (endpoint_lost and island and enemy_key == old_enemy
                    and old_range == strike_range):
                # Enemy drift can invalidate the final shot before the hero
                # reaches the bank. Finish the still-useful crossing, then
                # plan to the new target position from the observed landing.
                # The crossing must still be needed: the enemy may have come
                # back, or a hit may have carried the hero to the far bank. A
                # hero still inside the channel is not across yet.
                crossings = self._crossings_to(grid, start, goal, self._legs)
                if crossings:
                    if next(leg for leg in self._legs if leg.takeoff is not None) not in crossings:
                        self._bank_attempts.pop(enemy_key, None)
                    self._end_escalation()
                    self._legs = crossings
                    endpoint_lost = False
            points = [start, *(leg.point for leg in self._legs)]
            if (enemy_key != old_enemy or old_range != strike_range or endpoint_lost
                    or (zones != old_zones and any(
                        not grid.zones_clear(a, b, zones, escape=i == 0, tight=True)
                        for i, (a, b) in enumerate(zip(points, points[1:]))))):
                # Changed conditions invalidate the plan without showing a stall.
                self.interrupt()
                if not resumed:  # else a dodge would refund his takeoff attempts
                    self._bank_attempts.pop(enemy_key, None)
        self._route_key = route_key
        if (not self._legs and not inside_zone and grid.walk_clear(start, goal)
                and grid.zones_clear(start, goal, zones, escape=True, tight=True)):
            self.interrupt()
            return None
        escalating = self._escalation is not None
        if island and not inside_zone:
            self._island_attempt = enemy_key, (start, goal, strike_range, zones)
            if replan and self._legs:
                # A withheld pulse cannot show a wall stall, but a full
                # window without progress still retires the adopted route.
                return self._fallback(stalled_at=position, slot=True)
            escalation_allowed = self._escalation_allowed(enemy_key)
            # A dodge carried him out of reach of the crossing he had. With the
            # ordinary searches spent, look for it again now, not after 48
            # decisions without progress.
            replan = replan or (lost_crossing and self.island_search_capped(enemy_key))
            capped = self.island_search_capped(enemy_key) and not escalation_allowed
            pending = self._pending_plans.get(enemy_key)
            recovery = False
            if capped and not self._legs and not escalating and (
                    pending is None or pending.handover_slices is None):
                poses = self._bank_recovery_poses
                if not poses:
                    # Measure observed displacement from the first pose at
                    # which both budgets were spent.
                    poses.append(position)
                # Either a pose well clear of earlier ones, or a bounded wait
                # on a bank too short to leave them (083).
                self._bank_recovery_wait += 1
                recovery = (len(poses) <= MAX_BANK_RECOVERY_SEARCHES
                            and (self._bank_recovery_wait >= BANK_RECOVERY_WAIT_DECISIONS
                                 or all(math.dist(position, pose) >= ISLAND_RETRY_DISTANCE
                                        for pose in poses)))
            if not escalating and self.escalation_failed_at(position, enemy, frozenset(zones)):
                return self._fallback()
            if not escalating and (recovery or (replan and escalation_allowed)):
                self._pending_plans.pop(enemy_key, None)
                self._bank_attempts.pop(enemy_key, None)
                self._legs = ()
                self._last_move = self._paused_stride = None
                self._trail.clear()
                self._stalls = self._retry = 0
                if recovery:
                    self._bank_recovery_poses.append(position)
                    self._bank_recovery_wait = 0
                self._escalation = enemy_key, position, recovery
                escalating = True
                self.escalation_started = True
        if self._retry and not inside_zone:
            self._retry -= 1
            return None
        paused_stride, self._paused_stride = self._paused_stride, None
        stride = paused_stride or COMBAT_WALK_STEP
        if infer_stalls and self._last_move and paused_stride is None:
            previous, sector = self._last_move
            stalled = _progress(previous, position, sector) < STALL_UNITS
            self._stalls = self._stalls + 1 if stalled else 0
            if not stalled:
                stride = min(COMBAT_GUARD_STEP, math.dist(previous, position))
                self._record_travel(stride)
            if inside_zone and stalled:
                self._escape_failed.add(sector)
        if inside_zone and (self._escape_exhausted or len(self._escape_failed) >= STALLS_TO_PLAN):
            self._escape_exhausted = True
            return self._fallback()
        stalls = (STALLS_AFTER_HELD_WALKS if held_walk_room(obs)
                  else STALLS_TO_PLAN)
        if self._stalls >= stalls and not inside_zone and not self._island_pending:
            # Asphodel also has moving lava and held walks on maps without
            # baked lava polygons. Keep its stall and crossing rules intact.
            if ((visit[0] or "").startswith("B_") or grid.lava_ids or island
                    or not self._legs or self._last_move is None or self.held
                    or any(leg.takeoff is not None for leg in self._legs)
                    # In reach and in the game's own line of sight: the fight
                    # goes on from here, whatever the map says (live114 77828).
                    or (distance <= attack_range and enemy.get("los") is True)):
                return self._fallback(stalled_at=position if self._legs else None, slot=True)
            # A clear map segment can still stop against a wall in the game.
            # Try a different checked heading from this pose before giving
            # up the route and letting the direct pursuit undo the detour.
            # Not for ever: a sidestep forgets the heading it left, and two
            # spots could otherwise send him to and fro for good.
            if self._detour_pose is None or math.dist(start, self._detour_pose) > DETOUR_PROGRESS:
                self._detours, self._detour_pose = 0, start
            self._detours += 1
            if self._detours > MAX_DETOURS:
                return self._fallback(stalled_at=position)
            self._blocked_walks[self._last_move[1]] = start
            self._stalls = 0

        launch_radius = 2 * COMBAT_GUARD_STEP if island else planner.DASH_RADIUS
        if self._legs:
            previous = planner.transform(self._last_move[0], mirror) if self._last_move else start
            while self._legs:
                leg = self._legs[0]
                arrived = _segment_distance(leg.point, previous, start) <= planner.WAYPOINT_RADIUS
                # A short dash can clear the channel without reaching the
                # nominal landing. Continue from the observed far bank.
                crossed = (island and leg.takeoff is not None and not leg.static_gap
                           and any(grid.lava_intervals(leg.takeoff, start))
                           and grid.terrain_step_clear(start, leg.point)
                           and grid.lava_clearance(start, leg.point, planner.HERO_RADIUS)
                           >= planner.HERO_RADIUS
                           and grid.zones_clear(start, leg.point, zones, escape=True, tight=True))
                if not (arrived or crossed):
                    break
                if leg.takeoff is not None:
                    self._bank_attempts.pop(enemy_key, None)
                slots = self._slots.get(enemy_key, {})
                for slot in [slot for slot in slots if math.dist(slot, leg.point) <= SLOT_RADIUS]:
                    del slots[slot]
                self._legs = self._legs[1:]
            if not self._legs and escalating:
                # The endpoint was reached within the waypoint tolerance.
                # If the hero still cannot attack, try a different approach.
                return self._fallback()
            if self._legs:
                waypoint = self._legs[0].takeoff or self._legs[0].point
                # A fixed pulse can lose sight of a nearby waypoint at a
                # corner. Keep it while guarded steering tries to reconnect.
                corner = (planner.cell_at(*start) in grid.cells
                          and math.dist(start, waypoint) <= 3 * stride)
                queued_crossing = next((leg for leg in self._legs if leg.takeoff is not None), None)
                near_bank = (island and queued_crossing is not None and not queued_crossing.lava_walk
                             and math.dist(start, queued_crossing.takeoff) <= launch_radius)
                if not near_bank and (
                        (not corner and not grid.terrain_step_clear(start, waypoint))
                        or not grid.zones_clear(start, waypoint, zones, escape=True, tight=True)):
                    if island:
                        return self._fallback(slot=not corner and not grid.terrain_step_clear(start, waypoint))
                    self._legs = ()
        if not self._legs and not inside_zone:
            # Follow a moving island enemy's search across cell boundaries.
            # The returned route still has to reach the latest visible pose.
            plan_key = enemy_key if island else planner.cell_at(*goal)
            pending = self._pending_plans.get(plan_key)
            start_cell = planner.cell_at(*start)
            origin = pending.failure_key[0] if pending else start
            root_cell = planner.cell_at(*origin)
            # Keep the forward frontier while the hero can still rejoin
            # its origin. After losing sight of it, search from the target
            # so subsequent fallback steps can join from either side.
            def can_join(point):
                return (grid.terrain_step_clear(start, point)
                        and grid.zones_clear(start, point, zones, escape=True, tight=True))

            if pending is not None and pending.widened:
                # A room-wide search keeps its direction until it ends: a
                # forward one must not restart as a padded reverse search and
                # its holds (handoff 106), and a reverse one must resume rather
                # than restart forward (Grok review of 252dd00).
                reverse = pending.reverse
            else:
                reverse = bool(not grid.lava_ids and pending and (
                    pending.reverse or (start_cell != root_cell and not can_join(origin))))
            destination = pending.failure_key[1] if pending else goal
            slots = self._shut_slots.get(enemy_key, ()) if self._slots_asked else ()
            # A search under way keeps its circles: they depend on where he stood.
            circles = pending.circles if pending is not None and pending.slots == slots else (
                self._slot_circles(slots, start))
            plan_zones = tuple(sorted((*zones, *circles))) if circles else zones
            search_context = reach, planner.search_zones(root_cell, planner.cell_at(*destination), reach, plan_zones)
            restart = (pending is None or pending.slots != slots or pending.context != search_context or pending.reverse != reverse
                       or (pending.widened and any(not _zone_present(zone, pending.zones) for zone in plan_zones))
                       or (island and not escalating and math.dist(destination, goal) >= ISLAND_RETRY_DISTANCE)
                       or max(abs(a - b) for a, b in zip(start_cell, root_cell)) >= planner.SEARCH_PAD)
            if (island and not escalating and self._island_search_slices >= MAX_VISIT_ISLAND_SEARCH_SLICES
                    and (restart or pending.handover_slices is None)):
                return self._fallback(failed=False)
            if restart:
                circles = self._slot_circles(slots, start)
                plan_zones = tuple(sorted((*zones, *circles))) if circles else zones
                search_context = reach, planner.search_zones(start_cell, planner.cell_at(*goal), reach, plan_zones)
                # Exact-edge and raster-only searches have separate failure keys.
                failure_key = start, goal, search_context, bool(zones)
                failed = self._island_failures.get(enemy_key) if island else None
                capped = island and self.island_search_capped(enemy_key)
                if not escalating and (capped or failure_key in self._failed_plans or (
                        island and self.island_failed_at(start, goal, enemy_key, strike_range, zones))):
                    self._pending_plans.pop(plan_key, None)
                    self._island_pending = False
                    self._island_attempt = None
                    self.no_route = True
                    return None
                if failed is not None:
                    del self._island_failures[enemy_key]
                self._pending_plans.pop(plan_key, None)
                if len(self._pending_plans) == MAX_PENDING_SEARCHES:
                    del self._pending_plans[next(iter(self._pending_plans))]
                options = {"reverse": True} if reverse else {}
                if cast_ok is not None:
                    options["goal_ok"] = goal_ok
                budget = ISLAND_PLAN_EXPANSIONS if island else COMBAT_PLAN_EXPANSIONS
                if circles:
                    options["narrow"] = bool(zones)  # the circles alone must not ask for exact edges
                if escalating:
                    budget = ISLAND_ESCALATION_EXPANSIONS
                    options["split_crossing"] = True
                widened = []
                # Bosses roam the arena and come to the hero: a room-wide
                # detour after one is not worth it (handoff 106). In a lava
                # room only an escalation takes one: he has stalled, and it
                # has its own allowance. Sooner, it spent the ordinary slices
                # of enemies that were about to come within reach (180).
                options["widen"] = not enemy.get("boss") and (escalating or not grid.lava_ids)
                if options["widen"]:
                    options["on_widen"] = lambda: widened.append(True)
                search = grid.combat_search(start, goal, reach, plan_zones, budget, **options)
                pending = self._pending_plans[plan_key] = _PendingCombatSearch(
                    search_context, failure_key, search, reverse, widened=widened, zones=plan_zones, slots=slots, circles=circles)
                legs = next(search)
            else:
                if pending.handover_slices is not None:
                    pending.handover_slices -= 1
                legs = pending.search.send(start)
            spent = False  # ended by its allowance, which says nothing about the way
            failure_key = pending.failure_key
            origin, destination = failure_key[:2]
            if island and not escalating and pending.handover_slices is None:
                self._island_search_slices += 1
            if escalating:
                self._escalation_slices += 1
                bank_recovery = self._escalation[2]
                slice_limit = MAX_BANK_RECOVERY_SLICES if bank_recovery else MAX_ISLAND_ESCALATION_SLICES
                if not bank_recovery:
                    self._escalation_spent[enemy_key] = self._escalation_spent.get(enemy_key, 0) + 1
                if legs is planner.SEARCH_PENDING:
                    if not bank_recovery and not self._escalation_allowed(enemy_key):
                        # The target or visit budget ran out mid-search: that says nothing
                        # about the route. Hand the frontier to the ordinary
                        # sliced search and its own allowance (review of 96317ee).
                        # The frontier keeps the rest of this attempt's slices
                        # even if the ordinary allowance is spent (review of 1247ef8).
                        pending.handover_slices = MAX_ISLAND_ESCALATION_SLICES - self._escalation_slices
                        self._escalation = None
                        self._escalation_slices = 0
                        self.escalation_holding = False
                    elif self._escalation_slices < slice_limit:
                        # Keep the frontier and release movement until the next slice.
                        self._island_pending = self.escalation_holding = True
                        self._paused_stride = stride
                        return 0
                    else:
                        legs, spent = None, True
            if legs is planner.SEARCH_PENDING:
                if island:
                    holds = self._island_hold_counts.get(enemy_key, 0)
                    if pending.handover_slices is not None:
                        # The cutoff slice was already charged to escalation.
                        exhausted = pending.handover_slices == 0
                    else:
                        exhausted = holds >= MAX_ISLAND_SEARCH_SLICES
                        if not exhausted:
                            self._island_hold_counts[enemy_key] = holds + 1
                    if exhausted:
                        legs, spent = None, True  # defer this target just as for an exhausted search
                    else:
                        self._island_pending = True
                elif spear_gap and self._search_holds < MAX_SPEAR_GAP_SEARCH_HOLDS:
                    # Direct pursuit backs out of the gap while the search
                    # finds the way through. Give it a bounded wait instead.
                    self._search_holds += 1
                elif self._search_holds < MAX_SEARCH_HOLDS and not pending.widened:
                    # The room-wide search (handoff 106) is a long shot: keep
                    # moving as before it existed until it returns a route.
                    self._search_holds += 1
                else:
                    return None
                if legs is planner.SEARCH_PENDING:
                    if not island:
                        self._paused_stride = stride
                        return 0
                    # Steering below may close the distance while this search
                    # is pending. Never walk across a gap without a certified leg.
                    self._stalls = 0
            if legs is not planner.SEARCH_PENDING:
                del self._pending_plans[plan_key]
                self._island_pending = False
            if legs is None:
                if circles and not spent:
                    # No way round it: the next search may use the slot again.
                    self._open_slots(enemy_key)
                    return self._fallback(failed=False) if island else None
                if island:
                    return self._fallback()
                self.no_route = True
                # A reverse search tests the latest hero position. Its
                # exhaustion only describes the cached endpoints if the
                # hero is still at the origin used to define the bounds.
                if not reverse or start == origin:
                    if len(self._failed_plans) == MAX_FAILED_SEARCHES:
                        del self._failed_plans[next(iter(self._failed_plans))]
                    self._failed_plans[failure_key] = None
                return None
            if legs is not planner.SEARCH_PENDING:
                if not legs:
                    return self._fallback() if island else None
                if ((cast_ok is not None and not goal_ok(legs[-1].point))
                        or (goal != destination and (math.dist(legs[-1].point, goal) > strike_range
                                                    or not grid.attack_clear(legs[-1].point, goal)))):
                    # He moved while the search ran, which takes a second or
                    # more. The crossings to his island are still the way.
                    legs = self._crossings_to(grid, start, goal, legs) if island else None
                    if not legs:
                        return self._fallback(failed=False) if island else None
                    self._end_escalation()  # landing at its end is no failure
                if (reverse or start != origin) and not can_join(legs[0].takeoff or legs[0].point):
                    if reverse or not can_join(origin):
                        return self._fallback() if island else None
                    legs = [planner.Leg(origin), *legs]
                self._legs = legs
                self._note_slot(legs, enemy_key, start)
                self.route_adopted = island
                self._search_holds = 0
                self._island_failures.pop(enemy_key, None)
                self._stalls = 0
                if island:
                    self._last_move = None
                    self._trail.clear()

        directions = tuple(combat_direction(sector) for sector in range(AIM_SECTORS))
        if mirror is not None:
            directions = tuple((-dx, dy) for dx, dy in directions)

        # Island approaches keep 10 units of centre clearance over the guard segment.
        # Preserve outward escape when already inside a combat hazard.
        bank_view = LavaView(obs, grid, mirror) if island and not inside_zone else None

        def candidate_steps(point, guard=COMBAT_GUARD_STEP, travel=stride):
            """Each heading's nominal end with a check of its guard segment."""
            for sector, (dx, dy) in enumerate(directions):
                if inside_zone and sector in self._escape_failed:
                    continue
                end = point[0] + dx * guard, point[1] + dy * guard
                step = min(travel, guard)
                nominal = point[0] + dx * step, point[1] + dy * step

                def safe(point=point, nominal=nominal, end=end):
                    return (grid.terrain_step_clear(point, end, include_lava=bank_view is None)
                            and (bank_view is None or bank_view.walk_clear(*(
                                planner.transform(p, mirror) for p in (point, nominal, end))))
                            and grid.zones_clear(point, end, zones, escape=True, tight=True))
                yield nominal, sector, safe

        def safe_steps(point, guard=COMBAT_GUARD_STEP, travel=stride):
            return ((nominal, sector) for nominal, sector, safe in candidate_steps(point, guard, travel) if safe())

        walk_guard = bank_guard if bank_view is not None and bank_guard else COMBAT_GUARD_STEP
        steps = list(safe_steps(start, walk_guard))

        if inside_zone:
            if not steps:
                self._escape_exhausted = True
                return self._fallback()
            _, sector = max(steps, key=lambda step: min(
                planner.zone_gap(zone, step[0], step[0]) - zone[2] for zone in inside))
            return sector + 1

        if not self._legs and self._island_pending:
            nearest = min(((math.dist(end, destination), sector) for end, sector in steps), default=None)
            if nearest and nearest[0] < math.dist(start, destination) - STALL_UNITS:
                # On open ground a timed walk is as safe as on a route step.
                self.short_bank_pulse = bank_guard is not None and not (
                    bank_view is not None and bank_view.open_walk(position, nearest[1] + 1, routes))
                return nearest[1] + 1
            self._paused_stride = stride
            return 0

        # A full walk pulse can overshoot the bank. Try the first crossing
        # from the actual pose, even if nearby walk waypoints remain.
        for index, leg in enumerate(self._legs):
            takeoff = leg.takeoff
            if takeoff is None:
                continue
            if math.dist(start, takeoff) > launch_radius:
                break
            origin, landing = (planner.transform(point, mirror) for point in (takeoff, leg.point))
            move = min(range(1, AIM_SECTORS + 1),
                       key=lambda choice: math.dist(LavaView.end(origin, choice, planner.LAVA_DASH_DISTANCE),
                                                    landing))
            crossing_view = bank_view or LavaView(obs, grid, mirror)
            # The raster takeoff fixes a nominal heading. Search nearby
            # reachable launch poses for any heading that joins its far bank.
            headings = (move,)
            mapped_crossing = island and not leg.static_gap and not leg.lava_walk
            if mapped_crossing:
                headings += tuple(choice for choice in range(1, AIM_SECTORS + 1) if choice != move)

            def launch_from(point, hazards=dash_zones):
                world = planner.transform(point, mirror)
                mapped_world = planner.transform(world, mirror)
                for choice in headings:
                    near, far = crossing_view.landing_span(world, choice, planner.LAVA_DASH_DISTANCE)
                    mapped_near = planner.transform(near, mirror)
                    if (mapped_crossing and not any(grid.lava_intervals(mapped_world, mapped_near))
                            and not crossing_view.intervals(world, near, live_only=True)):
                        continue
                    actual = planner.transform(
                        crossing_view.end(world, choice, planner.LAVA_DASH_DISTANCE), mirror)
                    mapped_far = planner.transform(far, mirror)
                    if (grid.terrain_step_clear(actual, leg.point)
                            and crossing_view.dash_clear(world, choice, planner.LAVA_DASH_DISTANCE)
                            and grid.zones_clear(point, mapped_far, hazards, escape=True, tight=True)
                            and grid.zones_clear(actual, leg.point, hazards, escape=True, tight=True)):
                        return choice
                return None

            reachable_takeoff = island or (grid.terrain_step_clear(start, takeoff) and
                                           grid.zones_clear(start, takeoff, zones, escape=True, tight=True))
            launch = launch_from(start) if reachable_takeoff else None
            if launch is not None:
                self._legs = self._legs[index:]
                self._splash_waits = 0
                return launch, DASH
            if (island and dash_zones != zones and self._splash_waits < MAX_SPLASH_WAITS
                    and launch_from(start, zones) is not None):
                # Only a splash where he would land is in the way. It is soon
                # gone, so this is no failure of the takeoff and no stall.
                self._splash_waits += 1
                self._paused_stride = stride
                self.escalation_holding = True
                return 0
            if island and not leg.lava_walk:
                # Count observed bank decisions without a launch, even when
                # a detour from the pulse search looked viable at the time.
                attempts = self._bank_attempts.get(enemy_key, 0)
                if attempts >= MAX_BANK_APPROACH_DECISIONS:
                    return self._fallback()
                self._bank_attempts[enemy_key] = attempts + 1
                guard = bank_guard or COMBAT_GUARD_STEP
                # Away from the edge the timed island walk covers about three
                # taps' ground in half the time of one. The search weighs both
                # at every step, so the first step fits the rest of its plan.
                timed = bank_guard is not None and bank_view is not None
                tap = stride
                if timed:
                    tap = sorted(self._taps)[len(self._taps) // 2] if self._taps else BANK_PULSE_STEP
                plan_key = enemy_key, takeoff, guard, tap, timed
                plan = self._bank_plan
                self._bank_plan = None
                if plan is not None and plan[0] == plan_key and plan[2]:
                    # Reuse the next step if the observed pose matches and
                    # the current geometry still permits the walk and takeoff.
                    _, expected, remaining, launch_point = plan
                    move, walk, end = remaining[0]
                    checked = safe_steps(start, travel=COMBAT_WALK_STEP) if walk else safe_steps(start, guard, tap)
                    if (math.dist(start, expected) <= BANK_PLAN_SLACK and launch_from(launch_point)
                            and any(sector + 1 == move for _, sector in checked)):
                        self._bank_plan = plan_key, end, remaining[1:], launch_point
                        self.short_bank_pulse = bank_guard is not None and not walk
                        return move
                trail = []
                pulse = self._bank_pulse(
                    start, takeoff, min(tap, guard), launch_radius,
                    lambda point: candidate_steps(point, guard, tap), launch_from,
                    (lambda point: candidate_steps(point, travel=COMBAT_WALK_STEP)) if timed else None, trail)
                if pulse is not None:
                    move, walk = pulse
                    if timed:
                        self._bank_plan = plan_key, trail[0][2], trail[1:], trail[-1][2]
                    self.short_bank_pulse = bank_guard is not None and not walk
                    return move
            break
        leg = self._legs[0]
        waypoint = leg.takeoff or leg.point
        if self._blocked_walks and not any(leg.takeoff is not None for leg in self._legs):
            # Keep the failed heading out of the next pulse even if the
            # sidestep moved partway clear of the original pose.
            self._blocked_walks = {sector: pose for sector, pose in self._blocked_walks.items()
                                   if math.dist(start, pose) <= COMBAT_WALK_STEP}
            steps = [(end, sector) for end, sector in steps if sector not in self._blocked_walks]
        skip = 0
        narrow = planner.cell_at(*waypoint) in grid.cells or planner.cell_at(*start) in grid.cells
        for i, leg in enumerate(self._legs[1:], 1):
            if self._legs[i - 1].takeoff is not None or leg.takeoff is not None:
                break
            if narrow:
                clear = (grid.terrain_step_clear(start, leg.point)
                         and grid.zones_clear(start, leg.point, zones, tight=True))
            else:
                clear = grid.walk_clear(start, leg.point, zones, tight=True)
            if not clear:
                break
            waypoint = leg.point
            skip = i
        # A pot, trap or splash this near may be what refuses the steps, and may go.
        hazard = any(planner.zone_gap(zone, start, start) <= zone[2] + COMBAT_GUARD_STEP for zone in zones)
        ranked = sorted((_segment_distance(waypoint, start, end), math.dist(end, waypoint), sector)
                        for end, sector in steps)
        if not ranked:
            return self._fallback(slot=not hazard)
        gap, _, sector = ranked[0]
        reverse = (self._last_move[1] + AIM_SECTORS // 2) % AIM_SECTORS if self._last_move else None
        nominal = next(end for end, candidate in steps if candidate == sector)
        trail = tuple(planner.transform(point, mirror) for point in self._trail)

        def revisits(point):
            return any(math.dist(point, seen) < STALL_UNITS for seen in trail)

        dead_end = narrow and not any(_sector_gap(sector, following) != AIM_SECTORS // 2
                                      for _, following in safe_steps(nominal, walk_guard))
        waypoint_blocked = not grid.terrain_step_clear(start, waypoint)
        if (waypoint_blocked or dead_end or revisits(nominal) or sector == reverse
                or gap >= math.dist(start, waypoint) - 1e-6):
            # A safe pulse towards a corner can finish at a point from which
            # the next pulse has to go sideways first. Check its continuation
            # before issuing a reversal that would undo the previous pulse.
            continuation = min(
                ((revisits(end), revisits(end2), math.dist(end2, waypoint), math.dist(end, waypoint), candidate)
                 for end, candidate in steps if candidate != reverse
                 for end2, following in safe_steps(end, walk_guard)
                 if _sector_gap(candidate, following) != AIM_SECTORS // 2),
                default=None,
            )
            if continuation is not None:
                *_, sector = continuation
            elif dead_end or gap >= math.dist(start, waypoint) - 1e-6:
                # If the corner only allows a reversal, back out once. The
                # trail makes the next turn prefer an unvisited position.
                visits = sum(math.dist(nominal, seen) < STALL_UNITS for seen in trail)
                if not narrow or sector != reverse or len(steps) != 1 or visits >= 2:
                    return self._fallback(slot=not hazard)
        self._legs = self._legs[skip:]
        # A pulse moves about 18 units in 0.35 s, an ordinary step 53 in 0.1 s.
        # Only the last stretch before an edge, turn or hazard needs the pulse.
        self.short_bank_pulse = bank_view is not None and bank_guard is not None and not (
            not waypoint_blocked and math.dist(start, waypoint) > COMBAT_WALK_STEP
            and bank_view.open_walk(position, sector + 1, routes))
        return sector + 1

    @staticmethod
    def _bank_pulse(start, takeoff, stride, launch_radius, safe_steps, can_launch, walk_steps=None, trail=None):
        """First step of the quickest guarded way to a usable takeoff pose.

        Returns (movement, whether it is a timed walk), or None. Without
        walk_steps every step costs the same. A trail list receives the
        planned steps as (movement, timed walk, nominal end). Step sources
        yield (end, sector), or (end, sector, check) to check it lazily.
        """
        # Bound the detour in world units so slowed steps get more turns.
        max_depth = math.ceil(2 * launch_radius / stride)
        order = itertools.count()
        queue = []
        seen = {(round(start[0] / 10), round(start[1] / 10))}
        kinds = ((walk_steps, BANK_WALK_COST),) if walk_steps else ()
        kinds = (*kinds, (safe_steps, BANK_PULSE_COST))

        def add(point, path, cost, depth):
            for steps, step_cost in kinds:
                for candidate in steps(point):
                    end, sector = candidate[:2]
                    key = round(end[0] / 10), round(end[1] / 10)
                    if key in seen or math.dist(end, takeoff) > launch_radius:
                        continue
                    safe = candidate[2] if len(candidate) == 3 else None
                    heapq.heappush(queue, (cost + step_cost, next(order), end, key, safe,
                                           (*path, (sector + 1, steps is walk_steps, end)), depth + 1))

        add(start, (), 0, 0)
        # The launch disk and bucket size already bound the frontier. A step
        # is checked only once it is taken, which is about a tenth of them.
        while queue:
            cost, _, point, key, safe, path, depth = heapq.heappop(queue)
            if key in seen or (safe is not None and not safe()):
                continue
            seen.add(key)
            if can_launch(point):
                if trail is not None:
                    trail[:] = path
                return path[0][:2]
            if depth < max_depth:
                add(point, path, cost, depth)
        return None

    def record_move(self, position, movement):
        if self._paused_stride is not None:
            return
        self._last_move = (position, movement - 1) if movement else None
        self._last_short = self.short_bank_pulse
        if movement:
            self._trail.append(position)

    def note_applied_movement(self, movement):
        """Only use an applied pulse to judge the heading chosen for the route."""
        if self._last_move is not None and movement != self._last_move[1] + 1:
            self._last_move = None
            self._trail.pop()

    def route_progress(self, position, enemy=None):
        """Distance gained along the route that issued the previous pulse."""
        if (not self._legs or self._last_move is None or self._route_key is None
                or (enemy is not None and self._route_key[1] != (enemy.get("id"), enemy.get("name")))):
            return None
        _, _, mirror = self._route_key[0]
        first = self._legs[0]
        waypoint = first.takeoff or first.point
        before = planner.transform(self._last_move[0], mirror)
        after = planner.transform(position, mirror)
        # The remaining legs are identical at both poses, so their lengths
        # cancel. Use the current waypoint even on a detour away from the enemy.
        return math.dist(before, waypoint) - math.dist(after, waypoint)

    def _record_travel(self, travel):
        """Keep the latest taps' travel. Only an unbroken run of the newest
        taps counts: walks after old taps must not open the narrow check
        (Grok, 136), as a speed boon in between would not show."""
        if self._last_short:
            self._taps.append(travel)
            self._room_taps.append(travel)
        else:
            self._taps.clear()

    def lining_up_short(self, enemy):
        """Several tries at this takeoff have failed, with taps short enough for the narrow check."""
        attempts = self._bank_attempts.get((enemy.get("id"), enemy.get("name")), 0)
        if self._fine_takeoff():
            # The strip is out of reach of the wide check, so no run of misses
            # is needed first. The proof of short taps may have walks in
            # between: on this bank he alternates (Codex review of 7bf3214c).
            return (attempts > 0 and len(self._room_taps) == self._room_taps.maxlen
                    and max(self._room_taps) <= NARROW_BANK_TAP)
        return (attempts >= NARROW_BANK_ATTEMPTS
                and self._last_short  # the latest move was a tap too: the policy asks before move() records it
                and len(self._taps) == self._taps.maxlen and max(self._taps) <= NARROW_BANK_TAP)

    def _fine_takeoff(self):
        """Whether the next takeoff lies between the planner's cell centres (handoff 206)."""
        takeoff = next((leg.takeoff for leg in self._legs if leg.takeoff is not None), None)
        return takeoff is not None and planner.centre(planner.cell_at(*takeoff)) != tuple(takeoff)

    def following(self, enemy):
        # Keep an island search selected while it is pending so nearby
        # enemies swapping priority cannot restart the search every decision.
        # The same holds for what a dodge has interrupted.
        key = enemy.get("id"), enemy.get("name")
        if self._paused is not None and self._paused[0][1] == key:
            return True
        if self._route_key is None and self._escalation is not None and self._escalation[0] == key:
            return True
        return bool(self._route_key and (self._legs or self._island_pending)
                    and self._route_key[1] == key)

    @property
    def interrupted(self) -> bool:
        """Whether a dodge has interrupted a crossing or a wider search, and neither goes on yet."""
        return self._paused is not None or (self._route_key is None and self._escalation is not None)

    @staticmethod
    def _crossings_to(grid, start, goal, legs):
        """The part of a route that still leads to an enemy who has moved to `goal`, or None.

        It ends with the first crossing that lands on his ground. The place to
        attack from is planned after it.
        """
        if not any(grid.lava_intervals(start, goal)):
            return None
        ground, kept = grid.dry_ground(goal), []
        for leg in legs:
            if leg.takeoff is None:
                kept.append(leg)
            elif any(grid.lava_intervals(leg.takeoff, start)) and not any(grid.lava_intervals(start, leg.point)):
                kept = [planner.Leg(leg.point)]  # over this one already: go on from where it lands
            elif leg.static_gap or leg.lava_walk:
                return None
            else:
                kept.append(leg)
                if (not any(grid.lava_intervals(leg.point, goal))
                        or ground and grid.dry_ground(leg.point) == ground):
                    return kept
        return None

    def _fallback(self, *, failed=True, stalled_at=None, slot=False):
        """Give up the route. `slot`: for want of a step towards its next point, not for a hazard or a crossing."""
        if (slot and self._slots_asked and self._route_key is not None and len(self._legs) > 1
                and self._legs[0].takeoff is None and self._shut_slot(self._legs[0].point, self._route_key[1])):
            # He can't get on from here to the next point of a walk. That says
            # nothing yet about the enemy: first look for a way round the point.
            failed, stalled_at = False, None
        if self._island_attempt is not None:
            enemy_key, failure = self._island_attempt
            if stalled_at is not None:
                self._remember_approach_failure(enemy_key, stalled_at, failure[3])
            self._end_escalation(failed_in=failure[3] if failed else None)
            if failed:
                self._island_failures[enemy_key] = failure
            self._pending_plans.pop(enemy_key, None)
            self._island_pending = False
            self._bank_attempts.pop(enemy_key, None)
            self.no_route = True
        self._legs = ()
        self._last_move = None
        self._stalls = 0
        self._trail.clear()
        self._forget_detours()
        self._retry = 0 if self._island_attempt is not None else SUPPRESS_DECISIONS
        return None


class Navigator:
    def __init__(self, graphs: dict | None = None, trails: dict | None = None) -> None:
        # Shared with walkgraph's cache on purpose: floor learnt this session
        # is kept until the graph file changes.
        self._graphs = graphs if graphs is not None else walkgraph.load()
        self._trails = trails if trails is not None else (walkgraph.load_trails() if graphs is None else {})
        self.reset()

    def reset(self) -> None:
        self._room: str | None = None
        self._last_position: tuple[float, float] | None = None
        self._last_frame: int | None = None
        self._last_hp: float | None = None
        self._lock_until = -1      # frame before which motion says nothing about walls
        self._last_move = 0        # 1-based movement applied last decision (0 = none or dash)
        self._last_intent = 0      # 1-based movement the policy asked for last decision
        self._route: list[tuple[float, float]] = []
        self._route_intent: int | None = None  # 0-based sector the route serves
        self._suppress = 0
        self._stalls = 0
        self._failed_anchors: set = set()
        self._exit_state: dict = {}  # a certified way off a trap zone, kept while it holds
        self._lava_alignment = CombatApproach()
        self._next_gap_dash = -1
        self._route_from_trail = False
        self._route_anchor: tuple[float, float] = (0.0, 0.0)
        self._last_waypoint: tuple[float, float] | None = None  # last waypoint reached or passed
        self.rerouted = False      # whether the last adjust changed the movement

    def reset_route(self) -> None:
        """Drop the detour only.

        The certified trap exit, the lava alignment and the gap-dash
        recharge stay. A full reset would forget those on a still stand.
        """
        self._route = []
        self._route_intent = None
        self._suppress = 0
        self._stalls = 0
        self._failed_anchors = set()
        self._route_from_trail = False
        self._route_anchor = (0.0, 0.0)
        self._last_waypoint = None
        self.rerouted = False

    def adjust(self, action, obs: dict, *, frame: int | None = None, paused: bool = False,
               approach_pulse: bool = False, bank_guard: float | None = None,
               guarded_spawn_wait: bool = False, spawn_wait_ranged_clear=None, known_enemies=None,
               wading: int = 0) -> np.ndarray:
        """Return the action to apply: `action` with its movement possibly re-routed.

        `frame` is the bridge frame of `obs`; `paused` is set while the policy
        is dodging or escaping a hazard, which must not be re-routed.
        A ranged-guarded spawn wait may change to another checked heading.
        `known_enemies` are the rows the policy decided on, if it can tell:
        `obs` also has those of enemies he has not seen (handoff 234).
        """
        action = np.asarray(action, dtype=np.int64)
        self.rerouted = False
        hero = obs.get("hero") or {}
        room = (obs.get("room") or {}).get("name")
        x, y = hero.get("x"), hero.get("y")
        if room is None or x is None or y is None:
            self._room, self._last_position, self._route = None, None, []
            return action
        if frame is None:
            frame = 0 if self._last_frame is None else self._last_frame + DEFAULT_FRAME_STEP
        position = (float(x), float(y))
        lava = None
        if room.startswith("B_") or any(planner.visible_lava(obs)):
            _, grid, (aligned, mirror) = self._lava_alignment.terrain_view(obs)
            lava = LavaView(obs, grid if aligned else None, mirror)
        hp = visible_hud(obs).get("hp")
        hurt = hp is not None and self._last_hp is not None and hp < self._last_hp
        edges = self._graphs.setdefault(room, {})
        if room != self._room:
            self._room, self._last_position, self._route, self._suppress = room, None, [], 0
            self._failed_anchors = set()
            self._last_move, self._last_intent, self._lock_until = 0, 0, -1
            self._exit_state.clear()
        # Motion right after a swing, dash or hit (knockback) is not walking:
        # it neither shows a wall nor proves floor.
        if hurt:
            self._lock_until = max(self._lock_until, frame + HURT_LOCK_FRAMES)
        clean = not hurt and frame >= self._lock_until
        if clean and self._last_position is not None and self._last_move:
            walkgraph.add_path(edges, [self._last_position, position])
        # Progress is measured along the direction walked: sliding along a
        # wall moves the hero but gets him nowhere (live 2026-11-27, A_Combat15:
        # 2170 of 2615 decisions walked east, the hero never passed x = 4830).
        stalled = (clean and self._last_move != 0 and self._last_position is not None
                   and _progress(self._last_position, position, self._last_move - 1) < STALL_UNITS)
        self._stalls = self._stalls + 1 if stalled else 0
        blocked = walkgraph.hazard_cells(obs)
        self._suppress = max(0, self._suppress - 1)

        intent, button = int(action[0]), int(action[1])
        applied = intent
        spawn_circles = ()
        if (button == IDLE and not approach_pulse and bank_guard is None
                and (obs.get("room") or {}).get("combat") and obs.get("spawns")
                and (guarded_spawn_wait or (not paused and not any(
                    hazard_class(enemy) is None for enemy in (
                        obs.get("enemies") or () if known_enemies is None else known_enemies))))):
            spawn_circles = nearest_units(hero, obs["spawns"])
        walk_reach = bank_guard or COMBAT_GUARD_STEP
        if bank_guard is not None and intent:
            # Recheck the exact, timed pulse against the input-time scene.
            end = LavaView.end(position, intent, walk_reach)
            pulse_end = LavaView.end(position, intent, min(COMBAT_WALK_STEP, walk_reach))
            zones, _ = planner.combat_zones(obs)
            if (lava is None or lava.grid is None or not lava.walk_clear(position, pulse_end, end)
                    or not lava.terrain_clear(position, end)
                    or not planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)):
                applied = 0
            approach_pulse = True
        elif (approach_pulse and paused and intent and button == IDLE and lava is not None
              and lava.grid is not None and lava.grid.lava_ids and not lava.intervals(position, position)
              and not lava.open_walk(position, intent, planner.combat_zones(obs)[0])):
            # An island step planned as an ordinary walk: the scene or the
            # pose moved since. Stop for this decision; the next one replans.
            applied = 0
        if paused or guarded_spawn_wait or bank_guard is not None or intent == 0 or button == DASH:
            self._route = []
        else:
            sector = intent - 1
            if self._route and self._route_intent is not None and _sector_gap(sector, self._route_intent) <= 1:
                if self._stalls >= STALLS_TO_PLAN:
                    # The detour itself is blocked. The link it was following
                    # may cross a wall the grid could not see (a cell can
                    # straddle a thin wall): count it, and do not re-plan at once.
                    source = self._last_waypoint or position
                    if self._route_from_trail:
                        # A trail stretch that stalls is not tried from here again.
                        self._failed_anchors.add(walkgraph.cell(*self._route_anchor))
                    elif walkgraph.cell(*position) == walkgraph.cell(*source):  # stalled on that very link
                        walkgraph.block(edges, source, self._route[0])
                    self._route, self._suppress = [], SUPPRESS_DECISIONS
                else:  # moving, or one rooted decision: keep following the route
                    self._advance(position, self._last_position)
                    if self._route and walkgraph.cell(*self._route[0]) in blocked:
                        self._route = []  # a hazard is armed on the route now
                    if self._route:
                        applied = _sector_towards(position, self._route[0]) + 1
            else:
                self._route = []
            # Re-plan only when the policy still wants the way that just stalled.
            if (not self._route and self._stalls >= STALLS_TO_PLAN and not self._suppress and self._last_intent
                    and _sector_gap(sector, self._last_intent - 1) <= 1):
                route = self._plan(edges, position, sector, blocked, self._trails.get(self._room) or [])
                if not route:
                    self._suppress = SUPPRESS_DECISIONS  # no route: do not search again every decision
                    dash = (None if lava is not None or spawn_circles
                            else self._gap_dash(edges, position, sector, blocked, frame))
                    if dash is not None:
                        self.rerouted = True
                        self._exit_state.clear()
                        self._last_position, self._last_frame, self._last_hp = position, frame, hp
                        self._last_intent, self._last_move = intent, 0
                        self._lock_until = frame + LOCK_FRAMES
                        out = action.copy()
                        out[0], out[1] = dash + 1, DASH
                        return out
                if route:
                    self._route_anchor = route[0]
                    self._route, self._route_intent, self._last_waypoint = route, sector, position
                    self._stalls = 0  # the detour's own stalls count from here
                    applied = _sector_towards(position, route[0]) + 1
        wet_walk = lava is not None and button != DASH and lava.intervals(position, position)
        if wet_walk and bank_guard is None and (applied or paused):
            choices = lava.escapes(position, COMBAT_GUARD_STEP, zones=lava_escape_zones(obs))
            if choices and applied not in {move for _, move in choices}:
                applied = choices[0][1]
            elif not choices and applied:
                # Use the requested backtrack when the geometry has no exit,
                # subject to the existing trap and fuse checks below.
                wet_walk = False
        if button != DASH and not wet_walk:
            last_step = None if self._last_position is None else math.dist(position, self._last_position)

            def terrain_ok(move):
                _, grid, (aligned, mirror) = self._lava_alignment.terrain_view(obs)
                end = LavaView.end(position, move, walk_reach)
                if lava is not None and lava.intervals(position, end):
                    return False
                return not aligned or grid.terrain_step_clear(
                    planner.transform(position, mirror), planner.transform(end, mirror))

            if applied and not any(terrain_ok(move) for move in range(1, AIM_SECTORS + 1)):
                # In a slot where the map refuses every step (handoff 214) the
                # policy's own way out still counts: it has checked the pits.
                mapped_ok, own = terrain_ok, applied

                def terrain_ok(move):
                    return move == own and not (lava is not None and lava.intervals(
                        position, LavaView.end(position, move, walk_reach))) or mapped_ok(move)

            guarded = _keep_off_traps(applied, position, walkgraph.trap_zones(obs), self._exit_state,
                                      last_step, step=walk_reach, preserve_safe=approach_pulse,
                                      terrain_ok=terrain_ok, direction=combat_direction)
            # A new trap in the input-time observation may veto a route
            # pulse. A replacement direction has no terrain certificate.
            applied = 0 if approach_pulse and guarded != applied else guarded
            if applied:
                # Every walk keeps out of visible lit fuse blasts at input
                # time, not only reflex walks (fresh Codex review of 71166be:
                # an Unstick substitute and an ordinary approach walked into a
                # lit blast). The walk stops for this decision rather than
                # detouring: a replacement heading would bypass the trap, lava
                # and pit checks (review of a0e4f13). The policy re-decides on
                # the next decision and a blast lasts moments.
                fuse_zones = list(planner.fuse_zones(obs))

                def fuse_clear(move):
                    dx, dy = combat_direction(move - 1)
                    end = position[0] + dx * walk_reach, position[1] + dy * walk_reach
                    return planner.RoomGrid.zones_clear(position, end, fuse_zones, escape=True, tight=True)

                if fuse_zones and not fuse_clear(applied):
                    plates = [(tx, ty, radius - GUARD_MARGIN) for tx, ty, radius in walkgraph.trap_zones(obs)]
                    if any(math.dist(position, (tx, ty)) <= radius for tx, ty, radius in plates):
                        # Standing on an armed plate: never freeze there
                        # (Claude review of a0e4f13). Step off by the shared
                        # rule among the fuse-clear headings; if none clears
                        # the blast, keep the way off the plate.
                        # The policy's own request first when it clears the
                        # blast: it carries the policy's terrain, pit and lava
                        # checks, which a saved trap exit does not (fresh Codex
                        # review of 8687336: the saved exit east was vetoed and
                        # step_off then chose north into a mapped pit).
                        # A replacement must also clear mapped walls, pits and
                        # lava (Claude review of ccceec2: step_off chose a
                        # heading into a mapped pit). An approach pulse never
                        # gets a replacement heading: it has no terrain
                        # certificate (the rule above). With no qualifying
                        # heading the trap-guarded way off stands.
                        base = intent if intent and fuse_clear(intent) else applied
                        order = [] if approach_pulse else [
                            (base - 1 + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)
                            if fuse_clear((base - 1 + turn) % AIM_SECTORS + 1)
                            and terrain_ok((base - 1 + turn) % AIM_SECTORS + 1)]
                        if order:
                            self._exit_state.clear()  # the vetoed saved exit no longer applies
                            applied = walkgraph.step_off(position, plates, order, walk_reach,
                                                         self._exit_state, last_step, direction=combat_direction) + 1
                    else:
                        applied = 0
        else:
            self._exit_state.clear()  # a dash moves him far: a kept way out no longer applies (review 028)
        if lava is not None and applied:
            reach = (planner.LAVA_DASH_DISTANCE * planner.LAVA_DASH_FRACTIONS[-1]
                     if button == DASH else walk_reach)
            end = lava.end(position, applied, reach)
            if button == DASH and (lava.intervals(position, end) or not lava.landing_clear(
                    *lava.landing_span(position, applied, planner.LAVA_DASH_DISTANCE))):
                mapped = lava.grid is not None and bool(lava.grid.lava_ids)
                dry_start = not lava.intervals(position, position)
                if ((mapped or dry_start)
                        and not (applied == wading and lava.wade_clear(
                            position, applied, planner.LAVA_DASH_DISTANCE, lava_escape_zones(obs)))
                        and not (lava.dash_clear(position, applied, planner.LAVA_DASH_DISTANCE)
                                 and planner.RoomGrid.zones_clear(position, end, lava_escape_zones(obs),
                                                                 escape=True, tight=True))):
                    escape = (lava.escape(position, walk_reach, zones=lava_escape_zones(obs))
                              if not dry_start else None)
                    applied, button = escape[1] if escape else 0, IDLE
                    self._route = []
            elif not wet_walk and not lava.intervals(position, position) and lava.intervals(position, end):
                applied = 0
                self._route = []
        def ranged_clear(move):
            if spawn_wait_ranged_clear is None:
                return move == intent  # only the original heading was checked
            return spawn_wait_ranged_clear(position, move)

        if spawn_circles or (guarded_spawn_wait and applied and not ranged_clear(applied)):
            # Navigation, live traps and lava can all replace the policy's
            # heading. Recheck the combined hazards at the input-time pose.
            if lava is None:
                _, grid, (aligned, mirror) = self._lava_alignment.terrain_view(obs)
                lava = LavaView(obs, grid if aligned else None, mirror)
            choices = spawn_wait_walks(obs, position, spawn_circles, intent, lava,
                                       walk_clear=ranged_clear if guarded_spawn_wait else None)
            if guarded_spawn_wait:
                # Clearance ordering breaks ties between equally close turns.
                applied = (min(choices, key=lambda move: _sector_gap(move, intent), default=0)
                           if intent else next(iter(choices), 0))
                self._exit_state.clear()
            elif applied not in choices:
                applied = intent if intent in choices else next(iter(choices), 0)
                self._route = []
                self._exit_state.clear()
        self.rerouted = applied != intent
        if button != IDLE:
            self._lock_until = frame + LOCK_FRAMES
        if button == DASH:
            self._next_gap_dash = max(self._next_gap_dash, frame + GAP_DASH_FRAMES)  # shared charge
        self._last_position, self._last_frame, self._last_hp = position, frame, hp
        self._last_intent = intent
        self._last_move = 0 if button == DASH else applied
        out = action.copy()
        out[0], out[1] = applied, button
        return out

    def clear_ahead(self, obs: dict, move: int, *, magma=(), least: float, most: float) -> float:
        """`LavaView.clear_ahead` from the hero, clear of drawn traps and fuses
        and of the `magma` pools that have landed."""
        position = unit_position(obs.get("hero") or {})
        if position is None:
            return 0.0
        _, grid, (aligned, mirror) = self._lava_alignment.terrain_view(obs)
        if not aligned:
            return 0.0
        return LavaView(obs, grid, mirror, magma=magma).clear_ahead(
            position, move, planner.combat_zones(obs)[0], least=least, most=most)

    def _gap_dash(self, edges: dict, position: tuple[float, float], sector: int, blocked, frame: int) -> int | None:
        """A sector within one of `sector` whose dash lands on known floor
        clear of hazards, or None. Rate-limited to the dash recharge."""
        if frame < self._next_gap_dash:
            return None
        for candidate in (sector, (sector - 1) % AIM_SECTORS, (sector + 1) % AIM_SECTORS):
            dx, dy = _direction(candidate)
            near, far = GAP_DASH_LANDING[0], GAP_DASH_LANDING[-1]
            landing = walkgraph.cells_on_segment((position[0] + dx * near, position[1] + dy * near),
                                                 (position[0] + dx * far, position[1] + dy * far))
            if all(c in edges and c not in blocked for c in landing):
                self._next_gap_dash = frame + GAP_DASH_FRAMES
                return candidate
        return None

    def _advance(self, position: tuple[float, float], previous: tuple[float, float] | None = None) -> None:
        """Drop waypoints reached, or passed along the route (the hero is
        beyond the waypoint in the direction of the next one). A waypoint the
        last movement swept past within reach counts as reached (review: a
        long step could hop over a turn and bounce back)."""
        while self._route:
            point = self._route[0]
            swept = previous is not None and _segment_distance(point, previous, position) < WAYPOINT_REACHED
            if math.dist(position, point) < WAYPOINT_REACHED or swept:
                self._last_waypoint = self._route.pop(0)
                continue
            if len(self._route) > 1 and not self._is_turn(0):
                # A straight-leg point may be stepped past (a decision covers
                # ~50 units): the hero is beyond it along the next segment
                # and close to that segment. Turns must be reached.
                nxt = self._route[1]
                sx, sy = nxt[0] - point[0], nxt[1] - point[1]
                length = math.hypot(sx, sy) or 1.0
                along = ((position[0] - point[0]) * sx + (position[1] - point[1]) * sy) / length
                off = abs((position[0] - point[0]) * sy - (position[1] - point[1]) * sx) / length
                if along > 0 and off < PASS_DISTANCE:
                    self._last_waypoint = self._route.pop(0)
                    continue
            break

    def _is_turn(self, index: int) -> bool:
        """A waypoint where the route bends by more than 30 degrees must be
        reached, or the hero cuts the corner through the wall (review)."""
        before = self._last_waypoint if index == 0 else self._route[index - 1]
        if before is None or index + 1 >= len(self._route):
            return False
        point, nxt = self._route[index], self._route[index + 1]
        a = math.atan2(point[1] - before[1], point[0] - before[0])
        b = math.atan2(nxt[1] - point[1], nxt[0] - point[0])
        return abs(math.remainder(b - a, math.tau)) > math.radians(30)

    def _plan(self, edges: dict, position: tuple[float, float], sector: int,
              blocked=frozenset(), trails: list | None = None) -> list[tuple[float, float]]:
        dx, dy = _direction(sector)
        # A walked trail first: it cannot cross a ledge the cell graph links
        # across. Far goals too: the point ahead can lie in a pit.
        for distance in TRAIL_GOAL_DISTANCES if trails else ():
            goal = (position[0] + dx * distance, position[1] + dy * distance)
            # The trail must get the hero most of the way, not end beside him
            # at the edge of the goal radius; both limits apply in the scan.
            route = walkgraph.trail_route(
                trails, position, goal, goal_radius=TRAIL_GOAL_RADIUS, blocked=blocked, direction=(dx, dy),
                min_progress=0.6 * distance, max_length=MAX_ROUTE_FACTOR * distance,
                avoid_anchors=self._failed_anchors)
            if route:
                self._route_from_trail = True
                return route
        self._route_from_trail = False
        for distance in GOAL_DISTANCES:
            goal = (position[0] + dx * distance, position[1] + dy * distance)
            path = walkgraph.plan(edges, *position, *goal, goal_radius=GOAL_RADIUS, spacing=WAYPOINT_SPACING,
                                  blocked=blocked)
            if len(path) < 2:
                continue
            length = sum(math.dist(a, b) for a, b in zip([position, *path], path))
            if length > MAX_ROUTE_FACTOR * distance:
                continue
            waypoints = [p for p in path if math.dist(p, position) >= WAYPOINT_REACHED]
            if waypoints:
                return waypoints
        return []
