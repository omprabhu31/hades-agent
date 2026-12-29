"""Where a Soul Catcher's butterflies may be, and which step meets the fewest (handoff 307).

A Catcher lets 18 butterflies go in one cast. They leave it up to 85 degrees to
either side of its facing, fly slowly after him and turn slowly, live for 15 s
and die with it. A player sees the swarm; the game gives scripts no places of
shots. But the cast is seen, and all that follows is slow and regular: here each
butterfly is a few fainter ones, spread over the fan, that follow him as the
game's data says. On seven recorded sessions the swarm so reckoned foretells
the hits, and best at exactly the game's figures (`runtime/analysis/307/fit2.py`).

Input is what the policy may see: a cast he saw, the Catcher's place and facing
then, its fall, and his own way since.
"""
from __future__ import annotations

import math

import numpy as np

# FlurrySpawnerWeapon and its elite: EnemyWeapons.sjson, EnemyProjectiles.sjson.
SHOTS, FAN, LIFE = 18, math.radians(85), 15.0
TURN = math.radians(50)                    # a second
SPEED, BETWEEN = 200.0, 0.25
ELITE_SPEED, ELITE_BETWEEN = 250.0, 0.1
_PARTS = 3                                 # fainter ones for each butterfly
_TOUCH = 35.0                              # his shape and theirs, by the recorded hits
_COSTS = 0.42                              # so many of the touches reckoned cost HP in seven sessions
_AT_ONCE = 0.15                            # a look so soon after the release still saw it
_NEXT_CAST = 2.5                           # a release sooner after the last cast's start is the same cast
_DASH_PACE = 900.0                         # units a second: faster than any walk, so he was not to be hurt
_GOLDEN = 0.6180339887498949               # even spread over the fan, the same in every run

_STEP = 0.1
HORIZON = 0.9
_HERO_SPEED = 540.0
_LATENCY = 0.05
_TIMES = np.arange(1, round(HORIZON / _STEP) + 1) * _STEP
_WALKS = (0.2, 0.45, 0.8)
_ROOT = 0.3                                # a swing holds him so long
_DASH_TIME, _DASH_SAFE = 0.24, 0.29
GAIN = 0.25                                # touches a walk must save over the step he wants
SWING_GAIN = 2.0                           # and over a swing
FIRING_GAIN = 0.5                          # and over the Rail's fire, which breaking off costs a moment
PROGRESS = 0.5                             # touches a step straight towards his goal is worth, among those that save enough
DASH_FROM = 1.2                            # a dash is for more touches than this
DASH_GAIN = 0.8                            # and must save so many


class Butterflies:
    def __init__(self) -> None:
        self._casts: dict = {}   # Catcher -> [start, shots gone, place, facing, elite]
        self._since: dict = {}   # Catcher in plain view -> since when, without a break
        self._shown: set = set()  # those in plain view at this look
        self._serial = 0
        self._now = None
        self._position = None
        self._clear()

    def _clear(self) -> None:
        # Each part: x, y, and the way it flies (unit vector, y down), its speed, when it dies, its Catcher.
        self._at, self._way = np.zeros((0, 2)), np.zeros((0, 2))
        self._pace, self._dies = np.zeros(0), np.zeros(0)
        self._owner = np.zeros(0, dtype=object)

    def reset(self) -> None:
        self.__init__()

    def observe(self, key, now, place, facing, fired_age, elite) -> None:
        """A Catcher in plain view; `fired_age` since it let go, which counts only if he saw it do so."""
        since = self._since.setdefault(key, now)
        self._shown.add(key)
        cast = self._casts.get(key)
        if fired_age is not None and now - fired_age >= since - _AT_ONCE and (cast is None or now - fired_age > cast[0] + _NEXT_CAST):
            cast = self._casts[key] = [now - fired_age, 0, place, facing, elite]
        if cast is not None and place is not None:
            cast[2] = place

    def dead(self, key) -> None:
        """He saw it fall: its butterflies go with it."""
        self._casts.pop(key, None)
        self._keep(np.array([owner != key for owner in self._owner], dtype=bool))

    def keys(self) -> set:
        return set(self._casts)

    def _keep(self, mask) -> None:
        self._at, self._way = self._at[mask], self._way[mask]
        self._pace, self._dies, self._owner = self._pace[mask], self._dies[mask], self._owner[mask]

    def advance(self, now, position) -> None:
        """Fly them all on to now, after him along the way he went."""
        self._since = {key: since for key, since in self._since.items() if key in self._shown}
        shown, self._shown = self._shown, set()
        before, start = self._now, self._position
        self._now, self._position = now, position
        if before is None or position is None:
            return
        gone = now - before
        if gone > 0 and len(self._at):
            if gone > 1.0 or start is None:
                start = position
            steps = max(1, math.ceil(gone / 0.06 - 1e-9))
            pace = math.dist(start, position) / gone
            for index in range(1, steps + 1):
                share = index / steps
                him = np.array([start[0] + share * (position[0] - start[0]), start[1] + share * (position[1] - start[1])])
                self._at, self._way, gap = _fly(self._at, self._way, self._pace, him, gone / steps)
                if pace < _DASH_PACE:  # what has touched him is spent
                    self._keep(gap > _TOUCH)
        for key, cast in self._casts.items():
            between = ELITE_BETWEEN if cast[4] else BETWEEN
            fresh = []
            while cast[1] < SHOTS and cast[0] + cast[1] * between <= now:
                # Of those it lets go out of his sight he knows nothing.
                for part in range(_PARTS if key in shown else 0):
                    self._serial += 1
                    spread = 2 * ((self._serial * _GOLDEN) % 1.0) - 1
                    angle = cast[3] + FAN * spread
                    late = now - cast[0] - cast[1] * between
                    speed = ELITE_SPEED if cast[4] else SPEED
                    way = math.cos(angle), -math.sin(angle)
                    fresh.append((cast[2][0] + way[0] * speed * late, cast[2][1] + way[1] * speed * late, *way, speed,
                                  now - late + LIFE))
                cast[1] += 1
            if fresh:
                fresh = np.array(fresh)
                self._at = np.vstack([self._at, fresh[:, :2]])
                self._way = np.vstack([self._way, fresh[:, 2:4]])
                self._pace = np.concatenate([self._pace, fresh[:, 4]])
                self._dies = np.concatenate([self._dies, fresh[:, 5]])
                owners = np.empty(len(fresh), dtype=object)
                owners[:] = [key] * len(fresh)
                self._owner = np.concatenate([self._owner, owners])
        if len(self._at):
            self._keep(self._dies > now)

    def near(self, position, reach=(_HERO_SPEED + ELITE_SPEED) * HORIZON + _TOUCH) -> int:
        """How many butterflies could touch him before long, whatever he does."""
        if not len(self._at) or position is None:
            return 0
        return int((np.hypot(*(self._at - np.asarray(position)).T) <= reach).sum())

    def expected(self, paths, since=0.0):
        """Touches that cost HP on each path (n, len(_TIMES), 2), a late one for less."""
        paths = np.asarray(paths, float)
        close = np.hypot(*(self._at - paths[0, 0]).T) <= (_HERO_SPEED + ELITE_SPEED) * HORIZON + _TOUCH + 100
        at = np.repeat(self._at[close][None], len(paths), axis=0)
        way = np.repeat(self._way[close][None], len(paths), axis=0)
        pace, dies, total = self._pace[close], self._dies[close] - (self._now or 0.0), np.zeros(len(paths))
        there = np.ones(at.shape[:2])
        for index, when in enumerate(_TIMES):
            at, way, gap = _fly(at, way, pace, paths[:, index, None], _STEP)
            if when < since:
                continue
            # Softer than the shape itself: the parts stand for places in between.
            touch = np.clip((_TOUCH + 40 - gap) / 50, 0.0, 1.0) * there * (dies > when)
            total += touch.sum(axis=1) * (1.0 if when <= 0.45 else 0.6)
            there = there - touch
        return total * _COSTS / _PARTS

    def dash_meets(self, position, way, far) -> float:
        """Touches expected where a dash of `far` units comes down, if he then stands there."""
        share = np.clip((_TIMES - _LATENCY) / _DASH_TIME, 0.0, 1.0)[:, None]
        return float(self.expected([np.asarray(position) + share * far * np.asarray(way)], since=_DASH_SAFE)[0])

    def step(self, position, ways, move, swing, goal, clear, dash, firing=False):
        """(heading, whether to dash) that meets clearly fewer than his own action, or None.

        The arguments are those of `WitchBolts.step`; `firing` the Adamant Rail."""
        gain = SWING_GAIN if swing else FIRING_GAIN if firing else GAIN

        def progress(choice):
            return PROGRESS * (ways[choice][0] * goal[0] + ways[choice][1] * goal[1])

        def walk(way, seconds):
            return np.asarray(position) + (np.clip(_TIMES - _LATENCY, 0.0, seconds) * _HERO_SPEED)[:, None] * np.asarray(way)

        still = walk((0.0, 0.0), 0.0)
        own = still if swing or not move else walk(ways[move], HORIZON)
        alone = float(self.expected([own])[0])
        if alone < gain:
            return None
        paths, options = [], []
        for choice, way in ways.items():
            for seconds in _WALKS:
                path = walk(way, seconds)
                if not clear(choice, math.dist(position, path[-1]) + 25, False):
                    break
                paths.append(path)
                options.append(choice)
        best, least = None, alone
        if paths:
            for hit, choice in zip(self.expected(paths), options):
                if alone - hit >= gain:
                    score = hit - progress(choice)
                    if best is None or score < best[0]:
                        best, least = (score, choice), float(hit)
        if dash is not None and least > DASH_FROM:
            open_ = [choice for choice in ways if clear(choice, dash, True)]
            if open_:
                share = np.clip((_TIMES - _LATENCY) / _DASH_TIME, 0.0, 1.0)[:, None]
                rushes = [np.asarray(position) + share * dash * np.asarray(ways[choice]) for choice in open_]
                dashes = [(float(hit) - progress(choice), choice)
                          for hit, choice in zip(self.expected(rushes, since=_DASH_SAFE), open_)
                          if least - hit >= DASH_GAIN and alone - hit >= gain]
                if dashes:
                    return min(dashes)[1], True
        return None if best is None else (best[1], False)


def _fly(at, way, pace, him, seconds):
    """Places, ways and distances to him after one step; they turn towards him first."""
    to = him - at
    gap = np.hypot(to[..., 0], to[..., 1])
    want = to / np.maximum(gap, 1e-6)[..., None]
    most = TURN * seconds
    dot = way[..., 0] * want[..., 0] + way[..., 1] * want[..., 1]
    side = np.sign(way[..., 0] * want[..., 1] - way[..., 1] * want[..., 0])
    side = np.where(side == 0, 1.0, side)
    cos, sin = math.cos(most), math.sin(most) * side
    turned = np.stack([way[..., 0] * cos - way[..., 1] * sin, way[..., 0] * sin + way[..., 1] * cos], axis=-1)
    way = np.where((dot >= cos)[..., None], want, turned)
    at = at + way * (np.asarray(pace) * seconds)[..., None]
    gap = np.hypot(him[..., 0] - at[..., 0], him[..., 1] - at[..., 1])
    return at, way, gap
