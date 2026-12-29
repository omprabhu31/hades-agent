"""Where to stand, and which way to dash, for Theseus' spin (handoff 326).

He lunges at the hero and strikes twice, 0.2 and 0.4 s after the launch. One dash
protects from the first strike only, so what counts is where it ends."""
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
