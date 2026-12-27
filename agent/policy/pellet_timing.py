"""Where a Spreader's pellets will be, and which walk meets the fewest.

A lane (`_shot_zone`) covers all a pellet may cross in half a second, whenever
that is. With two fans in the air every heading then enters some lane, and he
stood still and was hit (handoff 188). Here each pellet is a point that moves,
as a player sees it, so that he can cross behind one or before the next.

Input is what the policy may see: the rounded rows of `obs.shots`, and the
fans it follows from a Spreader's drawn charge.
"""
from __future__ import annotations

import numpy as np

SPEED = 450.0            # EnemyProjectiles.sjson, SpreadShotWeapon
HERO_SPEED = 540.0
STEP = 0.05
HORIZON = 0.9
LATENCY = 0.05           # a decision reaches the game one frame later
WALKS = (0.1, 0.2, 0.35, 0.55, 0.8)
_PELLET = 24.0           # half width of the pellet's shape
_POSITION_ERROR = 14.0   # rounding to 25 units, and the error along the path
_TURN_ERROR = 0.06       # rounding to 10 degrees, as a slope
_SOON, _LATE, _LATE_WEIGHT = 0.4, 0.9, 0.35  # he decides again before a late one
TIMES = np.arange(1, round(HORIZON / STEP) + 1) * STEP


def walk_path(position, heading, seconds, distance=np.inf):
    """His places at TIMES: a walk of `seconds`, at most `distance`, then a stop."""
    walked = np.minimum(np.clip(TIMES - LATENCY, 0.0, seconds) * HERO_SPEED, distance)
    return np.asarray(position) + walked[:, None] * np.asarray(heading)


def expected_hits(paths, pellets, *, speed=SPEED, since=0.0):
    """Expected hits on each path from `since` on. `paths` is (n, len(TIMES), 2).

    `pellets` are (x, y, angle in radians, seconds until launch), with x, y
    the place now, or the muzzle of one still to come."""
    paths = np.asarray(paths, float)
    if not len(pellets):
        return np.zeros(len(paths))
    x, y, angle, wait = np.asarray(pellets, float).T
    ux, uy = np.cos(angle), -np.sin(angle)
    flown = np.maximum(0.0, TIMES[:, None] - wait) * speed
    dx = paths[:, :, 0, None] - (x + flown * ux)
    dy = paths[:, :, 1, None] - (y + flown * uy)
    along, across = np.abs(dx * ux + dy * uy), np.abs(dx * uy - dy * ux)
    # The hero's shape has the corners (16, 24) and (48, 8), mirrored.
    reach_along = _PELLET + np.maximum(16 * abs(ux) + 24 * abs(uy), 48 * abs(ux) + 8 * abs(uy))
    reach_across = _PELLET + np.maximum(16 * abs(uy) + 24 * abs(ux), 48 * abs(uy) + 8 * abs(ux))
    error = _POSITION_ERROR + _TURN_ERROR * flown
    inside = np.minimum(np.clip((reach_across + error - across) / (2 * error), 0.0, 1.0),
                        np.clip((reach_along + _POSITION_ERROR - along) / (2 * _POSITION_ERROR), 0.0, 1.0))
    weight = np.interp(TIMES, (_SOON, _LATE), (1.0, _LATE_WEIGHT))[:, None] * (TIMES[:, None] >= np.maximum(wait, since))
    return (inside * weight).max(axis=1).sum(axis=1)
