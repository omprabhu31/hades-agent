"""The armoured Pest's thrown bombs in the Temple of Styx (handoff 275).

A bomb comes down where the hero stood 0.2 s before the throw (24 recorded
throws at a hero on the move, handoff 291), on a marker drawn there while it
flies: 25 damage in 349 by 164 units. It is lobbed at 60 degrees from 101 above
the ground, under a gravity of 1000 (EnemyProjectiles.sjson), and lands within
0.03 s of what that gives in all nine recorded hits. A Pest throws twice, 0.2 s
apart.

The throw itself comes from the Pest as he sees it, the place, when the marker
is drawn, from the marker (handoff 306). A marker without a throw he saw is a
bomb whose time he does not know: it comes down some time between a throw from
the edge of the picture and one from far beyond it.
"""

import math

THROWERS = {"ThiefImpulseMineLayer", "ThiefImpulseMineLayerElite"}
AIMED = 0.2  # seconds before the throw
SAME = 0.12  # closer than this it is the same throw
SEEN = 0.45  # a throw first seen later than this may have begun out of sight
SOONEST, LATEST = 1.2, 2.1  # to the ground from a throw he did not see (26 recorded ones: 1.52 to 2.08 s)
MARKED = 0.06  # a marker and a throw closer than this belong together
KEPT = 2.5  # longer than a marker's row lasts
MARKER = "GrenadierWeapon"
HALF_X, HALF_Y = 365.0, 178.0  # DamageRadius 410 by 0.85 and 0.4, with a little for the body


def flight(distance: float) -> float:
    """Seconds from the throw to the ground."""
    return math.sqrt(2.0 * (distance * math.tan(math.radians(60)) + 101.0) / 1000.0)


class PestBombs:
    def __init__(self) -> None:
        self._visit = None
        # (the Pest or None, when it threw, where it comes down, when at the soonest, and at the latest, marker)
        self._bombs: list[tuple] = []

    def observe(self, visit, now, place_at, throwers, markers=()) -> None:
        """`place_at(time)`: where he was; `throwers`: (id, place, seconds since its shot) of each Pest in view;
        `markers`: (place, seconds since it was thrown) of each marker drawn."""
        if visit != self._visit:
            self._visit, self._bombs = visit, []
        # Also a while after they came down: the marker's row may outlive the marker.
        self._bombs = [bomb for bomb in self._bombs if bomb[1] <= now < bomb[1] + KEPT]
        for ident, origin, ago in throwers:
            if ago is None or not 0 <= ago <= SEEN:
                continue
            thrown = now - ago
            if any(bomb[0] == ident and abs(thrown - bomb[1]) < SAME for bomb in self._bombs):
                continue
            place = place_at(thrown - AIMED)
            lands = thrown + flight(math.dist(origin, place))
            self._bombs.append((ident, thrown, place, lands, lands, None))
        for place, age in markers:
            self._mark(now, place, now - age)

    def _mark(self, now, place, thrown) -> None:
        """A marker puts the bomb of the throw it belongs to in its place, or is a bomb of its own."""
        if any(bomb[5] == place and abs(thrown - bomb[1]) < MARKED for bomb in self._bombs):
            return
        own = [k for k, bomb in enumerate(self._bombs) if bomb[5] is None and abs(thrown - bomb[1]) < MARKED]
        if own:
            # Two Pests may throw at once: the throw aimed nearest to the marker.
            k = min(own, key=lambda k: math.dist(self._bombs[k][2], place))
            self._bombs[k] = (*self._bombs[k][:2], place, *self._bombs[k][3:5], place)
        elif now < thrown + LATEST:
            self._bombs.append((None, thrown, place, thrown + SOONEST, thrown + LATEST, place))

    def live(self, now) -> bool:
        return any(now < bomb[4] for bomb in self._bombs)

    def strikes(self, now, way, until, shielded=None) -> int:
        """Bombs that come down on him within `until` seconds if he goes `way(seconds from now)`."""
        def struck(place, left):
            if shielded and shielded[0] <= left <= shielded[1]:
                return False
            x, y = way(left)
            return ((x - place[0]) / HALF_X) ** 2 + ((y - place[1]) / HALF_Y) ** 2 <= 1

        hits = 0
        for _, _, place, soonest, latest, _ in self._bombs:
            first, last = max(soonest - now, 0.0), min(latest - now, until)
            if first > last:
                continue
            steps = math.ceil((last - first) / 0.1)  # of the time in which it may come down
            hits += any(struck(place, first + (last - first) * k / max(steps, 1)) for k in range(steps + 1))
        return hits
