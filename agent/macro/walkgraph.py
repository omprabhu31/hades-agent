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


def centre(c: tuple[int, int]) -> tuple[float, float]:
    return c[0] * CELL + CELL / 2, c[1] * CELL + CELL / 2


def add_path(edges: dict, points: list[tuple[float, float]]) -> None:
    """Link consecutive positions of one continuous stay in a room."""
    prev = None
    for x, y in points:
        c = cell(x, y)
        if prev is not None and c != prev and max(abs(prev[0] - c[0]), abs(prev[1] - c[1])) <= MAX_STEP_CELLS:
            edges.setdefault(prev, set()).add(c)
            edges.setdefault(c, set()).add(prev)
        prev = c


def block(edges: dict, a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Remove the link between the cells of a and b (both ways).

    A 50-unit cell can straddle a thin diagonal wall, so positions on either
    side share a cell and the graph links floor that is not connected (live
    2026-11-27, A_Combat08A). A walk that fails between two linked cells
    removes that link, in memory only; a rebuild from logs restores it.
    Returns whether a link was removed.
    """
    ca, cb = cell(*a), cell(*b)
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


def plan(edges: dict, hx: float, hy: float, tx: float, ty: float,
         goal_radius: float = 200.0, spacing: float = 150.0) -> list[tuple[float, float]]:
    """Waypoints from the hero to within goal_radius of the target, or []."""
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
            if v not in came:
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
