"""The poison puddles of the Styx's rat brutes (handoff 279).

A brute (RatThug) shakes four to six small puddles off itself. They are drawn
for 15 s and dose the hero about every half second: each dose adds 1 HP to a
tick that comes every 0.13 s, until 8 s after the first. The large puddle it
leaves where it dies carries no poison. The bridge sends no puddles, so the
policy goes by what else the picture shows: where he stands when the poison
starts, or stood when a further dose took hold, with a brute about that has
shaken, a small one lies.
"""

import math

BRUTES = {"RatThug", "RatThugElite", "RatThugMiniboss"}
_SHAKES = ("EnemyRatThugShake_Start", "EnemyRatThugShake_Loop")
_BITE = "EnemyRatThugAttackBite_Start"
# A brute whose attack fails, stunned for instance, throws its puddles without
# the pose. Then only the launch tells: the lobs are drawn like any others.
_LAUNCH = 0.4  # seconds ago at most: farther back it may have thrown them elsewhere
_BITES = 0.45  # from the start of its pose a bite comes no sooner
_POSED = 0.35  # and no later than this after the pose was last seen
Y_SCALE = 0.6
_BODY = 20.0
_RADIUS = 75.0  # DamageRadius
CLEAR = 2 * _RADIUS + _BODY / 2  # its middle is anywhere within its radius of him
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
_LASTS_FOR = 8.0  # from the first dose on, however many follow
_STACKS = 10  # doses that count at once

GAS_TRAP = "PoisonTrap"
_GAS_SPEED, _GAS_REACH, _GAS_Y_SCALE = 75.0, 425.0, 0.58  # BlastSpeed, DamageRadius, DamageRadiusScaleY
_GAS_LEAD = 0.5  # seconds of its growth to keep ahead of
_GAS_LASTS = _GAS_REACH / _GAS_SPEED + 0.1


class GasClouds:
    """The clouds of the Temple's gas traps (handoff 280): each grows for some six
    seconds from where he saw its trap go off, and doses who stands in it every 0.8 s."""

    def __init__(self) -> None:
        self._visit, self._fired = None, {}  # id of a trap: where, and when it went off

    def observe(self, visit, now, traps) -> None:
        """`traps`: rows without the cues of those out of the picture."""
        if visit != self._visit:
            self._visit, self._fired = visit, {}
        self._fired = {ident: row for ident, row in self._fired.items() if 0 <= now - row[1] < _GAS_LASTS}
        for trap in traps or ():
            ago, place = trap.get("firedAgo"), (trap.get("x"), trap.get("y"))
            if trap.get("name") == GAS_TRAP and None not in place and ago is not None and 0 <= ago < _GAS_LASTS:
                self._fired[trap.get("id")] = place, now - ago

    def zones(self, now, step=0.0) -> list[tuple]:
        """As `Puddles.zones`, as large as they will be shortly. `step`: rounded up to this, for a route."""
        sizes = [(place, min(_GAS_REACH, _GAS_SPEED * (now - fired + _GAS_LEAD))) for place, fired in self._fired.values()]
        return [(place, (math.ceil(size / step) * step if step else size) + _BODY, _GAS_Y_SCALE) for place, size in sizes]


class Puddles:
    def __init__(self) -> None:
        self._visit = None
        self._clear()

    def _clear(self) -> None:
        self._marks: list[tuple] = []  # (place, until when)
        self._shaken: list[tuple] = []  # (when, where) brutes shook
        self._threw: dict = {}  # id of a brute: when its last launch was
        self._bites: dict = {}  # id: (when its bite's pose was last seen, from when on a launch is that bite)
        self._trail: list[tuple] = []  # (when, where) he was, the last two seconds
        self._hp = None
        self._level = 0  # HP a tick, the most seen in this poisoning
        self._stronger = None  # (HP a tick, when) seen once: a further dose, or a light blow
        self._dosed = -math.inf  # when the poison began

    def observe(self, visit, now, position, poisoned, hp, units, lost_sight) -> None:
        """`units`: the enemies listed, `lost_sight` tells which of them he cannot see."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self._clear()
        before = self._trail[-1][0] if self._trail else now
        self._trail = [row for row in self._trail if now - row[0] <= 2.0] + [(now, position)]
        self._marks = [mark for mark in self._marks if now < mark[1]]
        self._shaken = [row for row in self._shaken if now - row[0] <= _LASTS + 1.5]
        self._watch(now, units, lost_sight)
        if not poisoned:
            self._level, self._stronger, self._dosed = 0, None, -math.inf
        elif self._dosed == -math.inf:
            self._dosed = now
            self._mark(now, position)
        elif hp is not None and self._hp is not None and hp < self._hp:
            # At most so many ticks fell into this step. More than the strongest poison takes is a blow.
            level = math.ceil((self._hp - hp) / (math.floor((now - before) / _TICK) + 1) - 1e-9)
            if level <= _STACKS:
                self._tick(now, level)
        self._hp = hp

    def _tick(self, now, level) -> None:
        if level <= self._level:
            self._stronger = None
        elif self._stronger is None:
            self._stronger = level, now
        else:
            # The next tick is stronger than before, too: a dose, no blow.
            confirmed, since = self._stronger
            if self._level:  # the first tick is the dose that `poisoned` told of
                taken = since - _TAKES_HOLD - _TICK / 2
                self._mark(now, min(self._trail, key=lambda row: abs(row[0] - taken))[1])
            self._level = min(level, confirmed)
            self._stronger = (level, now) if level > confirmed else None

    def _watch(self, now, units, lost_sight) -> None:
        for unit in units or ():
            if unit.get("name") not in BRUTES or unit.get("lastSeen") or lost_sight(unit.get("id")):
                continue
            place = unit.get("x"), unit.get("y")
            if None in place:
                continue
            if self._launched(now, unit) or (unit.get("windup") or {}).get("name") in _SHAKES:
                self._shaken = [row for row in self._shaken if math.dist(row[1], place) > _SAME] + [(now, place)]

    def _launched(self, now, unit) -> bool:
        """Whether it has just launched what can only be its puddles, no bite."""
        ident, pose, ago = unit.get("id"), unit.get("windup") or {}, unit.get("firedAgo")
        bites = [self._bites.get(ident, (-math.inf, math.inf))]
        if pose.get("name") == _BITE:
            # Begun out of the picture it may be of any age: then any launch since he sees it is the bite.
            self._bites[ident] = now, now - (pose.get("ago") or 0.0) + (-0.03 if pose.get("late") else _BITES)
            bites.append(self._bites[ident])
        if ago is None or not 0 <= ago <= _LAUNCH:
            return False
        fired = now - ago
        if fired <= self._threw.get(ident, -math.inf) + 0.03:
            return False
        self._threw[ident] = fired
        return not any(fired - seen < _POSED and fired >= since for seen, since in bites)

    def _mark(self, now, place) -> None:
        """A small puddle at that place, unless one known covers it or no brute can have thrown it there."""
        near = [when for when, origin in self._shaken if math.dist(origin, place) <= _THROWN]
        if near and not any(self._inside(mark, place) for mark in self._marks):
            self._marks.append((place, max(near) + _LASTS + 1.0))

    @staticmethod
    def _inside(mark, place) -> bool:
        x, y = mark[0]
        return math.hypot(place[0] - x, (place[1] - y) / Y_SCALE) < CLEAR

    def zones(self, shaken=False) -> list[tuple]:
        """(place, half width, height as a share of the width) of every puddle he knows of.

        `shaken`: while poisoned, also the ground where others are likely to lie,
        unless he stands in one he knows of: between the two he would find no way out."""
        known = [(place, CLEAR, Y_SCALE) for place, _ in self._marks]
        if (shaken and self._dosed > -math.inf
                and not any(self._inside(mark, self._trail[-1][1]) for mark in self._marks)):
            known += [(place, _SHAKEN, Y_SCALE) for _, place in self._shaken]
        return known

    def poison_left(self, now) -> float:
        """Seconds that the poison he has will still hurt."""
        return max(0.0, self._dosed + _LASTS_FOR - now)
