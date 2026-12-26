"""Where and when a Grenadier's three bombs go off (handoff 247).

The burst flies out from the Grenadier: one bomb along its facing, one 120
degrees to each side. In 45 recorded bursts (live107 to live113) the 135 bombs
came down 217 units out, on a circle flattened to 0.75 as in the game's data:
6 units off at the median, 17 at 90%. The times are the medians recorded.

Everything here comes from the Grenadier as he sees it: its place and facing
just before the shot. After the shot it turns to leap away.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

BLASTS = ((0.75, 0.0), (0.825, -math.tau / 3), (0.90, math.tau / 3))  # seconds after the shot, turn
OUT = 217.0
SQUASH = 0.75  # ProjectileAngleOffsetScaleY
RADIUS = 280.0  # DamageRadius
FLAT = 0.58  # DamageRadiusScaleY
OVER = 0.05  # a blast this long past is over (one bridge frame)
WALK_ROOM = 25.0  # the bombs scatter by up to 17 units in 9 of 10
LATENCY = 0.05  # a decision reaches the game one frame later


@dataclass(frozen=True)
class Burst:
    origin: tuple[float, float]
    axis: float  # radians, as the bridge gives it: y grows downwards
    launch: float

    def blasts(self, now):
        """(centre, seconds left) of each bomb still to go off."""
        found = []
        for after, turn in BLASTS:
            left = self.launch + after - now
            if left > -OVER:
                way = self.axis + turn
                found.append(((self.origin[0] + OUT * math.cos(way), self.origin[1] - OUT * SQUASH * math.sin(way)), left))
        return found


def caught(point, centre, room=WALK_ROOM) -> bool:
    return math.hypot(point[0] - centre[0], (point[1] - centre[1]) / FLAT) < RADIUS + room


def ways_out(position, headings, blasts, speed, step=27.0, least=0.0):
    """{heading: the shortest walk that keeps clear of every blast as it goes off}.

    `headings` maps a heading to its direction. He walks at once and then stands;
    he can stop only at his next decision, `least` units on."""
    found = {}
    last = max((left for _, left in blasts), default=0.0)
    for heading, (dx, dy) in headings.items():
        for count in range(math.ceil(max(0.0, last - LATENCY) * speed / step) + 1):
            way = least + count * step
            if not any(caught((position[0] + dx * walked, position[1] + dy * walked), centre)
                       for centre, left in blasts
                       for walked in (min(way, max(0.0, left - LATENCY) * speed),)):
                found[heading] = way
                break
    return found
