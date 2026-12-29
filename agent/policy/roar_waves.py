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
AGE_STEP, AGE_SLACK = (0.9, 1.3), 0.03  # of a row's age to the policy's clock, as for the Wave-Makers' waves
MEMORY = 1.0           # seconds a wave without a row is remembered; none flies for more than 2.4
ROW_TURN = math.radians(5)  # a row's direction is rounded to 10 degrees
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


def _carries_on(wave: RoarWave, row, now: float) -> float | None:
    """How far a row is from where this wave should be by now, or None if it is another one."""
    point, heading, age = row
    step, passed = age - wave.age, now - wave.time
    ahead, aside = wave.along(point), wave.aside(point)
    if (wave.row_heading != heading or step <= 0 or aside > TRACK
            or not AGE_STEP[0] * passed - AGE_SLACK <= step <= AGE_STEP[1] * passed + AGE_SLACK
            or not SPEEDS[0] * step - 3 * ROUNDING <= ahead <= SPEEDS[1] * step + 3 * ROUNDING):
        return None
    return math.hypot(ahead - wave.travel(step), aside)


def follow(waves: list[RoarWave], rows, now: float, gone: list[RoarWave] | None = None) -> list[RoarWave]:
    """The waves drawn now, each with what was learnt of it from earlier rows.

    `gone` holds those without a row for a while (out of the box for the rows, or
    hidden). It is kept up to date here, so that one that comes back is known."""
    seen = read(rows)
    known = [*waves, *(wave for wave in gone or () if now - wave.time <= MEMORY)]
    # The best pairs first, whatever the order of the rows: the three waves of
    # a fan have one age and nearly one direction, and differ to the side.
    pairs = sorted((gap, index, number) for index, row in enumerate(seen) for number, wave in enumerate(known)
                   if (gap := _carries_on(wave, row, now)) is not None)
    match, taken = {}, set()
    for _, index, number in pairs:
        if index not in match and number not in taken:
            match[index] = known[number]
            taken.add(number)
    out = []
    for index, (point, heading, age) in enumerate(seen):
        wave = match.get(index)
        if wave is None:
            out.append(RoarWave(point, heading, now, age, (point, age), heading))
            continue
        step, base = age - wave.age, age - wave.first[1]
        (x, y), flown = wave.first[0], math.dist(point, wave.first[0])
        if flown >= STRAIGHT:
            # A row's direction is right to 5 degrees, so what two rounded places say beyond that is wrong.
            turn = math.remainder(math.atan2(y - point[1], point[0] - x) - heading, math.tau)
            wave.heading = heading + max(-ROW_TURN, min(ROW_TURN, turn))
        if wave.followed or base < BASELINE:
            speed = wave.speed + ACCELERATION * step
        else:  # the mean speed since its first row, brought on to now
            speed = flown / base + ACCELERATION * base / 2
        wave.speed = min(SPEEDS[1], max(SPEEDS[0], speed))
        wave.point, wave.time, wave.age = point, now, age
        out.append(wave)
    if gone is not None:
        gone[:] = [wave for number, wave in enumerate(known) if number not in taken and now - wave.time <= MEMORY]
    return out
