"""The armoured Pest's thrown bombs in the Temple of Styx (handoffs 275, 291, 306, 325).

A bomb is thrown towards where the hero stood 0.2 s before (24 recorded throws
at a hero on the move), as far as he stands then and the barrel's 55 units
more: 25 damage in 349 by 164 units. It is lobbed at 60 degrees from 101 above
the ground, under a gravity of 1000 (EnemyProjectiles.sjson), and all 69
recorded bombs came down within 0.04 s of what that gives. A Pest throws twice,
0.2 s apart.

He knows of a bomb from the throw, if he saw it, and from its marker, a ring
on the floor that is drawn where the bomb will come down and goes when it does.
A ring without a throw he saw is a bomb whose time he does not know well: it
comes down some time between a throw from the edge of the picture and one from
far beyond it. If its place was not in the picture at the look before, he does
not know when it was thrown either.
"""

import math
from dataclasses import dataclass

from agent.env.lightning import VISIBLE_AGE

THROWERS = {"ThiefImpulseMineLayer", "ThiefImpulseMineLayerElite"}
AIMED = 0.2  # seconds before the throw
BARREL = 55.0
SAME = 0.12  # closer than this it is the same throw
SEEN = 0.45  # a throw first seen later than this may have begun out of sight
KNOWN = 0.2  # seconds between the soonest and the latest landing of a bomb whose time he as good as knows
SOONEST, LATEST = 1.2, 2.9  # to the ground from a throw he did not see (36 recorded ones: 1.52 to 2.86 s)
MARKED = 0.06  # a ring and a throw closer than this may belong together
NEAR = 300.0  # and so may a ring this near to where the throw should come down (0.3 s between looks: up to 274)
STEADY = 0.03  # ages are rounded to 0.01 s
DRIFT = 0.09  # and his clock counts whole frames of 0.05 s: the most a ring's time may move between two looks
MISSED = 0.3  # seconds before its time in which a ring that is gone means it has come down
KEPT = 3.0  # longer than any bomb flies
MARKER = "GrenadierWeapon"
RING = VISIBLE_AGE[MARKER]  # its age when it is surely drawn: younger ones are not passed on
HALF_X, HALF_Y = 365.0, 178.0  # DamageRadius 410 by 0.85 and 0.4, with a little for the body


def flight(distance: float) -> float:
    """Seconds from the throw to the ground, `distance` without the barrel."""
    return math.sqrt(2.0 * (distance * math.tan(math.radians(60)) + 101.0) / 1000.0)


@dataclass(eq=False)
class Bomb:
    place: tuple  # where it comes down
    soonest: float
    latest: float  # when
    thrower: object = None
    thrown: float | None = None  # None: not known
    origin: tuple | None = None  # of a throw he saw
    ring: tuple | None = None  # (place, its age taken from the clock), to know the row again
    stands: tuple | None = None  # (thrower, thrown) of the throw that an older ring stands for


class PestBombs:
    def __init__(self) -> None:
        self._visit = None
        self._bombs: list[Bomb] = []
        self._looked = -math.inf
        self._showed = None  # `shows` of the look before

    def observe(self, visit, now, place_at, throwers, rings=(), shows=lambda place: False) -> None:
        """`place_at(time)`: where he was; `throwers`: (id, place, seconds since its shot) of each Pest in view;
        `rings`: (place, age) of each marker drawn; `shows(place)`: whether a ring there would be seen."""
        if visit != self._visit:
            self._visit, self._bombs, self._looked, self._showed = visit, [], now, None
        self._bombs = [bomb for bomb in self._bombs if now < bomb.soonest + KEPT]
        self._throws(now, place_at, throwers)
        self._rings(now, [(tuple(place), now - age) for place, age in rings], shows)
        self._looked, self._showed = now, shows

    def _throws(self, now, place_at, throwers) -> None:
        for ident, origin, ago in throwers:
            if ago is None or not 0 <= ago <= SEEN:
                continue
            thrown = now - ago
            if any(bomb.thrower == ident and abs(thrown - bomb.thrown) < SAME
                   for bomb in self._bombs if bomb.origin is not None):
                continue
            aim, there = place_at(thrown - AIMED), place_at(thrown)
            reach, line = math.dist(origin, there), math.dist(origin, aim) or 1.0
            place = tuple(a + (b - a) / line * (reach + BARREL) for a, b in zip(origin, aim))
            lands = thrown + flight(reach)
            # Its ring may have been seen first.
            known = min((bomb for bomb in self._bombs if bomb.origin is None and bomb.thrown is not None
                         and abs(bomb.thrown - thrown) < MARKED and math.dist(bomb.place, place) < NEAR),
                        key=lambda bomb: math.dist(bomb.place, place), default=None)
            if known is None:
                # Or it came into the picture before the thrower did. The ring stands for the bomb then, and its
                # time stays open: of a pair's two rings he cannot say which one is this throw's.
                older = min((bomb for bomb in self._bombs if bomb.thrown is None and (
                    bomb.stands[0] == ident and abs(bomb.stands[1] - thrown) < SAME if bomb.stands else
                    thrown <= bomb.latest - LATEST + STEADY and math.dist(bomb.place, place) < NEAR)),
                    key=lambda bomb: (bomb.stands is None, math.dist(bomb.place, place)), default=None)
                if older is not None:
                    older.stands = older.stands or (ident, thrown)
                    continue
                self._bombs.append(Bomb(place, lands, lands, ident, thrown, origin))
            else:
                known.thrower, known.thrown, known.origin = ident, thrown, origin
                self._time(known)

    @staticmethod
    def _time(bomb) -> None:
        """The landing of a throw he saw, from the place of its ring."""
        bomb.soonest = bomb.latest = bomb.thrown + flight(max(math.dist(bomb.origin, bomb.place) - BARREL, 0.0))

    def _rings(self, now, rings, shows) -> None:
        """Each ring is one bomb: those he knew, then those of a throw he saw, then new ones."""
        def pairs(bombs, fits):
            found = sorted(((cost, k, n) for k, bomb in enumerate(bombs) for n, ring in enumerate(rings)
                            if (cost := fits(bomb, *ring)) is not None))
            taken, used = set(), set()
            for _, k, n in found:
                if k not in taken and n not in used:
                    taken.add(k)
                    used.add(n)
                    yield bombs[k], n
            rings[:] = [ring for n, ring in enumerate(rings) if n not in used]

        known = [bomb for bomb in self._bombs if bomb.ring is not None]
        still = set()
        for bomb, n in pairs(known, lambda bomb, place, thrown: (
                abs(thrown - bomb.ring[1]) if math.dist(place, bomb.ring[0]) < 1 and abs(thrown - bomb.ring[1]) < DRIFT
                else None)):
            still.add(id(bomb))
            # The ring's age is the better clock: left alone, the two come apart within a flight.
            later, bomb.ring = rings[n][1] - bomb.ring[1], rings[n]
            if bomb.thrown is not None:
                bomb.thrown += later
                bomb.soonest += later
                bomb.latest += later
        # A ring that is gone although it would show: the bomb has come down. Not one whose time he knows
        # and that is well before it: a row was missing for a look.
        self._bombs = [bomb for bomb in self._bombs
                       if bomb.ring is None or id(bomb) in still or not shows(bomb.place)
                       or bomb.origin is not None and bomb.soonest > now + MISSED]
        # A ring that was drawn since the last look, at a place he could see then too, was thrown when its age says.
        # Any other came into the picture with its floor, and its age is not used.
        ages = {ring: ring[1] + RING > self._looked - STEADY and self._showed is not None and self._showed(ring[0])
                for ring in rings}
        unmarked = [bomb for bomb in self._bombs if bomb.ring is None and bomb.origin is not None]

        def near(bomb, place, may):
            away = math.dist(place, bomb.place)
            return away if may and away < NEAR else None

        before = list(rings)
        for bomb, n in pairs(unmarked, lambda bomb, place, thrown: near(
                bomb, place, ages[place, thrown] and abs(thrown - bomb.thrown) < MARKED)):
            bomb.place, bomb.ring = rings[n][0], rings[n]
            self._time(bomb)
        # An older ring stands for a throw that is left and whose own should be drawn by now. It could be another
        # throw's too, so its time stays open.
        for bomb, n in pairs([bomb for bomb in unmarked if bomb.ring is None], lambda bomb, place, thrown: near(
                bomb, place, not ages[place, thrown] and bomb.thrown + RING <= now + STEADY)):
            self._bombs.remove(bomb)
            self._bombs.append(Bomb(rings[n][0], now, now - RING + LATEST, ring=rings[n],
                                    stands=(bomb.thrower, bomb.thrown)))
        for ring in rings:
            place, thrown = ring
            if ages[ring]:
                self._bombs.append(Bomb(place, thrown + SOONEST, thrown + LATEST, thrown=thrown, ring=ring))
            else:
                self._bombs.append(Bomb(place, now, now - RING + LATEST, ring=ring))
        for bomb in self._bombs:  # while its ring is drawn it has not come down
            if (id(bomb) in still or bomb.ring in before) and (bomb.origin is None or bomb.latest <= now):
                bomb.latest = max(bomb.latest, now + 0.1)

    def live(self, now, visit=None) -> bool:
        """Whether any is still to come down; with `visit`, in that room."""
        return visit in (None, self._visit) and any(now < bomb.latest for bomb in self._bombs)

    def strikes(self, now, way, until, shielded=None, early=0.0) -> float:
        """Bombs that come down on him within `until` seconds if he goes `way(seconds from now)`.

        One whose time he knows counts whole. One that may come at any moment counts by the share
        of that time, as far as `until`, in which it would hit him: no way out is safe then, but
        the shorter one is better than staying (handoff 402). It is over 0 if it could hit at all.
        `early`: or would, if they came down up to so much sooner, or half as much later."""
        def struck(place, left):
            if shielded and shielded[0] <= left <= shielded[1]:
                return False
            x, y = way(left)
            return ((x - place[0]) / HALF_X) ** 2 + ((y - place[1]) / HALF_Y) ** 2 <= 1

        hits = 0
        for bomb in self._bombs:
            first, last = max(bomb.soonest - early - now, 0.0), min(bomb.latest + early / 2 - now, until)
            if first > last or bomb.latest <= now:
                continue
            steps = math.ceil((last - first) / 0.1)  # of the time in which it may come down
            struck_at = [struck(bomb.place, first + (last - first) * k / max(steps, 1)) for k in range(steps + 1)]
            known = bomb.latest - bomb.soonest <= KNOWN
            hits += any(struck_at) if known else sum(struck_at) / len(struck_at)
        return hits
