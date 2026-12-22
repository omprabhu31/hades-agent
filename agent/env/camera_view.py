"""What the camera shows, estimated from the hero's position.

Two filters share this module and err in opposite directions:

- `enemy_view` removes whole enemy rows outside a box padded outwards, so a
  drawn target is never lost. Experimental, off by default (handoff 107).
- `CueView` removes only the attack cues of enemies outside a box pulled
  inwards, so an undrawn wind-up is never used. Always on in the heuristic
  policy (handoff 162). Positions stay.
"""

import math

from .lightning import CAMERA_HALF_HEIGHT, CAMERA_HALF_WIDTH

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


def on_screen(hero: dict, room: str, unit: dict, *, margin: float = EDGE_MARGIN) -> bool:
    """Keep a point inside the padded view or when the view is unknown."""
    bounds = half_extents(room)
    centre, point = _point(hero), _point(unit)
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
    return {**obs, "enemies": [unit for unit in obs["enemies"] if on_screen(hero, name, unit)]}


# Drawn or exported only as part of an attack. Everything else in an enemy row
# (position, facing, health, pips) is left alone.
ATTACK_CUES = ("windup", "firedAgo", "beamFiredAgo", "leaping")
_LAUNCHES = ("firedAgo", "beamFiredAgo")
_AGE_SLACK = 0.02  # ages are rounded to 0.01 s


def cue_in_view(hero: tuple[float, float] | None, point: tuple[float, float] | None) -> bool:
    """Whether a pose drawn at `point` can be read: the Fury lightning inset.

    The sides and the bottom of the picture reach further, but a body stands
    above its ground point, so near the top edge the pose is cut off
    (docs/knowledge/camera_view.md, "Attack cues")."""
    return (hero is not None and point is not None
            and abs(point[0] - hero[0]) <= CAMERA_HALF_WIDTH
            and abs(point[1] - hero[1]) <= CAMERA_HALF_HEIGHT)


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

    An enemy not exported at the previous decision (a spawn, or the first
    decision in a room) did not walk into view, so its exported ages stand.
    Ages of unseen attacks are tracked here only to tell a new attack from
    the one before. They never reach the policy.
    """

    def __init__(self) -> None:
        self._visit = None
        self._reset()

    def _reset(self) -> None:
        self._inside: dict = {}    # id: in view at the previous decision
        self._poses: dict = {}     # id: (name, exported age, unseen part of it or None if never seen)
        self._launches: dict = {}  # (id, field): (exported age, in view when it happened)
        self._beams: dict = {}     # id: exported age of the last seen beam

    def lost_sight(self, ident) -> bool:
        """Whether that enemy is still there but out of view."""
        return self._inside.get(ident) is False

    def apply(self, obs: dict, elapsed: float = 0.0) -> dict:
        """`obs` without unseen cues; `elapsed` is game time since the last call."""
        room = obs.get("room") or {}
        visit = room.get("name"), room.get("depth")
        if visit != self._visit:
            self._visit = visit
            self._reset()
        hero = _point(obs.get("hero") or {})
        inside, poses, launches, rows = {}, {}, {}, []
        for enemy in obs.get("enemies") or ():
            ident = enemy.get("id")
            seen = cue_in_view(hero, _point(enemy))
            stayed = seen and self._inside.get(ident, True)
            if ident is not None:
                inside[ident] = seen
            hidden = set() if seen else {key for key in ATTACK_CUES if key in enemy}
            pose = self._pose(ident, enemy.get("windup"), seen, stayed, elapsed, poses)
            for key in _LAUNCHES:
                age = _age(enemy.get(key))
                if age is None:
                    continue
                last = self._launches.get((ident, key))
                fresh = last is None or self._renewed(age, last[0], elapsed)
                known = stayed if fresh else last[1]
                launches[ident, key] = age, known
                if not (seen and known):
                    hidden.add(key)
            if hidden or pose is not enemy.get("windup"):
                enemy = {key: value for key, value in enemy.items() if key not in hidden}
                if "windup" in enemy:
                    enemy["windup"] = pose
            rows.append(enemy)
        self._inside, self._poses, self._launches = inside, poses, launches
        beams = self._drawn_beams(hero, obs.get("beams") or (), elapsed)
        # Same objects when nothing is withheld, so an ordinary frame is untouched.
        changed = {}
        if any(new is not old for new, old in zip(rows, obs.get("enemies") or ())):
            changed["enemies"] = rows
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

    def _drawn_beams(self, hero, beams, elapsed) -> list[dict]:
        """Estimated rows whose launch or beam was in view; drawn rows as they are."""
        kept, live = [], {}
        for row in beams:
            if row.get("est") is True:
                ident, age = row.get("id"), _age(row.get("firedAt"))
                last = self._beams.get(ident)
                known = last is not None and age is not None and not self._renewed(age, last, elapsed)
                if not (known or cue_in_view(hero, _point(row))):
                    continue
                live[ident] = age if age is not None else 0.0
            kept.append(row)
        self._beams = live
        return kept
