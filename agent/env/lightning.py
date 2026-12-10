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
   world units (half extents about 1066 by 600). Grok's reading of the
   enraged-chase frame agrees: drawn content 1010 and 1121 units to the sides
   and 567 and 629 up and down from the hero (0.45 px a unit). The camera
   follows the hero with an offset: on frames through two Megaera dashes
   (room_0127, one across, one up) the hero sat up to about 50 px, about 110
   units, off the frame centre. The gate is the half view less a 150-unit
   lag margin, which covers that offset with about 40 units to spare:
   910 by 450 half-extents round the hero's visible position.

   A circle centred beyond that box can still reach into it, so the
   heuristic does not land a dash where such an unseen circle could strike
   (LANDING_HALF_WIDTH and LANDING_HALF_HEIGHT below).

Only kind, centre and age pass. Rows failing either gate, other kinds (Bother
grenades) and rows past the fuse never reach the policy.
"""

from __future__ import annotations

import math

# Latest clip-frame age with a clearly drawn ring, plus the clip-to-log
# alignment uncertainty, rounded up to 0.05 s (session 071 clips, handoffs 091
# rounds 1 and 2; frames in docs/knowledge/lightning_warnings.md):
# Megaera room_0127, re-aligned on two HUD changes (offset 3.58 s): the first
# volley shows no ring at 0.15 s and the first clear ring at 0.22 s.
# Alecto room_0024: enraged-chase ring first drawn at about 0.17 s (up to
# 0.24 s) at the nearest HUD offset, 2.997 s. Tisiphone room_0169: line rings
# clear at 0.21 and 0.23 s with 0.08 s alignment uncertainty (0.31, rounded
# up). Megaera and Alecto take the
# strict method too (lead decision): Megaera's clear frame may lie as late as
# about 0.29 s at the lowest offset Grok's reading allows; Alecto up to 0.24 s,
# with a margin.
VISIBLE_AGE = {
    "HarpyLightning": 0.30,           # Megaera
    "HarpyLightningAlecto": 0.30,     # Alecto, chase and enraged chase
    "HarpyLightningTisiphone": 0.35,  # Tisiphone, line and cardinal
}
FUSE = 0.75  # HarpyLightning Fuse, Game/Projectiles/EnemyProjectiles.sjson
# Half view about 1066 by 600 units, less a 150-unit camera lag margin.
CAMERA_HALF_WIDTH = 910.0
CAMERA_HALF_HEIGHT = 450.0
# The 300 by 150 strike ellipse of a circle centred just outside the gated box
# reaches this far inside it. While circles are drawn, a dash landing beyond
# these half-extents from the hero could be struck by one the player cannot
# see, so the heuristic rejects it.
STRIKE_RADII = (300.0, 150.0)
LANDING_HALF_WIDTH = CAMERA_HALF_WIDTH - STRIKE_RADII[0]
LANDING_HALF_HEIGHT = CAMERA_HALF_HEIGHT - STRIKE_RADII[1]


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
