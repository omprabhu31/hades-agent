"""Stationary, visible marks from Theseus' god between Wrath casts (342, 354).

A mark strikes once, about its fuse after the launch. While Theseus is slowed by
the hero's boons of Demeter it comes later: 0.76 s in his ordinary state, 0.85 with
her full Chill and up to 0.90 with a second slowdown (184 marks of live130 and
live133; a Heroic one, not met yet, is reckoned at up to 0.915). The bridge takes
the row away at the fuse, but the ring stays on the ground until it strikes, so
`GodMarks` remembers it. How far he is slowed is not known here: with such a boon
a strike may come at any time from the fuse to the latest of these."""

import math

from agent.env.lightning import THESEUS_STRIKES, VISIBLE_AGE
from agent.env.observations import unit_position

EARLY = 0.02  # before the fuse: by 0.017 s at most in 240 of Poseidon's strikes, 0.0203 in 771 of Athena's
LATE = 0.02  # after it: by 0.013 s while nothing slows him
LATE_CHILLED = 0.17  # by 0.148 s with her boons, and by 0.156 to 0.165 s reckoned for a Heroic second slowdown
SURE = 0.5  # what a mark that may strike him counts at the least (`Marks.strikes`)
_TICK = 0.04  # a strike's time is looked at in steps no longer than this
BODY = 15.0  # the hero's body reaches a little beyond its ground point


class Marks:
    """The marks that can still reach him: (from when, until when, centre, half width, half height)."""

    def __init__(self, marks, near):
        self.marks, self.near = marks, near

    def strikes(self, _now, way, until, shielded=None, early=0.0):
        """How many can strike him within `until` seconds on `way(seconds from now)`.
        One counts for a half if any moment at which it may come finds him in it,
        unprotected, and for up to one by the share of those moments: so a way that is
        clear for certain goes first, then one that is clear sooner."""
        return sum(self._struck(mark, way, until, shielded, early) for mark in self.marks)

    @staticmethod
    def _struck(mark, way, until, shielded, early):
        first, last, (x, y), rx, ry = mark
        first = max(0.0, first - early)
        if first > until:
            return 0
        parts, found = max(1, math.ceil((last - first) / _TICK - 1e-9)), 0
        for part in range(parts + 1):
            at = first + (last - first) * part / parts
            if shielded and shielded[0] <= at <= shielded[1]:
                continue
            hx, hy = way(at)
            found += ((hx - x) / rx) ** 2 + ((hy - y) / ry) ** 2 <= 1
        return SURE + (1 - SURE) * found / (parts + 1) if found else 0


class GodMarks:
    """The rings he has seen on the ground and that have not struck yet."""

    def __init__(self):
        self._visit = None
        self._drawn = []  # [kind, centre, launch]

    def observe(self, visit, now, rows, *, chilled=False, in_view=lambda place: False):
        """`rows`: `groundWarnings` of the policy's view; `chilled`: the hero holds a
        boon of Demeter; `in_view`: whether a ring at a place would be in the picture now."""
        if visit != self._visit:
            self._visit, self._drawn = visit, []
        self._late = LATE_CHILLED if chilled else LATE
        seen = []
        for row in rows or ():
            kind = row.get("kind")
            if not isinstance(kind, str) or kind not in THESEUS_STRIKES or kind not in VISIBLE_AGE:
                continue
            fuse, age, centre = THESEUS_STRIKES[kind][0], row.get("age"), unit_position(row)
            if (centre is None or isinstance(age, bool) or not isinstance(age, (float, int))
                    or not VISIBLE_AGE[kind] <= age < fuse):
                continue
            seen.append([kind, centre, now - age])
        for kind, centre, born in self._drawn:
            fuse = THESEUS_STRIKES[kind][0]
            if not born <= now <= born + fuse + self._late:
                continue  # it has struck, or the clock was set back
            if any(kind == other and math.dist(centre, place) < 1 and abs(born - since) < 0.3
                   for other, place, since in seen):
                continue
            if now - born < fuse - 0.05 and in_view(centre):
                continue  # gone before its time: all are cleared when a fight ends
            seen.append([kind, centre, born])
        self._drawn = seen

    def around(self, now, position, speed, dash=math.inf):
        """Those that can strike him here, or where he can be by then."""
        marks, near = [], False
        for kind, centre, born in self._drawn:
            fuse, rx, ry = THESEUS_STRIKES[kind]
            left = born + fuse - now
            rx, ry = rx + BODY, ry + BODY
            gap = math.dist(position, centre) - rx - speed * max(0.0, left + self._late)
            near |= gap <= 0
            # A dash out of a nearby mark can reach others beyond walking range.
            # Those beyond the dash as well cannot hit him: they would only cost time.
            if gap <= dash:
                marks.append((max(0.0, left - EARLY), max(0.0, left + self._late), centre, rx, ry))
        return Marks(marks, near)
