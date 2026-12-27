"""Where Alecto's thrown saws may be, as a cloud of guesses (handoffs 154, 187).

The bridge cannot list live projectiles. Her throw is drawn: the
AlectoWhipShotCharge pose, then `firedAgo` restarting, with her position and
facing. From there each guess flies HarpyWhipShot's course
(EnemyProjectiles.sjson): 400 units/s, turning towards the hero's visible
position at about 35 degrees a second for 12 s, and thrown back by the outer
walls. A visible loss of HP of a saw's size favours guesses near the hero, and
standing unhurt rules out guesses on top of him.

This ranks risk; it does not locate a saw. Up to its first wall the course is
close to exact; after one, about four in ten modelled contacts are real
(handoff 187). Callers compare risks, not distances.
"""
import math

import numpy as np

from agent.env.lightning import CAMERA_HALF_HEIGHT, CAMERA_HALF_WIDTH
from agent.env.observations import unit_position, visible_hud
from agent.macro import planner

ROOM = "A_Boss02"
BOSS = "Harpy2"
POSE = "AlectoWhipShotCharge"
_SPEED = 400.0
_LIFE = 12.0
_RADIUS = {False: 125.0, True: 175.0}  # HarpyWhipShot, HarpyWhipShotRage
_SCALE = 1.3, 0.7
_FAST_CHARGE = 0.8  # normal throws leave 0.94 to 1.14 s after the pose, enraged ones 0.61 to 0.66 s
# At a wall (handoff 187, from 37 saws with logged ends): a saw turns when its
# own body (90 by 45, scaled) reaches it, leaves near the wall's normal, blended
# from straight back, and homes again after a moment.
_BODY = 1.25 * 90.0, 1.25 * 45.0
_BOUNCE = 0.85
_PAUSE = 0.25
# Fitted on live071-074 only.
_GUESSES = 48
_TURN, _TURN_SPREAD = math.radians(35), math.radians(7)
_AIM_SPREAD, _DELAY_SPREAD = math.radians(4), 0.04
_WOBBLE, _DRIFT = 0.25, 70.0  # heading (rad) and position (units) noise per root second
# About what the player sees: 910 by 450 units either side of the hero (the
# Fury arenas' view at ZoomFraction 0.9 less 150 units for camera lag, as in
# agent/env/lightning.py). A guess that leaves it drifts faster: an unseen saw
# is known less well, never tracked as if it were seen.
_VIEW = CAMERA_HALF_WIDTH, CAMERA_HALF_HEIGHT
_UNSEEN = 1.6
_TICK = 1 / 30
_HANDOFF = 0.35  # longest wait from the last drawn pose to its release
_GAP = 1.0  # a longer silence (pause, hitch) loses the saws
_DETONATE = 0.2  # seconds between two hits of one saw
_HIT = (5, 8), (12, 15)  # HP lost to one saw hit or two
_BLAMELESS, _UNHURT = 0.15, 0.6
# A saw that keeps up with him hits every 0.2 s: two losses this close
# together, the last one this fresh (handoff 302).
_CHAIN, _FRESH = 0.35, 0.15
_DASH_SPEED = 650.0  # moving faster than any walk, so hits may pass him
IMMUNE = 0.2  # no recorded saw hit within 0.2 s of a dash


def arena(grid):
    """Half-planes of the four outer walls, pushed out by the saw's body.
    Saws fly over the pillars and the smaller props (handoff 187)."""
    rows = []
    for item in grid.geometry["blocking_polygons"]:
        if "Tile64Iso" not in item.get("kind", ""):
            continue
        points = item["vertices"]
        middle = np.mean(points, axis=0)
        sides = []
        for (ax, ay), (bx, by) in zip(points, [*points[1:], points[0]]):
            normal = np.array((by - ay, ax - bx), dtype=float)
            length = np.linalg.norm(normal)
            if length < 1e-6:
                continue
            normal /= length
            if normal @ (middle - (ax, ay)) > 0:
                normal = -normal
            sides.append((*normal, normal @ (ax, ay) + max(_BODY[0] * abs(normal[0]), _BODY[1] * abs(normal[1]))))
        rows.append(sides)
    if not rows:
        return None
    most = max(map(len, rows))
    return np.array([[*sides, *[sides[0]] * (most - len(sides))] for sides in rows])


class SawCloud:
    """Guesses for every saw thrown in one room visit, from visible state."""

    def __init__(self) -> None:
        self._walls = self._walls_grid = None
        self.reset()

    def reset(self) -> None:
        """Forget everything, on a new room visit or a new boss."""
        # Start of the newest drawn throw without a cloud; the caller guards it.
        self._uncovered = -math.inf
        self._struck = -math.inf, -math.inf  # the last two losses of a saw's size
        self._visit = None
        self._clear()

    def _clear(self) -> None:
        # x, y, heading, turn rate, enraged, weight, seconds before it homes
        # again after a wall; `born` names the throw
        self._rows = np.zeros((0, 7))
        self._born = np.zeros(0)
        self._starts: dict[float, float] = {}  # throw: when its pose began
        self._random = np.random.default_rng(0)  # repeatable decisions
        self._hero = self._seen = self._hp = self._pose = self._mirror = None
        self._fired = self._dashed = -math.inf

    def _lose(self) -> None:
        """Drop the clouds but remember that their saws may still be out."""
        starts = [start for born, start in self._starts.items() if (self._born == born).any()]
        if self._pose is not None:
            starts.append(self._pose[0])
        self._uncovered = max([self._uncovered, *starts])
        self._struck = -math.inf, -math.inf
        self._clear()

    def uncovered(self, now, window) -> bool:
        """A throw drawn within `window` seconds has no cloud: its launch was
        missed or off screen, or the map lapsed while its saw was out. A pose
        that ended without a release read yet counts too: its saw is out."""
        ended = self._pose is not None and self._seen is not None and self._pose[1] < self._seen
        return ended and now - self._pose[0] <= window or 0 <= now - self._uncovered <= window

    @property
    def ready(self) -> bool:
        """The map is aligned and this decision's hero position is known."""
        return self._hero is not None

    @property
    def alive(self) -> bool:
        return len(self._rows) > 0

    def riding(self, now) -> bool:
        """A saw is on him and stays there: it has hit twice running."""
        before, last = self._struck
        return last - before <= _CHAIN and 0 <= now - last <= _FRESH

    def observe(self, visit, now, obs, boss, grid, aligned, mirror, in_view) -> None:
        """Advance to `now` with the hero's visible path and note a new throw.

        `in_view`: she is on screen (CueView's box, which knows the camera's
        limits). Only then are her pose, release and facing used."""
        if visit != self._visit:
            self.reset()
            self._visit = visit
        hero = obs.get("hero") or {}
        position = unit_position(hero)
        if grid is not self._walls_grid:
            self._walls_grid, self._walls = grid, None if grid is None else arena(grid)
        if (not aligned or self._walls is None or hero.get("dead")
                or position is None or not all(map(math.isfinite, position))):
            self._lose()
            self._note_pose(now, boss, False)
            self._drop_pose()
            return
        if self._seen is not None and (mirror != self._mirror or not 0 <= now - self._seen <= _GAP):
            self._lose()
        self._mirror = mirror
        point = np.array(planner.transform(position, mirror))
        hp = visible_hud(obs).get("hp")
        seconds = 0.0 if self._seen is None else now - self._seen
        if hp is None:
            self._struck = -math.inf, -math.inf
        elif seconds > 0 and self._hp is not None and any(low <= self._hp - hp <= high for low, high in _HIT):
            self._struck = self._struck[1], now  # once a reading: time may stand still
        if seconds > 0:
            if math.dist(point, self._hero) > _DASH_SPEED * seconds:
                self._dashed = now
            if self.alive:
                self._fly(seconds, point)
                self._weigh(now, seconds, point, hp)
        self._hero, self._seen = point, now
        if seconds > 0 or self._hp is None or hp is None:
            self._hp = hp
        origin = unit_position(boss) if boss is not None else None
        # A pose already running when she came into view (`late`) has an unknown
        # length, which is what tells the two saws apart: the orbit covers it.
        late = ((boss or {}).get("windup") or {}).get("late")
        seen = (in_view and not late and origin is not None and boss.get("angle") is not None
                and math.isfinite(boss["angle"]))
        self._note_pose(now, boss, seen)
        self._throw(now, boss, origin)

    def _drop_pose(self) -> None:
        if self._pose is not None:
            self._uncovered = max(self._uncovered, self._pose[0])
            self._pose = None

    def _note_pose(self, now, boss, seen) -> None:
        windup = (boss or {}).get("windup") or {}
        if windup.get("name") == POSE:
            start = now - (windup.get("ago") or 0.0)
            if self._pose is not None and start > self._pose[0] + 0.3:
                self._drop_pose()  # the last charge never showed a release
            self._pose = start, now
        if not seen:
            self._drop_pose()

    def _throw(self, now, boss, origin) -> None:
        if self._pose is None:  # also whenever she is out of view
            return
        if now - self._pose[1] > _HANDOFF:
            self._drop_pose()
            return
        ago = boss.get("firedAgo")
        if ago is None:
            return
        fired, start = now - ago, self._pose[0]
        if not (0 <= ago <= 0.3 and fired > start + 0.3 and fired - self._fired > 0.3):
            return
        enraged = fired - start < _FAST_CHARGE
        self._pose, self._fired = None, fired
        self._starts = {born: begun for born, begun in self._starts.items() if now - born < _LIFE}
        self._starts[fired] = start
        facing = math.radians(boss["angle"])
        if self._mirror is not None:
            facing = math.pi - facing
        normal = self._random.normal
        heading = facing + normal(0, _AIM_SPREAD, _GUESSES)
        flown = _SPEED * np.maximum(0, ago + normal(0, _DELAY_SPREAD, _GUESSES))
        x, y = planner.transform(origin, self._mirror)
        rows = np.column_stack((
            x + flown * np.cos(heading), y - flown * np.sin(heading), heading,
            normal(_TURN, _TURN_SPREAD, _GUESSES), np.full(_GUESSES, enraged), np.full(_GUESSES, 1 / _GUESSES), np.zeros(_GUESSES)))
        self._rows = np.vstack((self._rows, rows))
        self._born = np.append(self._born, np.full(_GUESSES, fired))

    def _step(self, rows, hero_x, hero_y, seconds) -> None:
        """One tick of homing flight; a guess reaching a wall is thrown back."""
        turn = np.arctan2(rows[:, 1] - hero_y, hero_x - rows[:, 0]) - rows[:, 2]
        turn = (turn + math.pi) % math.tau - math.pi
        limit = np.where(rows[:, 6] > 0, 0.0, rows[:, 3] * seconds)
        rows[:, 6] = np.maximum(0.0, rows[:, 6] - seconds)
        heading = rows[:, 2] + np.clip(turn, -limit, limit)
        dx, dy = np.cos(heading) * _SPEED * seconds, -np.sin(heading) * _SPEED * seconds
        x, y = rows[:, 0] + dx, rows[:, 1] + dy
        walls = self._walls
        depth = x[:, None, None] * walls[..., 0] + y[:, None, None] * walls[..., 1] - walls[..., 2]
        inside, polygon = np.nonzero(depth.max(axis=2) < 0)
        if len(inside):
            side = walls[polygon, depth[inside, polygon].argmax(axis=1)]
            entering = dx[inside] * side[:, 0] + dy[inside] * side[:, 1] < 0
            back, first = np.unique(inside[entering], return_index=True)
            normal = np.arctan2(-side[entering][first, 1], side[entering][first, 0])
            reverse = heading[back] + math.pi
            x[back], y[back] = rows[back, 0], rows[back, 1]
            heading[back] = reverse + _BOUNCE * ((normal - reverse + math.pi) % math.tau - math.pi)
            rows[back, 6] = _PAUSE
        rows[:, 0], rows[:, 1], rows[:, 2] = x, y, heading

    def _fly(self, seconds, hero) -> None:
        steps = max(1, round(seconds / _TICK))
        tick = seconds / steps
        for index in range(steps):
            at = self._hero + (index + 1) / steps * (hero - self._hero)
            self._step(self._rows, at[0], at[1], tick)
        rows = self._rows
        unseen = (np.abs(rows[:, 0] - hero[0]) > _VIEW[0]) | (np.abs(rows[:, 1] - hero[1]) > _VIEW[1])
        spread = math.sqrt(seconds) * np.where(unseen, _UNSEEN, 1.0)
        normal = self._random.normal
        rows[:, 0] += normal(0, _DRIFT, len(rows)) * spread
        rows[:, 1] += normal(0, _DRIFT, len(rows)) * spread
        rows[:, 2] += normal(0, _WOBBLE, len(rows)) * spread

    @staticmethod
    def _gap(rows, hero_x, hero_y):
        """Distance to the hero in hit radii: 1 is the edge of the ellipse."""
        radius = np.where(rows[:, 4] > 0, _RADIUS[True], _RADIUS[False])
        return np.hypot((rows[:, 0] - hero_x) / (radius * _SCALE[0]), (rows[:, 1] - hero_y) / (radius * _SCALE[1]))

    def _weigh(self, now, seconds, hero, hp) -> None:
        alive = now - self._born < _LIFE
        self._rows, self._born = self._rows[alive], self._born[alive]
        if not self.alive or hp is None or self._hp is None:
            return
        rows, lost = self._rows, self._hp - hp
        gap = self._gap(rows, *hero)
        throws = [np.flatnonzero(self._born == born) for born in np.unique(self._born)]
        if any(low <= lost <= high for low, high in _HIT):
            near = gap <= 1.15
            share = [rows[throw, 5] @ near[throw] for throw in throws]
            anyone = 1 - math.prod(1 - min(1.0, part) for part in share)
            for throw, part in zip(throws, share):
                blame = (part + 0.02) / (anyone + 0.04)
                rows[throw, 5] *= np.where(near[throw], 1.0, 1 - blame * (1 - _BLAMELESS))
        elif now - self._dashed > 0.3:
            rows[:, 5] *= np.where(gap <= 0.8, _UNHURT ** (seconds / _DETONATE), 1.0)
        for throw in throws:
            weights, total = rows[throw, 5], rows[throw, 5].sum()
            if not np.isfinite(total) or total < 1e-9 or (weights < 0).any():
                weights, total = np.ones(len(throw)), len(throw)  # no guess explains it: start even
            weights = weights / total
            rows[throw, 5] = weights
            if 1 / (weights @ weights) < 0.4 * len(throw):
                kept = rows[self._random.choice(throw, len(throw), p=weights)]
                kept[:, :2] += self._random.normal(0, 15.0, (len(throw), 2))
                kept[:, 5] = 1 / len(throw)
                rows[throw] = kept

    def landing(self, plans, horizon) -> list[float]:
        """Expected saw hits within `horizon` seconds for each plan.

        A plan is (ends, immune): `ends` lists (seconds, point) legs the hero
        walks from where he is, then he stands; hits before `immune` pass."""
        if not self.alive:
            return [0.0] * len(plans)
        count, size = len(plans), len(self._rows)
        left = np.tile(self._born + _LIFE - self._seen, count)  # seconds before each saw ends
        rows = np.tile(self._rows, (count, 1))
        total = np.zeros(count)
        paths = []
        for ends, _ in plans:
            times, points = [0.0], [self._hero]
            for seconds, point in ends:
                times.append(times[-1] + seconds)
                points.append(np.array(planner.transform(point, self._mirror)))
            paths.append((times, np.array(points)))
        steps = round(horizon / _TICK)
        for index in range(1, steps + 1):
            now = index * _TICK
            at = np.array([[np.interp(now, times, points[:, axis]) for axis in (0, 1)] for times, points in paths])
            hero = np.repeat(at, size, axis=0)
            self._step(rows, hero[:, 0], hero[:, 1], _TICK)
            touching = (self._gap(rows, hero[:, 0], hero[:, 1]) <= 1) * (now < left) * rows[:, 5]
            open_ = np.array([now > immune for _, immune in plans])
            total += touching.reshape(count, size).sum(axis=1) * open_ * _TICK / _DETONATE
        return total.tolist()
