"""Theseus' Wrath in his second phase (handoff 274).

He raises himself for about 0.4 s and then calls 30 strikes of his god within
4.5 s. Each leaves a mark on the ground where the hero stands at that moment
and bursts there 0.75 s later. Played over the three recorded spells (live116,
live117) this gives all 17 hits.

So a hero who keeps running is never there when a mark bursts, and one who
stands to swing takes 10 health seven times a second. `strikes` plays a way
forward against the marks already down and those his own way will add.

It starts with the pose, if that was in view. If Theseus is out of view, it
starts with the second of two equal losses of health within a third of a
second. In view that would not do: two hits of his spin look the same. The
marks lie under the hero, so they need no Theseus in view. He calls none before
his health bar is half empty (18 recorded spells: 0.48 to 0.50 left), so two
equal losses mean nothing until then (handoff 338). The bar is drawn all the
time, also with him out of view.
"""

from collections import deque

POSE = "Theseus_WrathStart"
FUSE = 0.75
SPELL = 4.6  # seconds from the end of the pose to the last strike: 30, every 0.15 s (WeaponData.lua)
EVERY = 0.13  # a little closer, as recorded in two of four spells
HALF_X, HALF_Y = 265.0, 160.0  # DamageRadius 250 by 0.6 (EnemyProjectiles.sjson), with a little for the body
HALF_EMPTY = 0.55  # of his bar, with a little to spare
_TICK = 0.35  # between two bursts on a hero who stands, with a frame or two to spare


class Wrath:
    def __init__(self) -> None:
        self._visit = None
        self._trail: deque = deque()  # (game time, the hero's place)
        self.clear()

    def clear(self) -> None:
        self._trail.clear()
        self.since = self.until = -float("inf")  # the first and the last strike
        self._hp = None
        self._loss = -float("inf"), 0  # the last loss of health: when, how much
        self._second_phase = False

    def observe(self, visit, now, hero, hp, theseus, bar=None) -> None:
        """`hp`: the hero's; `theseus`: his row while he is in view, else None; `bar`: the share left in his bar."""
        if visit != self._visit or self._trail and now < self._trail[-1][0]:
            self._visit = visit
            self.clear()
        if not self._trail or now > self._trail[-1][0]:
            self._trail.append((now, hero))
        while now - self._trail[0][0] > FUSE + 0.5:
            self._trail.popleft()
        self._second_phase = self._second_phase or bar is not None and bar <= HALF_EMPTY
        lost = self._hp - hp if self._hp is not None and hp is not None else 0
        if hp is None or lost < 0:
            self._loss = -float("inf"), 0  # healed, a Death Defiance, or no bar to read
        self._hp = hp
        if ((theseus or {}).get("windup") or {}).get("name") == POSE:
            if now > self.until:
                self.since = now
            self.until = now + SPELL
        elif now <= self.until + FUSE + _TICK:
            self._loss = -float("inf"), 0  # the last marks of a spell already known
        elif lost > 0:
            when, before = self._loss
            if theseus is None and self._second_phase and now - when <= _TICK and abs(lost - before) < 1:
                self.since, self.until = when - FUSE, now + SPELL - FUSE
            self._loss = now, lost

    def live(self, now) -> bool:
        """Whether a mark is on the ground or still to come."""
        return now < self.until + FUSE

    def _marks(self, now):
        """(burst, place) of the marks on the ground."""
        trail = list(self._trail)
        at = min(now, self.until)
        while at > max(now - FUSE, self.since) and at >= trail[0][0]:
            later = next(k for k, (seen, _) in enumerate(trail) if seen >= at)
            (t1, b), (t0, a) = trail[later], trail[max(0, later - 1)]
            share = (at - t0) / (t1 - t0) if t1 > t0 else 1.0
            yield at + FUSE, (a[0] + share * (b[0] - a[0]), a[1] + share * (b[1] - a[1]))
            at -= EVERY

    def strikes(self, now, way, until, shielded=None) -> int:
        """Marks that burst on him within `until` seconds if he goes `way(seconds from now)`."""
        def struck(burst, place):
            left = burst - now
            if not 0 <= left <= until or shielded and shielded[0] <= left <= shielded[1]:
                return False
            x, y = way(left)
            return ((x - place[0]) / HALF_X) ** 2 + ((y - place[1]) / HALF_Y) ** 2 <= 1

        hits = sum(struck(burst, place) for burst, place in self._marks(now))
        ahead = EVERY
        while ahead + FUSE <= until and now + ahead <= self.until:
            hits += struck(now + ahead + FUSE, way(ahead))
            ahead += EVERY
        return hits
