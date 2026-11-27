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

STALL_UNITS = 8.0          # walking covers ~50 units per 0.1 s decision
GOAL_DISTANCES = (400.0, 300.0, 200.0)
GOAL_RADIUS = 150.0
WAYPOINT_SPACING = 100.0
WAYPOINT_REACHED = 40.0
MAX_ROUTE_FACTOR = 4.0     # ignore detours longer than this times the straight distance


def _sector_gap(a: int, b: int) -> int:
    gap = abs(a - b) % AIM_SECTORS
    return min(gap, AIM_SECTORS - gap)


def _direction(sector: int) -> tuple[float, float]:
    """World direction (y down) of a 0-based sector."""
    return math.cos(sector * SECTOR_ANGLE), -math.sin(sector * SECTOR_ANGLE)


def _sector_towards(origin: tuple[float, float], point: tuple[float, float]) -> int:
    return aim_sector(math.atan2(-(point[1] - origin[1]), point[0] - origin[0]))


class Navigator:
    def __init__(self, graphs: dict | None = None) -> None:
        # Shared with walkgraph's cache on purpose: floor learnt this session
        # is kept until the graph file changes.
        self._graphs = graphs if graphs is not None else walkgraph.load()
        self.reset()

    def reset(self) -> None:
        self._room: str | None = None
        self._last_position: tuple[float, float] | None = None
        self._last_move = 0        # 1-based movement applied last decision (0 = none or dash)
        self._last_intent = 0      # 1-based movement the policy asked for last decision
        self._last_button = IDLE   # an attack or dash locks movement briefly: no stall then
        self._route: list[tuple[float, float]] = []
        self._route_intent: int | None = None  # 0-based sector the route serves
        self.rerouted = False      # whether the last adjust changed the movement

    def adjust(self, action, obs: dict) -> np.ndarray:
        """Return the action to apply: `action` with its movement possibly re-routed."""
        action = np.asarray(action, dtype=np.int64)
        self.rerouted = False
        hero = obs.get("hero") or {}
        room = (obs.get("room") or {}).get("name")
        x, y = hero.get("x"), hero.get("y")
        if room is None or x is None or y is None:
            self._room, self._last_position, self._route = None, None, []
            return action
        position = (float(x), float(y))
        edges = self._graphs.setdefault(room, {})
        if room != self._room:
            self._room, self._last_position, self._route = room, None, []
            self._last_move, self._last_intent, self._last_button = 0, 0, IDLE
        elif self._last_position is not None:
            walkgraph.add_path(edges, [self._last_position, position])  # learn floor as we go

        intent = int(action[0])
        stalled = (self._last_move != 0 and self._last_button == IDLE and self._last_position is not None
                   and math.dist(position, self._last_position) < STALL_UNITS)
        applied = intent
        if intent == 0 or int(action[1]) == DASH:
            self._route = []
        else:
            sector = intent - 1
            on_route = (self._route and self._route_intent is not None
                        and _sector_gap(sector, self._route_intent) <= 1)
            if on_route:
                # A waypoint is done when reached, or when the hero is already
                # as close to the next one (a decision covers ~50 units, so
                # it can step past a waypoint without coming within reach).
                while self._route and (
                        math.dist(position, self._route[0]) < WAYPOINT_REACHED
                        or len(self._route) > 1
                        and math.dist(position, self._route[1]) <= math.dist(self._route[0], self._route[1])):
                    self._route.pop(0)
                if not self._route or stalled:
                    self._route = []  # finished, or the route itself is blocked: the policy's way again
                else:
                    applied = _sector_towards(position, self._route[0]) + 1
            else:
                self._route = []
            # Re-plan only when the policy still wants the way that just stalled.
            if not self._route and stalled and self._last_intent and _sector_gap(sector, self._last_intent - 1) <= 1:
                route = self._plan(edges, position, sector)
                if route:
                    self._route, self._route_intent = route, sector
                    applied = _sector_towards(position, route[0]) + 1
        self.rerouted = applied != intent
        self._last_position = position
        self._last_intent = intent
        self._last_button = int(action[1])
        self._last_move = 0 if int(action[1]) == DASH else applied
        out = action.copy()
        out[0] = applied
        return out

    def _plan(self, edges: dict, position: tuple[float, float], sector: int) -> list[tuple[float, float]]:
        dx, dy = _direction(sector)
        for distance in GOAL_DISTANCES:
            goal = (position[0] + dx * distance, position[1] + dy * distance)
            path = walkgraph.plan(edges, *position, *goal, goal_radius=GOAL_RADIUS, spacing=WAYPOINT_SPACING)
            if len(path) < 2:
                continue
            length = sum(math.dist(a, b) for a, b in zip([position, *path], path))
            if length > MAX_ROUTE_FACTOR * distance:
                continue
            waypoints = [p for p in path if math.dist(p, position) >= WAYPOINT_REACHED]
            if waypoints:
                return waypoints
        return []
