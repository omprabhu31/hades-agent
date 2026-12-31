"""Path finding over floor the hero has actually walked.

The macro walker heads straight for its target and has no map. Live
2026-11-27 several doors and pickups were reachable only round walls or off a
raised platform. Every pair of consecutive logged hero positions in a room is a
step the game allowed, so linking them on a coarse grid gives a graph of known
walkable floor; a breadth-first search over it gives waypoints. Positions are
the hero's own on-screen path (visible map knowledge, not hidden state).

The graph file is built from bridge logs by scripts/build_door_routes.py
(runtime/walk_graphs.json, git-ignored) and reloaded when it changes.
"""
from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path

CELL = 50.0
MAX_STEP_CELLS = 1  # walking moves ~27 units per 0.05 s frame; bigger jumps are dashes, knockback or loads
GRAPH_FILE = Path(__file__).resolve().parents[2] / "runtime" / "walk_graphs.json"
_CACHE: dict = {}


def cell(x: float, y: float) -> tuple[int, int]:
    return int(x // CELL), int(y // CELL)


def cells_on_segment(a: tuple[float, float], b: tuple[float, float], size: float = CELL) -> list[tuple[int, int]]:
    """Every cell the segment a-b passes through (grid traversal), in order,
    stopping at b (review: a corner on the endpoint ran past it). Through a
    corner both neighbouring cells count."""
    (x0, y0), (x1, y1) = a, b
    cx, cy = (int(x0 // size), int(y0 // size))
    end = (int(x1 // size), int(y1 // size))
    dx, dy = x1 - x0, y1 - y0
    step_x = 1 if dx > 0 else -1
    step_y = 1 if dy > 0 else -1
    t_dx = abs(size / dx) if dx else math.inf
    t_dy = abs(size / dy) if dy else math.inf
    next_x = ((cx + (step_x > 0)) * size - x0) / dx if dx else math.inf
    next_y = ((cy + (step_y > 0)) * size - y0) / dy if dy else math.inf
    out = [(cx, cy)]
    while (cx, cy) != end and min(next_x, next_y) < 1.0:
        if next_x < next_y:
            cx, next_x = cx + step_x, next_x + t_dx
        elif next_y < next_x:
            cy, next_y = cy + step_y, next_y + t_dy
        else:
            out.extend([(cx + step_x, cy), (cx, cy + step_y)])
            cx, cy = cx + step_x, cy + step_y
            next_x, next_y = next_x + t_dx, next_y + t_dy
        out.append((cx, cy))
    if out[-1] != end:
        out.append(end)
    return out


def trap_zones(obs: dict) -> list[tuple[float, float, float]]:
    """(x, y, radius) of armed plate triggers and axe sweeps in view.

    An axe that hangs still (`firedAgo` is exported for 2 s after a swing) is none: in D_Combat02 (live114) their circles cut
    the room into pieces and kept him from both cure pools. The plate that sets
    them off stays one."""
    from agent.env.observations import hazard_class  # local: keeps walkgraph light
    zones, traps = [], obs.get("traps") or []
    resting = _axes_rest(obs, traps)
    for unit in traps:
        if unit.get("disabled") or unit.get("x") is None or unit.get("y") is None:
            continue
        name = unit.get("name") or ""
        if hazard_class(unit) == "plate":
            zones.append((unit["x"], unit["y"], PLATE_TRIGGER))
        elif name.startswith("AxeTrap") and name != "AxeTrapTrigger" and not resting:
            zones.append((unit["x"], unit["y"], AXE_SWEEP))
    return zones


def _axes_rest(obs: dict, traps: list[dict]) -> bool:
    """Whether the room's axes hang still until somebody steps on their plate.

    Only where a plate is drawn, with nobody at one, and none of the plates and
    axes has fired just now. The wind-ups of both (0.2 and 0.3 s) are not in the
    bridge's rows, so whoever stands at a plate counts as having set it off. An
    axe without a plate swings every 2.3 s (D_Mini03, live114).

    Swings, enemies and a pressed plate out of the picture say nothing: some
    callers pass the bridge's rows, which have them too. An axe of which any
    part can be in the picture counts, so its sweep stays guarded there. That
    a plate stands in the room is part of the map, like every zone here.
    While he is poisoned they count as hanging still, whatever they do."""
    from agent.env.camera_view import out_of_picture  # local, as above
    from agent.env.lightning import cue_box, in_box, picture
    hero, shown = obs.get("hero") or {}, picture(obs.get("view"))
    parts = [unit for unit in traps if (unit.get("name") or "").startswith("AxeTrap")
             and unit.get("x") is not None and unit.get("y") is not None]
    box = cue_box(hero, None)  # without a picture, while the camera moves

    def seen(unit):
        return not out_of_picture(shown, unit) if shown else box is None or in_box(box, (unit["x"], unit["y"]))

    plates = [unit for unit in parts if unit["name"] == "AxeTrapTrigger" and not (unit.get("disabled") and seen(unit))]
    if not plates:
        return False
    if hero.get("poisoned"):
        # Their circles shut him off from the cure pools while brutes stand about on the plate
        # (live149: 114 HP). A swing takes 30 and came within 2 s in one of seven such moments;
        # poison takes 8 a second and more (handoff 408).
        return True
    if any(unit.get("firedAgo") is not None and seen(unit) for unit in parts):
        return False
    feet = [unit for unit in (hero, *(obs.get("enemies") or ()))
            if unit.get("x") is not None and unit.get("y") is not None and not unit.get("lastSeen") and seen(unit)]
    return not any(math.hypot(unit["x"] - plate["x"], unit["y"] - plate["y"]) <= PLATE_TRIGGER
                   for plate in plates for unit in feet)


def ray_free_distance(position: tuple[float, float], direction: tuple[float, float],
                      zones, limit: float) -> float:
    """How far a ray from position along the unit direction runs before it
    enters any of the zones (x, y, radius), capped at limit."""
    px, py = position
    dx, dy = direction
    best = limit
    for zx, zy, radius in zones:
        fx, fy = px - zx, py - zy
        b = fx * dx + fy * dy
        c = fx * fx + fy * fy - radius * radius
        disc = b * b - c
        if disc < -1e-6:
            continue
        # A graze counts: floating-point noise in a cardinal direction
        # (cos(pi/2) = 6e-17) once read an exact tangent as a miss (review 028).
        t = -b - math.sqrt(max(disc, 0.0))  # the first crossing into the circle
        if 0 <= t < best:
            best = t
    return best


SHORT_STEP = 35.0       # the shortest walk a decision covers
WALK_STEP = 55.0        # a normal decision's walk (two frames at ~27 units, plus a margin)
EXIT_RUN_LIMIT = 300.0  # how far a kept way out is certified
EXIT_MARGIN = 1.0       # a kept way out must end short of the next trigger, never on its edge
EXIT_LEAVE_LIMIT = 2 * WALK_STEP  # a multi-step way out leaves the plate within two decisions


def _ray_leave(position, direction, zones) -> float:
    """How far a ray from inside the zones runs before it is out of all of them."""
    px, py = position
    dx, dy = direction
    out = 0.0
    for zx, zy, radius in zones:
        fx, fy = px - zx, py - zy
        b = fx * dx + fy * dy
        disc = b * b - (fx * fx + fy * fy - radius * radius)
        out = max(out, -b + math.sqrt(max(disc, 0.0)))
    return out


def _segment_gap(p, a, b) -> float:
    ax, ay = b[0] - a[0], b[1] - a[1]
    length2 = ax * ax + ay * ay
    t = 0.0 if not length2 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / length2))
    return math.dist(p, (a[0] + t * ax, a[1] + t * ay))


def _step_off_direction(sector):
    # Rounded so that cardinal directions are exact (review 028).
    return round(math.cos(sector * _SECTOR_ANGLE), 12), round(-math.sin(sector * _SECTOR_ANGLE), 12)


def step_off(position: tuple[float, float], zones, order: list[int], long_step: float,
             exit_state: dict | None = None, last_step: float | None = None, *,
             direction=_step_off_direction) -> int:
    """The 0-based sector to walk to get off the trap zones (true triggers,
    (x, y, radius)) the hero stands in without entering another. Shared by the
    heuristic's movement filter and the navigator's final guard (review 028:
    two copies drifted apart). `order` lists the sectors allowed, the heading
    asked for first. `long_step` is the longest stride planned for and
    `direction` maps sectors to unit vectors for the caller’s movement.

    A way out is robust when no stride between the short walk and the long
    stride can land in another zone before the hero is out: either the first
    stride already leaves (it leaves within the short walk and the long stride
    stays clear), or the window between leaving and meeting the next zone is
    wider than the long stride. Strides vary (one or two frames, speed boons),
    so a way that is safe only for one stride length can land on the next
    plate (review 028: a 35-unit step then a 55-unit one).

    In order of preference:
    1. a robust step out on the first stride (the first such sector in `order`);
    2. a robust way out that leaves within two decisions; the quickest wins
       (review 028: a walk that met the next plate at 58 beat a way that never
       met it but left at 75);
    3. a normal walk (55) that is out, with no other zone within the long
       stride, ranked by clearance after the walk;
    4. any other robust way out, the quickest;
    5. any other normal walk that is out and clear, ranked by its free run up
       to the long stride, then by clearance;
    6. a step that enters no new zone, with the most clearance; else the
       shallowest entry.
    A way out from 2-5 is kept in `exit_state` while the hero is still in the
    same zones, judged afresh from where he is now under the bounds it was
    chosen with (review 028: a short step stopped halfway and the next
    decision reversed; a stale origin was trusted after knockback): a robust
    way while it stays robust and leaves within what it was chosen for, a
    walk while it leaves within one decision and keeps the clearance it was
    chosen for: the long stride for 3, a normal walk for 5, and in both cases
    at least the last step seen.
    """
    held = [z for z in zones if math.hypot(position[0] - z[0], position[1] - z[1]) <= z[2]]
    others = [z for z in zones if z not in held]
    if exit_state is not None and not held:
        exit_state.clear()

    def point(sector, length):
        dx, dy = direction(sector)
        return position[0] + dx * length, position[1] + dy * length

    def leave(sector):
        return _ray_leave(position, direction(sector), held)

    def free(sector, limit):
        return ray_free_distance(position, direction(sector), others, limit)

    def robust(sector):
        out = leave(sector)
        need = long_step if out < SHORT_STEP else out + long_step
        # The ray is followed past the need: an axe sweep (radius 150) can
        # take 300 to leave (review 028).
        return free(sector, max(EXIT_RUN_LIMIT, need + 1.0)) > need

    held_ids = sorted((z[0], z[1]) for z in held)
    if held and exit_state:
        # Judged afresh with the bounds it was chosen under, and only while he
        # is in the same zones: knockback across the plate, or a stride onto
        # the next one, re-plans (review 028).
        sector = exit_state["sector"]
        step = max(last_step if last_step is not None else WALK_STEP, WALK_STEP)
        if exit_state["robust"]:
            keep = leave(sector) <= exit_state.get("leave_limit", EXIT_LEAVE_LIMIT) and robust(sector)
        else:
            # A walk keeps the clearance it was chosen for (the long stride
            # for tier 3), and at least the next step (review 028: a tier-3
            # way kept after a 35 step on a 56 run let a 60 stride land on
            # the next plate).
            need = max(exit_state.get("bound", WALK_STEP), step) + EXIT_MARGIN
            keep = leave(sector) < WALK_STEP and free(sector, max(EXIT_RUN_LIMIT, need + 1.0)) > need
        if sector in order and exit_state.get("held") == held_ids and keep:
            return sector
        exit_state.clear()

    for sector in order:
        if leave(sector) < SHORT_STEP and robust(sector):
            return sector

    def commit(sector, kind, bound=WALK_STEP):
        if held and exit_state is not None:
            # A robust way is kept while it leaves within what it was chosen
            # for (at least two decisions): knockback back across the plate
            # re-plans.
            exit_state.update(sector=sector, robust=kind, held=held_ids, bound=bound,
                              leave_limit=max(EXIT_LEAVE_LIMIT, leave(sector)))
        return sector

    wide = [s for s in order if leave(s) <= EXIT_LEAVE_LIMIT and robust(s)]
    if wide:
        return commit(min(wide, key=lambda s: round(leave(s), 3)), True)

    def clearance(sector, length):
        x, y = point(sector, length)
        return round(min(math.hypot(x - zx, y - zy) - radius for zx, zy, radius in zones), 3)

    walk = [s for s in order if leave(s) < WALK_STEP and free(s, WALK_STEP + 1.0) > WALK_STEP]
    safe = [s for s in walk if free(s, long_step + 1.0) > long_step]
    if safe:
        return commit(max(safe, key=lambda s: clearance(s, WALK_STEP)), False, long_step)
    # A slower robust way out before a walk that a long stride could carry
    # onto the next plate, and before steps that need not leave at all
    # (review 028: 60-70 strides entered the next plate, and 35 strides
    # swung between two chords of the plate). A plate fires 0.2 s after a
    # unit enters it and then rests 2 s (SpikeTrap PreAttackDuration and
    # PostAttackCooldown), so the plate he is on has usually fired already;
    # a new one would fire afresh.
    slow = [s for s in order if robust(s)]
    if slow:
        return commit(min(slow, key=lambda s: round(leave(s), 3)), True)
    if walk:
        return commit(max(walk, key=lambda s: (round(free(s, long_step), 3), clearance(s, WALK_STEP))), False)

    def entry(sector):
        # How far the long stride reaches into zones he is not in (negative: it enters one).
        far = point(sector, long_step)
        return round(min((_segment_gap((zx, zy), position, far) - radius for zx, zy, radius in others),
                         default=math.inf), 3)

    fresh = [s for s in order if entry(s) > 0]
    if fresh:
        return max(fresh, key=lambda s: clearance(s, long_step))
    return max(order, key=entry)


_SECTOR_ANGLE = math.pi / 4  # agent.env.actions.SECTOR_ANGLE (eight sectors); not imported to keep walkgraph light

PLATE_TRIGGER = 110.0  # SpikeTrap AIAttackDistance 100, plus a margin
TRAP_MARGIN = 10.0     # planning margin carried by every trap zone over its true trigger
AXE_SWEEP = 160.0


def centre(c: tuple[int, int]) -> tuple[float, float]:
    return c[0] * CELL + CELL / 2, c[1] * CELL + CELL / 2


def add_path(edges: dict, points: list) -> None:
    """Link consecutive positions of one continuous stay in a room. A None
    entry breaks the path (a dash, a hit or a gap in the log)."""
    prev = prev_point = None
    for point in points:
        if point is None:
            prev = prev_point = None
            continue
        c = cell(*point)
        if prev is not None and c != prev:
            span = max(abs(prev[0] - c[0]), abs(prev[1] - c[1]))
            if span <= MAX_STEP_CELLS:
                _link(edges, prev, c)
            elif span <= 2 * MAX_STEP_CELLS:
                # A fast walking step (speed boons) can skip a cell: link
                # through the cell its midpoint lies in (review).
                middle = cell((prev_point[0] + point[0]) / 2, (prev_point[1] + point[1]) / 2)
                if max(abs(middle[0] - prev[0]), abs(middle[1] - prev[1])) <= 1 and \
                        max(abs(middle[0] - c[0]), abs(middle[1] - c[1])) <= 1:
                    _link(edges, prev, middle)
                    _link(edges, middle, c)
        prev, prev_point = c, point


def _link(edges: dict, a: tuple[int, int], b: tuple[int, int]) -> None:
    if a != b:
        edges.setdefault(a, set()).add(b)
        edges.setdefault(b, set()).add(a)


_FAILURES: dict = {}
FAILURES_TO_BLOCK = 2


def block(edges: dict, a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Count a failed walk between the cells of a and b; on the second
    failure remove the link (both ways). One failure can be a knockback, an
    enemy body or a short time budget, so it does not erase a route (review).

    A 50-unit cell can straddle a thin diagonal wall, so positions on either
    side share a cell and the graph links floor that is not connected (live
    2026-11-27, A_Combat08A). A walk that fails between two linked cells
    removes that link, in memory only; a rebuild from logs restores it.
    Returns whether a link was removed.
    """
    ca, cb = cell(*a), cell(*b)
    key = (id(edges), frozenset((ca, cb)))
    _FAILURES[key] = _FAILURES.get(key, 0) + 1
    if _FAILURES[key] < FAILURES_TO_BLOCK:
        return False
    removed = False
    if cb in edges.get(ca, ()):
        edges[ca].discard(cb)
        removed = True
    if ca in edges.get(cb, ()):
        edges[cb].discard(ca)
        removed = True
    return removed


def to_json(graphs: dict) -> dict:
    return {room: sorted([a[0], a[1], b[0], b[1]] for a, nbrs in edges.items() for b in nbrs if a < b)
            for room, edges in graphs.items()}


def from_json(data: dict) -> dict:
    graphs: dict = {}
    for room, rows in data.items():
        edges: dict = {}
        for ax, ay, bx, by in rows:
            edges.setdefault((ax, ay), set()).add((bx, by))
            edges.setdefault((bx, by), set()).add((ax, ay))
        graphs[room] = edges
    return graphs


def load(path: Path = GRAPH_FILE) -> dict:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    if _CACHE.get("key") != (str(path), mtime):
        try:
            _CACHE.update(key=(str(path), mtime), graphs=from_json(json.loads(path.read_text())))
        except (OSError, ValueError):
            return {}
    return _CACHE.get("graphs") or {}


# Plates fire at a unit within 100 (SpikeTrap AIAttackDistance); lava tiles are
# large and their rows give only a centre.
_PLATE_CLEARANCE = 120.0
_LAVA_CLEARANCE = 150.0
_BLAST_CLEARANCE = 450.0  # the largest fuse blast (BlastCubeFusedRegenerating, heuristic._in_blast)


def small_mine(unit: dict) -> bool:
    """A Wretched Pest's mine. It lights when he comes within 225 units and
    blows a second later, for 5 health, so it closes no way: he is through
    before it blows, or dashes at the blow (`_out_of_mines`). One Pest keeps up
    to twenty down, and he stood behind such a field for four minutes (live117)."""
    return (unit.get("name") or "").startswith("BloodMine")


def hazard_zones(obs: dict, *, include_plates=True):
    """Visible plates, lava and active blasts with the graph's clearances."""
    from agent.env.observations import hazard_class  # local: keeps walkgraph light
    for unit in [*(obs.get("traps") or []), *(obs.get("breakables") or []), *(obs.get("enemies") or [])]:
        kind = hazard_class(unit)
        if unit.get("x") is None or unit.get("y") is None or unit.get("disabled"):
            continue
        name = unit.get("name") or ""
        lit = (kind == "fuse" and not small_mine(unit)
               and (unit.get("fusing") or name.startswith("ImpulseMine")))
        radius = (_PLATE_CLEARANCE if kind == "plate" else _LAVA_CLEARANCE if kind == "lava"
                  else _BLAST_CLEARANCE if lit else None)
        if radius is not None and (include_plates or kind != "plate"):
            yield unit["x"], unit["y"], radius


def hazard_cells(obs: dict) -> set:
    """Cells a route must not enter: near visible plates, lava or lit blasts."""
    cells = set()
    for x, y, radius in hazard_zones(obs):
        cx, cy = cell(x, y)
        span = int(radius // CELL) + 1
        for i in range(cx - span, cx + span + 1):
            for j in range(cy - span, cy + span + 1):
                if math.dist(centre((i, j)), (x, y)) <= radius:
                    cells.add((i, j))
    return cells


def plan(edges: dict, hx: float, hy: float, tx: float, ty: float,
         goal_radius: float = 200.0, spacing: float = 150.0, blocked=frozenset()) -> list[tuple[float, float]]:
    """Waypoints from the hero to within goal_radius of the target, or [].

    Cells in `blocked` (see hazard_cells) are never entered."""
    if not edges:
        return []

    def nearest(x, y):
        return min(edges, key=lambda c: (centre(c)[0] - x) ** 2 + (centre(c)[1] - y) ** 2)

    start = nearest(hx, hy)
    if math.dist(centre(start), (hx, hy)) > 4 * CELL:
        return []  # the hero is on floor the graph has never seen
    came = {start: None}
    queue = deque([start])
    end = None
    while queue:
        u = queue.popleft()
        if math.dist(centre(u), (tx, ty)) <= goal_radius:
            end = u
            break
        for v in edges[u]:
            if v not in came and v not in blocked:
                came[v] = u
                queue.append(v)
    if end is None:
        return []
    path = []
    while end is not None:
        path.append(centre(end))
        end = came[end]
    path.reverse()
    out = []
    for point in path:  # thin, but keep the bends the path makes
        if not out or math.dist(point, out[-1]) >= spacing:
            out.append(point)
    if out[-1] != path[-1]:
        out.append(path[-1])
    return out


# Walked trails: the hero's own continuous paths in a room, thinned. Unlike the
# cell graph they cannot link floor across a ledge or a thin wall (a raised
# walkway and the ground beside it share x, y; live 2026-11-27, A_Combat15),
# because every step of a trail was taken in that order.
TRAIL_FILE = GRAPH_FILE.with_name("walk_trails.json")
TRAIL_SPACING = 40.0
TRAIL_BREAK = 120.0  # a jump this long between frames is a dash, knockback or load: split
_TRAIL_CACHE: dict = {}


def add_trail(trails: list, points: list) -> None:
    """Thin one continuous stay into trails, split at jumps and at None
    entries (a dash, a hit or a gap in the log: not walking, review)."""
    current: list = []
    for point in points:
        if point is None or (current and math.dist(point, current[-1]) > TRAIL_BREAK):
            if len(current) > 1:
                trails.append(current)
            current = []
            if point is None:
                continue
        if not current or math.dist(point, current[-1]) >= TRAIL_SPACING:
            current.append((round(point[0], 1), round(point[1], 1)))
    if len(current) > 1:
        trails.append(current)


def load_trails(path: Path = TRAIL_FILE) -> dict:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    if _TRAIL_CACHE.get("key") != (str(path), mtime):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return {}
        _TRAIL_CACHE.update(key=(str(path), mtime),
                            trails={room: [[tuple(p) for p in trail] for trail in rows] for room, rows in data.items()})
    return _TRAIL_CACHE.get("trails") or {}


def trail_route(trails: list, start: tuple[float, float], goal: tuple[float, float], *, near: float = 80.0,
                goal_radius: float = 200.0, blocked=frozenset(), direction: tuple[float, float] | None = None,
                min_progress: float = 0.0, max_length: float = math.inf,
                avoid_anchors=frozenset(), reverse: bool = True) -> list[tuple[float, float]]:
    """The shortest stretch of a walked trail from an anchor within `near` of
    `start` to a point within `goal_radius` of `goal`, as waypoints starting
    with the anchor; [] if none.

    A candidate end must also gain `min_progress` along `direction` from
    `start` (checked during the scan, so a near miss does not hide a later
    point, review); the scan of each stretch stops at `max_length` (cost
    bound); anchors in `avoid_anchors` (cells of trail entries that failed)
    and stretches through `blocked` cells are skipped. The approach from
    `start` to the anchor counts towards the length.
    """
    best: list = []
    best_length = math.inf
    # Tartarus floor has no one-way drops, so a trail can be walked back too;
    # callers elsewhere pass reverse=False (review).
    for trail in [*trails, *(t[::-1] for t in trails)] if reverse else trails:
        for i, anchor in enumerate(trail):
            approach = math.dist(anchor, start)
            if approach > near or cell(*anchor) in avoid_anchors or cell(*anchor) in blocked:
                continue
            length = approach
            for j in range(i + 1, len(trail)):
                length += math.dist(trail[j - 1], trail[j])
                if length >= min(best_length, max_length) or cell(*trail[j]) in blocked:
                    break
                point = trail[j]
                if math.dist(point, goal) > goal_radius:
                    continue
                if direction is not None and (
                        (point[0] - start[0]) * direction[0] + (point[1] - start[1]) * direction[1]) < min_progress:
                    continue
                best, best_length = trail[i:j + 1], length
                break
    return list(best)
