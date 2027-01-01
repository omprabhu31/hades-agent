"""Local room navigation from visible terrain and observed dash landings."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from itertools import groupby
import json
import math

import numpy as np

from . import walkgraph

GEOMETRY_DIR = walkgraph.GRAPH_FILE.parent / "geometry"
CELL = 25.0
HERO_RADIUS = 20.0  # provisional XY clearance, in bridge world units
POT_RADIUS = 55.0  # same lateral clearance used by blocking_pot
WAYPOINT_RADIUS = 15.0
START_SNAP_CELLS = 4
LAVA_DASH_DISTANCE = 300.0
# Live032's Asphodel dash samples displaced 259–387 units over 0.25 s.
# Allow extra room for timing, shortened travel and post-dash drift.
LAVA_DASH_FRACTIONS = (0.75, 1.0, 1.4)
# Steps from a dry bank cell towards the lava in the search for a takeoff that
# no cell centre offers (handoff 206).
FINE_TAKEOFF_STEP = 5.0
FINE_TAKEOFF_REACH = 45.0
GAP_DASH_SPAN = (225.0, 322.5, 420.0)
# At 540 units/s this allows about half a second of exposure before pulse delays.
# Lava checks every 0.19 s and ramps consecutive damage within 0.8 s.
MAX_LAVA_WALK = 250.0
DASH_RADIUS = 20.0
DOOR_MESH_RADIUS = 50.0  # Tartarus front meshes measured 21.5–39.4 units from the anchor
LANE_WIDTH = 75.0  # planning buffer around a drawn firing axis
LANE_LENGTH = {"SawTrap": 9999, "SpearTrap": 9999, "ArcherTrap": 9999, "DartTrapEmitter": 4000}
SPIKE_CUBE_RADIUS = 210.0
SEARCH_PENDING = object()
UNSNAPPED_START = object()
# A budgeted combat search that ran its A* and exhausted its box (handoff 106).
# Only combat_search asks for it, to tell a real failure from one that a wider
# box could not change (no free start, no goal cell, no mapped cells).
SEARCH_EXHAUSTED = object()
_NO_GOAL = object()
# A long route can spend more time checking shortcuts than expanding nodes.
COMBAT_SHORTCUT_CHECKS = 400
SEARCH_PAD = 32
# A route can leave the padded box round both endpoints: live070b, A_Combat11,
# the only way off a pit-edge ledge looped 975 units east of the hero, past the
# box's edge, so no route was found and the batch stalled at the exits. A
# failed macro plan is searched again over the mapped room (handoff 073).
ROOM_PAD = 2
ROOM_SEARCH_EXPANSIONS = 60000  # caps that wider search where a map edge is open
POLYGON_BIN = 250.0
COVER = CELL / math.sqrt(2)  # cover the full cell, including its corners
NEIGHBOURS = tuple((dx, dy, math.hypot(dx, dy) * CELL)
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)


@dataclass(frozen=True)
class Leg:
    point: tuple[float, float]
    takeoff: tuple[float, float] | None = None
    lava_walk: bool = False
    static_gap: bool = False


def cell_at(x, y):
    return int(x // CELL), int(y // CELL)


def centre(cell):
    return (cell[0] + 0.5) * CELL, (cell[1] + 0.5) * CELL


def crossed_cells(a, b):
    return walkgraph.cells_on_segment(a, b, CELL)


LAVA_TYPES = {"LavaTile", "LavaTileTriangle01", "LavaTileTriangle02"}


def is_lava_tile(row):
    return row.get("name") in LAVA_TYPES and not row.get("disabled")


def visible_lava(obs):
    for key in ("traps", "breakables", "enemies"):
        for row in obs.get(key) or ():
            if is_lava_tile(row) and row.get("x") is not None and row.get("y") is not None:
                yield row


def convex_interval(start, end, vertices):
    """Clip a segment to a convex tile, returning entry and exit fractions."""
    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(vertices[-1:] + vertices[:-1], vertices))
    sign = 1 if area > 0 else -1
    entry, exit = 0.0, 1.0
    for a, b in zip(vertices[-1:] + vertices[:-1], vertices):
        dx, dy = b[0] - a[0], b[1] - a[1]
        first = sign * (dx * (start[1] - a[1]) - dy * (start[0] - a[0]))
        last = sign * (dx * (end[1] - a[1]) - dy * (end[0] - a[0]))
        if first < 0 and last < 0:
            return None
        if first < 0:
            entry = max(entry, first / (first - last))
        elif last < 0:
            exit = min(exit, first / (first - last))
        if entry > exit:
            return None
    return entry, exit


def live_zones(obs):
    return list(dict.fromkeys([*walkgraph.trap_zones(obs),
                               *walkgraph.hazard_zones(obs, include_plates=False),
                               *_walk_obstacles(obs)]))


def _walk_obstacles(obs):
    from agent.env.observations import hazard_class

    zones = []
    for row in obs.get("breakables") or ():
        name = row.get("name") or ""
        x, y = row.get("x"), row.get("y")
        if x is not None and y is not None and not row.get("disabled") and name.startswith("Breakable"):
            zones.append((x, y, POT_RADIUS))

    for key in ("traps", "enemies", "breakables"):
        for row in obs.get(key) or ():
            x, y = row.get("x"), row.get("y")
            if row.get("disabled") or x is None or y is None or hazard_class(row) != "lane":
                continue
            name = row.get("name") or ""
            if name.startswith("SpikeCube"):
                zones.append((x, y, SPIKE_CUBE_RADIUS))
                continue
            length = next((length for prefix, length in LANE_LENGTH.items() if name.startswith(prefix)), None)
            if length is None:
                continue
            angle = row.get("angle")
            if angle is None:
                # Trap rows generally only give position. Reserve the emitter
                # footprint without guessing a direction from its name.
                zones.append((x, y, LANE_WIDTH))
            else:
                theta = math.radians(angle)
                zones.append((x, y, LANE_WIDTH, x + length * math.cos(theta), y - length * math.sin(theta)))
    return zones


def blast_shape(name):
    """Radius and Y scale of the visible fuse decal."""
    if name.startswith("BlastCubeFused"):
        return (450 if name.startswith("BlastCubeFusedRegenerating") else 400), 0.5
    if name.startswith("BloodMine"):
        return 300, 0.58
    if name.startswith("ImpulseMine"):
        return 300, 1.0
    return 450, 1.0


def fuse_zones(obs):
    from agent.env.observations import hazard_class

    for key in ("traps", "breakables", "enemies"):
        for row in obs.get(key) or ():
            name = row.get("name") or ""
            if (row.get("disabled") or row.get("x") is None or row.get("y") is None
                    or walkgraph.small_mine(row) or not (row.get("fusing") or name.startswith("ImpulseMine"))
                    or hazard_class(row) != "fuse"):
                continue
            radius, scale = blast_shape(name)
            yield row["x"], row["y"], radius, scale


def combat_zones(obs):
    """Separate damaging areas from routing buffers and pot bodies."""
    from agent.env.observations import hazard_class

    traps = walkgraph.trap_zones(obs)
    blasts = list(fuse_zones(obs))
    hazards = [(x, y, radius - walkgraph.TRAP_MARGIN) for x, y, radius in traps] + blasts
    routes = [*traps, *_walk_obstacles(obs), *blasts]
    for key in ("traps", "breakables", "enemies"):
        for row in obs.get(key) or ():
            if row.get("disabled") or row.get("x") is None or row.get("y") is None:
                continue
            if hazard_class(row) == "lava":
                lava = row["x"], row["y"], walkgraph._LAVA_CLEARANCE
                routes.append(lava)
                if (obs.get("hero") or {}).get("lava"):
                    hazards.append(lava)
    # Combat uses the existing 10-unit trap margin (110 for a 100-unit
    # plate). Live032 frame 59904 passed this plate at 132.2 units.
    # Extra waypoint and cell padding would close that walkway.
    return list(dict.fromkeys(routes)), hazards


def segment_gap(a, b, c, d):
    if segments_intersect(a, b, c, d):
        return 0.0
    return min(walkgraph._segment_gap(a, c, d), walkgraph._segment_gap(b, c, d),
               walkgraph._segment_gap(c, a, b), walkgraph._segment_gap(d, a, b))


def search_zones(start_cell, target_cell, radius, zones):
    """Keep zones whose raster or buffer can reach the bounded search area."""
    pad = max(SEARCH_PAD, math.ceil(radius / CELL) + 1)
    lo = [(min(a, b) - pad) * CELL for a, b in zip(start_cell, target_cell)]
    hi = [(max(a, b) + pad + 1) * CELL for a, b in zip(start_cell, target_cell)]
    relevant = []
    for zone in zones:
        x, y, size, *end = zone
        if len(end) == 2:
            ex, ey = end
            height = size
        else:
            ex, ey = x, y
            height = size * end[0] if end else size
        if (min(x, ex) - size - COVER <= hi[0] and max(x, ex) + size + COVER >= lo[0]
                and min(y, ey) - height - COVER <= hi[1] and max(y, ey) + height + COVER >= lo[1]):
            relevant.append(zone)
    return tuple(relevant)


def zone_gap(zone, a, b):
    """Distance to a circle centre or the axis of a directional trap lane."""
    x, y, _, *end = zone
    if len(end) == 1:  # ellipse with a scaled Y axis
        scale = end[0]
        return walkgraph._segment_gap((x, y / scale), (a[0], a[1] / scale), (b[0], b[1] / scale))
    start = x, y
    if not end:
        return walkgraph._segment_gap(start, a, b)
    return segment_gap(start, end, a, b)


def segments_intersect(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    ax, ay = a
    bx, by = b
    cx, cy = c
    dx, dy = d
    return (min(ax, bx) <= max(cx, dx) and min(cx, dx) <= max(ax, bx)
            and min(ay, by) <= max(cy, dy) and min(cy, dy) <= max(ay, by)
            and side(a, b, c) * side(a, b, d) <= 0
            and side(c, d, a) * side(c, d, b) <= 0)


def transform_zones(zones, mirror):
    return [(*transform((x, y), mirror), radius, *(transform(end, mirror) if len(end) == 2 else end))
            for x, y, radius, *end in zones]


def transform(point, mirror):
    x, y = point
    return (x if mirror is None else mirror - x), y


def polygon_distance(x, y, vertices):
    """Distance to a filled polygon, vectorised over grid centres."""
    inside = np.zeros(np.broadcast_shapes(x.shape, y.shape), dtype=bool)
    distance = np.full(inside.shape, np.inf)
    ax, ay = vertices[-1]
    for bx, by in vertices:
        dx, dy = bx - ax, by - ay
        if dy:
            inside ^= ((ay > y) != (by > y)) & (x < ax + dx * (y - ay) / dy)
        if dx or dy:
            t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
            distance = np.minimum(distance, np.hypot(x - ax - t * dx, y - ay - t * dy))
        ax, ay = bx, by
    return np.where(inside, 0, distance)


def signed_polygon_distance(x, y, vertices):
    """Like polygon_distance, but negative inside: minus the distance to the
    edge, so moving deeper into a pit lowers it (review of 06b9254)."""
    inside = np.zeros(np.broadcast_shapes(np.shape(x), np.shape(y)), dtype=bool)
    distance = np.full(inside.shape, np.inf)
    ax, ay = vertices[-1]
    for bx, by in vertices:
        dx, dy = bx - ax, by - ay
        if dy:
            inside ^= ((ay > y) != (by > y)) & (x < ax + dx * (y - ay) / dy)
        if dx or dy:
            t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
            distance = np.minimum(distance, np.hypot(x - ax - t * dx, y - ay - t * dy))
        ax, ay = bx, by
    return np.where(inside, -distance, distance)


def pack_cells(cells):
    """Store contiguous runs instead of one JSON row per occupied cell."""
    runs = []
    for x, column in groupby(sorted(cells), key=lambda cell: cell[0]):
        start = end = None
        for _, y in column:
            if end is not None and y != end + 1:
                runs.append((x, start, end))
                start = None
            if start is None:
                start = y
            end = y
        runs.append((x, start, end))
    return runs


def unpack_cells(runs):
    return {(x, y) for x, start, end in runs for y in range(start, end + 1)}


class RoomGrid:
    def __init__(self, geometry):
        self.geometry = geometry
        self.anchors = {int(key): xy for key, xy in geometry.get("anchors", {}).items()}
        self.boat_interactions = {int(key): row for key, row in geometry.get("boat_interactions", {}).items()}
        self.landmarks = {int(key): row for key, row in geometry.get("landmarks", {}).items()}
        self._polygons = [*geometry["blocking_polygons"], *geometry["gap_polygons"],
                          *geometry.get("lava_polygons", ())]
        self.polygons = [item["vertices"] for item in self._polygons]
        self._lava_start = len(geometry["blocking_polygons"]) + len(geometry["gap_polygons"])
        self.lava_ids = {item["id"] for item in geometry.get("lava_polygons", ()) if "id" in item}
        self._bounds = []
        self._edges = []
        self._polygon_bins = defaultdict(list)
        for i, item in enumerate(self._polygons):
            vertices = item["vertices"]
            xs, ys = zip(*vertices)
            left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
            self._bounds.append((left, right, top, bottom))
            self._edges.append(tuple(
                (a, b, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]))
                for a, b in zip(vertices[-1:] + vertices[:-1], vertices)
            ))
            for x in range(int(left // POLYGON_BIN), int(right // POLYGON_BIN) + 1):
                for y in range(int(top // POLYGON_BIN), int(bottom // POLYGON_BIN) + 1):
                    self._polygon_bins[x, y].append(i)
        self._blocker_count = len(geometry["blocking_polygons"])
        raster = geometry.get("planner_raster") or {}
        if raster.get("parameters") == [CELL, HERO_RADIUS]:
            self.cells = unpack_cells(raster["clearance"])
            self.solid = unpack_cells(raster["solid"])
        else:
            self.cells, self.solid = self._raster()
        self.dashes = ()
        self._terrain_edges = {}
        self._lava_links = {}
        self._lava_bank_links = {}
        self._fine_links = {}
        self._dry_regions = {}
        self._gap_floor = unpack_cells(geometry.get("gap_floor", ()))
        self._gap_links = {}
        self._door_meshes = [item for item in geometry["blocking_polygons"]
                             if "door" in item.get("kind", "").lower() and "position" in item]

    def export_raster(self):
        return {"parameters": [CELL, HERO_RADIUS],
                "clearance": pack_cells(self.cells), "solid": pack_cells(self.solid)}

    @property
    def after_wrapping(self):
        if not hasattr(self, "_after_wrapping"):
            geometry = self.geometry.get("after_wrapping")
            self._after_wrapping = RoomGrid(geometry) if geometry else self
        return self._after_wrapping

    def alignment(self, doors, previous=None, *, breakables=()):
        """Return (aligned, mirror sum). Retain a known orientation through missing anchors."""
        pots = []
        for row in breakables:
            name, x, y = self.landmarks.get(row.get("id"), (None, None, None))
            if (name is not None and name == row.get("name") and row.get("x") is not None
                    and row.get("y") is not None and abs(row["y"] - y) <= 0.06):
                pots.append((row["x"], x))
        anchors = pots or [(row["x"], self.anchors[row["id"]][0]) for row in doors
                   if row.get("id") in self.anchors and row.get("x") is not None and row.get("y") is not None
                   and abs(row["y"] - self.anchors[row["id"]][1]) <= 0.06]
        if anchors and all(abs(seen - stored) <= 0.06 for seen, stored in anchors):
            return True, None
        sums = [seen + stored for seen, stored in anchors]
        if sums and max(sums) - min(sums) <= 0.12:
            return True, sum(sums) / len(sums)
        return previous or (False, None)

    def lava_intervals(self, start, end):
        if self._lava_start == len(self._polygons):
            return
        for item in self._intersecting_polygons(start, end, kind="lava"):
            interval = convex_interval(start, end, item["vertices"])
            if interval is not None:
                yield interval

    def _raster(self):
        cells = set()
        solid = set()
        margin = HERO_RADIUS + COVER
        for vertices in self.polygons:
            xs, ys = zip(*vertices)
            x0, y0 = cell_at(min(xs) - margin, min(ys) - margin)
            x1, y1 = cell_at(max(xs) + margin, max(ys) + margin)
            x = (np.arange(x0, x1 + 1)[:, None] + 0.5) * CELL
            y = (np.arange(y0, y1 + 1)[None, :] + 0.5) * CELL
            distance = polygon_distance(x, y, vertices)
            cells.update((int(i) + x0, int(j) + y0) for i, j in np.argwhere(distance <= margin))
            solid.update((int(i) + x0, int(j) + y0) for i, j in np.argwhere(distance <= COVER))
        return cells, solid

    @property
    def _centre_blockers(self):
        if not hasattr(self, "_centre_cells"):
            cells = set()
            for vertices, (left, right, top, bottom) in zip(self.polygons, self._bounds):
                x0, y0 = cell_at(left - HERO_RADIUS, top - HERO_RADIUS)
                x1, y1 = cell_at(right + HERO_RADIUS, bottom + HERO_RADIUS)
                x = (np.arange(x0, x1 + 1)[:, None] + 0.5) * CELL
                y = (np.arange(y0, y1 + 1)[None, :] + 0.5) * CELL
                cells.update((int(i) + x0, int(j) + y0)
                             for i, j in np.argwhere(polygon_distance(x, y, vertices) <= HERO_RADIUS))
            self._centre_cells = cells
        return self._centre_cells

    def target_meshes(self, target, *, door=False):
        """Ignore the target footprint for interaction sight, keeping gaps solid."""
        meshes = {id(item) for item in self._intersecting_polygons(target, target, kind="wall")}
        if door:
            meshes.update(id(item) for item in self._door_meshes
                          if math.dist(item["position"], target) <= DOOR_MESH_RADIUS)
        return meshes

    def has_sight(self, start, target, *, door=False, ignored=None):
        """Interaction sight uses the solid footprint without walking clearance."""
        if not self.solid.intersection(crossed_cells(start, target)):
            return True
        if ignored is None:
            ignored = self.target_meshes(target, door=door)
        return all(id(item) in ignored for item in self._intersecting_polygons(start, target, kind="physical"))

    def arrived(self, start, target, radius, *, door=False):
        return (math.dist(start, target) <= radius and self.has_sight(start, target, door=door)
                and not any(self.lava_intervals(start, start)))

    def travel_service_near(self, point, radius):
        """Conservatively exclude the Well, Pool and keepsake display area."""
        x, y = point
        for item, (left, right, top, bottom) in zip(self._polygons, self._bounds):
            if item.get("kind") in {"ChallengeSwitchBase", "GiftRack"}:
                if math.hypot(max(left - x, x - right, 0), max(top - y, y - bottom, 0)) <= radius:
                    return True
        return False

    def walk_clear(self, start, end, zones=(), *, escape=False, tight=False):
        cells = crossed_cells(start, end)
        if self.cells.intersection(cells):
            if not (escape and cells[0] in self.cells and cells[-1] not in self.cells
                    and self.terrain_step_clear(start, end)):
                return False
        return self.zones_clear(start, end, zones, escape=escape, tight=tight)

    @staticmethod
    def zones_clear(start, end, zones, *, escape=False, tight=False):
        left, right = sorted((start[0], end[0]))
        top, bottom = sorted((start[1], end[1]))
        padding = 0 if tight else WAYPOINT_RADIUS
        for zone in zones:
            x, y, radius = zone[:3]
            limit = radius + padding
            if len(zone) != 5:
                y_limit = limit * zone[3] if len(zone) == 4 else limit
                if x < left - limit or x > right + limit or y < top - y_limit or y > bottom + y_limit:
                    continue
            gap = zone_gap(zone, start, end)
            if gap > limit:
                continue
            initial = zone_gap(zone, start, start)
            if (not escape or gap < initial - 1e-6
                    or zone_gap(zone, end, end) <= initial):
                return False
        return True

    def step_clear(self, start, end, zones):
        """Check a movement segment against physical polygons and current hazards."""
        return (not any(self._intersecting_polygons(start, end))
                and self.zones_clear(start, end, zones))

    def clearance_path(self, start, origin, edge_clear, max_legs):
        """Find the fewest checked legs from the observed pose to free floor."""
        sx, sy = origin
        span = START_SNAP_CELLS
        floor, bends = [], []
        for x in range(sx - span, sx + span + 1):
            for y in range(sy - span, sy + span + 1):
                cell = x, y
                (bends if cell in self.cells else floor).append(centre(cell))
        if not floor:
            return ()

        # Prefer bends that shorten the distance to free floor before
        # considering a short move in place or a retreat.
        remaining = {point: min(math.dist(point, end) for end in floor) for point in bends}
        paths = deque([(start, ())])
        visited = {start}
        while paths:
            here, path = paths.popleft()
            if len(path) >= max_legs:
                continue
            for point in sorted(floor, key=lambda p: (math.dist(here, p), p)):
                if point not in visited and edge_clear(here, point):
                    return (*path, point)
            distance_to_floor = min(math.dist(here, end) for end in floor)
            candidates = sorted((point for point in bends if point not in visited),
                                key=lambda p: (remaining[p] >= distance_to_floor, math.dist(here, p), p))
            for point in candidates:
                if edge_clear(here, point):
                    visited.add(point)
                    paths.append((point, (*path, point)))
        return ()

    def terrain_step_clear(self, start, end, *, include_lava=True):
        """Check a hero-width pulse, allowing outward motion from initial overlap."""
        if not self.cells.intersection(crossed_cells(start, end)):
            return True
        if any(self._intersecting_polygons(start, end, kind=None if include_lava else "physical")):
            return False
        left, right = sorted((start[0], end[0]))
        top, bottom = sorted((start[1], end[1]))
        x0, y0 = (math.floor(v / POLYGON_BIN) for v in (left - HERO_RADIUS, top - HERO_RADIUS))
        x1, y1 = (math.floor(v / POLYGON_BIN) for v in (right + HERO_RADIUS, bottom + HERO_RADIUS))
        candidates = {i for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)
                      for i in self._polygon_bins.get((x, y), ())}
        for i in candidates:
            if not include_lava and i >= self._lava_start:
                continue
            px0, px1, py0, py1 = self._bounds[i]
            if (px1 < left - HERO_RADIUS or px0 > right + HERO_RADIUS
                    or py1 < top - HERO_RADIUS or py0 > bottom + HERO_RADIUS):
                continue
            for a, b, ex0, ex1, ey0, ey1 in self._edges[i]:
                if (ex1 < left - HERO_RADIUS or ex0 > right + HERO_RADIUS
                        or ey1 < top - HERO_RADIUS or ey0 > bottom + HERO_RADIUS):
                    continue
                gap = segment_gap(start, end, a, b)
                if gap >= HERO_RADIUS - 1e-6:
                    continue
                # A segment edge is convex: the distance along the pulse
                # cannot dip and recover when it is smallest at the start.
                initial = walkgraph._segment_gap(start, a, b)
                if gap < initial - 1e-6 or walkgraph._segment_gap(end, a, b) <= initial:
                    return False
        return True

    def _terrain_edge_clear(self, a, b):
        key = (a, b) if a < b else (b, a)
        if key not in self._terrain_edges:
            self._terrain_edges[key] = self.terrain_step_clear(centre(a), centre(b))
        return self._terrain_edges[key]

    def _intersecting_polygons(self, a, b, *, kind=None):
        candidates = {i for cell in walkgraph.cells_on_segment(a, b, POLYGON_BIN)
                      for i in self._polygon_bins.get(cell, ())}
        ax, ay = a
        bx, by = b
        x0, x1 = sorted((ax, bx))
        y0, y1 = sorted((ay, by))
        for i in candidates:
            if (kind == "wall" and i >= self._blocker_count
                    or kind == "gap" and not self._blocker_count <= i < self._lava_start
                    or kind == "physical" and i >= self._lava_start
                    or kind == "lava" and i < self._lava_start):
                continue
            left, right, top, bottom = self._bounds[i]
            if x1 < left or x0 > right or y1 < top or y0 > bottom:
                continue
            item = self._polygons[i]
            inside = False
            for previous, current, ex0, ex1, ey0, ey1 in self._edges[i]:
                # Nearby polygons may have many edges far from this segment.
                # Those edges cannot touch it, but still count in the ray test.
                if (ex0 <= x1 and ex1 >= x0 and ey0 <= y1 and ey1 >= y0
                        and segments_intersect(a, b, previous, current)):
                    yield item
                    break
                cx, cy = previous
                dx, dy = current
                if (cy > ay) != (dy > ay) and ax < cx + (dx - cx) * (ay - cy) / (dy - cy):
                    inside = not inside
            else:
                if inside:
                    yield item

    def dash_clear(self, start, end, *, ignored=()):
        return all(id(item) in ignored for item in self._intersecting_polygons(start, end, kind="wall"))

    def gap_crossing(self, start, end, *, ignored=()):
        """Require free banks and penetration into a mapped gap, beyond a graze."""
        if (cell_at(*start) in self.cells or cell_at(*end) in self.cells
                or not self.dash_clear(start, end, ignored=ignored)):
            return False
        x = np.linspace(start[0], end[0], 21)
        y = np.linspace(start[1], end[1], 21)
        length = math.dist(start, end)
        if not length:
            return False
        dx, dy = (end[1] - start[1]) * 10 / length, (start[0] - end[0]) * 10 / length
        for gap in self._intersecting_polygons(start, end, kind="gap"):
            interior = ((polygon_distance(x + dx, y + dy, gap["vertices"]) == 0)
                        & (polygon_distance(x - dx, y - dy, gap["vertices"]) == 0))
            if np.any(interior[:-2] & interior[1:-1] & interior[2:]):
                return True
        return False

    def static_gap_span(self, start, sector):
        """Return the measured-distance window if this heading clears the gap."""
        from agent.env.navigation import combat_direction

        dx, dy = combat_direction(sector)
        near, end, far = ((start[0] + dx * distance, start[1] + dy * distance)
                          for distance in GAP_DASH_SPAN)
        if (cell_at(*start) in self._gap_floor
                and all(c in self._gap_floor for c in crossed_cells(near, far))
                and self.gap_crossing(start, end)
                and self.dash_clear(start, far)
                and self.terrain_step_clear(near, near)
                and self.terrain_step_clear(near, far)):
            return near, end, far
        return None

    def static_gap_landed(self, point, near, far):
        """Accept a dry landing within the validated distance window."""
        length = math.dist(near, far)
        dx, dy = (far[0] - near[0]) / length, (far[1] - near[1]) / length
        x, y = point[0] - near[0], point[1] - near[1]
        return (-1e-6 <= x * dx + y * dy <= length + 1e-6
                and abs(x * dy - y * dx) <= HERO_RADIUS
                and cell_at(*point) in self._gap_floor
                and self.terrain_step_clear(point, point))

    def _static_gap_links(self, cell):
        if cell not in self._gap_floor:
            return ()
        if cell in self._gap_links:
            return self._gap_links[cell]
        start = centre(cell)
        links = []
        for sector in range(8):
            span = self.static_gap_span(start, sector)
            if span is None:
                continue
            _, end, far = span
            # Preserve the legacy Tartarus wall check on the dispatch ray.
            angle = -sector * math.pi / 4
            nominal = GAP_DASH_SPAN[1]
            legacy_end = (start[0] + nominal * math.cos(angle), start[1] + nominal * math.sin(angle))
            room = self.geometry.get("room", "")
            tartarus = room.startswith("A_") or room in ("RoomOpening", "RoomSimple01")
            if ((not tartarus or self.dash_clear(start, legacy_end))
                    and self.walk_clear(end, centre(cell_at(*end)))):
                links.append((cell_at(*end), Leg(end, start, static_gap=True), far))
        self._gap_links[cell] = links
        return links

    def lava_clearance(self, start, end, limit):
        """Distance from the landing segment to lava, capped at limit."""
        left, right = sorted((start[0], end[0]))
        top, bottom = sorted((start[1], end[1]))
        x0, y0 = (math.floor(v / POLYGON_BIN) for v in (left - limit, top - limit))
        x1, y1 = (math.floor(v / POLYGON_BIN) for v in (right + limit, bottom + limit))
        candidates = {i for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)
                      for i in self._polygon_bins.get((x, y), ()) if i >= self._lava_start}
        if any(self.lava_intervals(start, end)):
            return 0.0
        for i in candidates:
            px0, px1, py0, py1 = self._bounds[i]
            if px1 < left - limit or px0 > right + limit or py1 < top - limit or py0 > bottom + limit:
                continue
            for a, b, ex0, ex1, ey0, ey1 in self._edges[i]:
                if (ex1 >= left - limit and ex0 <= right + limit
                        and ey1 >= top - limit and ey0 <= bottom + limit):
                    limit = min(limit, segment_gap(start, end, a, b))
        return limit

    def lava_dash_clear(self, start, near, far, zones=()):
        """Validate the entire landing interval and the physical dash corridor."""
        return (self.lava_clearance(near, far, HERO_RADIUS) >= HERO_RADIUS
                and self.terrain_step_clear(near, far, include_lava=False)
                and self.terrain_step_clear(start, far, include_lava=False)
                and self.zones_clear(start, far, zones, escape=True, tight=True))

    def _lava_crossings(self, cell, walking):
        """Eight controller headings from a dry grid point."""
        key = cell, walking
        if key in self._lava_links:
            return self._lava_links[key]
        from agent.env.navigation import combat_direction

        start = centre(cell)
        links = []
        if any(self.lava_intervals(start, start)):
            self._lava_links[key] = ()
            return self._lava_links[key]
        max_reach = 600 if walking else LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[0]
        if not any(left - max_reach <= start[0] <= right + max_reach
                   and top - max_reach <= start[1] <= bottom + max_reach
                   for left, right, top, bottom in self._bounds[self._lava_start:]):
            self._lava_links[key] = ()
            return self._lava_links[key]
        for sector in range(8):
            dx, dy = combat_direction(sector)
            reach = 600 if walking else LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[-1]
            far = start[0] + dx * reach, start[1] + dy * reach
            intervals = tuple(self.lava_intervals(start, far))
            if not intervals:
                continue
            width = (max(b for _, b in intervals) - min(a for a, _ in intervals)) * reach
            if walking:
                if width > MAX_LAVA_WALK:
                    continue
                # Find the first grid cell comfortably clear of the far bank.
                distance = max(b for _, b in intervals) * reach + CELL
                while distance <= reach:
                    end = start[0] + dx * distance, start[1] + dy * distance
                    if cell_at(*end) not in self.cells:
                        break
                    distance += CELL
                else:
                    continue
                if not self.terrain_step_clear(start, end, include_lava=False):
                    continue
            else:
                near = (start[0] + dx * LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[0],
                        start[1] + dy * LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[0])
                if not self.lava_dash_clear(start, near, far):
                    continue
                end = start[0] + dx * LAVA_DASH_DISTANCE, start[1] + dy * LAVA_DASH_DISTANCE
                # Prefer routes whose full landing span sits deeper on the bank.
                width += 2 * HERO_RADIUS - self.lava_clearance(near, far, 2 * HERO_RADIUS)
            landing = cell_at(*end)
            if self.walk_clear(end, centre(landing)):
                links.append((landing, Leg(end, start, walking), width, end if walking else far))
        self._lava_links[key] = tuple(links)
        return self._lava_links[key]

    def _bank_dash_links(self, cell):
        """Cache static launches from a bank cell and its dry neighbours."""
        if cell not in self._lava_bank_links:
            bank = centre(cell)
            links = list(self._lava_crossings(cell, False))
            for dx, dy, _ in NEIGHBOURS:
                launch_cell = cell[0] + dx, cell[1] + dy
                if launch_cell not in self.cells:
                    continue
                # The walking raster is conservative near an angled bank.
                # A neighbouring dry centre can still be a precise launch.
                launch = centre(launch_cell)
                if (self.terrain_step_clear(bank, launch, include_lava=False)
                        and not any(self.lava_intervals(bank, launch))):
                    links.extend(self._lava_crossings(launch_cell, False))
            self._lava_bank_links[cell] = tuple(links)
        return self._lava_bank_links[cell]

    def dry_ground(self, point):
        """The free cells that can be walked to from here without touching lava.

        A point just off the free cells, as at a wall, counts as in the
        nearest one within two cells. Empty if there is none.
        """
        x, y = cell_at(*point)
        near = [cell for cell in ((x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3))
                if cell not in self.cells and not any(self.lava_intervals(point, centre(cell)))]
        if not near or not self.cells:
            return frozenset()
        root = min(near, key=lambda cell: math.dist(point, centre(cell)))
        if root not in self._dry_regions:
            x0, x1, y0, y1 = self.room_extent
            region, queue = {root}, [root]
            while queue:
                cx, cy = queue.pop()
                for cell in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (cell not in region and cell not in self.cells
                            and x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1):
                        region.add(cell)
                        queue.append(cell)
            region = frozenset(region)
            self._dry_regions.update(dict.fromkeys(region, region))
        return self._dry_regions[root]

    def _fine_dash_links(self, cell):
        """Certified dashes from between the cell centres, for a last search.

        On a wide channel only the last units of the bank reach the far side.
        In B_Combat05 that strip is 16 units deep and falls between two rows
        of centres, so the island behind it had a way out but none in
        (live108: 230 s under a Wave-Maker's fire, dead; handoff 206).
        """
        if cell in self._fine_links:
            return self._fine_links[cell]
        from agent.env.navigation import LAVA_WALK_CLEARANCE, combat_direction

        bank = centre(cell)
        links = []
        steps = [FINE_TAKEOFF_STEP * i for i in range(1, round(FINE_TAKEOFF_REACH / FINE_TAKEOFF_STEP) + 1)]
        for sector in range(8):
            dx, dy = combat_direction(sector)

            def ahead(distance):
                return bank[0] + dx * distance, bank[1] + dy * distance

            shore = min((a for a, _ in self.lava_intervals(bank, ahead(2 * FINE_TAKEOFF_REACH))), default=None)
            if shore is None:
                continue
            window = []
            for step in steps:
                if step >= shore * 2 * FINE_TAKEOFF_REACH:
                    break
                near, far = (ahead(step + LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[i]) for i in (0, -1))
                if self.lava_dash_clear(ahead(step), near, far):
                    window.append(step)
                elif window:
                    break
            if not window:
                continue
            # The middle of the strip leaves the most room on either side. A
            # tap keeps LAVA_WALK_CLEARANCE from lava, so nearer is a last choice.
            window = [step for step in window
                      if self.lava_clearance(ahead(step), ahead(step), LAVA_WALK_CLEARANCE) >= LAVA_WALK_CLEARANCE
                      ] or window
            step = window[len(window) // 2]
            takeoff, end, far = (ahead(step + reach) for reach in (
                0, LAVA_DASH_DISTANCE, LAVA_DASH_DISTANCE * LAVA_DASH_FRACTIONS[-1]))
            landing = cell_at(*end)
            if self.terrain_step_clear(bank, takeoff, include_lava=False) and self.walk_clear(end, centre(landing)):
                width = sum(b - a for a, b in self.lava_intervals(takeoff, far)) * math.dist(takeoff, far)
                links.append((landing, Leg(end, takeoff), width, far))
        self._fine_links[cell] = tuple(links)
        return self._fine_links[cell]

    def plan(self, start, target, radius, zones=(), *, allow_dash=True, approach=False, door=False,
             tight=False, lava_crossing=False, goal_ok=None, narrow=False, walk_ok=None, report_unsnapped=False,
             lava_walks=True):
        """Plan to a free point in range with sight of the interaction target.

        Narrow routes check exact clearance near terrain. A walk_ok predicate
        may restrict waypoints to a convex region, such as a counter's front.
        With report_unsnapped, return UNSNAPPED_START if at least one variant
        had a candidate goal but no start entry, and no variant with a
        candidate goal could start its route search. Without lava_walks a
        crossing may only be dashed.
        """
        options = dict(allow_dash=allow_dash, approach=approach, door=door,
                       tight=tight or narrow, goal_ok=goal_ok, walk_ok=walk_ok)

        unsnapped = False
        route_failed = False

        def search(**variant):
            nonlocal unsnapped, route_failed
            result = next(self._plan(start, target, radius, zones, **options, **variant,
                                     report_unsnapped=report_unsnapped))
            if result is UNSNAPPED_START:
                unsnapped = True
                return None
            if result is _NO_GOAL:
                return None
            if result is None:
                route_failed = True
            return result

        def cascade(**wide):
            legs = search(narrow=narrow, **wide)
            if legs is None and tight and zones and not narrow:
                legs = search(narrow=True, **wide)
            if legs is None and allow_dash and self._gap_floor and not self.lava_ids:
                legs = search(static_gaps=True, **wide)
            if legs is None and lava_crossing and self.lava_ids:
                for crossing in ("dash", "mixed") if lava_walks else ("dash",):
                    legs = search(crossing=crossing, **wide)
                    if legs is not None:
                        break
            return legs

        legs = cascade()
        if legs is None and self._room_box_wider(cell_at(*start), cell_at(*target)):
            legs = cascade(room_box=True)
        return UNSNAPPED_START if legs is None and unsnapped and not route_failed else legs

    @property
    def room_extent(self):
        """Cell bounds of the mapped room: every raster and polygon cell."""
        if not hasattr(self, "_room_extent"):
            cols, rows = [], []
            for cells in (self.cells, self.solid):
                if cells:
                    cols += [min(c for c, _ in cells), max(c for c, _ in cells)]
                    rows += [min(r for _, r in cells), max(r for _, r in cells)]
            for left, right, top, bottom in self._bounds:
                (c0, r0), (c1, r1) = cell_at(left, top), cell_at(right, bottom)
                cols += [c0, c1]
                rows += [r0, r1]
            self._room_extent = ((min(cols) - ROOM_PAD, max(cols) + ROOM_PAD, min(rows) - ROOM_PAD,
                                  max(rows) + ROOM_PAD) if cols else None)
        return self._room_extent

    @property
    def room_exterior(self):
        """Cells outside the room: open floor joined to the edge of its box.

        The room-wide search keeps out of them, so it never routes round the
        outside of a map. Where the walls leave a gap the exterior floods the
        room and that search finds nothing, as before handoff 073."""
        if not hasattr(self, "_room_exterior"):
            exterior = set()
            if self.room_extent is not None:
                x0, x1, y0, y1 = self.room_extent
                pending = deque(cell for cell in ((x, y) for x in range(x0, x1 + 1) for y in (y0, y1))
                                if cell not in self.solid)
                pending.extend(cell for cell in ((x, y) for x in (x0, x1) for y in range(y0 + 1, y1))
                               if cell not in self.solid)
                exterior.update(pending)
                while pending:
                    x, y = pending.popleft()
                    for cell in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                        if (x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1
                                and cell not in exterior and cell not in self.solid):
                            exterior.add(cell)
                            pending.append(cell)
            self._room_exterior = frozenset(exterior)
        return self._room_exterior

    def _search_box(self, start_cell, target_cell, room_box=False):
        (sx, sy), (tx, ty) = start_cell, target_cell
        x0, x1 = min(sx, tx) - SEARCH_PAD, max(sx, tx) + SEARCH_PAD
        y0, y1 = min(sy, ty) - SEARCH_PAD, max(sy, ty) + SEARCH_PAD
        extent = self.room_extent if room_box else None
        if extent is not None:
            # Widen only: the padded box still bounds endpoints off the map.
            x0, x1 = min(x0, extent[0]), max(x1, extent[1])
            y0, y1 = min(y0, extent[2]), max(y1, extent[3])
        return x0, x1, y0, y1

    def _room_box_wider(self, start_cell, target_cell):
        return self._search_box(start_cell, target_cell, True) != self._search_box(start_cell, target_cell)

    def combat_search(self, start, target, radius, zones, expansion_budget, *, reverse=False, goal_ok=None,
                      split_crossing=False, on_widen=None, widen=True, narrow=None):
        """Yield after each slice, or use math.inf to search to completion.

        A reverse search accepts the latest hero position via send().
        Split the crossing phase when the caller needs a strict per-slice
        expansion bound across both searches. With widen, a failed search
        moves on to the whole mapped room, calling on_widen() first: the dry
        search outside lava rooms, the certified dash search in them.
        With narrow the dry search takes exact edges, by default whenever
        there are zones.
        """
        narrow = bool(zones) if narrow is None else narrow
        options = dict(allow_dash=False, approach=True, door=False, tight=True,
                       expansion_budget=expansion_budget, goal_ok=goal_ok)
        if widen and not self.lava_ids and self._room_box_wider(cell_at(*start), cell_at(*target)):
            # Live075d A_Combat11 (handoff 106): the only walk from the hero to
            # the LightSpawners rounds the pit 40 cells east, outside the
            # padded box, so every search failed and the hero pushed into the
            # wall below the spawners for two full step limits. Widen to the
            # mapped room as the macro planner does (handoff 073), but only
            # after the padded A* has run and exhausted its box.
            dry = self._plan(start, target, radius, zones, narrow=narrow, reverse=reverse,
                             report_exhausted=True, **options)
            # The room-wide phase keeps the padded search's direction. Rooting
            # it at the target to follow the walking hero gave poorer routes:
            # the A_Combat11 projection took 59-226 decisions instead of 49-65.
            # A reverse search joins from the hero's latest pose; it may have
            # walked behind a wall since the padded search started (review).
            return self._widen_on_failure(dry, lambda hero: self._plan(
                hero if reverse and hero is not None else start, target, radius, zones,
                narrow=narrow, reverse=reverse, room_box=True, **options), on_widen)
        dry = self._plan(start, target, radius, zones, narrow=narrow, reverse=reverse, **options)
        if not self.lava_ids or reverse:
            return dry

        def search():
            for legs in dry:
                if legs is not None:
                    yield legs
                    if legs is not SEARCH_PENDING:
                        return
            if split_crossing:
                # Keep the final dry expansions and the first crossing slice
                # on separate decisions.
                yield SEARCH_PENDING
            if not widen:
                yield from self._plan(start, target, radius, zones, crossing="dash", **options)
                return
            # Live100 B_Combat03 (handoff 180): the only certified way off the
            # hero's bank left the padded box, so every search failed and he
            # paced for 280 s. The wider search takes certified dashes only,
            # and as a last resort those that take off between the cells (206).
            wider = self._room_box_wider(cell_at(*start), cell_at(*target))
            yield from self._widen_on_failure(
                self._plan(start, target, radius, zones, crossing="dash", report_exhausted=True, **options),
                lambda _hero: self._plan(start, target, radius, zones, crossing="fine", room_box=wider, **options),
                on_widen)

        return search()

    @staticmethod
    def _widen_on_failure(search, wider, on_widen=None):
        """Run search; if its A* exhausts the padded box, run wider() from the next slice.

        Any other failure (no free start, no goal cell) is final at once: the
        room box cannot change it, and a stale pending search would only delay
        a fresh search from the hero's next pose (Antigravity review of 2c60ea0).
        The pending slice between the searches keeps each decision within one
        expansion budget. The room-wide search stops at ROOM_SEARCH_EXPANSIONS.
        Hero positions sent to a reverse search are passed on to both, and
        wider(hero) receives the latest one.
        """
        legs = next(search)
        while legs is SEARCH_PENDING:
            legs = search.send((yield legs))
        if legs is not SEARCH_EXHAUSTED:
            yield legs
            return
        if on_widen is not None:
            on_widen()
        hero = yield SEARCH_PENDING
        wide = wider(hero)
        legs = next(wide)
        while legs is SEARCH_PENDING:
            hero = yield legs
            legs = wide.send(hero)
        yield None if legs is SEARCH_EXHAUSTED else legs

    def attack_clear(self, start, target):
        """Check attack and cast sight against projectile-blocking obstacles."""
        return (not self.solid.intersection(crossed_cells(start, target))
                or not any(item.get("stops_projectiles", True)
                           for item in self._intersecting_polygons(start, target, kind="wall")))

    def shot_stopped(self, start, end):
        """Whether a wall ends a shot. Elysium's statues do not, as far as is
        known; shots were judged without them before they were mapped (272)."""
        return any(item.get("kind") != "PhalanxTrap"
                   for item in self._intersecting_polygons(start, end, kind="wall"))

    def beam_stopped(self, start, end):
        """Whether a wall ends a Snakestone's beam (handoff 320). Of the outlines
        that lay between him and a burning beam in seven sessions these did not
        stop it: what the map marks as letting shots through, what hangs on
        another object (arches, gables), and the Temple's pillars once they are
        worn. How worn one is the bridge does not say, so none counts as cover."""
        return any(item.get("stops_projectiles", True) and not item.get("attach_to_id")
                   and item.get("kind") not in ("PhalanxTrap", "StyxDestructiblePillar")
                   for item in self._intersecting_polygons(start, end, kind="wall"))

    def _plan(self, start, target, radius, zones, *, allow_dash, approach, door, tight,
              narrow=False, expansion_budget=None, reverse=False, crossing=None, static_gaps=False, goal_ok=None,
              walk_ok=None, room_box=False, report_unsnapped=False, report_exhausted=False):
        combat = expansion_budget is not None
        if not self.cells:
            yield None
            return
        ignored = self.target_meshes(target, door=door) if approach and not combat else ()

        def visible(point):
            if combat:
                return self.attack_clear(point, target)
            return self.has_sight(point, target, ignored=ignored)

        if ((goal_ok is None or goal_ok(start)) and (walk_ok is None or walk_ok(start))
                and math.dist(start, target) <= radius and visible(start)
                and not any(self.lava_intervals(start, start))):
            yield []
            return
        start_cell = cell_at(*start)
        target_cell = cell_at(*target)
        # The exact edge checks already enforce clearance. A budgeted
        # search can use the cached solid raster as its cheap prefilter
        # and check endpoint clearance only where it needs it.
        if narrow:
            blocked = self.solid if combat else self._centre_blockers
        else:
            blocked = self.cells
        dynamic = set()
        near_dynamic = set()
        for zone in zones:
            x, y, size, *end = zone
            margin = size + COVER + (0 if tight else WAYPOINT_RADIUS)
            if len(end) == 1:
                end = []  # the blast ellipse fits inside this raster search box
            # Rasterise a lane in short pieces so the work scales with its
            # length even for a diagonal crossing the whole room.
            pieces = max(1, math.ceil(math.dist((x, y), end) / CELL)) if end else 1
            for i in range(pieces):
                a = (x + (end[0] - x) * i / pieces, y + (end[1] - y) * i / pieces) if end else (x, y)
                b = (x + (end[0] - x) * (i + 1) / pieces, y + (end[1] - y) * (i + 1) / pieces) if end else a
                x0, y0 = cell_at(min(a[0], b[0]) - margin, min(a[1], b[1]) - margin)
                x1, y1 = cell_at(max(a[0], b[0]) + margin, max(a[1], b[1]) + margin)
                for col in range(x0, x1 + 1):
                    for row in range(y0, y1 + 1):
                        cell = col, row
                        point = centre(cell)
                        gap = (walkgraph._segment_gap(point, a, b) if end
                               else zone_gap(zone, point, point))
                        if gap <= (size if tight else margin):
                            dynamic.add(cell)
                        if tight:
                            near_dynamic.add(cell)

        outside = self.room_exterior if room_box else ()

        def free(cell):
            return (cell not in blocked and cell not in dynamic and cell not in outside
                    and (walk_ok is None or walk_ok(centre(cell))))

        def endpoint_free(cell):
            if not free(cell):
                return False
            if narrow and combat and cell in self.cells:
                point = centre(cell)
                return self.terrain_step_clear(point, point)
            return True

        def clear(a, b):
            terrain = (self.terrain_step_clear(a, b) if narrow
                       else all(free(cell) for cell in crossed_cells(a, b)))
            return (terrain and (walk_ok is None or walk_ok(b))
                    and (not tight or self.zones_clear(a, b, zones, tight=True)))

        if (goal_ok is None or goal_ok(target)) and clear(start, target):
            yield [Leg(target)]
            return

        def goal_cells():
            span = math.ceil(radius / CELL) + 1
            tx, ty = target_cell
            return {cell for i in range(tx - span, tx + span + 1) for j in range(ty - span, ty + span + 1)
                    if math.dist(centre(cell := (i, j)), target) <= radius and endpoint_free(cell)
                    and (goal_ok is None or goal_ok(centre(cell)))
                    and (visible(centre(cell)) if approach else clear(centre(cell), target))}

        if reverse:
            goals = goal_cells()
            if not goals:
                yield None
                return
            yield from self._combat_route(start, start_cell, target_cell, goals, zones,
                                          free, clear, narrow, near_dynamic, expansion_budget,
                                          room_box=room_box, report_exhausted=report_exhausted)
            return

        # Align a clearance-band start to the nearest free cell that can be
        # reached without crossing real terrain or a current hazard.
        entries = []
        if start_cell in self.cells:
            sx, sy = start_cell
            nearby = ((x, y) for x in range(sx - START_SNAP_CELLS, sx + START_SNAP_CELLS + 1)
                      for y in range(sy - START_SNAP_CELLS, sy + START_SNAP_CELLS + 1))
            candidates = sorted((centre(cell) for cell in nearby if cell != start_cell and endpoint_free(cell)),
                                key=lambda point: math.dist(start, point))
            entries = []
            for point in candidates:
                if narrow:
                    reachable = (self.terrain_step_clear(start, point)
                                 and self.zones_clear(start, point, zones, escape=True, tight=True))
                else:
                    reachable = self.walk_clear(start, point, zones, escape=True, tight=tight)
                if reachable:
                    entries.append(point)
            if not entries:
                if report_unsnapped:
                    yield UNSNAPPED_START if goal_cells() else _NO_GOAL
                else:
                    yield None
                return
            first = entries[0]
            if ((goal_ok is None or goal_ok(first)) and math.dist(first, target) <= radius
                    and visible(first)):
                yield [Leg(first)]
                return
            if (goal_ok is None or goal_ok(target)) and clear(first, target):
                yield [Leg(first), Leg(target)]
                return

        # Keep the existing dynamic-start search for macro callers.
        def leave_clearance(a, b):
            return all(cell == start_cell or (cell not in self.solid and cell not in dynamic)
                       for cell in crossed_cells(a, b))

        tx, ty = target_cell
        goals = goal_cells()
        if not goals:
            yield _NO_GOAL if report_unsnapped else None
            return

        dash_links = {}
        if allow_dash:
            for a, b in self.dashes:
                ca, cb = cell_at(*a), cell_at(*b)
                if (free(ca) and free(cb) and self.gap_crossing(a, b, ignored=ignored if door else ())
                        and all(zone_gap(zone, a, b) > zone[2] + DASH_RADIUS for zone in zones)):
                    dash_links.setdefault(ca, []).append((cb, a, b))

        # A combat approach needs any safe route quickly. A heavier distance
        # estimate lets this search trade optimal path length for fewer visits.
        weight = 4.0 if combat else 1.0

        def heuristic(cell):
            return weight * max(0.0, math.dist(centre(cell), target) - radius)

        # Bound exploration to the endpoints' area plus detour space. Missing
        # map boundaries and disconnected goals otherwise permit unbounded search.
        sx, sy = start_cell
        x0, x1, y0, y1 = self._search_box(start_cell, target_cell, room_box)
        queue = [(0, heuristic(start_cell), 0, start_cell)]
        costs = {start_cell: (0, 0)}
        previous = {}
        if entries:
            queue.clear()
            for rank, point in enumerate(entries):
                rank = 0 if combat or crossing else rank
                nxt = cell_at(*point)
                distance = math.dist(start, point)
                costs[nxt] = rank, distance
                previous[nxt] = start_cell, None
                heappush(queue, (rank, distance + heuristic(nxt), distance, nxt))
        elif not free(start_cell):
            queue.clear()
            for i in range(sx - 3, sx + 4):
                for j in range(sy - 3, sy + 4):
                    nxt = i, j
                    point = centre(nxt)
                    if free(nxt) and leave_clearance(start, point):
                        distance = math.dist(start, point)
                        costs[nxt] = 0, distance
                        previous[nxt] = start_cell, None
                        heappush(queue, (0, distance + heuristic(nxt), distance, nxt))
        work = 0
        expansions = 0
        while queue:
            if work == expansion_budget:
                yield SEARCH_PENDING
                work = 0
            work += 1  # stale heap entries also consume a unit of work
            expansions += 1
            if room_box and expansions > ROOM_SEARCH_EXPANSIONS:
                yield None
                return
            rank, _, cost, cell = heappop(queue)
            if (rank, cost) != costs[cell]:
                continue
            if cell in goals and cell != start_cell:
                break
            x, y = cell
            options = []
            for dx, dy, distance in NEIGHBOURS:
                nxt = x + dx, y + dy
                if not (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1 and free(nxt)):
                    continue
                if not narrow and dx and dy and not (free((x + dx, y)) and free((x, y + dy))):
                    continue
                if cell == start_cell:
                    if not clear(start, centre(nxt)):
                        continue
                elif tight:
                    if narrow and (cell in self.cells or nxt in self.cells
                                   or (dx and dy and ((x + dx, y) in self.cells or (x, y + dy) in self.cells))):
                        if not self._terrain_edge_clear(cell, nxt):
                            continue
                    if (cell in near_dynamic or nxt in near_dynamic) and not self.zones_clear(
                            centre(cell), centre(nxt), zones, tight=True):
                        continue
                options.append((nxt, distance, None, 0))
            for nxt, a, b in dash_links.get(cell, ()):
                # Charge an extra walk-equivalent distance for the risk of a dash.
                if cell != start_cell or clear(start, a):
                    options.append((nxt, math.dist(a, b) + 200, Leg(b, a), 0))
            if static_gaps and (cell != start_cell or clear(start, centre(cell))):
                for nxt, leg, far in self._static_gap_links(cell):
                    if (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1 and free(nxt)
                            and clear(leg.point, centre(nxt))
                            and self.zones_clear(leg.takeoff, far, zones, tight=True)
                            and all(zone_gap(zone, leg.takeoff, far) > zone[2] + DASH_RADIUS
                                    for zone in zones)):
                        options.append((nxt, math.dist(leg.takeoff, leg.point) + 200, leg, 0))
            if crossing and cell not in self.cells:
                bank = centre(cell)
                if cell != start_cell or clear(start, bank):
                    links = self._bank_dash_links(cell)
                    if crossing == "mixed":
                        links = [*links, *self._lava_crossings(cell, True)]
                    fine = self._fine_dash_links(cell) if crossing == "fine" else ()
                    links = [*links, *fine]
                    for nxt, leg, width, far in links:
                        if (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1 and free(nxt)
                                and self.zones_clear(bank, leg.takeoff, zones, tight=True)
                                and self.zones_clear(leg.takeoff, far, zones, tight=True)):
                            # Minimise walks first, then crossing count and channel width.
                            # A takeoff between the cells is for want of any other.
                            penalty = (1000000 if leg.lava_walk or any(leg is link[1] for link in fine) else 0
                                       ) + 10000 + width
                            if cell_at(*leg.takeoff) in self.cells:
                                penalty += HERO_RADIUS
                            options.append((nxt, math.dist(bank, leg.point), leg, penalty))
            for nxt, distance, dash, penalty in options:
                new_rank = rank + penalty
                new_cost = cost + distance
                if (new_rank, new_cost) < costs.get(nxt, (math.inf, math.inf)):
                    costs[nxt] = new_rank, new_cost
                    previous[nxt] = cell, dash
                    heappush(queue, (new_rank, new_cost + heuristic(nxt), new_cost, nxt))
        else:
            # With no entry at all (a start in a hazard buffer whose escape
            # cells are all blocked) the A* never ran: not an exhaustion.
            yield SEARCH_EXHAUSTED if report_exhausted and expansions else None
            return

        goal = centre(cell)
        points = []
        while cell != start_cell:
            parent, dash = previous[cell]
            points.append(dash or Leg(centre(cell)))
            cell = parent
        points.reverse()
        if points[-1].takeoff is not None and (
                not self.arrived(points[-1].point, target, radius, door=door)
                or (goal_ok is not None and not goal_ok(points[-1].point))):
            points.append(Leg(goal))
        prefix = []
        if entries or not free(start_cell):
            prefix, points = points[:1], points[1:]
            start = prefix[0].point
        checks = COMBAT_SHORTCUT_CHECKS if combat and math.isfinite(expansion_budget) else None
        yield from _simplify(start, points, clear, checks=checks, prefix=prefix)

    def _combat_route(self, start, start_cell, target_cell, goals, zones, free,
                      clear, narrow, near_dynamic, expansion_budget, *, room_box=False, report_exhausted=False):
        # Keep the original region and priority for the lifetime of the search.
        # Only the local connection to the goal-rooted tree follows the hero.
        # The room box keeps out of room_exterior through free().
        x0, x1, y0, y1 = self._search_box(start_cell, target_cell, room_box)
        expansions = 0

        def priority(cell, cost):
            return cost + 4.0 * math.dist(centre(cell), start)

        queue = []
        costs = dict.fromkeys(goals, 0.0)
        parents = {}
        explored = set()
        for cell in sorted(goals):
            heappush(queue, (priority(cell, 0.0), 0.0, cell))

        hero = start

        def joinable(point):
            cx, cy = cell_at(*point)
            if (cx, cy) not in self.cells and free((cx, cy)):
                candidates = [(cx, cy)]
            else:
                candidates = [(x, y)
                              for x in range(cx - START_SNAP_CELLS, cx + START_SNAP_CELLS + 1)
                              for y in range(cy - START_SNAP_CELLS, cy + START_SNAP_CELLS + 1)]
            for cell in sorted(candidates, key=lambda cell: math.dist(point, centre(cell))):
                if not free(cell):
                    continue
                end = centre(cell)
                if narrow:
                    reachable = (self.terrain_step_clear(point, end)
                                 and self.zones_clear(point, end, zones, escape=True, tight=True))
                else:
                    reachable = self.walk_clear(point, end, zones, escape=True, tight=True)
                if reachable:
                    yield cell

        # Each slice attempts to join from the latest observation before
        # consuming more heap pops. A connection may already be explored.
        while True:
            entries = tuple(joinable(hero))
            entry_cells = set(entries)
            joined = next((cell for cell in entries if cell in explored), None)
            work = 0
            while joined is None and queue and work < expansion_budget:
                work += 1
                expansions += 1
                if room_box and expansions > ROOM_SEARCH_EXPANSIONS:
                    yield None
                    return
                _, cost, cell = heappop(queue)
                if cost != costs[cell]:
                    continue
                explored.add(cell)
                if cell in entry_cells:
                    joined = cell
                    break
                x, y = cell
                for dx, dy, distance in NEIGHBOURS:
                    nxt = x + dx, y + dy
                    if not (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1 and free(nxt)):
                        continue
                    new_cost = cost + distance
                    if new_cost >= costs.get(nxt, math.inf):
                        continue
                    if dx and dy:
                        sides = (x + dx, y), (x, y + dy)
                        if not narrow and not all(free(side) for side in sides):
                            continue
                    if narrow and (cell in self.cells or nxt in self.cells
                                   or (dx and dy and any(side in self.cells for side in sides))):
                        if not self.terrain_step_clear(centre(nxt), centre(cell)):
                            continue
                    if (cell in near_dynamic or nxt in near_dynamic) and not self.zones_clear(
                            centre(cell), centre(nxt), zones, tight=True):
                        continue
                    costs[nxt] = new_cost
                    parents[nxt] = cell
                    heappush(queue, (priority(nxt, new_cost), new_cost, nxt))
            if joined is not None:
                break
            if not queue:
                yield SEARCH_EXHAUSTED if report_exhausted and expansions else None
                return
            updated = yield SEARCH_PENDING
            if updated is not None:
                hero = updated

        points = [Leg(centre(joined))]
        while joined in parents:
            joined = parents[joined]
            points.append(Leg(centre(joined)))
        prefix = []
        if cell_at(*hero) != cell_at(*points[0].point):
            prefix, points = points[:1], points[1:]
            hero = prefix[0].point
        checks = COMBAT_SHORTCUT_CHECKS if math.isfinite(expansion_budget) else None
        yield from _simplify(hero, points, clear, checks=checks, prefix=prefix)


class PitWays:
    """The time to a place from which an enemy is in reach, with and without dashes over pits (handoff 322).

    `RoomGrid.combat_search` leads round a pit, also where a dash would cross it.
    Two bands of pits cut C_MiniBoss02 in three: round them a way takes four
    seconds, over them less than one. All points are in map orientation.

    What hangs on the room alone is reckoned a few places at a time (`build`);
    there is no way before that is done.
    """

    SPACING = 50.0
    PACE = 540.0  # units a second on foot
    DASH_SECONDS = 0.4  # the decision, the dash and the stop after it
    STEP = 54.0  # what he walks from one decision to the next, at least
    # He must have floor wherever the dash may end. 107 dashes over open floor in
    # seven visits to C_MiniBoss02 went 253 to 330 units (268 in the middle, one
    # reading of 682 left out). The eight that crossed a pit went 257 to 362, steps
    # beside them included. With no floor at 300 the game carries him on, to 394 at
    # the most, or he stops on the near side: with floor from 250 on 300 will do.
    NEAR, USUAL, FAR = 250.0, 270.0, 365.0
    MAX_STEPS = 400  # places looked at in one decision

    def __init__(self, grid):
        self._grid = grid
        self._floor = {}
        self._walks: dict = {}  # place -> [(place, seconds)] on foot
        self._hops = defaultdict(list)  # place -> the dashes that come down there
        self._open: deque = deque()  # places whose links are still to be reckoned
        self._known: set = set()
        self._fields: dict = {}
        self.ready = False

    def _at(self, node):
        return node[0] * self.SPACING, node[1] * self.SPACING

    def _free(self, node):
        known = self._floor.get(node)
        if known is None:  # `grid.cells` keep his width off all outlines
            known = self._floor[node] = cell_at(*self._at(node)) not in self._grid.cells
        return known

    def _round(self, point):
        x, y = math.floor(point[0] / self.SPACING), math.floor(point[1] / self.SPACING)
        return [(x + dx, y + dy) for dx in (-1, 0, 1, 2) for dy in (-1, 0, 1, 2)]

    def build(self, point, places) -> bool:
        """Reckon the links of so many more places of the floor joined on foot to `point`; whether all are done."""
        if self.ready:
            return True
        if not self._known:
            near = [node for node in self._round(point)
                    if self._free(node) and self._grid.walk_clear(point, self._at(node))]
            if not near:
                return False
            first = min(near, key=lambda node: math.dist(point, self._at(node)))
            self._known.add(first)
            self._open.append(first)
        for _ in range(places):
            if not self._open:
                self.ready = True
                break
            node = self._open.popleft()
            here, links = self._at(node), []
            for dx, dy, _ in NEIGHBOURS:
                other = node[0] + dx, node[1] + dy
                if self._free(other) and self._grid.walk_clear(here, self._at(other)):
                    links.append((other, math.hypot(dx, dy) * self.SPACING / self.PACE))
                    if other not in self._known:
                        self._known.add(other)
                        self._open.append(other)
            self._walks[node] = links
            for sector in range(8):
                span = self.landing(here, sector)
                if span is None:
                    continue
                gap, near = min(((math.dist(span[1], self._at(place)), place)
                                 for place in self._round(span[1]) if self._free(place)
                                 and self._grid.walk_clear(span[1], self._at(place))), default=(0.0, None))
                if near is not None:
                    self._hops[near].append((node, self.DASH_SECONDS + gap / self.PACE))
        return self.ready

    def _wall_beside(self, start, end):
        """Whether a wall comes into the hero's width between two points."""
        left, right = sorted((start[0], end[0]))
        top, bottom = sorted((start[1], end[1]))
        columns, rows = (range(int((low - HERO_RADIUS) // POLYGON_BIN), int((high + HERO_RADIUS) // POLYGON_BIN) + 1)
                         for low, high in ((left, right), (top, bottom)))
        for i in {i for x in columns for y in rows for i in self._grid._polygon_bins.get((x, y), ())
                  if i < self._grid._blocker_count}:
            vertices = self._grid.polygons[i]
            x0, x1, y0, y1 = self._grid._bounds[i]
            if (x1 >= left - HERO_RADIUS and x0 <= right + HERO_RADIUS
                    and y1 >= top - HERO_RADIUS and y0 <= bottom + HERO_RADIUS
                    and any(segment_gap(start, end, a, b) < HERO_RADIUS
                            for a, b in zip(vertices[-1:] + vertices[:-1], vertices))):
                return True
        return not self._grid.dash_clear(start, end)

    def landing(self, start, sector):
        """(nearest, usual, farthest) place where a dash over a pit comes down; None if it
        crosses none, if a wall is in its way or if it may end anywhere but on floor."""
        from agent.env.navigation import combat_direction

        dx, dy = combat_direction(sector)
        near, usual, far = ((start[0] + dx * length, start[1] + dy * length)
                            for length in (self.NEAR, self.USUAL, self.FAR))
        cells = self._grid.cells
        if (cell_at(*near) in cells or cell_at(*far) in cells or not cells.isdisjoint(crossed_cells(near, far))
                # Edges of the map's cells alone are no pit: there he can walk, or something else stands.
                or next(self._grid._intersecting_polygons(start, near, kind="gap"), None) is None
                or self._wall_beside(start, far)):
            return None
        return near, usual, far

    def field(self, goal, reach, hops):
        """{place: seconds} to where a swing meets `goal`; an enemy that has hardly moved keeps its field."""
        key = round(goal[0] / self.SPACING), round(goal[1] / self.SPACING), reach, hops
        known = self._fields.get(key)
        if known is not None:
            return known
        goal, span = (key[0] * self.SPACING, key[1] * self.SPACING), int(reach // self.SPACING) + 1
        best, queue = {}, []
        for dx in range(-span, span + 1):
            for dy in range(-span, span + 1):
                node = key[0] + dx, key[1] + dy
                at = self._at(node)
                if math.dist(at, goal) <= reach and node in self._walks and self._grid.attack_clear(at, goal):
                    best[node] = 0.0
                    queue.append((0.0, node))
        while queue:
            cost, node = heappop(queue)
            if cost > best[node]:
                continue
            for other, seconds in self._walks[node] + (self._hops.get(node, []) if hops else []):
                total = cost + seconds
                if total < best.get(other, math.inf):
                    best[other] = total
                    heappush(queue, (total, other))
        if len(self._fields) >= 64:
            self._fields.clear()
        self._fields[key] = best
        return best

    def seconds(self, field, point):
        """The time from any point, by way of a place beside it that he can walk to."""
        options = sorted((field[node] + math.dist(point, self._at(node)) / self.PACE, node)
                         for node in self._round(point) if node in field)
        return next((cost for cost, node in options if self._grid.terrain_step_clear(point, self._at(node))),
                    options[0][0] if options else math.inf)

    def step(self, start, goal, reach, zones=(), *, wait=0.0, least=0.0, stride=STEP, barred=None):
        """(heading, whether to dash, seconds left) towards `goal`, a heading of None to wait for
        the dash at the takeoff; None where the dashes save less than `least` seconds.

        `wait` is the time until he can dash and counts as such. `stride` is what he walks
        until the next decision. Walks and dashes keep off `zones`, and he does not come
        down between two places for which `barred` holds."""
        from agent.env.navigation import combat_direction

        if not self.ready:
            return None
        foot = self.seconds(self.field(goal, reach, False), start)
        field = self.field(goal, reach, True)
        if not foot - self.seconds(field, start) >= least:  # also if neither field knows a way
            return None
        # He cannot stop between two decisions, so a takeoff counts only where one of his steps
        # ends: heading for the nearest place of the lattice he walks to and fro beside it.
        queue, seen, count = [(self.seconds(field, start), 0, 0, start, None, None)], set(), 0
        while queue and len(seen) < self.MAX_STEPS:
            cost, _, steps, point, first, dash = heappop(queue)
            if not foot - cost >= least:
                return None  # what is left is worse still
            if dash is not None:  # nothing else is as quick
                if first is not None:
                    return first, False, cost
                return (dash, True, cost) if wait <= 0 else (None, False, cost)
            if first is not None and math.dist(point, goal) <= reach and self._grid.attack_clear(point, goal):
                return first, False, cost
            key = round(point[0] / 12), round(point[1] / 12)
            if key in seen:
                continue
            seen.add(key)
            spent = steps * stride / self.PACE
            for sector in range(8):
                dx, dy = combat_direction(sector)
                span = self.landing(point, sector)
                if (span is not None and self._grid.zones_clear(point, span[2], zones, escape=True, tight=True)
                        and self._grid.zones_clear(span[0], span[2], zones, tight=True)
                        and (barred is None or not barred(span[0], span[2]))):
                    count += 1
                    heappush(queue, (max(spent, wait) + self.DASH_SECONDS + self.seconds(field, span[1]),
                                     count, steps, point, first, sector))
                end = point[0] + dx * stride, point[1] + dy * stride
                if (self._grid.terrain_step_clear(point, end)
                        and self._grid.zones_clear(point, end, zones, escape=True, tight=True)):
                    count += 1
                    heappush(queue, (spent + stride / self.PACE + self.seconds(field, end), count, steps + 1, end,
                                     sector if first is None else first, None))
        return None


@lru_cache(maxsize=2)
def pit_ways(grid):
    """One `PitWays` a map, so that what it has reckoned outlives a visit."""
    return PitWays(grid)


def simplify(start, legs, clear):
    """Combine walk legs with line of sight, keeping learned dash endpoints."""
    return next(_simplify(start, legs, clear))


def _simplify(start, legs, clear, *, checks=None, prefix=()):
    checked = 0
    result = list(prefix)
    pending = []
    for leg in [*legs, None]:
        if leg is not None and leg.takeoff is None:
            pending.append(leg)
            continue
        if leg is not None and (pending[-1].point if pending else start) != leg.takeoff:
            pending.append(Leg(leg.takeoff))
        index = 0
        while index < len(pending):
            far = len(pending) - 1
            while far > index:
                if checked == checks:
                    yield SEARCH_PENDING
                    checked = 0
                checked += 1
                if clear(start, pending[far].point):
                    break
                far -= 1
            result.append(pending[far])
            start = pending[far].point
            index = far + 1
        pending.clear()
        if leg is not None:
            result.append(leg)
            start = leg.point
    yield result


@lru_cache(maxsize=12)
def _load_grid(directory, room, stamp):
    geometry = json.loads((directory / f"{room}.json").read_text())
    if geometry["room"] != room:
        return None
    grid = RoomGrid(geometry)
    grid.dashes = [(tuple(a), tuple(b)) for a, b in geometry.get("dash_edges", [])]
    return grid


def load(room, directory=GEOMETRY_DIR):
    if not room or not room.replace("_", "").isalnum():
        return None
    try:
        path = directory / f"{room}.json"
        return _load_grid(directory, room, path.stat().st_mtime_ns)
    except (OSError, ValueError, KeyError, TypeError):
        return None
