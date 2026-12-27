"""The armoured Pest's thrown bombs in the Temple of Styx (handoff 275).

A bomb comes down where the hero stood 0.2 s before the throw (24 recorded
throws at a hero on the move, handoff 291), on a marker drawn there while it
flies: 25 damage in 349 by 164 units. It is lobbed at 60 degrees from 101 above
the ground, under a gravity of 1000 (EnemyProjectiles.sjson), and lands within
0.03 s of what that gives in all nine recorded hits. A Pest throws twice, 0.2 s
apart.

The throw itself comes from the Pest as he sees it. One that began out of his
sight stays unknown.
"""

import math

THROWERS = {"ThiefImpulseMineLayer", "ThiefImpulseMineLayerElite"}
AIMED = 0.2  # seconds before the throw
SAME = 0.12  # closer than this it is the same throw
SEEN = 0.45  # a throw first seen later than this may have begun out of sight
HALF_X, HALF_Y = 365.0, 178.0  # DamageRadius 410 by 0.85 and 0.4, with a little for the body


def flight(distance: float) -> float:
    """Seconds from the throw to the ground."""
    return math.sqrt(2.0 * (distance * math.tan(math.radians(60)) + 101.0) / 1000.0)


class PestBombs:
    def __init__(self) -> None:
        self._visit = None
        self._bombs: list[tuple] = []  # (the Pest, when it threw, where it comes down, when)

    def observe(self, visit, now, place_at, throwers) -> None:
        """`place_at(time)`: where he was; `throwers`: (id, place, seconds since its shot) of each Pest in view."""
        if visit != self._visit:
            self._visit, self._bombs = visit, []
        self._bombs = [bomb for bomb in self._bombs if now < bomb[3] and bomb[1] <= now]
        for ident, origin, ago in throwers:
            if ago is None or not 0 <= ago <= SEEN:
                continue
            thrown = now - ago
            if any(who == ident and abs(thrown - when) < SAME for who, when, _, _ in self._bombs):
                continue
            place = place_at(thrown - AIMED)
            self._bombs.append((ident, thrown, place, thrown + flight(math.dist(origin, place))))

    def live(self, now) -> bool:
        return any(now < lands for _, _, _, lands in self._bombs)

    def strikes(self, now, way, until, shielded=None) -> int:
        """Bombs that come down on him within `until` seconds if he goes `way(seconds from now)`."""
        hits = 0
        for _, _, place, lands in self._bombs:
            left = lands - now
            if not 0 <= left <= until or shielded and shielded[0] <= left <= shielded[1]:
                continue
            x, y = way(left)
            hits += ((x - place[0]) / HALF_X) ** 2 + ((y - place[1]) / HALF_Y) ** 2 <= 1
        return hits
