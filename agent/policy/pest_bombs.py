"""The armoured Pest's thrown bombs in the Temple of Styx (handoff 275).

A bomb comes down where the hero stood at the throw, on a marker drawn there
while it flies: 25 damage in 349 by 164 units. It flies 0.06 s times the root
of the distance, within 0.03 s of the four recorded hits (live117). A Pest
throws twice, 0.2 s apart.

The throw itself comes from the Pest as he sees it. One that began out of his
sight stays unknown.
"""

import math

THROWERS = {"ThiefImpulseMineLayer", "ThiefImpulseMineLayerElite"}
FLIGHT = 0.06
SAME = 0.12  # closer than this it is the same throw
SEEN = 0.45  # a throw first seen later than this may have begun out of sight
HALF_X, HALF_Y = 365.0, 178.0  # DamageRadius 410 by 0.85 and 0.4, with a little for the body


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
            place = place_at(thrown)
            self._bombs.append((ident, thrown, place, thrown + FLIGHT * math.sqrt(math.dist(origin, place))))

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
