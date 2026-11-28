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

import math

import numpy as np

from agent.macro import walkgraph

from .actions import AIM_SECTORS, DASH, IDLE, SECTOR_ANGLE, aim_sector
from .observations import visible_hud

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
STALLS_TO_PLAN = 2         # consecutive clean stalls before a detour (a rooted frame is not a wall)
PASS_DISTANCE = 60.0       # a waypoint counts as passed only with the hero near its segment


def _sector_gap(a: int, b: int) -> int:
    gap = abs(a - b) % AIM_SECTORS
    return min(gap, AIM_SECTORS - gap)


def _direction(sector: int) -> tuple[float, float]:
    """World direction (y down) of a 0-based sector."""
    return math.cos(sector * SECTOR_ANGLE), -math.sin(sector * SECTOR_ANGLE)


SAFE_STEP = 70.0  # a decision's walk, with boons, plus a margin
SHORT_STEP = 35.0  # the shortest a decision walks: leaving a zone is judged by it (review 028)
EXIT_RUN_LIMIT = 300.0  # a kept way out is certified up to this far
EXIT_MARGIN = 1.0  # a kept way out must end short of the next trigger, never on its edge
WALK_STEP = 55.0   # a decision's walk (two frames at ~27 units each, plus a margin): the fallback's first test
GUARD_MARGIN = walkgraph.TRAP_MARGIN  # trap zones carry this margin over the true trigger


def _keep_off_traps(move: int, position: tuple[float, float], zones: list, exit_state: dict | None = None,
                    last_step: float | None = None) -> int:
    """Last check before input: a walk never ends a step inside an armed
    plate's trigger or an axe's sweep (review: the navigator and unstick act
    after the policy's own filter). Turns by 45 or 90 degrees, else stands."""
    if not move or not zones:
        return move

    # The true trigger (plate 100, axe 150), not the policy's planning margin:
    # a lane 103 from two plates is passable (review).
    zones = [(tx, ty, radius - GUARD_MARGIN) for tx, ty, radius in zones]

    def inside(sector: int) -> bool:
        # The whole step, not samples along it (review: a trigger edge
        # between two samples was missed).
        dx, dy = _direction(sector)
        end = (position[0] + dx * SAFE_STEP, position[1] + dy * SAFE_STEP)
        return any(_segment_distance((tx, ty), position, end) <= radius for tx, ty, radius in zones)

    holding = [z for z in zones if math.hypot(position[0] - z[0], position[1] - z[1]) <= z[2]]
    if exit_state is not None and not holding:
        exit_state.clear()
    if holding and exit_state:
        # Still inside, still within the distance the chosen way out was
        # certified for: keep it (review 028: a short step stopped halfway,
        # and a fresh check from there reversed).
        # The next step too must stay within the run (estimated from the last
        # step seen).
        step = max(last_step if last_step is not None else WALK_STEP, SHORT_STEP)
        if math.dist(position, exit_state["origin"]) + step < exit_state["run"] - EXIT_MARGIN:
            return exit_state["sector"] + 1
        exit_state.clear()
    if holding:
        # Already inside (a knock onto a plate): a step must take him out of
        # the zones he is in after even a short walk, and keep the whole step
        # out of the others (review 028); else the step with the most clearance
        # from every zone, ties going to the requested heading.
        held = {(z[0], z[1]) for z in holding}

        def point(sector: int, length: float) -> tuple[float, float]:
            dx, dy = _direction(sector)
            return position[0] + dx * length, position[1] + dy * length

        def legal(sector: int) -> bool:
            far, near = point(sector, SAFE_STEP), point(sector, SHORT_STEP)
            return all((math.hypot(near[0] - zx, near[1] - zy) > radius) if (zx, zy) in held
                       else _segment_distance((zx, zy), position, far) > radius
                       for zx, zy, radius in zones)

        def clearance(sector: int) -> float:
            x, y = point(sector, SAFE_STEP)
            # Rounded: floating-point noise must not break a tie (review 028).
            return round(min(math.hypot(x - zx, y - zy) - radius for zx, zy, radius in zones), 3)

        def entry(sector: int) -> float:
            # How far the whole step reaches into zones he is not in
            # (negative: it enters one).
            far = point(sector, SAFE_STEP)
            return round(min((_segment_distance((zx, zy), position, far) - radius
                              for zx, zy, radius in zones if (zx, zy) not in held), default=math.inf), 3)

        order = [(move - 1 + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)]
        for sector in order:
            if legal(sector):
                return sector + 1
        # First, steps that enter no new zone; the most clearance among those;
        # else the shallowest entry (review 028).
        def walk_clear(sector: int) -> bool:
            # A real walk (50) leaves the zones he is in and stays out of the
            # others (review 028: a three-plate pocket).
            far = point(sector, WALK_STEP)
            return all((math.hypot(far[0] - zx, far[1] - zy) > radius) if (zx, zy) in held
                       else _segment_distance((zx, zy), position, far) > radius
                       for zx, zy, radius in zones)

        def walk_clearance(sector: int) -> float:
            x, y = point(sector, WALK_STEP)
            return round(min(math.hypot(x - zx, y - zy) - radius for zx, zy, radius in zones), 3)

        others = [z for z in zones if (z[0], z[1]) not in held]

        def free_run(sector: int, limit: float = SAFE_STEP) -> float:
            # Capped at the long stride for ranking (review 028).
            return round(walkgraph.ray_free_distance(position, _direction(sector), others, limit), 3)

        out = [s for s in order if walk_clear(s)]
        if out:
            # Ranked by how far the ray stays out of other triggers, then by
            # clearance at 50 (review 028).
            best = max(out, key=lambda s: (free_run(s), walk_clearance(s)))
            if exit_state is not None:
                exit_state.update(sector=best, origin=position, run=free_run(best, EXIT_RUN_LIMIT))  # the real distance
            return best + 1
        fresh = [s for s in order if entry(s) > 0]
        if fresh:
            return max(fresh, key=clearance) + 1
        return max(order, key=entry) + 1
    if not inside(move - 1):
        return move  # a clear step
    for turn in (1, -1, 2, -2):
        sector = (move - 1 + turn) % AIM_SECTORS
        if not inside(sector):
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
        self._next_gap_dash = -1
        self._route_from_trail = False
        self._route_anchor: tuple[float, float] = (0.0, 0.0)
        self._last_waypoint: tuple[float, float] | None = None  # last waypoint reached or passed
        self.rerouted = False      # whether the last adjust changed the movement

    def adjust(self, action, obs: dict, *, frame: int | None = None, paused: bool = False) -> np.ndarray:
        """Return the action to apply: `action` with its movement possibly re-routed.

        `frame` is the bridge frame of `obs`; `paused` is set while the policy
        is dodging or escaping a hazard, which must not be re-routed.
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
        hp = visible_hud(obs).get("hp")
        hurt = hp is not None and self._last_hp is not None and hp < self._last_hp
        edges = self._graphs.setdefault(room, {})
        if room != self._room:
            self._room, self._last_position, self._route, self._suppress = room, None, [], 0
            self._failed_anchors = set()
            self._last_move, self._last_intent, self._lock_until = 0, 0, -1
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
        if paused or intent == 0 or button == DASH:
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
                    dash = self._gap_dash(edges, position, sector, blocked, frame)
                    if dash is not None:
                        self.rerouted = True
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
        if button != DASH:
            last_step = None if self._last_position is None else math.dist(position, self._last_position)
            applied = _keep_off_traps(applied, position, walkgraph.trap_zones(obs), self._exit_state, last_step)
        self.rerouted = applied != intent
        if button != IDLE:
            self._lock_until = frame + LOCK_FRAMES
        if button == DASH:
            self._next_gap_dash = max(self._next_gap_dash, frame + GAP_DASH_FRAMES)  # shared charge
        self._last_position, self._last_frame, self._last_hp = position, frame, hp
        self._last_intent = intent
        self._last_move = 0 if button == DASH else applied
        out = action.copy()
        out[0] = applied
        return out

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
