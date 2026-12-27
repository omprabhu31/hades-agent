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
_FAN = (-8.0, -4.0, 0.0, 4.0, 8.0)          # degrees off her facing: the middles of fifths of -10 to 10
_SLOWED = 1.5          # Demeter's Chill stretches her clock up to so much (284)
_LATE = 0.12           # a release shows within so long after the charge
_ROOT = 0.3            # a swing holds him so long
_GAIN = 0.1            # expected hits a walk must save over the walk he wants
_SWING_GAIN = 0.4      # and over a swing
_PROGRESS = 0.15       # hits that a step straight towards his goal is worth
_DASH_FROM = 0.8       # a dash is for more expected hits than this
_DASH_GAIN = 0.5       # and must save so many
_DASH_TIME, _DASH_SAFE = 0.24, 0.29


class WitchBolts:
    def __init__(self) -> None:
        # Witch -> her volleys still about, oldest first: [when its charge began,
        # her place, her facing in radians, when the last release seen left her, bolts]
        self._volleys: dict = {}

    def reset(self) -> None:
        self._volleys.clear()

    def observe(self, key, now, origin, facing, charge_age, fired_age, watched=False) -> None:
        """Her drawn charge starts a volley; so does a release he sees without one.

        `watched`: he sees her whole pose now, so no charge and no release means there is none."""
        volleys = self._volleys.setdefault(key, [])
        last = volleys[-1] if volleys else None
        if last is not None and now - last[0] > _SLOWED * (CHARGE + SHOTS * BETWEEN):
            last = None  # over; what comes now is a new one
        if charge_age is not None:
            if last is None or last[3] is not None or now - charge_age > last[0] + _SLOWED * CHARGE:
                last = [now - charge_age, origin, facing, None, SHOTS]
                volleys.append(last)
            # A chilled Witch charges for longer: nothing leaves while the pose is drawn.
            last[0] = max(last[0], now - CHARGE)
        elif fired_age is not None:
            if last is None:
                volleys.append([now - fired_age - CHARGE, origin, facing, now - fired_age, SHOTS])
            else:
                if last[3] is None:
                    last[0] = min(max(last[0], now - fired_age - CHARGE), last[0] + BETWEEN)
                last[3] = now - fired_age
        elif watched and last is not None:  # stunned, or she broke off
            if last[3] is None:
                if now - last[0] > CHARGE + _LATE:
                    volleys.pop()
            elif now - last[3] > _SLOWED * BETWEEN + _LATE:
                last[4] = min(last[4], 1 + max(0, round((last[3] - last[0] - CHARGE) / BETWEEN)))
        if not volleys:
            del self._volleys[key]

    def dead(self, key, now) -> None:
        """He saw her die: what had not left her by then never will."""
        kept = []
        for begun, origin, facing, released, bolts in self._volleys.pop(key, ()):
            shots = [shot for shot in range(bolts) if now - begun - CHARGE - shot * BETWEEN >= 0]
            kept += [[begun + shot * BETWEEN, origin, facing, released, 1] for shot in shots]
        if kept:
            self._volleys[key, "dead", now] = kept

    def _flights(self, now) -> list:
        """(place, facing, seconds since launch) of each bolt; forgets volleys that are over."""
        flights = []
        for key, volleys in list(self._volleys.items()):
            left = []
            for volley in volleys:
                begun, origin, facing, _, bolts = volley
                ages = [now - begun - CHARGE - shot * BETWEEN for shot in range(bolts)]
                ages = [age for age in ages if BARREL + max(0.0, age) * SPEED <= REACH]
                if ages:
                    left.append(volley)
                    flights += [(origin, facing, age) for age in ages]
            if left:
                self._volleys[key] = left
            else:
                del self._volleys[key]
        return flights

    def active(self, now) -> bool:
        return bool(self._flights(now))

    def keys(self) -> list:
        return [key for key in self._volleys if not (isinstance(key, tuple) and "dead" in key)]

    def flying(self, now) -> list:
        """(x, y, angle, seconds until launch) of every bolt that may be there, five for each."""
        bolts = []
        for (x, y), facing, age in self._flights(now):
            flown = BARREL + max(0.0, age) * SPEED
            for off in _FAN:
                angle = facing + math.radians(off)
                bolts.append((x + flown * math.cos(angle), y - flown * math.sin(angle), angle, max(0.0, -age)))
        return bolts

    @staticmethod
    def step(bolts, position, ways, move, swing, goal, clear, dash, dodging=False):
        """(heading, whether to dash) that meets clearly fewer bolts than his own action, or None.

        `ways` are the headings, `move` his own (0: none), `swing` whether he strikes,
        `goal` the unit vector he wants to go, `clear(heading, distance, dash)` whether
        the way is open (heading 0: to stand), `dash` how far a dash goes, or None if it
        is not ready, and `dodging` whether his own action already gets him out of something."""
        def progress(choice):
            return _PROGRESS * (ways[choice][0] * goal[0] + ways[choice][1] * goal[1])

        still = walk_path(position, (0.0, 0.0), 0.0)
        paths = [still if swing or not move else walk_path(position, ways[move], _ROOT)]
        options = [0]
        for choice, way in ways.items():
            for seconds in WALKS:
                path = walk_path(position, way, seconds)
                if not clear(choice, math.dist(position, path[-1]) + 25, False):
                    break
                paths.append(path)
                options.append(choice)
        if move and not swing and not dodging and clear(0, 0.0, False):
            paths.append(still)
            options.append(0)
        hits = [float(hit) for hit in expected_hits(paths, bolts, speed=SPEED) / len(_FAN)]
        own, gain = hits[0], _SWING_GAIN if swing or dodging else _GAIN
        # A way must meet clearly fewer bolts; only then does the way to his goal count.
        # If he only stands about and a bolt may come, the way to his goal is reason enough.
        soft = own > 0 and not (move or swing or dodging)
        walks = [(hit - (progress(choice) if choice else 0.0), index, choice)
                 for index, (choice, hit) in enumerate(zip(options[1:], hits[1:]))
                 if own - hit + (progress(choice) if soft and choice else 0.0) >= gain]
        best = min(walks, default=None)
        least = own if best is None else hits[best[1] + 1]
        if dash is not None and least > _DASH_FROM:
            share = np.clip((TIMES - LATENCY) / _DASH_TIME, 0.0, 1.0)[:, None]
            open_ = [choice for choice in ways if clear(choice, dash, True)]
            if open_:
                rushes = [np.asarray(position) + share * dash * np.asarray(ways[choice]) for choice in open_]
                after = expected_hits(rushes, bolts, speed=SPEED, since=_DASH_SAFE) / len(_FAN)
                dashes = [(float(hit) - progress(choice), choice) for hit, choice in zip(after, open_)
                          if least - hit >= _DASH_GAIN]
                if dashes:
                    return min(dashes)[1], True
        return None if best is None else (best[2], False)
