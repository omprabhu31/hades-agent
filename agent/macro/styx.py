"""The way through the Temple of Styx and out of a won run (handoff 236).

Room names, object places and use ranges come from the game's own scripts,
object data and maps, cited in collab/handoffs/236-styx-route.md. What he knows
about the state of a run comes from the screen only: the rooms he has been in,
the doors that are lit, the characters and the menus he sees.
"""
import copy
from collections import deque
import math

from agent.macro import planner

HUB, SACK_ROOM, BOSS, INTRO = "D_Hub", "D_Reprieve01", "D_Boss01", "D_Intro"
SURFACE, SURFACE_STORY = "E_Intro", "E_Story01"
RUN_CLEAR, PACT = "RunClear", "ShrineUpgrade"

LAST_DOOR = 547460
CERBERUS = (10771.0, 6885.0)  # map place of the character
CERBERUS_USE, CERBERUS_REACH = (-110.0, 0.0), 320.0
CERBERUS_NEAR = 400.0  # a character this near that place is Cerberus, not Charon at the shop
CERBERUS_BLOCKER = 551569  # the tile the game removes with him
MAX_CERBERUS_TRIES = 4  # per visit to the hub

# Doors whose anchor lies deep in the wall, but whose own use range is long.
FAR_EXITS = frozenset({INTRO, BOSS})

# Rooms cut in two by a pit: places to dash from, and the way to dash (map
# orientation, y grows downwards). On the room maps every dash of 250 to 400
# units from there lands on the far bank.
PITS = {
    "D_Mini08": (((7262.5, 8562.5), (7312.5, 8587.5)), (1.0, -1.0)),
    "D_Mini10": (((7462.5, 7987.5), (7437.5, 8012.5)), (-1.0, -1.0)),
}

# The road out of the underworld, along free cells of the rooms' maps.
ROADS = {
    SURFACE: ((9488.0, 13912.0), (9688.0, 13638.0), (9688.0, 13338.0), (9712.0, 13238.0), (9812.0, 13188.0),
              (9962.0, 13162.0), (11438.0, 12962.0)),
    SURFACE_STORY: ((7988.0, 16188.0), (8838.0, 15812.0)),
}
PERSEPHONE = (8842.0, 15824.0)
PERSEPHONE_NEAR = 600.0
MAX_FLOOD_CELLS = 20000  # the largest Temple map has under 5000 free cells
SLOW_WALK = 115.0  # world units per second on the road the first time

RUN_CLEAR_CLOSE = (1600, 990)  # 1920x1080 UI: the close button
PACT_START = (1260, 996)  # 1920x1080 UI: starts the escape; the ranks are never touched


def on_route(name):
    """The Temple and the surface: a failure here gives up the run, not the session."""
    return (name or "").startswith(("D_", "E_"))


def on_surface(name):
    return (name or "").startswith("E_")


def door_use(room, door_id):
    """(offset x, offset y, use range) of a Styx door, in map orientation."""
    if room == HUB:
        return (0.0, 0.0, 250.0) if door_id == LAST_DOOR else (0.0, -50.0, 170.0)
    if room == INTRO:
        return 0.0, 175.0, 400.0
    if room == BOSS:
        return 0.0, 175.0, 300.0
    if (room or "").startswith("D_Mini") and not room.startswith("D_MiniBoss"):
        return 0.0, 0.0, 170.0
    if (room or "").startswith("D_"):
        return 0.0, 0.0, 200.0
    return None


def open_hub(grid):
    """The hub's map without the tile that goes away with Cerberus."""
    if not hasattr(grid, "_without_cerberus"):
        geometry = copy.deepcopy(grid.geometry)
        found = False
        for key in ("gap_polygons", "blocking_polygons"):
            kept = [row for row in geometry.get(key, ()) if row.get("id") != CERBERUS_BLOCKER]
            found |= len(kept) != len(geometry.get(key, ()))
            geometry[key] = kept
        geometry.pop("planner_raster", None)
        geometry.pop("gap_floor", None)
        grid._without_cerberus = planner.RoomGrid(geometry) if found else grid
    return grid._without_cerberus


def reachable_cells(blocked, start):
    """The free cells connected to `start`, or to the nearest free cell when he
    stands against a wall. Bounded: a map with a hole in its walls leaks."""
    cx, cy = planner.cell_at(*start)
    first = min(((cx + i, cy + j) for i in range(-3, 4) for j in range(-3, 4) if (cx + i, cy + j) not in blocked),
                key=lambda cell: math.dist(planner.centre(cell), start), default=None)
    if first is None:
        return set()
    seen, queue = {first}, deque([first])
    while queue and len(seen) < MAX_FLOOD_CELLS:
        x, y = queue.popleft()
        for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if cell not in blocked and cell not in seen:
                seen.add(cell)
                queue.append(cell)
    return seen


def stand_points(blocked, start, use, reach, count=3):
    """Up to `count` places he can walk to from which the prompt shows, nearest it first."""
    near = sorted((math.dist(planner.centre(cell), use), planner.centre(cell))
                  for cell in reachable_cells(blocked, start)
                  if math.dist(planner.centre(cell), use) <= 0.75 * reach)
    points = []
    for _, point in near:
        if all(math.dist(point, other) >= 2 * planner.CELL for other in points):
            points.append(point)
            if len(points) == count:
                break
    return points


def _nearest(rows, place, limit):
    rows = [row for row in rows or () if row.get("x") is not None and row.get("y") is not None]
    row = min(rows, key=lambda row: math.dist((row["x"], row["y"]), place), default=None)
    return row if row is not None and math.dist((row["x"], row["y"]), place) <= limit else None


def character(obs, kind, place, limit):
    """The row of a character by what he looks like, else (older mod) by where he stands."""
    rows = obs.get("npcs") or ()
    named = [row for row in rows if row.get("kind") == kind]
    return named[0] if named else _nearest([row for row in rows if not row.get("kind")], place, limit)


def persephone(obs):
    return character(obs, "persephone", PERSEPHONE, PERSEPHONE_NEAR)


def clear_record(info, speed):
    """What a win is worth: only at normal speed, without God Mode, at Heat 0.

    An unknown value never counts. `info` is the mod's logging-only part."""
    run = (info or {}).get("run") or {}
    god_mode, heat = run.get("godMode"), run.get("heat")
    return {"speed": speed, "god_mode": god_mode, "heat": heat,
            "counts_as_milestone": speed == 1.0 and god_mode is False and heat == 0}


class StyxRun:
    """What the runner remembers of one escape: the sack, Cerberus, the end."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.sack = self.talked = self.hub_logged = self.cleared = False
        self.tries, self._visit, self._in_sack_room = 0, None, False
        self.end_presses = 0

    def observe(self, obs):
        room = obs.get("room") or {}
        name = room.get("name")
        if room.get("house") or obs.get("house"):
            self.reset()
            return
        if not name or obs.get("screen") == "LoadScreen":
            return
        visit = name, room.get("depth")
        if visit != self._visit:
            self._visit, self.tries = visit, 0
            # That room's exit stays shut until the sack is taken.
            self.sack |= self._in_sack_room and name == HUB
        self._in_sack_room = name == SACK_ROOM
        if name == SACK_ROOM and any(door.get("lit") for door in obs.get("doors") or ()):
            self.sack = True

    def wants_cerberus(self, obs):
        """Hand the sack over first: he stands in the way of the last door.

        The game has no wing with healing as its reward, so there is nothing to
        wait for once he has the sack; the shop came before this."""
        room, doors = obs.get("room") or {}, obs.get("doors") or ()
        if room.get("name") != HUB or room.get("combat") or not doors or self.tries >= MAX_CERBERUS_TRIES:
            return False
        exits = [door for door in doors if door.get("reward") == "BiomeExit"]
        if self.talked and len(exits) == len(doors):
            return False  # the hand-over shuts every other door
        return self.sack or any(door.get("lit") for door in exits)

    def cerberus_tried(self, talked):
        self.tries += 1
        self.talked |= bool(talked)
