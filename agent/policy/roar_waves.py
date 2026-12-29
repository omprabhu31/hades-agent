"""The waves of the Hydra's side heads as they are drawn on screen (handoff 327).

More than half of the side heads' Roars that hit him came from a head out of
view, so there was no fire cue to follow a wave from. The gated rows of
`obs.shots` show the wave itself: its place to 25 units, its direction to 10
degrees and the time since it was first shown. Its speed is not in a row. It is
measured from one row to the next, or known if he saw the head fire it."""

import math
from dataclasses import dataclass

ROW = "roar"
ACCELERATION = 450.0   # HydraRoar, EnemyProjectiles.sjson
SPEEDS = 200.0, 1240.0  # from the slowest start to the end of its range
# Until it has been measured. Waves not seen to leave their head come from afar:
# a quarter of all first rows of live112 to live115 were faster than 996.
UNSEEN_SPEED = 1000.0
BASELINE = 0.15        # seconds of rows that make a speed: the rounding is then up to 170 units/s
ROUNDING = 12.5
TRACK = 60.0           # furthest a row may be from the line of the one before
STRAIGHT = 150.0       # flown so far, its own two places tell its direction better than a row


@dataclass
class RoarWave:
    point: tuple[float, float]
    heading: float  # radians
    time: float
    age: float
    first: tuple[tuple[float, float], float]  # where and at what age its first row was
    row_heading: float
    speed: float = UNSEEN_SPEED
    followed: bool = False  # he saw it leave the head

    def along(self, position) -> float:
        """How far a place is ahead of the wave's middle."""
        dx, dy = position[0] - self.point[0], self.point[1] - position[1]
        return dx * math.cos(self.heading) + dy * math.sin(self.heading)

    def aside(self, position) -> float:
        dx, dy = position[0] - self.point[0], self.point[1] - position[1]
        return abs(dy * math.cos(self.heading) - dx * math.sin(self.heading))

    def travel(self, seconds) -> float:
        return self.speed * seconds + ACCELERATION * seconds * seconds / 2


def read(rows) -> list[tuple[tuple[float, float], float, float]]:
    """Place, direction in radians and age of each drawn wave."""
    out = []
    for row in rows if isinstance(rows, list) else ():
        if not isinstance(row, dict) or row.get("kind") != ROW:
            continue
        values = [row.get(key) for key in ("x", "y", "direction", "age")]
        if all(isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e6
               for value in values):  # also false for nan
            out.append(((values[0], values[1]), math.radians(values[2]), values[3]))
    return out


def follow(waves: list[RoarWave], rows, now: float) -> list[RoarWave]:
    """The waves drawn now, each with what was learnt of it from earlier rows."""
    before, out = list(waves), []
    for point, heading, age in read(rows):
        found = []
        for index, wave in enumerate(before):
            step = age - wave.age
            ahead = wave.along(point)
            if (wave.row_heading == heading and 0 < step <= now - wave.time + 0.1 and wave.aside(point) <= TRACK
                    and SPEEDS[0] * step - 3 * ROUNDING <= ahead <= SPEEDS[1] * step + 3 * ROUNDING):
                found.append((abs(ahead - wave.travel(step)), index, wave))
        if not found:
            out.append(RoarWave(point, heading, now, age, (point, age), heading))
            continue
        wave = min(found)[2]
        before.remove(wave)
        step, base = age - wave.age, age - wave.first[1]
        (x, y), flown = wave.first[0], math.dist(point, wave.first[0])
        if flown >= STRAIGHT:
            wave.heading = math.atan2(y - point[1], point[0] - x)
        if wave.followed or base < BASELINE:
            speed = wave.speed + ACCELERATION * step
        else:  # the mean speed since its first row, brought on to now
            speed = flown / base + ACCELERATION * base / 2
        wave.speed = min(SPEEDS[1], max(SPEEDS[0], speed))
        wave.point, wave.time, wave.age = point, now, age
        out.append(wave)
    return out
