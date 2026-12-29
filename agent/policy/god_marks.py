"""Stationary, visible marks from Theseus' god between Wrath casts (342)."""

import math

from agent.env.lightning import THESEUS_STRIKES, VISIBLE_AGE
from agent.env.observations import unit_position


class GodMarks:
    def __init__(self, rows, position, speed, dash=math.inf):
        self.marks = []
        self.near = False
        for row in rows:
            kind = row.get("kind")
            if not isinstance(kind, str) or kind not in THESEUS_STRIKES or kind not in VISIBLE_AGE:
                continue
            fuse, rx, ry = THESEUS_STRIKES[kind]
            age, centre = row.get("age"), unit_position(row)
            if (centre is None or isinstance(age, bool) or not isinstance(age, (float, int))
                    or not VISIBLE_AGE[kind] <= age < fuse):
                continue
            left = fuse - age
            # The hero's body reaches a little beyond its ground point.
            rx, ry = rx + 15, ry + 15
            gap = math.dist(position, centre) - rx - speed * left
            self.near |= gap <= 0
            # A dash out of a nearby mark can reach others beyond walking range.
            # Those beyond the dash as well cannot hit him: they would only cost time.
            if gap <= dash:
                self.marks.append((left, centre, rx, ry))

    def strikes(self, _now, way, until, shielded=None, early=0.0):
        hits = 0
        for left, (x, y), rx, ry in self.marks:
            at = max(0.0, left - early)
            if at > until or shielded and shielded[0] <= at <= shielded[1]:
                continue
            hx, hy = way(at)
            hits += ((hx - x) / rx) ** 2 + ((hy - y) / ry) ** 2 <= 1
        return hits
