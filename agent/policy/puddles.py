"""The poison puddles of the Styx's rat brutes (handoff 279).

A brute (RatThug) shakes four to six small puddles off itself, and leaves a
large one where it dies. They are drawn for 15 s and dose the hero about every
half second: each dose adds 1 HP to a tick that comes every 0.13 s, for 8 s,
some 60 HP a dose. The bridge sends no puddles, so the policy goes by what else
the picture shows:

- where a brute he watched has just died, its large puddle lies;
- where he stands when the poison starts, or stood when a further dose took
  hold, with a brute about that has shaken, a small one lies.
"""

import math

BRUTES = {"RatThug", "RatThugElite", "RatThugMiniboss"}
_SHAKES = ("EnemyRatThugShake_Start", "EnemyRatThugShake_Loop")
Y_SCALE = 0.6
_BODY = 20.0
_SMALL, _LARGE = 75.0, 175.0  # DamageRadius
# The small one's middle is anywhere within its radius of him.
SMALL_CLEAR = 2 * _SMALL + _BODY / 2
LARGE_CLEAR = _LARGE + _BODY
_LASTS = 15.5  # TotalFuse 15, and the time it falls
# A lob comes down 80 to 235 units from its brute, by its speed, angle and
# height. While poisoned he keeps off most of that: the next dose is as likely
# from the puddle beside the one he left, and shows only 0.85 s later. From its
# edge a swing still reaches the brute.
_SHAKEN = 200.0
_SAME = 60.0  # one brute, shaking on
_THROWN = 450.0  # no puddle lands farther from its brute, he may have walked a little since
_TICK = 0.13
_TAKES_HOLD = 0.85  # from a dose to its first tick
_DOSE_LASTS = 8.0
_STACKS = 10  # doses that count at once
_EDGE = 220.0  # one last seen farther inside the picture has not just walked out of it


class Puddles:
    def __init__(self) -> None:
        self._visit = None
        self._clear()

    def _clear(self) -> None:
        self._marks: list[tuple] = []  # (place, half width to keep off, until when)
        self._brutes: dict = {}  # id: where he saw it at the last decision
        self._shaken: list[tuple] = []  # (when, where) brutes shook
        self._trail: list[tuple] = []  # (when, where) he was, the last second and a half
        self._hp = None
        self._level = 0  # HP a tick, the most seen in this poisoning
        self._dosed = -math.inf  # when the latest dose known of was taken

    def observe(self, visit, now, position, poisoned, hp, units, lost_sight, box) -> None:
        """`units`: the enemies he sees now. `box`: the part of the picture where a unit shows whole, or None."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self._clear()
        before = self._trail[-1][0] if self._trail else now
        self._trail = [row for row in self._trail if now - row[0] <= 1.5] + [(now, position)]
        self._marks = [mark for mark in self._marks if now < mark[2]]
        self._shaken = [row for row in self._shaken if now - row[0] <= _LASTS + 1.5]
        self._watch(now, units, lost_sight, box)
        if not poisoned:
            self._level, self._dosed = 0, -math.inf
        elif self._dosed == -math.inf:
            self._dosed = now
            self._mark(now, position)
        elif hp is not None and self._hp is not None and hp < self._hp:
            # At most so many ticks fell into this step. More than the strongest poison takes is a blow.
            level = math.ceil((self._hp - hp) / (math.floor((now - before) / _TICK) + 1) - 1e-9)
            if self._level < level <= _STACKS:
                if self._level:  # the first tick is the dose that `poisoned` told of
                    taken = now - _TAKES_HOLD - _TICK / 2
                    self._dosed = max(self._dosed, taken)
                    self._mark(now, min(self._trail, key=lambda row: abs(row[0] - taken))[1])
                self._level = level
        self._hp = hp

    def _watch(self, now, units, lost_sight, box) -> None:
        seen = {}
        for unit in units or ():
            if unit.get("name") not in BRUTES or unit.get("lastSeen") or lost_sight(unit.get("id")):
                continue
            place = unit.get("x"), unit.get("y")
            if None in place:
                continue
            seen[unit["id"]] = place
            if (unit.get("windup") or {}).get("name") in _SHAKES:
                self._shaken = [row for row in self._shaken if math.dist(row[1], place) > _SAME] + [(now, place)]
        for ident, place in self._brutes.items():
            if ident not in seen and box is not None and (box[0] + _EDGE < place[0] < box[1] - _EDGE
                                                          and box[2] + _EDGE < place[1] < box[3] - _EDGE):
                self._marks.append((place, LARGE_CLEAR, now + _LASTS))
        self._brutes = seen

    def _mark(self, now, place) -> None:
        """A small puddle at that place, unless one known covers it or no brute can have thrown it there."""
        near = [when for when, origin in self._shaken if math.dist(origin, place) <= _THROWN]
        if near and not any(self._inside(mark, place) for mark in self._marks):
            self._marks.append((place, SMALL_CLEAR, max(near) + _LASTS + 1.0))

    @staticmethod
    def _inside(mark, place) -> bool:
        (x, y), clear, _ = mark
        return math.hypot(place[0] - x, (place[1] - y) / Y_SCALE) < clear

    def zones(self, shaken=False) -> list[tuple]:
        """(place, half width, height as a share of the width) of every puddle he knows of.

        `shaken`: while poisoned, also the ground where others are likely to lie."""
        known = [(place, clear, Y_SCALE) for place, clear, _ in self._marks]
        if shaken and self._dosed > -math.inf:
            known += [(place, _SHAKEN, Y_SCALE) for _, place in self._shaken]
        return known

    def poison_left(self, now) -> float:
        """Seconds that the poison he has will still hurt, as far as he can tell."""
        return max(0.0, self._dosed + _TAKES_HOLD + _DOSE_LASTS - now)
