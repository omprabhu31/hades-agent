# Fury lightning warnings

The raw bridge observation includes `groundWarnings`, a list of rows with
`kind`, world coordinates `x` and `y`, ellipse radii `rx` and `ry` in world
units, and `age` in seconds of game time since the launch event, rounded to
0.01 s. An in-run snapshot with no tracked warning has an empty list.

The radii are the strike's *damage* footprint (300 × 150, from the
projectile definition below), not the drawn size of the decal. The decal art
`FuryHellfirePreviewDecalDark` has `ScaleRadius = 200` and `StartScale = 0.9`
(`Game/Animations/Fx.sjson:54702–54718`), and how those map to an on-screen
ellipse is not established from the files. The damage footprint is the right
quantity for avoidance; it is exported only because the decal marks that
area on screen. The drawn size is to be confirmed in the live check.

## Source and lifetime

- `Scripts/WeaponData.lua:6186–6227` defines Megaera's lightning sequence.
  `Scripts/EnemyAI.lua:2462–2525` skips the randomly omitted slots, then
  fires at a temporary destination for each selected slot and destroys the
  destination. The bridge reads its position inside the existing
  `FireWeaponFromUnit` observer, before the game removes the target.
- `Game/Weapons/EnemyWeapons.sjson:3520–3566` maps the allowlisted weapons to
  their projectiles. The native `OnWeaponFired` event provides the owner,
  weapon, volley and projectile name (see `Scripts/Combat.lua:90–110` and
  `:2259–2313`). A position is exported only after the original call
  succeeds, the weapon's volley advances and the matching event confirms
  the expected projectile. Omitted slots and unsuccessful requests produce
  no warning rows.
- `Game/Projectiles/EnemyProjectiles.sjson:6983–7093` defines the stationary
  `HarpyLightning` projectile, its `FuryHellfirePreviewDecalDark` graphic,
  its 0.75 s fuse and its 300 × 150 strike radii. The same path covers
  `HarpyLightningAlecto` (chase, enraged chase and summon) and
  `HarpyLightningTisiphone` (line, cardinal and bombing run summon).
  Megaera's cone variants use the original `HarpyLightning` graphic.
- The bridge retires a matching decal on projectile death using the owner,
  projectile name and position (`Scripts/Combat.lua:2807–2856`). It also
  expires rows at 0.75 s and resets its private tables on map load. The hook
  calls the original fire function once with its original arguments and
  preserves its return values and errors. It reads engine state and writes
  only bridge-local tables. `AgentBridge` remains covered by `SaveIgnores`.

The live and tail clients both return the raw `obs` mapping. The v4 encoded
vector does not use this field. The current policy does not act on it.

## Live check

In a normal-speed Meg fight, record the room clip and the bridge JSONL. Use
the game-time order and clip to compare every new `HarpyLightning` row with
a floor decal and its ensuing strike. Check fixed centres against the hero's
position and the known slot spacing. Verify that no row precedes a visible
decal, appears at an omitted slot, or persists after detonation or a map
load. During an uninterrupted volley, check the age progression against
the 0.75 s fuse. Check `info.shots` if the clip shows decals and rows are
missing. In that case, inspect the native fire callback's volley and the
weapon property before and after the call in a log-only probe. The Lua
fixtures exercise callback ordering and cleanup, and engine timing and
coordinate agreement still need this live check.

Two further checks belong to the same session:

- **First volley of each fight.** Confirm that the first lightning volley
  in each Meg fight (and each Alecto or Tisiphone fight, when available)
  produces rows. The weapon may still be unreadable when the first volley
  fires, for example while AutoEquip is setting it up, and an unreadable
  volley produces no rows by design. If the first volley is missing while
  later ones are present, log the `Volley` property around that first call.
- **Drawn edge against the exported footprint.** On a few clip frames,
  compare the decal's visible edge with the 300 × 150 ellipse around the
  exported centre. Record the ratio. If the drawn edge differs materially
  from the damage footprint, note it here; the export stays the damage
  footprint either way.
