"""The fans of beams of the Snakestones in the Temple of Styx (handoff 267).

A Snakestone aims one beam at the hero and one to each side (the elite two),
360 units apart at his distance. For 0.8 s they are drawn thin and do no harm.
All of them turn after him by 18 degrees a second at most, so the fan closes on
him. Launched so and followed step by step, some beam lay within 45 units of
the hero in all 391 recorded hits by known launches (live114, live116,
live117); the aimed one alone in 331.

A step off the aimed beam therefore leads towards the next. He must be out of
the whole fan in time, or dash through it. `burns` plays a way forward against
the turning beams and counts what it costs.

Launches he saw count: crystals whose `firedAgo` has passed `CueView`. One out
of view stays where he last saw it. A fan from a crystal he was not looking at
gives itself away when it burns him (`burnt`, handoff 299).
"""

import math
from collections import deque
from dataclasses import dataclass

from agent.policy.brimstones import FUSE, WARM

SIDES = {"HeavyRangedForked": 1, "HeavyRangedForkedElite": 2}  # beams on each side of the aimed one
SPACING = 360.0  # ProjectileSpacing (EnemyWeapons.sjson), at the hero's distance
TURN = 18.0  # degrees a second, MaxAdjustRate (EnemyProjectiles.sjson)
REACH = 1330.0  # Range 1300 and a barrel of 30
HALF = 50.0  # half a beam's width with his body
TICK = 0.1  # seconds between two burns of one fan
_SAME = 0.25  # two readings of one launch differ by less; a crystal fires every 3.9 s


def _bearing(origin, place) -> float:
    return math.degrees(math.atan2(origin[1] - place[1], place[0] - origin[0]))


@dataclass
class Fan:
    launch: float  # game time
    turned: float  # when the bearings are right
    place: tuple[float, float]
    beams: list[float]  # bearings in degrees


class Fans:
    def __init__(self) -> None:
        self._visit = None
        self.fans: dict = {}  # crystal id: Fan
        self._trail: deque = deque()  # (game time, the hero's place)
        self._away: dict = {}  # crystal id: when its cues last could not be read

    def observe(self, visit, now, hero, enemies, lost, fell) -> None:
        """`lost(id)`: out of view. `fell(place)`: cannot have left the view from there."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self.fans.clear()
            self._trail.clear()
            self._away.clear()
        if not self._trail or now > self._trail[-1][0]:
            self._trail.append((now, hero))
        while now - self._trail[0][0] > FUSE + 0.5:
            self._trail.popleft()
        self._away.update((enemy.get("id"), now) for enemy in enemies or ()
                          if enemy.get("name") in SIDES and lost(enemy.get("id")))
        shown = {enemy.get("id"): enemy for enemy in enemies or ()
                 if enemy.get("name") in SIDES and enemy.get("x") is not None and not lost(enemy.get("id"))}
        for ident, enemy in shown.items():
            place, age, fan = (float(enemy["x"]), float(enemy["y"])), enemy.get("firedAgo"), self.fans.get(ident)
            if fan is not None:
                fan.place = place
            if age is None or age > FUSE or fan is not None and abs(now - age - fan.launch) < _SAME:
                continue
            launch, target = now - age, self._hero_at(now - age)
            aim = _bearing(place, target)
            gap = math.degrees(math.atan2(SPACING, max(1.0, math.dist(place, target))))
            sides = SIDES[enemy["name"]]
            self.fans[ident] = Fan(launch, launch, place, [aim + gap * side for side in range(-sides, sides + 1)])
        for ident, fan in list(self.fans.items()):
            if now - fan.launch > FUSE or ident not in shown and fell(fan.place):
                del self.fans[ident]
                continue
            while fan.turned < now:
                when = min(now, fan.turned + TICK / 2)
                _turn(fan.beams, fan.place, self._hero_at(when), when - fan.turned)
                fan.turned = when

    def on_him(self, now, hero) -> bool:
        """Whether a burning beam of a fan he knows lies on him."""
        for fan in self.fans.values():
            away, toward = math.dist(fan.place, hero), _bearing(fan.place, hero)
            if now - fan.launch >= WARM - TICK and any(
                    away <= HALF or abs(aside) < math.pi / 2 and away * abs(math.sin(aside)) <= HALF
                    for aside in (math.radians(math.remainder(beam - toward, 360)) for beam in fan.beams)):
                return True
        return False

    def burnt(self, now, hero, enemies) -> None:
        """He loses health from one decision to the next, as in a beam, off every
        beam he knows. A crystal out of view within the time of a fan can have
        fired it. The nearest of these is taken: its beams have closed on him by
        now, and have only just begun to burn."""
        near = [(math.dist(place, hero), enemy["id"], place) for enemy in enemies or ()
                if enemy.get("name") in SIDES and enemy.get("id") not in self.fans and enemy.get("x") is not None
                and now - self._away.get(enemy.get("id"), -math.inf) <= FUSE for place in [(float(enemy["x"]), float(enemy["y"]))]]
        if near and min(near)[0] <= REACH:
            _, ident, place = min(near)
            self.fans[ident] = Fan(now - WARM - TICK, now, place, [_bearing(place, hero)])

    def burns(self, now, way, until, wall, shielded=(math.inf, math.inf)) -> int:
        """How often the beams burn him on `way` (seconds from now: his place)
        up to `until`. `wall(place, bearing, reach)`: how far a beam gets."""
        count = 0
        for fan in self.fans.values():
            age, beams = now - fan.launch, list(fan.beams)
            for step in range(1, math.ceil(min(until, FUSE - age) / TICK) + 1):
                at = step * TICK
                point = way(at)
                _turn(beams, fan.place, point, TICK)
                if age + at < WARM or shielded[0] <= at <= shielded[1]:
                    continue
                away = math.dist(fan.place, point)
                if away > REACH + HALF:
                    continue
                toward = _bearing(fan.place, point)
                for beam in beams:
                    aside = math.radians(math.remainder(beam - toward, 360))
                    if (away <= HALF or abs(aside) < math.pi / 2 and away * abs(math.sin(aside)) <= HALF
                            and wall(fan.place, beam, REACH) >= away * math.cos(aside) - HALF):
                        count += 1
                        break
        return count

    def _hero_at(self, when):
        """His place at a time gone by, on a straight line between two decisions."""
        after = self._trail[-1]
        for before in reversed(self._trail):
            if before[0] <= when:
                part = (when - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0.0
                return tuple(a + (b - a) * part for a, b in zip(before[1], after[1]))
            after = before
        return after[1]


def _turn(beams, origin, place, seconds) -> None:
    """Turn the bearings after `place`."""
    toward, most = _bearing(origin, place), TURN * seconds
    for index, beam in enumerate(beams):
        beams[index] = beam + max(-most, min(most, math.remainder(toward - beam, 360)))
