"""Where to stand, and which way to dash, for Theseus' spin (handoff 326).

He lunges at the hero and strikes twice, 0.2 and 0.4 s after the launch. One dash
protects from the first strike only, so what counts is where it ends.

With Demeter as his god the launch itself chills the hero, however far off he
stands (23 of 23 spins, live123 and live132): for a second he walks at a third of
his speed, and a dash carries him 90 units instead of 290, but ends the cold. Its
protection keeps the cold off as well, so one ordered just before the launch goes
its full length (handoff 347)."""
import math

from agent.env.actions import AIM_SECTORS
from agent.env.navigation import combat_direction

WALK = 540.0  # units a second
DASH, DASH_SECONDS, DASH_LAG = 300.0, 0.165, 0.04  # as recorded, live118 to live121
ORDER = 0.1  # the dash is ordered about so long after the launch
SECOND = 0.4  # the second strike, after the launch
REACH, FLAT = 470.0, 0.64  # as in heuristic.py
# He can fly through the hero, but from near him half of the lunges ended short
# (4 of 8, live118 to live121): count on neither.
LUNGE, BODY = 390.0, 80.0
ENOUGH = 1.15  # clearance beyond this is no better
BULL = 220.0  # nearer than this Asterius swings, and holds up whoever walks into him
STRIKES = (0.2, SECOND)
SPEED = 1350.0  # of the lunge
# The policy counts on a launch 0.6 s after the wind-up began. It came after 0.48 to
# 0.5 s in nine spins of ten, else after 0.6 to 0.62 s. A dash covers 0.03 to 0.255 s
# after its order: ordered so long before the earlier time always that one, and the
# later one unless it was ordered in the first 0.02 s of this. In the model a shorter
# window loses more spins than that costs.
EARLY = 0.11
THROUGH = (0.04, 0.15)
# Clearance that is enough for it. Less than out of reach (0.95), as `through` counts on
# the worst of all cases, and a blow then seldom costs more than after the ordinary dash.
OUT = 0.9
LEAD = 0.1  # a dash through the launch is ordered about so long before it
COLD_WALK, COLD_SECONDS = 168.0, 1.0
TICK = 0.25  # so long after the launch the cold strikes again, and no dash through the launch covers that
AWAY = 5.0  # not looked at for so long: another fight
_PARTS = (1.0, 0.75, 0.5, 0.25)


def reach(point, move, distance, clear):
    """How far a step gets before a wall stops it."""
    dx, dy = combat_direction(move - 1)
    for part in _PARTS:
        end = point[0] + dx * distance * part, point[1] + dy * distance * part
        if clear(point, end):
            return end
    return point


def carried(left):
    """The way from the order of a dash until a strike `left` seconds on."""
    dash = min(1.0, max(0.0, left - DASH_LAG) / DASH_SECONDS)
    return DASH * dash + WALK * max(0.0, left - DASH_LAG - DASH_SECONDS)


def room(point, boss):
    """Clearance from a strike round `boss`: at 1 it no longer reaches."""
    return min(ENOUGH, math.hypot(point[0] - boss[0], (point[1] - boss[1]) / FLAT) / REACH)


def lunge(origin, ahead, clear):
    """How far his lunge gets before a wall ends it."""
    for part in range(6, 0, -1):
        way = LUNGE * part / 6
        if clear(origin, (origin[0] + way * ahead[0], origin[1] + way * ahead[1])):
            return way
    return 0.0


def past(position, move, left, bull):
    """Whether a walk of `left` seconds along `move` leads nearer to Asterius
    at `bull` than he may be, and nearer than the hero is to him now."""
    dx, dy = combat_direction(move - 1)
    size, way = math.hypot(dx, dy), WALK * left
    along = ((bull[0] - position[0]) * dx + (bull[1] - position[1]) * dy) / size ** 2
    along = min(way, max(0.0, along))
    near = math.hypot(position[0] + dx * along - bull[0], position[1] + dy * along - bull[1])
    return near < min(BULL, math.dist(position, bull) - 1.0)


def after_walk(position, origin, move, left, clear, best=0.0):
    """The clearance at the second strike of the best dash, if he walks along
    `move` until the launch in `left` seconds, whether or not the hero stops the lunge.
    No less than `best`, which another walk already gives."""
    launch = reach(position, move, WALK * left, clear)
    axis = math.atan2(launch[1] - origin[1], launch[0] - origin[0])
    start = reach(launch, move, WALK * (ORDER + DASH_LAG), clear)
    ahead = math.cos(axis), math.sin(axis)
    full = lunge(origin, ahead, clear)
    bosses = [(origin[0] + way * ahead[0], origin[1] + way * ahead[1])
              for way in (full, min(full, max(0.0, math.dist(origin, launch) - BODY)))]
    way = carried(SECOND - ORDER)
    ends = []
    for dash in range(1, AIM_SECTORS + 1):
        dx, dy = combat_direction(dash - 1)
        end = start[0] + dx * way, start[1] + dy * way
        ends.append((min(room(end, boss) for boss in bosses), dash))
    # The farthest first: a look at the map only while one could still be better.
    for free, dash in sorted(ends, reverse=True):
        if free <= best:
            break
        end = reach(start, dash, way, clear)
        best = max(best, min(room(end, boss) for boss in bosses))
    return best


class Chill:
    """The cold of Theseus' god, as the hero's health bar shows it: his spin's
    launch costs 1 to 3 health at once, with Demeter alone. Dionysus' poison can
    look the same once, so a launch that costs nothing takes it back."""

    def __init__(self) -> None:
        self._visit = None
        self.clear()

    def clear(self) -> None:
        self.known = False  # his god is Demeter
        self._hp = self._now = None
        self._small = -math.inf  # the last small loss: poison takes one a second
        self._launch = None  # the launch now looked at, and whether it could cost nothing and has so far
        self._free = self._sure = False
        self.until, self.dash = -math.inf, 1.0  # the cold's end, and the share of a dash left in it

    def observe(self, visit, now, hp, launch, dashed, sure=True) -> None:
        """`hp`: as drawn, else None; `launch`: when he was seen to launch a spin,
        else None; `dashed`: the order of the last dash; `sure`: the launch itself was
        seen, not reckoned from the wind-up, and no Call shielded him from it."""
        if visit != self._visit or self._now is not None and not 0 <= now - self._now < AWAY:
            self._visit = visit
            self.clear()
        lost = self._hp - hp if self._hp is not None and hp is not None else None
        before = self._now
        self._hp, self._now = hp, now
        if launch is not None and (self._launch is None or abs(launch - self._launch) > 0.3):
            # Only with a look before it.
            self._launch, self._sure = launch, False
            self._free = before is not None and before <= launch + 0.02
        if launch is not None and sure and not self._sure:
            self._launch, self._sure = launch, True  # until now it was only expected
            # Nor if a dash kept the cold off.
            self._free = self._free and not 0 <= launch - dashed <= 0.27
        if self._launch is not None:
            self._free = self._free and lost == 0
            if now - self._launch >= STRIKES[0]:
                if self._free and self._sure:
                    self.known = False
                self._launch = None if launch is None else self._launch
                self._free = False
        if not lost or lost < 0:
            lost = 0
        if 0 < lost <= 3 and launch is not None and 0 <= now - launch <= STRIKES[0] and not 0.8 < now - self._small < 1.2:
            self.known = True
        if 0 < lost <= 6:
            self._small = now
            # A loss seen just after a dash came before it, and the dash ended the cold.
            if self.known and not 0 <= now - dashed <= 0.25:
                # The marks of his passive and his Wrath take 5, and chill longer.
                self.until, self.dash = (now + COLD_SECONDS, 0.30) if lost <= 3 else (now + 2.2, 0.15)
        if self.until > now and now - dashed <= 0.25:
            self.until = -math.inf

    def left(self, now) -> float:
        return max(0.0, self.until - now)

    def length(self, now) -> float:
        """How far a dash carries him now."""
        return DASH * (self.dash if self.until > now else 1.0)


def through(position, origin, left, clear, length, best=0.0, allowed=None):
    """The best dash ordered now, `left` seconds before the launch: its clearance
    at the worse of the two strikes, from where the walk on along it has led him
    by then, and its heading (0: none better than `best`). `allowed`: whether a
    heading may be taken at all."""
    def way(seconds):
        walk = max(0.0, seconds - DASH_LAG - DASH_SECONDS)
        cold = min(walk, max(0.0, seconds - left - TICK))
        return (length * min(1.0, max(0.0, seconds - DASH_LAG) / DASH_SECONDS)
                + WALK * (walk - cold) + COLD_WALK * cold)

    def worst(move, clear):
        launch = reach(position, move, way(left), clear)
        axis = math.atan2(launch[1] - origin[1], launch[0] - origin[0])
        ahead = math.cos(axis), math.sin(axis)
        full = lunge(origin, ahead, clear)
        free = ENOUGH
        for strike in STRIKES:
            end = reach(position, move, way(left + strike), clear)
            gone = min(full, SPEED * (strike - 0.01))
            for far in (gone, min(gone, max(0.0, math.dist(origin, launch) - BODY))):
                free = min(free, room(end, (origin[0] + far * ahead[0], origin[1] + far * ahead[1])))
        return free

    # As in `after_walk`, the map only while a heading could still be better on open
    # floor. (A wall that stops his lunge can make one better yet: not looked for.)
    heading = 0
    for free, move in sorted(((worst(move, lambda *_: True), move) for move in range(1, AIM_SECTORS + 1)), reverse=True):
        if free <= best:
            break
        if (allowed is None or allowed(move)) and (free := worst(move, clear)) > best:
            best, heading = free, move
    return best, heading


def through_walk(position, origin, move, left, clear, best=0.0, *, cold=0.0, share=1.0):
    """As `after_walk`, for a dash through the launch in `left` seconds. The hero
    is chilled for another `cold` seconds, and a dash then goes only `share` as far."""
    walk = max(0.0, left - LEAD)
    slow = min(walk, cold)
    start = reach(position, move, COLD_WALK * slow + WALK * (walk - slow), clear)
    return through(start, origin, min(left, LEAD), clear, DASH * (share if cold > walk else 1.0), best)[0]
