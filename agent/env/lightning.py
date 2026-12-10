"""Fury lightning circles a human can see, for the policy view (handoff 091).

The bridge logs every Fury lightning strike as a row in the logging-only
`info.groundWarnings` (kind, world centre, age since the launch callback).
A row reaches the policy only when two gates say its ring is on screen
(AGENTS.md rule 5):

1. Visibility age. The ring is drawn some time after the launch callback.
   Each Fury's age is the latest clip-frame age at which the ring was clearly
   drawn in the normal-speed session 071 room clips (15 fps, clip time
   aligned to the log on HUD health changes), plus the alignment
   uncertainty, rounded up to 0.05 s. See docs/knowledge/lightning_warnings.md
   "Session 071 gate measurements" for the frames.
2. Camera view. The bridge exports no camera rectangle. The Fury arenas use
   ZoomFraction 0.9 (Scripts/RoomDataTartarus.lua, A_Boss01, inherited by
   A_Boss02 and A_Boss03), so the 1920 by 1080 view spans about 2133 by 1200
   world units, matching the ring spacing measured on the clips (about 0.45
   px a unit at 960 px wide). The camera follows the hero with a small offset
   (up to about 90 units on the sampled frames) and lags it in dashes, so the
   gate is a smaller rectangle round the hero: 760 by 400 half-extents, an
   inset of about 300 by 200 units from the full view.

Only kind, centre and age pass. Rows failing either gate, other kinds (Bother
grenades) and rows past the fuse never reach the policy.
"""

from __future__ import annotations

import math

# Latest clip-frame age with a clearly drawn ring, plus the clip-to-log
# alignment uncertainty, rounded up to 0.05 s (session 071 clips, handoff 091):
# Megaera room_0127 rings clear at 0.16 to 0.18 s on three volleys (alignment
# within 0.01 s); Alecto room_0024 ordinary chase clear at 0.02 to 0.09 s,
# enraged chase clear at 0.17 s (alignment within 0.07 s); Tisiphone
# room_0169 line volleys clear at 0.21 and 0.23 s (alignment within 0.08 s).
VISIBLE_AGE = {
    "HarpyLightning": 0.20,           # Megaera
    "HarpyLightningAlecto": 0.25,     # Alecto, chase and enraged chase
    "HarpyLightningTisiphone": 0.30,  # Tisiphone, line and cardinal
}
FUSE = 0.75  # HarpyLightning Fuse, Game/Projectiles/EnemyProjectiles.sjson
CAMERA_HALF_WIDTH = 760.0
CAMERA_HALF_HEIGHT = 400.0


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def visible_lightning(rows, hero: dict | None) -> list[dict]:
    """The rows of `info.groundWarnings` whose ring is drawn and on screen,
    reduced to kind, x, y and age. Needs the hero's visible position."""
    hero = hero or {}
    hx, hy = _number(hero.get("x")), _number(hero.get("y"))
    if hx is None or hy is None or not isinstance(rows, list):
        return []
    visible = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = row.get("kind")
        drawn = VISIBLE_AGE.get(kind)
        x, y, age = _number(row.get("x")), _number(row.get("y")), _number(row.get("age"))
        if drawn is None or x is None or y is None or age is None:
            continue
        if not drawn <= age < FUSE:
            continue
        if abs(x - hx) > CAMERA_HALF_WIDTH or abs(y - hy) > CAMERA_HALF_HEIGHT:
            continue
        visible.append({"kind": kind, "x": x, "y": y, "age": age})
    return visible
