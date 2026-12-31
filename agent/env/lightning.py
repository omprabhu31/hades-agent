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
2. Camera view. The Fury arenas use ZoomFraction 0.9
   (Scripts/RoomDataTartarus.lua, A_Boss01, inherited by A_Boss02 and
   A_Boss03), so the 1920 by 1080 view spans about 2133 by 1200 world units
   (half extents about 1066 by 600). Grok's reading of the enraged-chase frame
   agrees. On frames through two Megaera dashes (room_0127) the hero sat up to
   about 110 units off the frame centre. The gate is the half view less a
   150-unit margin: 910 by 450 half extents round the centre of the picture
   (`obs.view`, handoff 166), which stops short of the hero at room edges.
   Where that picture is known, the sides and the bottom follow its own edges
   instead (handoff 171, `cue_box` below).

   A circle centred beyond that box can still reach into it, so the
   heuristic does not land a dash where such an unseen circle could strike
   (`landing_box` below).

The rings of the Hydra's falling rocks pass the same two gates (handoff 205),
and so do the markers of the armoured Pest's bombs in the Temple of Styx
(handoff 306). So do the marks of Poseidon and Athena as Theseus'
god (handoffs 354 and 398). Those of the other gods stay in the logging ledger until the
visibility age and centre are established for each kind (342).

Only kind, centre and age pass. Rows failing either gate, other kinds and rows
past the fuse never reach the policy.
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
    # The Hydra's falling rocks (handoff 205): in live107's room_0024 and
    # room_0089 the ring is clear at the logged point by 0.07 to 0.13 s, in a
    # few crops by 0.27 s, plus 0.07 s of alignment uncertainty.
    "HydraSlamRockFall": 0.35,
    # The armoured Pest's bombs (handoff 306): the ring of red arrowheads is
    # clear by 0.07 s after the throw, in one strip by 0.13 s, in clips of live116,
    # live117 and live123 aligned on the camera's motion, plus 0.07 s of
    # alignment uncertainty.
    "GrenadierWeapon": 0.20,
    # Poseidon as Theseus' god (handoff 354): the ring is clear by 0.18 s in clips of
    # live114 and live130 and by 0.14 s in live133's, plus 0.12 s of alignment
    # uncertainty. All 136 strikes of live133 came down at the published centre.
    "TheseusPoseidonUpgradePassive": 0.30,
    # Athena as Theseus' god (handoff 398): the ring starts to show at 0.24 to 0.30 s and is
    # clear by 0.42 s in all 14 marks of three salvos in live145's clip, plus 0.07 s of
    # alignment uncertainty. All 771 strikes of live144 and live145 came at the published centre.
    "TheseusAthenaUpgradePassive": 0.50,
    # Handoff 342: add each other passive kind here once its draw age and centre
    # have both been measured against the recording and the bridge rows.
}
FUSE = 0.75  # HarpyLightning Fuse, Game/Projectiles/EnemyProjectiles.sjson
# EnemyWeapons.sjson:2528-2632 and EnemyProjectiles.sjson:4453-5187.
# These are the strike fuse and damage radii, independent of decal artwork.
THESEUS_STRIKES = {
    "TheseusZeusUpgradePassive": (0.75, 250.0, 125.0),
    "TheseusPoseidonUpgradePassive": (0.75, 325.0, 195.0),
    "TheseusAphroditeUpgradePassive": (0.75, 450.0, 270.0),
    "TheseusAthenaUpgradePassive": (0.75, 250.0, 150.0),
    "TheseusArtemisUpgradePassive": (1.0, 150.0, 90.0),
    "TheseusAresUpgradePassive": (1.0, 450.0, 270.0),
    "TheseusDionysusUpgradePassive": (1.5, 150.0, 90.0),
    "TheseusDemeterUpgradePassive": (1.5, 325.0, 195.0),
}
# A thrown bomb's marker stays until it lands; the bridge takes the row away then.
FUSES = {"GrenadierWeapon": 3.2,  # the longest recorded flight, from 2,240 units: 2.86 s
         **{kind: fuse for kind, (fuse, _, _) in THESEUS_STRIKES.items()}}
# Half view about 1066 by 600 units, less a 150-unit camera margin.
CAMERA_HALF_WIDTH = 910.0
CAMERA_HALF_HEIGHT = 450.0
# The box keeps at least this far inside the picture. It only matters above
# zoom 0.95 (Fury arenas reach 1.1, where the half view is 872 by 490). See
# collab/handoffs/166-view-centre.md for the measured centre error.
EDGE_WIDTH = 100.0
EDGE_HEIGHT = 115.0
# Rooms that show more than the Fury arenas do: where the picture is known, the
# box follows its sides and bottom instead of stopping at the inset (handoff
# 171). On the left the boon icons and their "+N" badge cover the first 154 of
# 1,920 pixels whatever the zoom, so that margin is a share of the picture. So
# is the bottom's: the health bar, the Death Defiance pips and the coins reach
# up to 110 of 1,080 pixels.
EDGE_LEFT_SHARE = 160 / 1920
EDGE_BOTTOM_SHARE = 110 / 1080
# The 300 by 150 strike ellipse of a circle centred just outside the gated box
# reaches this far inside it. While circles are drawn, a dash landing closer
# than this to the box's edge could be struck by one the player cannot see, so
# the heuristic rejects it.
STRIKE_RADII = (300.0, 150.0)
LANDING_HALF_WIDTH = CAMERA_HALF_WIDTH - STRIKE_RADII[0]
LANDING_HALF_HEIGHT = CAMERA_HALF_HEIGHT - STRIKE_RADII[1]


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def picture(view) -> tuple[float, float, float, float] | None:
    """(x, y, half width, half height) of a well-formed `obs.view`."""
    if not isinstance(view, dict):
        return None
    values = tuple(_number(view.get(key)) for key in ("x", "y", "halfWidth", "halfHeight"))
    return None if None in values or min(values[2:]) <= 0 else values


def _box(x, y, wide, high):
    return x - wide, x + wide, y - high, y + high


def cue_box(hero, view, last=None, *, half=None):
    """Where something drawn counts as seen: (left, right, top, bottom), or None.

    With the bridge's picture it is the inset round the picture's centre,
    widened to the picture's own sides and bottom less a margin. The top is
    not widened: a body stands above its ground point and is cropped there.
    A caller's own `half` is a limit on every side.
    Without it (a camera move, another lock target, an older bridge) it is the
    stricter of two: the inset round the hero, cut to the inset of `last`, the
    last picture sent in this room visit. It may then be empty."""
    limit = half or (CAMERA_HALF_WIDTH, CAMERA_HALF_HEIGHT)

    def inset(shown, widen):
        x, y, wide, high = shown
        across, up = min(limit[0], wide - EDGE_WIDTH), min(limit[1], high - EDGE_HEIGHT)
        clear = wide - 2 * wide * EDGE_LEFT_SHARE
        if not widen:
            return x - min(across, clear), x + across, y - up, y + up
        return x - clear, x + wide - EDGE_WIDTH, y - up, y + high - 2 * high * EDGE_BOTTOM_SHARE

    shown = picture(view)
    if shown is not None:
        return inset(shown, widen=half is None)
    hero = hero or {}
    x, y = _number(hero.get("x")), _number(hero.get("y"))
    if x is None or y is None:
        return None
    box, before = _box(x, y, *limit), picture(last)
    if before is None:
        return box
    old = inset(before, widen=False)
    return max(box[0], old[0]), min(box[1], old[1]), max(box[2], old[2]), min(box[3], old[3])


def landing_box(box):
    """Where no circle centred outside `box` can strike."""
    across, up = (radius - 1e-6 for radius in STRIKE_RADII)  # an end exactly on the edge is clear
    return None if box is None else (box[0] + across, box[1] - across, box[2] + up, box[3] - up)


def in_box(box, point) -> bool:
    return (box is not None and point is not None
            and box[0] <= point[0] <= box[1] and box[2] <= point[1] <= box[3])


def visible_lightning(rows, hero: dict | None, view: dict | None = None, last: dict | None = None) -> list[dict]:
    """The rows of `info.groundWarnings` whose ring is drawn and on screen,
    reduced to kind, x, y and age. `view` is `obs.view`, `last` the one before
    it in this room visit (see `cue_box`)."""
    box = cue_box(hero, view, last)
    if box is None or not isinstance(rows, list):
        return []
    visible = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = row.get("kind")
        if not isinstance(kind, str):
            continue
        drawn = VISIBLE_AGE.get(kind)
        x, y, age = _number(row.get("x")), _number(row.get("y")), _number(row.get("age"))
        if drawn is None or x is None or y is None or age is None:
            continue
        if not drawn <= age < FUSES.get(kind, FUSE):
            continue
        if not in_box(box, (x, y)):
            continue
        visible.append({"kind": kind, "x": x, "y": y, "age": age})
    return visible
