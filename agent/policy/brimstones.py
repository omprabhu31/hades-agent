"""Where the beams of the Brimstones are (handoffs 146 and 244).

The game does not give the drawn beam. What the player sees fixes it all the
same: the crystal fires at the hero, and the beam then turns after him by 16
degrees a second at most. Followed step by step from the launch it lay within
50 units of the hero in all 299 recorded frames of damage by a single beam,
and in none of the 1,820 frames in which he was farther off (live104 to
live113).

Only launches he saw count: the bridge's rows, and crystals whose `firedAgo`
has passed `CueView`. A crystal out of view stays where he last saw it.

A beam from out of the picture still burns him before his eyes, a point of
health every 0.1 s. `burnt` takes it to come from a beam he knows that a wall
on the map should have stopped short of him, else from the nearest crystal he
remembers that has no beam yet; if he goes on losing health off that line, it
was another one.
"""

import math
from collections import deque
from dataclasses import dataclass

FUSE = 2.5  # HeavyRangedWeapon (EnemyProjectiles.sjson): TotalFuse
TURN = 16.0  # degrees a second, MaxAdjustRate
# For its first 0.8 s the beam is drawn thin and does no harm: 0 of 3,701
# recorded frames. Then a tick every 0.1 s.
WARM = 0.8
REACH = 950.0  # Range 840, a barrel of 30, the hero's body, and some way the crystal may have drifted
CRYSTALS = {"HeavyRanged", "HeavyRangedElite"}
_HALF = 50.0  # all 299 frames of damage by a single beam lay this near its line
_STEP = 0.05  # seconds
_SAME = 0.25  # two readings of one launch differ by less; a crystal fires every 4 s


def turn_after(bearing: float, origin, place, seconds: float) -> float:
    """Turn `bearing` towards `place` for `seconds`."""
    dx, dy = place[0] - origin[0], place[1] - origin[1]
    if seconds <= 0 or dx == 0 and dy == 0:
        return bearing % 360
    delta = math.remainder(math.degrees(math.atan2(-dy, dx)) - bearing, 360)
    return (bearing + max(-TURN * seconds, min(TURN * seconds, delta))) % 360


@dataclass
class Beam:
    launch: float  # game time
    bearing: float  # degrees, right at `turned`
    turned: float
    place: tuple[float, float]
    bridged: bool  # the bridge gives a row for it as long as it lasts
    pierces: bool = False  # it burnt him past what the map gives as a wall


class Brimstones:
    def __init__(self) -> None:
        self._visit = None
        self.beams: dict = {}  # crystal id: Beam
        self._trail: deque = deque()  # (game time, the hero's place)

    def observe(self, visit, now, hero, records, enemies, lost, fell) -> None:
        """`lost(id)`: out of view. `fell(place)`: cannot have left the view from there."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self.beams.clear()
            self._trail.clear()
        if not self._trail or now > self._trail[-1][0]:
            self._trail.append((now, hero))
        while now - self._trail[0][0] > FUSE + 0.5:
            self._trail.popleft()
        rows = {row.get("id"): row for row in records if not lost(row.get("id"))}
        shown = {enemy.get("id"): enemy for enemy in enemies or ()
                 if enemy.get("name") in CRYSTALS and enemy.get("x") is not None and not lost(enemy.get("id"))}
        for ident in {**shown, **rows}:
            row, enemy = rows.get(ident), shown.get(ident) or {}
            place = tuple(float((row or enemy)[axis]) for axis in ("x", "y"))
            age = row["firedAt"] if row else enemy.get("firedAgo")
            beam = self.beams.get(ident)
            if beam is not None:
                beam.place = place
            if age is None or age > FUSE or beam is not None and abs(now - age - beam.launch) < _SAME:
                if beam is not None and beam.bridged and row is None:
                    del self.beams[ident]  # it broke off
                continue
            launch = now - age
            bearing = row["estBearing"] if row else turn_after(0.0, place, self._hero_at(launch), math.inf)
            self.beams[ident] = Beam(launch, float(bearing), launch, place, row is not None)
        for ident, beam in list(self.beams.items()):
            if now - beam.launch > FUSE or ident not in shown and ident not in rows and fell(beam.place):
                del self.beams[ident]
                continue
            while beam.turned < now:  # in short steps: he may cross its line within one decision
                when = min(now, beam.turned + _STEP)
                beam.bearing = turn_after(beam.bearing, beam.place, self._hero_at(when), when - beam.turned)
                beam.turned = when

    def burnt(self, now, hero, enemies, on_known: bool) -> None:
        """He lost a point or two of health, as from a beam's ticks."""
        if on_known:
            return
        for beam in self.beams.values():
            away = math.dist(beam.place, hero)
            aside = math.radians(math.remainder(
                beam.bearing - turn_after(0.0, beam.place, hero, math.inf), 360))
            if (now - beam.launch >= WARM and away < REACH and abs(aside) < math.pi / 2
                    and away * abs(math.sin(aside)) <= _HALF):
                beam.pierces = True
                return
        near = [(math.dist(place, hero), enemy["id"], place) for enemy in enemies or ()
                if enemy.get("name") in CRYSTALS and enemy.get("id") not in self.beams and enemy.get("x") is not None
                for place in [(float(enemy["x"]), float(enemy["y"]))]]
        if near and min(near)[0] < REACH:
            _, ident, place = min(near)
            self.beams[ident] = Beam(now - WARM, turn_after(0.0, place, hero, math.inf), now, place, False)

    @property
    def came_from(self):
        """His place at the decision before."""
        return self._trail[-2 if len(self._trail) > 1 else -1][1]

    def _hero_at(self, when):
        """His place at a time gone by, on a straight line between two decisions."""
        after = self._trail[-1]
        for before in reversed(self._trail):
            if before[0] <= when:
                part = (when - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0.0
                return tuple(a + (b - a) * part for a, b in zip(before[1], after[1]))
            after = before
        return after[1]
