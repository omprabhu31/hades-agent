"""The way through the Temple of Styx and out of a won run (handoff 236).

Room names, object places and use ranges come from the game's own scripts,
object data and maps, cited in collab/handoffs/236-styx-route.md. What he knows
about the state of a run comes from the screen only: the rooms he has been in,
the doors that are lit, the characters and the menus he sees.
"""
import copy
from collections import deque
import math

from agent.bridge import OLD_PAUSE_SPEED, PAUSE_SPEED
from agent.macro import characters, planner

HUB, SACK_ROOM, BOSS, INTRO = "D_Hub", "D_Reprieve01", "D_Boss01", "D_Intro"
SURFACE, SURFACE_STORY = "E_Intro", "E_Story01"
FIRST_BOAT = "Return01"
BOAT_ROOMS = frozenset(f"Return{i:02d}" for i in range(1, 7))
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

# 1920x1080 UI: the close buttons (RunClearScreen.lua:36-45, StoreScripts.lua:523-525,
# MetaUpgrades.lua). These screens block the pause menu (UIScripts.lua:2486).
RUN_CLEAR_CLOSE = (1600, 990)
# A click goes to whatever window lies on top, and in live125 a small floating bar
# of another app lay over this button's upper half: 68 clicks went to it (314).
# So its lower edge first (it is a circle of radius 33), the middle last.
RUN_CLEAR_CLICKS = ((1600, 1015), (1580, 1010), (1620, 1010), RUN_CLEAR_CLOSE)
BLOCKING_SCREENS = {RUN_CLEAR: RUN_CLEAR_CLOSE, "Store": (960, 980), PACT: (520, 996), "TraitTrayScreen": None,
                    "SellTraitMenu": None, "Codex": (960, 1020)}
SACK = (7554.0, 8013.0)  # its place on the map of the sack room
MAX_HEART_WALKS = 3
# Half width and height round the picture's centre in which the mod sends
# characters (PictureHalfWidth and PictureHalfHeight in mod/AgentBridge.lua).
PICTURE_HALF = (800.0, 400.0)
ATTACH_FRESH_S = 2.0  # frames older than this belong to a stream that has stopped
PACT_START = (1260, 996)  # 1920x1080 UI: starts the escape; the ranks are never touched


def on_route(name):
    """The Temple and the surface: a failure here gives up the run, not the session."""
    return (name or "").startswith("D_") or on_surface(name)


def on_surface(name):
    """After Hades. "Return01" to "06" are the boat ride home with Persephone."""
    return (name or "").startswith("E_") or on_boat(name)


def on_boat(name):
    return name in BOAT_ROOMS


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
    """Whether the mod would send a character standing there: inside its inset
    of the picture. Never while the picture is unknown (a camera move): a box
    round the hero can reach beyond what is drawn then."""
    from agent.env.lightning import cue_box, in_box, picture  # agent.env imports this package

    return picture(obs.get("view")) is not None and in_box(cue_box(None, obs["view"], half=PICTURE_HALF), (x, y))


def visible_characters(obs):
    """The rows of characters in the picture or with a drawn prompt."""
    if characters.wide_room(obs) and (obs.get("room") or {}).get("name"):
        return characters.visible(obs)
    return [row for row in obs.get("npcs") or () if row.get("x") is not None and row.get("y") is not None
            and (row.get("usePrompt") or in_picture(obs, row["x"], row["y"]))]


def character(obs, kind, place, limit):
    """The row of a character he can see: by his looks, else (older mod) by where he stands."""
    rows = visible_characters(obs)
    named = [row for row in rows if row.get("kind") == kind]
    return named[0] if named else _nearest([row for row in rows if not row.get("kind")], place, limit)


def cerberus(obs):
    return character(obs, "cerberus", CERBERUS, CERBERUS_NEAR)


def persephone(obs):
    return character(obs, "persephone", PERSEPHONE, PERSEPHONE_NEAR)


def _in_house(obs):
    return bool((obs.get("room") or {}).get("house") or obs.get("house"))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class Fairness:
    """Whether an escape was played by the rules of a milestone: normal speed,
    God Mode off, Heat 0. `note` has to see every frame of the bridge in order.
    What spoils the escape once spoils it to the end: a breach of the rules, a
    frame that does not tell, or a missing frame. Logging only."""

    def __init__(self):
        self.from_house, self.spoiled, self.rules = False, set(), None
        self.first = None  # the first offence: its reason, field, frame and room
        self.missing = self.pauses = 0
        self._frame, self._was_paused = None, False

    def attach(self, bridge, now, paused=lambda: False):
        """See every frame of `bridge` from now on. When he is in the House or
        has only just left it, the frames already read since then count too."""
        latest = bridge.latest_obs  # reads what is waiting, before the callback is set
        if latest is not None and now - (latest.t or 0.0) <= ATTACH_FRESH_S:
            recent = list(getattr(bridge, "recent_observations", lambda: (latest,))())
            home = [i for i, message in enumerate(recent) if _in_house((message.data or {}).get("obs") or {})]
            for message in recent[home[-1]:] if home else ():
                self.note(message, paused())
        bridge.on_observation = lambda message: self.note(message, paused())

    def _spoil(self, reason, field, message, room):
        self.spoiled.add(reason)
        if self.first is None:
            self.first = {"reason": reason, "field": field, "frame": message.frame, "room": room.get("name")}

    def note(self, message, paused=False):
        """`paused`: an interruption pause is on. It slows the game to
        PAUSE_SPEED (an older mod to 0.1) and sends no input: no breach then."""
        data = message.data or {}
        obs, frame = data.get("obs") or {}, message.frame
        room = obs.get("room") or {}
        last, self._frame = self._frame, frame
        if _in_house(obs):
            self.from_house, self.spoiled, self.first = True, set(), None
            self.missing = self.pauses = 0
            self._was_paused = paused
            return
        self.pauses += paused and not self._was_paused
        self._was_paused = paused
        if frame is None or last is not None and frame != last + 1:
            self.missing += 1
            self._spoil("missing_frames", "frame", message, room)
        if obs.get("loading") or obs.get("screen") == "LoadScreen":
            return  # nothing is played
        speed, run = data.get("speed"), (data.get("info") or {}).get("run") or {}
        god_mode, level, heat = run.get("godMode"), run.get("godModeLevel"), run.get("heat")
        # Between runs the mod says so and sends no rules; what it does send still counts.
        live = obs.get("inRun") is not False
        if live:
            self.rules = {"god_mode": god_mode, "god_mode_raw": run.get("godModeRaw"), "god_mode_level": level,
                          "heat": heat}
        for field, known in (("speed", _number(speed)), ("godMode", not live or isinstance(god_mode, bool)),
                             ("heat", not live or _number(heat))):
            if not known:
                self._spoil("unknown", field, message, room)
        if _number(speed) and speed != 1.0 and not (paused and speed in (PAUSE_SPEED, OLD_PAUSE_SPEED)):
            self._spoil("speed", "speed", message, room)
        if god_mode is True or level is not None:
            self._spoil("god_mode", "godMode" if god_mode is True else "godModeLevel", message, room)
        if _number(heat) and heat != 0:
            self._spoil("heat", "heat", message, room)

    def record(self, message, defeated):
        speed = (getattr(message, "data", None) or {}).get("speed")
        rules = self.rules or {"god_mode": None, "god_mode_raw": None, "god_mode_level": None, "heat": None}
        return {"speed": speed, **rules, "hades_defeated": defeated, "seen_from_house": self.from_house,
                "spoiled": sorted(self.spoiled), "first_offence": self.first, "gaps": self.missing, "pauses": self.pauses,
                "counts_as_milestone": bool(defeated and self.from_house and not self.spoiled and speed == 1.0
                                            and rules["god_mode"] is False and rules["heat"] == 0)}


class StyxRun:
    """What the runner remembers of one escape: the sack, Cerberus, the end."""

    def __init__(self):
        self.fair = Fairness()  # fed by the bridge itself, frame by frame
        self.reset()

    def reset(self):
        self.sack = self.talked = self.hub_logged = self.cleared = self.heart_tried = self.defeated = False
        self.tries, self._visit = 0, None
        self._cerberus_seen = self._sack_seen = self._heart_sought = False
        self.end_presses = self.heart_walks = 0

    def observe(self, obs):
        room = obs.get("room") or {}
        name = room.get("name")
        if _in_house(obs):
            self.reset()
            return
        if not name or obs.get("screen") == "LoadScreen":
            return
        visit = name, room.get("depth")
        if visit != self._visit:
            # The Heart is used up once he is in the wing, not by a failed walk.
            self.heart_tried |= self._heart_sought and self._visit is not None and self._visit[0] == HUB
            self._visit, self.tries = visit, 0
            self._cerberus_seen = self._sack_seen = self._heart_sought = False
        if name == HUB:
            self._cerberus_seen |= cerberus(obs) is not None
        if name == SACK_ROOM:
            # That room's exit stays shut until the sack is taken.
            self.sack |= any(door.get("lit") for door in obs.get("doors") or ())
            # A partial list still shows what lies there, but not what has gone.
            if obs.get("pickups") is not None:
                lying = _nearest([row for row in obs["pickups"] if row.get("blocking")], SACK, 100.0) is not None
                self.sack |= self._sack_seen and not lying and obs.get("pickupsComplete") is not False
                self._sack_seen |= lying
        # In the later story he lets his son pass: no fight, no run-clear screen.
        if name == BOSS:
            self.defeated |= bool(room.get("combat")) or RUN_CLEAR in (obs.get("screens") or ())

    def wants_cerberus(self, obs):
        """Hand the sack over first: he stands in the way of the last door."""
        room, doors = obs.get("room") or {}, obs.get("doors") or ()
        if room.get("name") != HUB or room.get("combat") or not doors or self.tries >= MAX_CERBERUS_TRIES:
            return False
        last = [door for door in doors if door.get("id") == LAST_DOOR]
        if self.talked and len(last) == len(doors):
            return False  # the hand-over shuts every other door
        if last and self._cerberus_seen and cerberus(obs) is None and in_picture(obs, *CERBERUS):
            return False  # he stood there in this visit and has gone: he has been fed
        return self.sack or any(door.get("lit") for door in last)

    def heart_wing(self, obs):
        """The id of a wing to do before Cerberus, once an escape: badly hurt,
        with the sack in hand and a Centaur Heart over a lit door. A Heart also
        heals what it adds. Not a marked wing: its mini-boss costs more."""
        hero = obs.get("hero") or {}
        hp, most = hero.get("hp"), hero.get("maxHp")
        if (self.heart_tried or self.heart_walks >= MAX_HEART_WALKS or not self.sack or (obs.get("room") or {}).get("name") != HUB
                or hp is None or not most or hp / most > BADLY_HURT):
            return None
        return next((door.get("id") for door in obs.get("doors") or () if door.get("lit")
                     and door.get("reward") == HEART and not door.get("mark")), None)

    def seek_heart(self, wing):
        """He sets out for the wing `heart_wing` named, or for none."""
        self._heart_sought = wing is not None
        self.heart_walks += self._heart_sought

    def cerberus_tried(self, talked):
        self.tries += 1
        self.talked |= bool(talked)
