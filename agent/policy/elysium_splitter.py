"""Short-horizon estimates from drawn Splitter launches and bursts."""
from dataclasses import dataclass
import math

from agent.env.lightning import EDGE_HEIGHT, EDGE_WIDTH, cue_box, in_box, picture

UNITS = {"SplitShotUnit", "SplitShotUnitElite"}
_CHARGE = "EnemyWretchCasterAttackCharge_SplitShot"
_SPEED = 570.0
_FUSE = 2.1
_RANGE = 1200.0
_BARREL = 55.0
_SHARD_DELAY = 0.2
_SHARD_Y_SCALE = 0.65
# Ten spokes are 36 degrees apart. Beyond this distance the gaps are too
# wide to treat as a single front without seeing the individual bearings.
_SHARD_GUARD_REACH = 220.0
_ORB_CLEARANCE = 64.0
_SHARD_CLEARANCE = 58.0
_POP_CLEARANCE = 110.0
_HORIZON = 0.30
_EVENT_MEMORY = 0.30
_POP_MATCH_DISTANCE = 96.0
_POP_MATCH_TIME = 0.15


def _number(value):
    return type(value) in (int, float) and -1e9 <= value <= 1e9


def _point(row):
    x, y = row.get("x"), row.get("y")
    return (x, y) if _number(x) and _number(y) else None


def _windup_box(hero, view):
    shown = picture(view)
    if shown is None:
        return cue_box({"x": hero[0], "y": hero[1]}, view, half=(800.0, 400.0))
    # Follow the HUD insets and retain the minimum edge clearances from Lua.
    x, y, wide, high = shown
    left, right, top, bottom = cue_box(None, view)
    return max(left, x - wide + EDGE_WIDTH), right, top, min(bottom, y + high - EDGE_HEIGHT)


def _events(obs):
    rows = obs.get("splitShotEvents")
    if not isinstance(rows, (list, tuple)):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind, age, bearing = row.get("kind"), row.get("age"), row.get("bearing")
        point = _point(row)
        if kind not in ("launch", "pop") or point is None or not _number(age) or not 0 <= age <= _EVENT_MEMORY:
            continue
        if kind == "launch" and not _number(bearing):
            continue
        yield age, kind, point, bearing if kind == "launch" else None, row.get("elite") is True


@dataclass
class _Orb:
    origin: tuple[float, float]
    direction: tuple[float, float]
    launch: float
    reach: float

    @property
    def pop(self):
        return self.launch + self.reach / _SPEED

    def point(self, at):
        distance = max(0.0, min(self.reach, (at - self.launch) * _SPEED))
        return tuple(axis + distance * step for axis, step in zip(self.origin, self.direction))


def _orbs(origin, bearing, when, elite, wall_stop):
    for offset in (-30, 0, 30) if elite else (0,):
        angle = bearing + offset
        radians = math.radians(angle)
        direction = math.cos(radians), -math.sin(radians)
        start = tuple(axis + _BARREL * step for axis, step in zip(origin, direction))
        reach = wall_stop(start, angle, min(_RANGE, _SPEED * _FUSE))
        yield _Orb(start, direction, when, reach)


class SplitterThreat:
    def __init__(self):
        self.flights = []
        self.bursts = []
        self.seen = {}

    def observe(self, obs, hero, now, wall_stop):
        self.flights = [orb for orb in self.flights
                        if now < orb.pop + _SHARD_DELAY + (_SHARD_GUARD_REACH + _SHARD_CLEARANCE) / _SPEED]
        self.bursts = [(point, time) for point, time in self.bursts
                       if now < time + _SHARD_DELAY + (_SHARD_GUARD_REACH + _SHARD_CLEARANCE) / _SPEED]
        self.seen = {key: time for key, time in self.seen.items() if now - time <= 0.6}
        for age, kind, point, bearing, elite in sorted(_events(obs), key=lambda event: -event[0]):
            when = now - age
            key = kind, point, bearing, elite
            if abs(when - self.seen.get(key, -math.inf)) <= 0.25:
                continue
            self.seen[key] = when
            if kind == "launch":
                self.flights.extend(_orbs(point, bearing, when, elite, wall_stop))
            else:
                candidates = [orb for orb in self.flights
                              if orb.launch - 0.05 <= when <= orb.pop + _POP_MATCH_TIME]
                nearest = min(candidates, key=lambda orb: math.dist(point, orb.point(when)), default=None)
                if nearest is not None and math.dist(point, nearest.point(when)) <= _POP_MATCH_DISTANCE:
                    self.flights.remove(nearest)
                self.bursts.append((point, when))

        # The last part of the visible charge buys one step against point-blank
        # launches. Rebuild each frame so an interrupted charge cannot linger.
        charging = []
        box = _windup_box(hero, obs.get("view"))
        for enemy in obs.get("enemies") or ():
            pose = enemy.get("windup") or {}
            if not isinstance(pose, dict):
                continue
            age, bearing = pose.get("ago"), enemy.get("angle")
            if (enemy.get("name") not in UNITS or pose.get("name") != _CHARGE
                    or not _number(age) or age < 0.32 or not _number(bearing)):
                continue
            origin = _point(enemy)
            if not in_box(box, origin):
                continue
            charging.extend(_orbs(origin, bearing, now + max(0.0, 0.5 - age),
                                  enemy["name"] == "SplitShotUnitElite", wall_stop))
        return [*self.flights, *charging]

    def shards_in(self, hero, now, window):
        """The next shards of a burst he saw to go through him in `window`, or None.

        Returns the seconds left and whether an orb itself hit him. Close to a burst he stands in the way of several of its ten shards at
        once, and none of its gaps is wide enough for him."""
        due, struck = [], False
        for (x, y), pop in self.bursts:
            gap = math.hypot(hero[0] - x, (hero[1] - y) / _SHARD_Y_SCALE)
            if gap < _POP_CLEARANCE:
                left = pop + _SHARD_DELAY + max(0.0, gap - _SHARD_CLEARANCE) / _SPEED - now
                if window[0] <= left <= window[1]:
                    due.append(left)
                    struck |= math.dist(hero, (x, y)) < _ORB_CLEARANCE
        return (min(due), struck) if due else None

    def step_cost(self, start, end, now, duration, orbs):
        """Penetration sampled along the step and its immediate endpoint."""
        horizon = max(duration, _HORIZON)
        samples = math.ceil(horizon / 0.05)
        bursts = [*self.bursts, *((orb.point(orb.pop), orb.pop) for orb in orbs if orb.pop <= now + horizon)]
        cost = 0.0
        for i in range(1, samples + 1):
            elapsed = horizon * i / samples
            fraction = min(1.0, elapsed / duration)
            hero = tuple(a + (b - a) * fraction for a, b in zip(start, end))
            at = now + elapsed
            for orb in orbs:
                if orb.launch <= at <= orb.pop:
                    cost += max(0.0, _ORB_CLEARANCE - math.dist(hero, orb.point(at)))
            for (x, y), pop in bursts:
                age = at - pop
                if age < -0.05:
                    continue
                gap = math.hypot(hero[0] - x, (hero[1] - y) / _SHARD_Y_SCALE)
                front = _SPEED * max(0.0, age - _SHARD_DELAY)
                if front <= _SHARD_GUARD_REACH + _SHARD_CLEARANCE:
                    # Leave the burst centre before the shards start moving.
                    clearance = _POP_CLEARANCE if age <= _SHARD_DELAY else _SHARD_CLEARANCE
                    cost += max(0.0, clearance - abs(gap - front))
        return cost
