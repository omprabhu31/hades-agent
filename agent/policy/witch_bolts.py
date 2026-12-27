"""Where the bolts of elite Witches may be, and which walk meets the fewest (handoff 294).

A lane covers all that a volley may cross, whenever that is. With two or more
Witches every step then enters some lane, and he stood in the crossfire. Here
each bolt is a point that moves, as a player sees it. Its direction is not
known: it leaves up to 10 degrees to either side of her facing (handoff 249),
so it counts as five fainter ones spread over that fan.

Input is what the policy may see: her drawn charge or a release he saw, her
place and her facing then.
"""
from __future__ import annotations

import math

import numpy as np

from agent.policy.pellet_timing import LATENCY, TIMES, WALKS, expected_hits, walk_path

SPEED, BARREL, REACH = 570.0, 55.0, 1200.0  # LightRangedWeapon, EnemyWeapons.sjson and EnemyProjectiles.sjson
CHARGE, SHOTS, BETWEEN = 0.25, 3, 0.15      # LightRangedElite, EnemyData.lua
_FAN = (-8.0, -4.0, 0.0, 4.0, 8.0)          # degrees off her facing
_ROOT = 0.3            # a swing holds him so long
_GAIN = 0.1            # expected hits a walk must save over the walk he wants
_SWING_GAIN = 0.4      # and over a swing
_PROGRESS = 0.15       # hits that a step straight towards his goal is worth
_DASH_FROM = 0.8       # a dash is for more expected hits than this
_DASH_GAIN = 0.5       # and must save so many
_DASH_TIME, _DASH_SAFE = 0.24, 0.29


class WitchBolts:
    def __init__(self) -> None:
        self._volleys: dict = {}  # Witch -> (when her charge began, her place, her facing in radians)

    def reset(self) -> None:
        self._volleys.clear()

    def observe(self, key, now, origin, facing, charge_age, fired_age) -> None:
        """Her drawn charge starts a volley; so does a release he sees without one."""
        known = self._volleys.get(key)
        current = known is not None and now - known[0] <= CHARGE + SHOTS * BETWEEN
        if charge_age is not None:
            if not current or now - charge_age > known[0] + CHARGE:
                self._volleys[key] = now - charge_age, origin, facing
        elif fired_age is not None and not current:
            self._volleys[key] = now - fired_age - CHARGE, origin, facing

    def flying(self, now) -> list:
        """(x, y, angle, seconds until launch) of every bolt that may be there, five for each."""
        bolts, live = [], {}
        for key, (begun, (x, y), facing) in self._volleys.items():
            for shot in range(SHOTS):
                age = now - begun - CHARGE - shot * BETWEEN
                flown = BARREL + max(0.0, age) * SPEED
                if flown > REACH:
                    continue
                live[key] = self._volleys[key]
                for off in _FAN:
                    angle = facing + math.radians(off)
                    bolts.append((x + flown * math.cos(angle), y - flown * math.sin(angle), angle, max(0.0, -age)))
        self._volleys = live
        return bolts

    @staticmethod
    def step(bolts, position, ways, move, swing, goal, clear, dash, dodging=False):
        """(heading, whether to dash) that meets clearly fewer bolts than his own action, or None.

        `ways` are the headings, `move` his own (0: none), `swing` whether he strikes,
        `goal` the unit vector he wants to go, `clear(heading, distance)` whether the
        way is open, `dash` how far a dash goes, or None if it is not ready, and
        `dodging` whether his own action already gets him out of something."""
        def progress(choice):
            return _PROGRESS * (ways[choice][0] * goal[0] + ways[choice][1] * goal[1])

        still = walk_path(position, (0.0, 0.0), 0.0)
        paths = [still if swing or not move else walk_path(position, ways[move], _ROOT)]
        options = [0]
        for choice, way in ways.items():
            for seconds in WALKS:
                path = walk_path(position, way, seconds)
                if not clear(choice, math.dist(position, path[-1]) + 25):
                    break
                paths.append(path)
                options.append(choice)
        if move and not swing and not dodging:
            paths.append(still)
            options.append(0)
        hits = expected_hits(paths, bolts, speed=SPEED) / len(_FAN)
        own = float(hits[0])
        costs = [float(hit) - (progress(choice) if choice else 0.0) for choice, hit in zip(options[1:], hits[1:])]
        best = min(range(len(costs)), key=costs.__getitem__, default=None)
        least = own if best is None else min(own, costs[best])
        if dash is not None and least > _DASH_FROM:
            share = np.clip((TIMES - LATENCY) / _DASH_TIME, 0.0, 1.0)[:, None]
            open_ = [choice for choice in ways if clear(choice, dash * 1.3)]
            if open_:
                rushes = [np.asarray(position) + share * dash * np.asarray(ways[choice]) for choice in open_]
                after = expected_hits(rushes, bolts, speed=SPEED, since=_DASH_SAFE) / len(_FAN)
                cost, choice = min((float(hit) - progress(choice), choice) for hit, choice in zip(after, open_))
                if cost + _DASH_GAIN < least:
                    return choice, True
        if best is None or own - costs[best] < (_SWING_GAIN if swing or dodging else _GAIN):
            return None
        if move and own - float(hits[best + 1]) < _GAIN:
            return None  # a walk of his own gives way to fewer bolts only, not to a straighter way
        return options[best + 1], False
