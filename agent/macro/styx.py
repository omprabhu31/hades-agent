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
HEART = "RoomRewardMaxHealthDrop"
BADLY_HURT = 0.45  # the rules' own emergency mark
MAX_FLOOD_CELLS = 20000  # the largest Temple map has under 5000 free cells
SLOW_WALK = 115.0  # world units per second on the road the first time

RUN_CLEAR_CLOSE = (1600, 990)  # 1920x1080 UI: the close button
PACT_START = (1260, 996)  # 1920x1080 UI: starts the escape; the ranks are never touched


def on_route(name):
    """The Temple and the surface: a failure here gives up the run, not the session."""
    return (name or "").startswith(("D_", "E_", "Return"))


def on_surface(name):
    """After Hades. "Return01" to "06" are the boat ride home with Persephone."""
    return (name or "").startswith(("E_", "Return"))


def on_boat(name):
    return (name or "").startswith("Return")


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


def in_picture(obs, x, y):
    """Whether a place is on the screen, by the bridge's picture or, while that
    is unknown, by the box round the hero that is always shown."""
    from agent.env.lightning import cue_box, in_box  # agent.env imports this package

    box = cue_box(obs.get("hero"), obs.get("view"))
    return box is not None and in_box(box, (x, y))


def character(obs, kind, place, limit):
    """The row of a character he can see: by his looks, else (older mod) by where he stands."""
    rows = [row for row in obs.get("npcs") or () if row.get("x") is not None and row.get("y") is not None
            and (row.get("usePrompt") or in_picture(obs, row["x"], row["y"]))]
    named = [row for row in rows if row.get("kind") == kind]
    return named[0] if named else _nearest([row for row in rows if not row.get("kind")], place, limit)


def cerberus(obs):
    return character(obs, "cerberus", CERBERUS, CERBERUS_NEAR)


def persephone(obs):
    return character(obs, "persephone", PERSEPHONE, PERSEPHONE_NEAR)


class Fairness:
    """Whether an escape was played by the rules of a milestone: normal speed,
    God Mode off, Heat 0. What spoils it once spoils it to the end, and what
    is not known never counts. Logging only."""

    def __init__(self):
        self.reset(False)

    def reset(self, from_house):
        self.from_house, self.spoiled = from_house, set()
        self._pauses, self._slow_ok = 0, False

    def note(self, message, pauses=0):
        """Look at one bridge message of the escape. An interruption pause runs
        the game at 0.1 with no input: its last frames may still be read."""
        data = getattr(message, "data", None) or {}
        if not ((data.get("obs") or {}).get("room") or {}).get("name"):
            return
        if pauses != self._pauses:
            self._pauses, self._slow_ok = pauses, True
        speed, run = data.get("speed"), (data.get("info") or {}).get("run") or {}
        if speed is not None and not (self._slow_ok and speed == 0.1):
            self._slow_ok = False
            if speed != 1.0:
                self.spoiled.add("speed")
        if run.get("godMode") is True:
            self.spoiled.add("god_mode")
        if run.get("heat"):
            self.spoiled.add("heat")

    def record(self, message, defeated):
        data = getattr(message, "data", None) or {}
        run = (data.get("info") or {}).get("run") or {}
        speed, god_mode, heat = data.get("speed"), run.get("godMode"), run.get("heat")
        return {"speed": speed, "god_mode": god_mode, "heat": heat, "hades_defeated": defeated,
                "seen_from_house": self.from_house, "spoiled": sorted(self.spoiled), "pauses": self._pauses,
                "counts_as_milestone": (defeated and self.from_house and not self.spoiled and speed == 1.0
                                        and god_mode is False and heat == 0 and heat is not False)}


class StyxRun:
    """What the runner remembers of one escape: the sack, Cerberus, the end."""

    def __init__(self):
        self.fair = Fairness()
        self.reset(False)

    def reset(self, from_house=True):
        self.sack = self.talked = self.hub_logged = self.cleared = self.heart_tried = self.defeated = False
        self.tries, self._visit, self._in_sack_room = 0, None, False
        self.end_presses = 0
        self.fair.reset(from_house)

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
        # In the later story he lets his son pass: no fight, no run-clear screen.
        self.defeated |= (name == BOSS and bool(room.get("combat"))) or RUN_CLEAR in (obs.get("screens") or ())

    def wants_cerberus(self, obs):
        """Hand the sack over first: he stands in the way of the last door."""
        room, doors = obs.get("room") or {}, obs.get("doors") or ()
        if room.get("name") != HUB or room.get("combat") or not doors or self.tries >= MAX_CERBERUS_TRIES:
            return False
        last = [door for door in doors if door.get("id") == LAST_DOOR]
        if self.talked and len(last) == len(doors):
            return False  # the hand-over shuts every other door
        if last and cerberus(obs) is None and in_picture(obs, *CERBERUS):
            return False  # his place is in view and empty: he has been fed already
        return self.sack or any(door.get("lit") for door in last)

    def heart_wing(self, obs):
        """The id of a wing to do before Cerberus, once an escape: badly hurt,
        with the sack in hand and a Centaur Heart over a lit door. A Heart also
        heals what it adds. Not a marked wing: its mini-boss costs more."""
        hero = obs.get("hero") or {}
        hp, most = hero.get("hp"), hero.get("maxHp")
        if (self.heart_tried or not self.sack or (obs.get("room") or {}).get("name") != HUB
                or hp is None or not most or hp / most > BADLY_HURT):
            return None
        return next((door.get("id") for door in obs.get("doors") or () if door.get("lit")
                     and door.get("reward") == HEART and not door.get("mark")), None)

    def cerberus_tried(self, talked):
        self.tries += 1
        self.talked |= bool(talked)
