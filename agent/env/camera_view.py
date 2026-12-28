"""What the camera shows.

The bridge sends the place of the picture as `obs.view` (centre and half size
only, handoff 166). `rendered_view` is the same calculation from the
logging-only `info.camera`, for replays of older logs and for tests. The
policy never calls it.

Two filters share this module and err in opposite directions:

- `enemy_view` removes whole enemy rows outside a box padded outwards, so a
  drawn target is never lost. Experimental, off by default (handoff 107).
- `CueView` removes only the attack cues of enemies outside a box pulled
  inwards, so an undrawn wind-up is never used. Always on in the heuristic
  policy (handoff 162) and in `HistoryEncoder` (handoff 170). Positions stay:
  for the policy, `LastSeen` in last_seen.py sees to them next (handoff 234).

`ShotView` in shot_view.py is the third filter. It makes the rows of enemy
shots that should be on screen (handoff 168).
"""

import math

from .lightning import cue_box, in_box, picture

# RoomDataTartarus.lua specifies the ordinary chamber zooms. RunData.lua
# substitutes ZoomFractionSwitch only with console menus enabled. Asphodel
# combat rooms inherit BaseAsphodel's zoom in RoomDataAsphodel.lua.
ROOM_ZOOM = {
    **{f"A_Combat{room}": 0.95 for room in (
        "01", "04", "05", "06", "07", "08A", "08B", "09", "15", "17", "19", "21", "24",
    )},
    **{f"A_Combat{room}": 0.90 for room in ("03", "10", "11", "12", "16", "18", "20")},
    **{f"A_Combat{room}": 0.85 for room in ("02", "13", "14", "25")},
    **{f"B_Combat{room:02}": 0.88 for room in (*range(1, 11), 21, 22)},
}
# World half extents at unit zoom and an outward allowance for camera motion
# and sprites overlapping the frame edge. See docs/knowledge/camera_view.md.
HALF_WIDTH = 960.0
HALF_HEIGHT = 550.0
EDGE_MARGIN = 250.0


def half_extents(room: str) -> tuple[float, float] | None:
    zoom = ROOM_ZOOM.get(room)
    if zoom is None:
        return None
    return HALF_WIDTH / zoom, HALF_HEIGHT / zoom


def _point(unit: dict) -> tuple[float, float] | None:
    x, y = unit.get("x"), unit.get("y")
    if all(isinstance(value, (int, float)) and not isinstance(value, bool)
           and math.isfinite(value) for value in (x, y)):
        return x, y
    return None


def on_screen(hero: dict, room: str, unit: dict, *, margin: float = EDGE_MARGIN, view: dict | None = None) -> bool:
    """Keep a point inside the padded view or when the view is unknown.

    `view` is the bridge's picture. Without it the hero is taken as centre."""
    bounds = half_extents(room)
    centre, point = _point(hero), _point(unit)
    shown = picture(view)
    if bounds is not None and shown is not None:
        centre = shown[:2]
        # Zoom changes during a room. Never cull more than the room's own view.
        bounds = tuple(max(pair) for pair in zip(bounds, shown[2:]))
    if bounds is None or centre is None or point is None:
        return True
    return all(abs(value - origin) <= half + margin
               for value, origin, half in zip(point, centre, bounds))


def enemy_view(obs: dict) -> dict:
    """Withhold only enemy rows outside the model during ordinary combat."""
    room = obs.get("room") or {}
    name = room.get("name")
    if (name not in ROOM_ZOOM or room.get("combat") is not True or obs.get("loading")
            or obs.get("screen") not in (None, "InGameUI") or not obs.get("enemies")):
        return obs
    hero = obs.get("hero") or {}
    return {**obs, "enemies": [unit for unit in obs["enemies"]
                                 if on_screen(hero, name, unit, view=obs.get("view"))]}


# Drawn or exported only as part of an attack. Everything else in an enemy row
# (position, facing, health, pips) is left alone.
ATTACK_CUES = ("windup", "firedAgo", "beamFiredAgo", "leaping")
_LAUNCHES = ("firedAgo", "beamFiredAgo")
# A body reaches about this far from its ground point into the picture. It
# stands above that point, so below the bottom edge it shows from farther off.
# With the error of the picture's centre (up to 85, handoff 166).
_BODY, _BODY_BELOW = 165.0, 200.0
_INSET = 100.0  # what lies on the ground so far inside the picture shows, also with that error
_AGE_SLACK = 0.02  # ages are rounded to 0.01 s


def cue_in_view(box, point: tuple[float, float] | None) -> bool:
    """Whether a pose drawn at `point` can be read: inside the box from
    `cue_box`, the Fury lightning inset placed where the camera is.

    The sides and the bottom of the picture reach further, but a body stands
    above its ground point, so near the top edge the pose is cut off
    (docs/knowledge/camera_view.md, "Attack cues")."""
    return in_box(box, point)


def out_of_picture(shown, unit: dict) -> bool:
    """Whether nothing of a unit can be in `shown`, a picture (x, y, half width, half height)."""
    at = _point(unit)
    return at is not None and (
        abs(at[0] - shown[0]) > shown[2] + _BODY or at[1] < shown[1] - shown[3] - _BODY
        or at[1] > shown[1] + shown[3] + _BODY_BELOW)


def pictures(hero, view, last) -> list[tuple]:
    """What may be the picture now: a unit is out of it only if it is out of all of these.

    With the bridge's picture that is the one. The bridge sends none while the
    camera moves. Then the camera is somewhere between the last picture sent
    in this visit, `last`, and the hero, or held at the room's edge, so both
    boxes count. Taking a drawn enemy near him for one out of the picture is
    the dangerous error, and the wider answer never makes it. `cue_box` takes
    the stricter of the two for the same reason: there the error is to use a
    wind-up that was not drawn. Empty before the first picture: nothing can be
    told."""
    shown, before = picture(view), picture(last)
    if shown is not None:
        return [shown]
    if before is None:
        return []
    at = _point(hero or {})
    return [before] if at is None else [before, (*at, *before[2:])]


def _age(value) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


class CueView:
    """Withhold the attack cues a player could not have seen (handoff 162).

    One rule: an attack counts from when the player first saw it.

    - Out of view, a row keeps no attack cue.
    - A pose that was already running when its enemy came into view starts at
      age 0 there and advances normally. If the player saw that same pose
      earlier, it keeps the age it had for them.
    - A launch is an instant: its age passes only if the enemy was in view
      when it happened, also after leaving view and coming back.
    - An estimated Brimstone beam passes once its crystal has been in view
      while it fires, and then until it ends.

    - A trap's launch follows the same rule as an enemy's. A lit fuse passes
      once it has been in view while lit, and then until it is gone.

    An enemy not exported at the previous decision (a spawn, or the first
    decision in a room) did not walk into view, so its exported ages stand.
    Ages of unseen attacks are tracked here only to tell a new attack from
    the one before. They never reach the policy.
    """

    def __init__(self) -> None:
        self._visit = None
        self._reset()

    def _reset(self) -> None:
        self.box = None  # where a cue counts as seen, (left, right, top, bottom)
        self._shown: list = []     # what may be the picture now, see `pictures`
        self._shown_before: list = []  # and at the previous decision
        self._view = None          # the last picture the bridge sent in this visit
        self._inside: dict = {}    # id: in view at the previous decision
        self._outside: set = set()  # ids of enemies of which nothing is in the picture
        self._poses: dict = {}     # id: (name, exported age, unseen part of it or None if never seen)
        self._launches: dict = {}  # (id, field): (exported age, in view when it happened)
        self._beams: dict = {}     # id: exported age of the last seen beam
        self._lit: set = set()     # ids of breakables seen with a lit fuse
        self.lost = frozenset()    # `LastSeen.lost`: out of view, whatever has become of them since

    def lost_sight(self, ident) -> bool:
        """Whether that enemy is out of view, as far as the player can tell still there."""
        return ident in self.lost or self._inside.get(ident) is False

    def drawn(self, point, before=False) -> bool:
        """Whether a thing that lies at `point` shows, for certain, or would have
        at the decision before. Wider than the box for cues: only its place is
        asked, no pose has to be read."""
        shown = self._shown_before if before else self._shown
        return point is not None and bool(shown) and all(
            abs(point[0] - x) <= wide - _INSET and abs(point[1] - y) <= high - _INSET for x, y, wide, high in shown)

    def off_screen(self, ident) -> bool:
        """Whether nothing of that enemy can be in the picture: wider than
        `lost_sight`, which asks whether its cues can be read. False before
        the bridge's first picture of a visit; see `pictures`."""
        return ident in self.lost or ident in self._outside

    @property
    def pictured(self) -> bool:
        """Whether the bridge has sent a picture in this visit. Until then
        `LastSeen` lets every row pass, also of enemies he has never seen."""
        return self._view is not None

    def launch_seen(self, place) -> bool:
        """Whether a launch there counts as seen: within 800 by 400 of the picture's centre.

        The area the user allowed for shots that are reckoned from their launch
        (AGENTS.md, 27 December 2026). False before the first picture."""
        return bool(self._shown) and all(
            abs(place[0] - box[0]) <= 800 and abs(place[1] - box[1]) <= 400 for box in self._shown)

    def apply(self, obs: dict, elapsed: float = 0.0) -> dict:
        """`obs` without unseen cues; `elapsed` is game time since the last call."""
        room = obs.get("room") or {}
        visit = room.get("name"), room.get("depth")
        if visit != self._visit:
            self._visit = visit
            self._reset()
        self.box = box = cue_box(obs.get("hero"), obs.get("view"), self._view)
        self._shown_before = self._shown
        shown = self._shown = pictures(obs.get("hero"), obs.get("view"), self._view)
        if picture(obs.get("view")) is not None:
            self._view = obs["view"]
        inside, poses, launches, rows = {}, {}, {}, []
        self._outside = {enemy.get("id") for enemy in obs.get("enemies") or ()
                         if shown and all(out_of_picture(box, enemy) for box in shown)} - {None}

        def unseen_launches(unit, ident, seen, stayed):
            hidden = set()
            for key in _LAUNCHES:
                age = _age(unit.get(key))
                if age is None:
                    continue
                last = self._launches.get((ident, key)) if ident is not None else None
                fresh = last is None or self._renewed(age, last[0], elapsed)
                known = stayed if fresh else last[1]
                if ident is not None:
                    launches[ident, key] = age, known
                if not (seen and known):
                    hidden.add(key)
            return hidden

        for enemy in obs.get("enemies") or ():
            ident = enemy.get("id")
            seen = cue_in_view(box, _point(enemy))
            stayed = seen and self._inside.get(ident, True)
            if ident is not None:
                inside[ident] = seen
            hidden = set() if seen else {key for key in ATTACK_CUES if key in enemy}
            pose = self._pose(ident, enemy.get("windup"), seen, stayed, elapsed, poses)
            hidden |= unseen_launches(enemy, ident, seen, stayed)
            if hidden or pose is not enemy.get("windup"):
                enemy = {key: value for key, value in enemy.items() if key not in hidden}
                if "windup" in enemy:
                    enemy["windup"] = pose
            rows.append(enemy)
        traps = []
        for trap in obs.get("traps") or ():
            ident = ("trap", trap["id"]) if trap.get("id") is not None else None  # apart from enemy ids
            seen = cue_in_view(box, _point(trap))
            stayed = seen and self._inside.get(ident, True)
            if ident is not None:
                inside[ident] = seen
            hidden = unseen_launches(trap, ident, seen, stayed)
            traps.append({key: value for key, value in trap.items() if key not in hidden} if hidden else trap)
        lit, breakables = set(), []
        for unit in obs.get("breakables") or ():
            if unit.get("fusing"):
                ident = unit.get("id")
                if ident in self._lit or cue_in_view(box, _point(unit)):
                    lit.add(ident)
                else:
                    unit = {key: value for key, value in unit.items() if key != "fusing"}
            breakables.append(unit)
        self._inside, self._poses, self._launches, self._lit = inside, poses, launches, lit - {None}
        beams = self._drawn_beams(box, obs.get("beams") or (), elapsed)
        # Same objects when nothing is withheld, so an ordinary frame is untouched.
        changed = {}
        for name, kept in (("enemies", rows), ("traps", traps), ("breakables", breakables)):
            if any(new is not old for new, old in zip(kept, obs.get(name) or ())):
                changed[name] = kept
        if len(beams) != len(obs.get("beams") or ()):
            changed["beams"] = beams
        return {**obs, **changed} if changed else obs

    @staticmethod
    def _renewed(age: float, last: float, elapsed: float) -> bool:
        """A new attack: its age fell, or a long gap hid the fall."""
        return age < last - _AGE_SLACK or age < last + 0.8 * elapsed - 0.1

    def _pose(self, ident, windup, seen, stayed, elapsed, poses):
        age = _age((windup or {}).get("ago"))
        if not windup or age is None:
            return windup
        name, last = windup.get("name"), self._poses.get(ident)
        unseen = None
        if last is not None and last[0] == name and not self._renewed(age, last[1], elapsed):
            unseen = last[2]
        if unseen is None and seen:
            unseen = 0.0 if stayed else age
        if ident is not None:
            poses[ident] = name, age, unseen
        if seen and unseen:
            # `late` tells a site that measures the whole pose that it can't.
            return {**windup, "ago": round(max(0.0, age - unseen), 3), "late": True}
        return windup

    def _drawn_beams(self, box, beams, elapsed) -> list[dict]:
        """Estimated rows whose launch or beam was in view; drawn rows as they are."""
        kept, live = [], {}
        for row in beams:
            if row.get("est") is True:
                ident, age = row.get("id"), _age(row.get("firedAt"))
                last = self._beams.get(ident)
                known = last is not None and age is not None and not self._renewed(age, last, elapsed)
                if not (known or cue_in_view(box, _point(row))):
                    continue
                live[ident] = age if age is not None else 0.0
            kept.append(row)
        self._beams = live
        return kept


_DEFAULT_SETTLE = 0.3  # the bridge's assumption for a request without Duration


def _nearest_on_edges(aim, points):
    """The nearest point of a closed polygon's edges, and whether `aim` is inside (even-odd)."""
    x, y = aim
    inside, best, distance = False, aim, math.inf
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        if (ay >= y) != (by >= y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        along = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0.0
        near = ax + along * dx, ay + along * dy
        gap = math.dist(aim, near)
        if gap < distance:
            best, distance = near, gap
    return best, inside


def clamp_centre(aim, points, soft: float, half) -> tuple[float, float]:
    """The engine's camera centre for the point it follows (Camera::ApplyClamp)."""
    if len(points) <= 2:
        low, high = ([pick(axis) for axis in zip(*points)] for pick in (min, max))
        if low[0] == high[0] or low[1] == high[1]:
            return aim
        # In this order: a region smaller than the picture gives its far side.
        nearest = tuple(min(max(value, a + size), b - size) for value, a, b, size in zip(aim, low, high, half))
    else:
        nearest, inside = _nearest_on_edges(aim, points)
        if inside:
            return aim
    if soft <= 0:
        return nearest
    return tuple(value + soft * (to - value) for value, to in zip(aim, nearest))


def rendered_view(camera: dict | None, hero: dict | None) -> dict | None:
    """`obs.view` rebuilt from `info.camera`, or None where the bridge sends none.

    For scoring and tests of logs older than handoff 166 only: `info` never
    reaches the policy. Keep it equal to `cameraView` in mod/AgentBridge.lua."""
    camera = camera or {}
    kind = camera.get("position")
    request, clamp = camera.get(kind) if kind in ("lock", "pan") else None, camera.get("clamp") or {}
    zoom, width, height, now = (_age(camera.get(key)) for key in ("zoom", "width", "height", "time"))
    if not request or not zoom or zoom <= 0 or None in (width, height, now):
        return None
    ids = request["Ids"] if request.get("Ids") is not None else [request.get("Id")]
    if len(ids) != 1 or request.get("OffsetX", 0) != 0 or request.get("OffsetY", 0) != 0:
        return None
    if now < request.get("time", math.inf) + request.get("Duration", _DEFAULT_SETTLE):
        return None
    if ids[0] == camera.get("heroId"):
        aim = _point(hero or {})
    else:  # a pan can leave the camera where the target was
        aim = _point((camera.get("targets") or [{}])[0]) if kind == "lock" else None
    points = [_point(row or {}) for row in clamp.get("points") or ()]
    if (aim is None or None in points or clamp.get("command") != "SetCameraClamp" or len(points) < 2
            or len(points) != len(clamp.get("Ids") or ())):
        return None
    soft = _age((camera.get("softClamp") or clamp).get("SoftClamp")) or 0
    half = tuple(math.floor(size / zoom) * 0.5 for size in (width, height))
    x, y = clamp_centre(aim, points, soft, half)
    return {"x": round(x, 1), "y": round(y, 1), "halfWidth": half[0], "halfHeight": half[1]}
