"""Enemies out of the picture are where the hero last saw them (handoff 234).

`LastSeen` rewrites the enemies' rows once, right after `CueView`, before the
policy decides on anything (AGENTS.md hard rule 5):

- An enemy in the picture keeps its row. The box is the wide one of
  `CueView.off_screen`, so a step over the picture's edge changes nothing.
- One that has left it keeps a row with the place and the health he last saw,
  marked `lastSeen`, whatever has become of it since. A boss's health is
  current, as its bar stays on the screen (`boss_bars`).
- When that place comes into the picture and nothing is there, the enemy has
  no known place and no row. One that he has never seen has none either.
- With no row left he looks for them: a single row, `SEARCH_NAME`, stands at a
  part of the room he has not had in the picture for long. Walking there is
  the policy's ordinary approach, over lava too.

A row that is gone means a death only if the enemy was in the picture. `lost`
holds the ids of all others he has seen, for whoever keeps clocks by id.

A boss may also turn unseen, as Hades does, and the bridge sends no row then.
The fight goes on, so he lives, unless another boss's bar is left: the bar of
a dead one goes, and the fight with it if he was the last.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from agent.macro import planner

from .camera_view import out_of_picture, pictures
from .lightning import picture

SEARCH_NAME, SEARCH_ID = "SearchPlace", -234  # ids of enemies are positive
_UNKNOWN = ("windup", "firedAgo", "beamFiredAgo", "leaping", "angle")
_REACHED = 240.0  # the sword's reach: he stands at the place
# All his known enemies fell before his eyes: the next wave may still come.
_WAVE_WAIT = 1.5
# A place he does not get to is left for another. A wider route search over
# lava starts after 48 decisions and may take 128 more, so a real enemy's place
# gets time for one. The parts of a search get more each time one fails.
_PLACE_STAND, _PLACE_LIMIT = 18.0, 45.0
_PART_STAND, _PART_LIMIT = 6.0, 20.0
_BLIND = 2.0, 8.0  # without a map there is no route to wait for, only walls to run into
_MOVED = 150.0  # less than this is standing or pacing
_ASIDE = 10.0  # doubles each time the same place fails
_SPACING = 6  # planner cells between the parts he may look at, 150 units
_FAILED_ROUND = 400.0  # a failed part takes its neighbours with it
_AGE_WORTH, _AGE_MOST = 300.0, 60.0  # units of way per second out of the picture
_ACROSS = 3000.0  # his own bank comes first
_NO_MAP = 300.0  # without a map he looks this far beyond what he has had in the picture
_HELD = 150.0  # so far off the picture's middle, the camera no longer follows him: the room ends there
_OUTSIDE = 12000.0  # units of way: 40 s out of the picture, so not for good, as the camera may have been held elsewhere


class _Known:
    """What he knows of one enemy he has seen."""

    def __init__(self, row: dict) -> None:
        self.row = row
        self.place = float(row["x"]), float(row["y"])
        self.visible = True
        self.aside_until, self.aside_for = -math.inf, _ASIDE

    def remembered(self) -> dict:
        kept = {key: value for key, value in self.row.items() if key not in _UNKNOWN}
        return {**kept, "los": False, "lastSeen": True}


def boss_bars(obs: dict) -> dict:
    """The health bars drawn for bosses, wherever they are: id to name and share.
    Take them from the bridge's rows. No place or facing goes with them."""
    return {row["id"]: {"name": row.get("name"), "hpFrac": row["hpFrac"]} for row in obs.get("enemies") or ()
            if row.get("boss") and row.get("id") is not None and row.get("hpFrac") is not None}


def _place(row) -> tuple[float, float] | None:
    values = row.get("x"), row.get("y")
    if all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
        return values
    return None


def _inside(shown, place) -> bool:
    return abs(place[0] - shown[0]) <= shown[2] and abs(place[1] - shown[1]) <= shown[3]


class LastSeen:
    def __init__(self) -> None:
        self._visit = self._view = None  # the last picture the bridge sent in this visit
        self._reset()

    def _reset(self) -> None:
        self.lost: set = set()  # ids he has seen, and not seen since, nor seen die
        self._bosses: set = set()  # those of them that are bosses, by all he can tell alive
        self.goal: int | None = None  # which part of the room he looks for now, counted up
        self._now = 0.0
        self._was_paused = False
        self._known: dict = {}
        self._pictures: deque = deque(maxlen=600)  # [centre and half size, last time, sides the room ends on]
        self._part = None  # where the search goes
        self._watched = False  # whether that part is in the picture already
        self._parts = self._failures = 0
        self._mapped = False  # whether the parts come from the room's map
        self._failed: list = []  # (place, when, from where if a wall may be in the way)
        self._origin = None  # where he last found nobody
        self._nobody_since = None
        self._waiting = None  # since when he has kept away on purpose
        self._start_clock(None, None)

    def _start_clock(self, key, hero) -> None:
        self._clock_key, self._clock = key, self._now
        self._anchor, self._anchored = hero, self._now

    def wait(self, limit) -> None:
        """To be called while he keeps away from the places he knows on purpose, as under cover.

        For `limit` seconds in all, until he sees an enemy again, he has then not failed to get there.
        It says nothing of whether anyone still is there: that he learns by going back."""
        if self._clock_key is None:
            return  # an enemy is in the picture
        if self._waiting is None:
            self._waiting = self._now
        if self._now - self._waiting <= limit:
            self._clock = self._anchored = self._now

    def _spent(self, key, hero, stand, limit) -> bool:
        """Whether going for the same thing has brought him nowhere for too long."""
        if key != self._clock_key or self._anchor is None:
            self._start_clock(key, hero)
        elif math.dist(hero, self._anchor) >= _MOVED:
            self._anchor, self._anchored = hero, self._now
        return self._now - self._anchored >= stand or self._now - self._clock >= limit

    def apply(self, obs: dict, elapsed: float, terrain=None) -> dict:
        """`obs` with the enemies he can know of; `elapsed` is game time since the last call.

        `terrain(obs)` gives the room's map as `CombatApproach.terrain_view` does."""
        room = obs.get("room") or {}
        visit = room.get("name"), room.get("depth")
        if visit != self._visit:
            self._visit, self._view = visit, None
            self._reset()
        elif not room.get("combat"):
            self._reset()
        paused = obs.get("screens") or obs.get("loading") or obs.get("screen") not in (None, "InGameUI")
        if not paused:
            self._now += 0.0 if self._was_paused else elapsed  # the first one brings the time under the screen along
        self._was_paused = bool(paused)
        hero, shown = _place(obs.get("hero") or {}), picture(obs.get("view"))
        around = pictures(obs.get("hero"), obs.get("view"), self._view)
        if shown is not None:
            self._view = obs["view"]
            self._note_picture(shown, hero)
        if hero is None or not around or not room.get("combat"):
            return obs  # as long as the bridge has sent no picture, nothing is known of it
        if not self._pictures:  # none since the fight began
            self._note_picture(around[0], None)
        rows, visible = obs.get("enemies") or [], []
        there = {row["id"]: row for row in rows if row.get("id") is not None}
        for row in rows:
            if _place(row) is None or not all(out_of_picture(box, row) for box in around):
                visible.append(row)
        if paused:  # nothing happens in the room, and a row that is gone says nothing
            kept = [known for ident, known in self._known.items()
                    if not known.visible and ident not in {row.get("id") for row in visible}]
            return obs if len(visible) == len(rows) and not kept else {
                **obs, "enemies": visible + [known.remembered() for known in kept]}
        self._remember(there, visible, around, shown, hero)
        kept = [known for known in self._known.values() if not known.visible]
        if len(visible) == len(rows) and not kept and rows:
            self._found()
            return obs  # the same object: an ordinary frame is untouched
        if visible:
            self._found()
            return {**obs, "enemies": visible + [known.remembered() for known in kept]}
        return {**obs, "enemies": self._unseen(obs, hero, shown, kept, terrain)}

    def _note_picture(self, shown, hero) -> None:
        if self._pictures and math.dist(self._pictures[-1][0][:2], shown[:2]) < 25 and (
                self._pictures[-1][0][2:] == shown[2:]):
            self._pictures[-1][1] = self._now
        else:
            self._pictures.append([shown, self._now, set()])
        if hero is not None:
            self._pictures[-1][2].update((axis, sign) for axis in (0, 1) for sign in (-1, 1)
                                         if sign * (hero[axis] - shown[axis]) > _HELD)

    def _remember(self, there, visible, around, shown, hero) -> None:
        now_visible = {row["id"] for row in visible if row.get("id") is not None and _place(row) is not None}
        for row in visible:
            if row.get("id") in now_visible:
                self._known[row["id"]] = _Known(row)
        self.lost -= now_visible
        self._bosses -= now_visible
        bosses = {ident for ident, row in there.items() if row.get("boss")}
        for ident in self._bosses - bosses if bosses else ():
            self._forget(ident)  # its bar is gone from beside the others
        for ident, known in list(self._known.items()):
            if ident in now_visible:
                continue
            row, boss = there.get(ident), known.row.get("boss")
            if row is not None and row.get("name") != known.row.get("name"):
                row = None  # the id went to another one, which he has not seen
            if boss:
                fell = row is None and bool(bosses)  # its bar is gone, and the fight goes on
            else:
                # Beyond the picture's very edge he can't tell a fall from a step out of it.
                fell = known.visible and ident not in there and all(_inside(box, known.place) for box in around)
            if fell:
                self._forget(ident)
                continue
            known.visible = False
            self.lost.add(ident)
            if boss:
                self._bosses.add(ident)
            if boss and row is not None:
                known.row = {**known.row, **{key: row[key] for key in ("hpFrac",) if key in row}}
            if shown is not None and _inside(shown, known.place) or math.dist(hero, known.place) <= _REACHED:
                del self._known[ident]  # nobody there: he can't tell where it went, or whether it lives
                self._origin = known.place

    def _forget(self, ident) -> None:
        self._known.pop(ident, None)
        self.lost.discard(ident)
        self._bosses.discard(ident)

    def _found(self) -> None:
        self.goal = self._part = self._origin = self._nobody_since = self._waiting = None
        self._failures = 0
        self._start_clock(None, None)

    def _unseen(self, obs, hero, shown, kept, terrain) -> list[dict]:
        """The rows while no enemy is in the picture: the places he knows, or else one to look at."""
        open_places = [known for known in kept if known.aside_until <= self._now]
        if open_places:
            self.goal = self._part = self._nobody_since = None
            if not self._spent(frozenset(known.row["id"] for known in open_places), hero, _PLACE_STAND, _PLACE_LIMIT):
                return [known.remembered() for known in open_places]
            for known in open_places:
                known.aside_until, known.aside_for = self._now + known.aside_for, 2 * known.aside_for
                self._failed.append((known.place, self._now, None))
        if obs.get("spawns") and not self._bosses:  # a boss who lives gives him no time to stand
            self.goal = self._part = self._nobody_since = None
            return []
        if self._nobody_since is None:
            self._nobody_since = self._now
        if not self.lost and self._now - self._nobody_since < _WAVE_WAIT:
            return []
        if self._part is not None:
            stand = min(_PLACE_STAND, _PART_STAND * (1 + self._failures))
            limits = (stand, max(_PART_LIMIT, 2 * stand)) if self._mapped else _BLIND
            if self._spent(self.goal, hero, *limits):
                self._failed.append((self._part, self._now, None if self._mapped else hero))
                self._failures += 1
                self._part = None
            elif (shown is not None and not self._watched and _inside(shown, self._part)
                  or math.dist(hero, self._part) <= _REACHED):
                self._failures = 0
                if self._watched:  # nobody there either: on to the other end of the room
                    self._failed.append((self._part, self._now, None))
                self._part = None
        if self._part is None:
            self._part = self._next_part(obs, hero, terrain)
            if self._part is None:
                self.goal = None
                return []
            self._parts += 1
            self.goal = self._parts
            self._start_clock(self.goal, hero)
        return [{"id": SEARCH_ID, "name": SEARCH_NAME, "x": self._part[0], "y": self._part[1],
                 "hpFrac": 1.0, "los": False, "lastSeen": True}]

    def _floor(self, obs, hero, terrain):
        """Places in the room that he may look at, and which of them are on his own ground."""
        if terrain is not None:
            _, grid, (aligned, mirror) = terrain(obs)
            if aligned and grid.room_extent:
                x0, x1, y0, y1 = grid.room_extent
                own = grid.dry_ground(planner.transform(hero, mirror))
                outside = grid.room_exterior
                if planner.cell_at(*planner.transform(hero, mirror)) in outside:
                    outside = ()  # a gap in the walls: the map can't tell the two apart
                cells = [(x, y) for x in range(x0, x1 + 1, _SPACING) for y in range(y0, y1 + 1, _SPACING)
                         if (x, y) not in grid.cells and (x, y) not in outside]
                if cells:
                    self._mapped = True
                    return ([planner.transform(planner.centre(cell), mirror) for cell in cells],
                            [not own or cell in own for cell in cells])
        self._mapped = False
        step = _SPACING * planner.CELL
        seen = np.array([shown for shown, *_ in self._pictures])
        (left, top), (right, bottom) = ((side(seen[:, :2] + sign * seen[:, 2:], axis=0) + sign * _NO_MAP) // step
                                        for side, sign in ((np.min, -1), (np.max, 1)))
        places = [(x * step, y * step) for x in range(int(left), int(right) + 1)
                  for y in range(int(top), int(bottom) + 1)]
        return places, [True] * len(places)

    def _next_part(self, obs, hero, terrain) -> tuple[float, float] | None:
        """The part longest out of the picture, less the way to it."""
        places, own = self._floor(obs, hero, terrain)
        at = np.array(places, dtype=float)
        last = np.full(len(at), -10.0)  # never seen: before he came in
        failed = np.full(len(at), -math.inf)
        outside = np.zeros(len(at), dtype=bool)
        for (x, y, wide, high), when, ends in self._pictures:
            across, down = abs(at[:, 0] - x) <= wide, abs(at[:, 1] - y) <= high
            last[across & down] = when
            for axis, sign in () if self._mapped else ends:
                beyond = sign * (at[:, axis] - (x, y)[axis]) > (wide, high)[axis]
                outside |= beyond & (down, across)[axis]
        for (x, y), when, start in self._failed:
            near = np.hypot(at[:, 0] - x, at[:, 1] - y) <= _FAILED_ROUND
            if start is not None:  # nor does he get to what lies behind it
                ahead, off = np.array([x, y]) - start, at - start
                near |= off @ ahead >= 0.7 * np.hypot(*off.T) * math.hypot(*ahead)
            last[near] = np.maximum(last[near], when)
            failed[near] = np.maximum(failed[near], when)
        way = np.hypot(at[:, 0] - hero[0], at[:, 1] - hero[1])
        cost = way - _AGE_WORTH * np.minimum(self._now - last, _AGE_MOST) + np.where(own, 0.0, _ACROSS)
        if self._origin is not None:  # it can't have gone far from where it was
            cost += np.hypot(at[:, 0] - self._origin[0], at[:, 1] - self._origin[1])
        cost[outside] += _OUTSIDE
        cost[way <= _REACHED] = math.inf
        in_sight = last >= self._now
        self._watched = bool(self._bosses) and bool(np.all(in_sight | np.isinf(cost)))
        if self._watched:
            # The whole room is in the picture and the boss is unseen in it. He
            # must not stand, so he walks about, not where he just failed to.
            cost += _AGE_WORTH * np.maximum(_AGE_MOST - (self._now - failed), 0.0)
        else:
            cost[in_sight] = math.inf
        best = int(np.argmin(cost))
        return places[best] if math.isfinite(cost[best]) else None
