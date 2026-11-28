"""Local room navigation from visible terrain and observed dash landings."""
from __future__ import annotations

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
DASH_RADIUS = 20.0
COVER = CELL / math.sqrt(2)  # cover the full cell, including its corners
NEIGHBOURS = tuple((dx, dy, math.hypot(dx, dy) * CELL)
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)


@dataclass(frozen=True)
class Leg:
    point: tuple[float, float]
    takeoff: tuple[float, float] | None = None


def cell_at(x, y):
    return int(x // CELL), int(y // CELL)


def centre(cell):
    return (cell[0] + 0.5) * CELL, (cell[1] + 0.5) * CELL


def crossed_cells(a, b):
    return walkgraph.cells_on_segment(a, b, CELL)


def live_zones(obs):
    zones = walkgraph.trap_zones(obs)
    for row in obs.get("breakables") or ():
        name = row.get("name") or ""
        x, y = row.get("x"), row.get("y")
        if x is not None and y is not None and not row.get("disabled") and name.startswith("Breakable"):
            zones.append((x, y, POT_RADIUS))
    return zones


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
        self.polygons = [item["vertices"] for key in ("blocking_polygons", "gap_polygons")
                         for item in geometry[key]]
        raster = geometry.get("planner_raster") or {}
        if raster.get("parameters") == [CELL, HERO_RADIUS]:
            self.cells = unpack_cells(raster["clearance"])
            self.solid = unpack_cells(raster["solid"])
        else:
            self.cells, self.solid = self._raster()
        self.dashes = ()

    def export_raster(self):
        return {"parameters": [CELL, HERO_RADIUS],
                "clearance": pack_cells(self.cells), "solid": pack_cells(self.solid)}

    def alignment(self, doors, previous=None):
        """Return (aligned, mirror sum). Retain a known orientation through missing anchors."""
        anchors = [(row["x"], self.anchors[row["id"]][0]) for row in doors
                   if row.get("id") in self.anchors and row.get("x") is not None and row.get("y") is not None
                   and abs(row["y"] - self.anchors[row["id"]][1]) <= 0.06]
        if anchors and all(abs(seen - stored) <= 0.06 for seen, stored in anchors):
            return True, None
        sums = [seen + stored for seen, stored in anchors]
        if sums and max(sums) - min(sums) <= 0.12:
            return True, sum(sums) / len(sums)
        return previous or (False, None)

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

    def plan(self, start, target, radius, zones=(), *, allow_dash=True, approach=False):
        """Plan to a free point within interaction range. None asks for legacy routing."""
        if not self.cells:
            return None
        if math.dist(start, target) <= radius:
            return []
        start_cell = cell_at(*start)
        target_cell = cell_at(*target)
        dynamic = set()
        for x, y, size in zones:
            margin = size + WAYPOINT_RADIUS + COVER
            x0, y0 = cell_at(x - margin, y - margin)
            x1, y1 = cell_at(x + margin, y + margin)
            dynamic.update((i, j) for i in range(x0, x1 + 1) for j in range(y0, y1 + 1)
                           if math.dist((x, y), centre((i, j))) <= margin)

        def free(cell):
            return cell not in self.cells and cell not in dynamic

        def clear(a, b):
            return all(free(cell) for cell in crossed_cells(a, b))

        if clear(start, target):
            return [Leg(target)]

        # The hero can be inside the clearance band at the end of combat.
        # Connect to nearby free cells without crossing another solid cell.
        def leave_clearance(a, b):
            return all(cell == start_cell or (cell not in self.solid and cell not in dynamic)
                       for cell in crossed_cells(a, b))

        span = math.ceil(radius / CELL) + 1
        tx, ty = target_cell
        goals = {cell for i in range(tx - span, tx + span + 1) for j in range(ty - span, ty + span + 1)
                 if free(cell := (i, j)) and math.dist(centre(cell), target) <= radius
                 and (approach or clear(centre(cell), target))}
        if not goals:
            return None

        dash_links = {}
        start_dashes = []
        if allow_dash:
            for a, b in self.dashes:
                ca, cb = cell_at(*a), cell_at(*b)
                if not free(cb) or any(
                        walkgraph._segment_gap((x, y), a, b) <= size + DASH_RADIUS for x, y, size in zones):
                    continue
                if free(ca):
                    dash_links.setdefault(ca, []).append((cb, a, b))
                elif math.dist(start, a) <= DASH_RADIUS:
                    # Repeated dashes can authorise a take-off where the
                    # static map misclassifies the lip. Only from the actual lip.
                    start_dashes.append((cb, a, b))

        def heuristic(cell):
            return max(0.0, math.dist(centre(cell), target) - radius)

        # Bound exploration to the endpoints' area plus detour space. Missing
        # map boundaries and disconnected goals otherwise permit unbounded search.
        sx, sy = start_cell
        pad = 32
        x0, x1 = min(sx, tx) - pad, max(sx, tx) + pad
        y0, y1 = min(sy, ty) - pad, max(sy, ty) + pad
        queue = [(heuristic(start_cell), 0, start_cell)]
        costs = {start_cell: 0}
        previous = {}
        if not free(start_cell):
            queue.clear()
            for i in range(sx - 3, sx + 4):
                for j in range(sy - 3, sy + 4):
                    nxt = i, j
                    point = centre(nxt)
                    if free(nxt) and leave_clearance(start, point):
                        distance = math.dist(start, point)
                        costs[nxt] = distance
                        previous[nxt] = start_cell, None
                        heappush(queue, (distance + heuristic(nxt), distance, nxt))
        for nxt, a, b in start_dashes:
            distance = math.dist(start, b) + 200
            if distance < costs.get(nxt, math.inf):
                costs[nxt] = distance
                previous[nxt] = start_cell, Leg(b, a)
                heappush(queue, (distance + heuristic(nxt), distance, nxt))
        while queue:
            _, cost, cell = heappop(queue)
            if cost != costs[cell]:
                continue
            if cell in goals:
                break
            x, y = cell
            options = []
            for dx, dy, distance in NEIGHBOURS:
                nxt = x + dx, y + dy
                if not (x0 <= nxt[0] <= x1 and y0 <= nxt[1] <= y1 and free(nxt)):
                    continue
                if dx and dy and not (free((x + dx, y)) and free((x, y + dy))):
                    continue
                if cell != start_cell or clear(start, centre(nxt)):
                    options.append((nxt, distance, None))
            for nxt, a, b in dash_links.get(cell, ()):
                # Charge an extra walk-equivalent distance for the risk of a dash.
                if cell != start_cell or clear(start, a):
                    options.append((nxt, math.dist(a, b) + 200, Leg(b, a)))
            for nxt, distance, dash in options:
                new_cost = cost + distance
                if new_cost < costs.get(nxt, math.inf):
                    costs[nxt] = new_cost
                    previous[nxt] = cell, dash
                    heappush(queue, (new_cost + heuristic(nxt), new_cost, nxt))
        else:
            return None

        points = []
        while cell != start_cell:
            parent, dash = previous[cell]
            points.append(dash or Leg(centre(cell)))
            cell = parent
        points.reverse()
        if not free(start_cell):
            return [points[0], *simplify(points[0].point, points[1:], clear)]
        return simplify(start, points, clear)


def simplify(start, legs, clear):
    """Combine walk legs with line of sight, keeping learned dash endpoints."""
    result = []
    pending = []
    for leg in [*legs, None]:
        if leg is not None and leg.takeoff is None:
            pending.append(leg)
            continue
        if leg is not None:
            pending.append(Leg(leg.takeoff))
        index = 0
        while index < len(pending):
            far = len(pending) - 1
            while far > index and not clear(start, pending[far].point):
                far -= 1
            result.append(pending[far])
            start = pending[far].point
            index = far + 1
        pending.clear()
        if leg is not None:
            result.append(leg)
            start = leg.point
    return result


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
