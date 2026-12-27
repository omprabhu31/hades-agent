# Fury lightning warnings

The bridge's logging-only `info` block includes `groundWarnings`, a list of rows with
`kind`, world coordinates `x` and `y`, and `age` in seconds of game time since
the launch event, rounded to 0.01 s. An in-run snapshot with no tracked
warning has an empty list.

The bridge still keeps the rows out of `obs`. Since handoff 091 the env
moves Fury lightning rows into the policy view, in Python, only when their
ring is drawn by their age and their centre is in a conservative camera
view (`agent/env/lightning.py`, see "Session 071 gate measurements" below).
The rings of the Hydra's falling rocks (`HydraSlamRockFall`) pass the same gates
since handoff 205. Other rows never reach the policy. The encoded vector does not change.

The rows carry no radii. The strike's *damage* footprint is 300 × 150 (from
the projectile definition below), but the decal art
`FuryHellfirePreviewDecalDark` has `ScaleRadius = 200` and `StartScale = 0.9`
(`Game/Animations/Fx.sjson:54702–54718`), and how those map to an on-screen
ellipse is not established from the files. Under rule 5 an unverified size
counts as hidden, so the export omits it (Codex review, 2026-12-03). The live
check below measures the drawn edge; radii are added only once they match
what the screen shows.

## Source and lifetime

- `Scripts/WeaponData.lua:6186–6227` defines Megaera's lightning sequence.
  `Scripts/EnemyAI.lua:2462–2530` skips the randomly omitted slots, then
  fires at a temporary destination for each selected slot and destroys the
  destination. The bridge reads its position inside the existing
  `FireWeaponFromUnit` observer, before the game removes the target.
- `Game/Weapons/EnemyWeapons.sjson:3520–3566` maps the allowlisted weapons to
  their projectiles. The native `OnWeaponFired` event provides the owner,
  weapon, volley and projectile name (see `Scripts/Combat.lua:90–110` and
  `:2259–2313`). A position is exported after the fire call returns
  normally and the matching event confirms the expected projectile.
  In the installed macOS build, `FireWeaponFromUnit` calls
  `Weapon::RequestFire` (`Game.macOS` at `0x10032730d`). The queued
  path stores the target and returns (`0x10025811f–0x1002581b8`).
  `GunWeapon::Fire` advances the volley later (`0x1002394bd`).
  The old bridge discarded queued requests before the event arrived.
  The bridge keeps a FIFO per attacker and weapon until its launches
  arrive or the room resets. At `Game.macOS:0x1003272f8` the
  `FireWeaponFromUnit` binding zeroes the target vector before
  `Weapon::RequestFire`; the Fury lightning and single-shot Bother
  definitions do not set `FireFromObstacle` or `FireToObstacle`.
  `PostFire` can therefore report `TargetX = 0` and `TargetY = 0`
  (`0x100253d85` and `0x100253dde`). The callback supplies a projectile
  name and volley, with no spawned projectile ID. See
  `docs/game_state_reference.md` §3 for the projectile API limits.
  A matching volley confirms a position when there is exactly one
  outstanding request and the queue is synchronised. Zero or missing
  target coordinates are treated as absent, and a nonzero target must
  agree with the copied destination. Overlap suppresses rows until the
  queue drains. Rejected requests are removed immediately, but a native
  launch can still follow. Rejection and overflow both suppress that
  attacker and weapon until the room resets. Each queue holds at most
  eight requests.
- `Scripts/WeaponData.lua:6358` and `Scripts/EnemyAI.lua:1069–1071`
  select `HarpyLightningChaseRage` under enrage. The fire call at
  `EnemyAI.lua:2408` requests that weapon name with `AutoEquip`. The
  macOS binding looks up the named gun, then calls `PickupWeapon` when it
  is absent (`Game.macOS:0x100325747–0x1003257e8`). The new name has no
  readable pre-equip counter. The gun pool can reuse a counter because
  `Weapon::defaults` (`0x1002517e0`) leaves its volley field intact.
  Assuming zero before equip could therefore reject the first return and
  suppress every subsequent strike from that source. For the first such
  request, the bridge checks the matching event's volley against the
  equipped gun and the counter read on return. Later requests use the
  ordinary sequential check. The historical logs show the rejection
  and subsequent suppression. They do not record the raw counters.
- `Game/Projectiles/EnemyProjectiles.sjson:6983–7093` defines the stationary
  `HarpyLightning` projectile, its `FuryHellfirePreviewDecalDark` graphic,
  its 0.75 s fuse and its 300 × 150 strike radii. The same path covers
  `HarpyLightningAlecto` (chase, enraged chase and summon) and
  `HarpyLightningTisiphone` (line, cardinal and bombing run summon).
  Megaera's cone variants use the original `HarpyLightning` graphic.
- The bridge retires a matching decal on projectile death using the owner,
  projectile name, position and, when present, weapon and projectile volley
  (`Scripts/Combat.lua:2807–2856`). If the death arrives before the launch
  callback, a matching staged request stays in the queue to preserve
  alignment and is ineligible for publication. It also
  expires rows at 0.75 s and resets its private tables on map load. The hook
  calls the original fire function once with its original arguments and
  preserves its return values and errors. It reads engine state and writes
  only bridge-local tables. `AgentBridge` remains covered by `SaveIgnores`.

The field is in `info`, which is for logging and reward only; the v4
encoded vector never sees it, and the policy sees only the gated rows
described under "Session 071 gate measurements".

## Live check

In a normal-speed Meg fight, record the room clip and the bridge JSONL. Use
the game-time order and clip to compare every new `HarpyLightning` row with
a floor decal and its ensuing strike. Check fixed centres against the hero's
position and the known slot spacing. Verify that no row precedes a visible
decal, appears at an omitted slot, or persists after detonation or a map
load. During an uninterrupted volley, check the age progression against
the 0.75 s fuse. Check `info.shots` if the clip shows decals and rows are
missing. Per-room counters in `info.groundWarningDiagnostics` are keyed
by attacker ID and weapon. Compare `queued`, `popped`, `published`,
`desync`, `overflow` and `droppedByReset` to account for missing rows.
Check whether each tick includes a single-outstanding launch and compare
the exported centres with the clip.

Further checks belong to the same session:

- **First volley of each fight.** Confirm that the first lightning volley
  in each Meg fight (and each Alecto or Tisiphone fight, when available)
  produces rows. The weapon may still be unreadable when the first volley
  fires, for example while AutoEquip is setting it up. Check that the
  first matching launch still publishes the correct strike.
- **Enraged chase.** In Alecto's normal-speed room clip, align each
  `HarpyLightningAlecto` decal with the JSONL. Use the
  `HarpyLightningChaseRage` diagnostics for the enraged source and
  `HarpyLightningChase` for the ordinary source, since both use the same
  projectile. Include the first weapon swap, when `autoEquipBaseline`
  can appear. Check `launchEvent`, `popped` and `published` for one
  publication per confirmed strike, and account for any `desync`,
  `deathBeforeLaunch` or `unexpectedVolleyAfter`.
- **Drawn edge against the exported footprint.** On a few clip frames,
  measure the decal's visible edge around the exported centre and compare
  it with the 300 × 150 damage ellipse. Record the drawn radii and the
  ratio. Add `rx` and `ry` to the rows only as the drawn size, and only
  after this measurement.
- **Camera view.** Note any row whose centre lies outside the camera view
  when it appears. The bridge exports room objects without a camera check
  (as for enemies and projectiles); if lightning lands off screen in the Meg
  arena, a camera filter for every world export is the follow-up.
- **Callback lag.** Age counts from the `OnWeaponFired` delivery. At speed
  1.0, compare the clip frame where each decal appears with its first row;
  a lag above 0.05 s means age understates the decal's time on screen and
  expiry runs late.
- **Strike retirement.** When two strikes resolve in one room, check that
  each row disappears at its decal's detonation, not at the 0.75 s fuse.
  Repeat this after a save load or a return to the main menu: the death
  hook is registered once per Lua state, so if the engine cleared its
  handler list while the bridge survived, rows would fall back to the fuse.

## Tisiphone rows in the session 070 logs

These rows are not the live check above. They only show that the logger already emits `HarpyLightningTisiphone`.

In live070b the `HarpyLightningLine` source published 5 strikes and the hero took no lightning damage. In live070d it published 15, and 3 hit for 9 each. At each of those hits a row aged 0.70 to 0.75 s sat inside the 300 by 150 damage ellipse. The hero had no lightning pose in `obs`. `HarpyLightningLine` sets `FireAnimation = "Fury3Lightning"` and no `PreAttackAnimation` (`Scripts/WeaponData.lua:6688`). The decal is `FuryHellfirePreviewDecalDarkTisiphone`. The clip was not measured against these centres, so the drawn edge, camera and lag checks are still open. Until they pass, the rows stay in `info`.

## Session 071 live check

The check above was run on the normal-speed heuristic session 071 (bridge log and room clips). Ellipse distance is sqrt((dx/300)^2 + (dy/150)^2), using the 300 by 150 strike radii as semi-axes. Observations in the boss fights were contiguous at speed 1, and warning age advanced by 0.05 s per observation.

Lightning hits, deduplicated on time, weapon, amount and HP after the hit: 94, all 6 or 9. Alecto 522 (chase 225 over four fights, enraged chase 297 over three), Megaera 207 over two fights, Tisiphone 96 (line 72, cardinal 24) over two fights. Episodes 57, 68 and 95 took no lightning and logged no lightning request.

Every hit had a row whose last sample was 0 to 3 observations earlier (77 of them one observation, 0.05 s), last age 0.70 to 0.75, with the hero inside the damage ellipse. The furthest was 0.979 ellipse units. On every source that fired, requests, launches, pops and published rows were equal, and the track count matched `published`. No desync, overflow, reset drop or death-before-launch. The enraged chase's first equip logged `autoEquipBaseline` once, in two fights, and that strike was published. The first row of every firing fight had age 0.01 to 0.06. The next room after each boss had an empty warning list. The log does not contain a main-menu reload after the opening handshake, so retirement after a fresh Lua state was not tested. Every track still ended at age 0.69 to 0.75, including fights after a death.

The room clips are 15 fps at 960 px wide, so a 0.05 s lag cannot be resolved. On Megaera's first volley the ring is absent on the first row's frame and visible about 0.15 s later, and a strike column replaces one ring within about 0.13 s of the last sample. Alecto's enraged chase shows a ring with the hero in it, at the logged centre, and a later ring that stays on the floor after she moves. Tisiphone's line shows several dark rings on three volleys, absent on the frame before the first row. Megaera and Tisiphone rings are cut by the screen edge. No centre was shown to be off camera. The drawn radius was not measured, so the rows still have no `rx` or `ry`.

The rows stay in `info`. The hit and diagnostic checks passed. The clip does not yet clear the 0.05 s lag gate or the drawn size, and discs are clipped by the view.

## Session 071 gate measurements

Lead decision (2026-12-10, handoff 091): rather than wait for a faster capture, gate each row on the age at which the clips show its ring drawn, and on its centre being in view.

**Clip alignment.** Clip media time minus the log's wall time since the clip record's start was read from HUD health changes: the first 15 fps frame showing the new value against the first observation with the new `heroHealth`. Each reading lies between the true offset minus 0.05 s (observation spacing) and plus 0.067 s (one frame).

- Megaera, `room_0127` (episode 108): 3.58, 3.60, 3.64, 3.69 and 3.65 s on five changes between 46.9 and 62.6 s. They agree on 3.62 to 3.63 s, so ages below are good to about 0.01 s plus one frame.
- Alecto, `room_0024` (episode 20): 3.14, 3.10 and 3.00 s at 45.4, 66.0 and 94.1 s. The offset drifts, so each volley uses its nearest reading, good to about 0.07 s.
- Tisiphone, `room_0169` (episode 143): 3.37, 3.38 and 3.53 s at 28.2, 35.4 and 41.6 s. Same treatment, good to about 0.08 s.

**Ring onset.** Launch time is the first row's time minus its age. A frame's age is its aligned time minus the launch. "Clear" means the ring at the logged centre is plainly drawn on that frame. One frame earlier it is absent or faint.

| Fury | Volley (seconds into the clip record) | Absent or faint at | Clear at |
| --- | --- | --- | --- |
| Megaera | 44.67, three circles | 0.11 | 0.18 |
| Megaera | 46.02, three circles | 0.09 | 0.16 |
| Megaera | 47.41, three circles | 0.10 | 0.17 |
| Alecto, chase | 44.59 | -0.04 | 0.02 |
| Alecto, enraged | 92.63 (after Death Defiance) | 0.10 (faint) | 0.17 |
| Tisiphone, line | 27.19 | 0.16 (faint) | 0.23 |
| Tisiphone, line | 34.34 | 0.15 (faint) | 0.21 |

Other Alecto volleys were unreadable: the hero stood behind scenery, or the rage chase's rings overlapped the previous ring at nearly the same place.

**Round 2 re-reading (Grok review of 375cfac).** The table above is the round 1 reading; the gates below follow the review.

- Megaera, `room_0127`: re-aligned on two HUD changes, 55 to 46 (media 50.533 s against log 46.952 s) and 46 to 37 (media 51.917 s against log 48.334 s), an offset of 3.58 s. With that offset the first volley (launch 44.666 s) shows no ring at age 0.15 s (media 48.400 s) and the first clear ring at 0.22 s (media 48.467 s), so the table's 0.18 s row is replaced by 0.22 s. The round 1 offset (3.62 to 3.63 s, from five readings) puts the same two frames at 0.11 and 0.18 s. The difference is the offset, not the frames.
- Alecto, `room_0024`: Grok's reading used offset 3.145 s and put the enraged-chase ring clear at 0.20 s after a blank frame. Correction (round 3, Grok review of fc52acb): the HUD change nearest that volley gives offset 2.997 s, which puts the ring first drawn at about 0.17 s, up to 0.24 s within the alignment margin. The gate stays 0.30 s. The 090 note "faint at about 0.3 s" came from a wrong offset.
- Tisiphone, `room_0169`: Grok saw a clear ring at 0.24 s, within the method's alignment margin of the 0.23 s reading.

**Gates** (`VISIBLE_AGE`): the latest clear age plus the alignment uncertainty, rounded up to 0.05 s. Megaera 0.30 s (0.22 s at Grok's offset, up to about 0.29 s at the lowest offset that reading allows), Alecto 0.30 s (first drawn about 0.17 s, up to 0.24 s at the nearest HUD offset of 2.997 s; one gate for both chases since they share the projectile and `kind`), Tisiphone 0.35 s (0.23 + 0.08 = 0.31). Lead decision (2026-12-10): every gate takes the strict method, so no row reaches the policy before its ring can be drawn. A row is usable from that age until the 0.75 s fuse.

Each HUD reading lies between the true offset minus 0.05 s and plus 0.067 s. Taken on its own, Grok's 3.58 s allows a true offset down to about 3.51 s, which would put Megaera's clear frame at about 0.29 s; the round 1 readings (up to 3.69 s) rule that out only if they are right. Likewise Alecto's ring, first drawn at about 0.17 s at the nearest HUD offset, could be as late as 0.24 s, which rounds to 0.25 s; 0.30 s keeps a margin over that. A capture faster than 15 fps would settle both.

**Camera.** The bridge exports no camera rectangle. The three Fury rooms use `ZoomFraction = 0.9` (`Scripts/RoomDataTartarus.lua`, `A_Boss01`, which `A_Boss02` and `A_Boss03` inherit). A 1920 by 1080 view therefore spans about 2133 by 1200 world units, half extents about 1066 by 600. That matches the clips: Tisiphone's line rings (168 units apart) are about 0.45 px a unit apart at 960 px. Grok measured the drawn view on the enraged-chase frame: content edges about 1010 and 1121 units to the sides and 567 and 629 up and down from the hero (the 960 by 602 clip frame holds a 960 by 540 picture between black bars).

The camera follows the hero with an offset. On the frames through two Megaera dashes in `room_0127` (log 38.79 s, 300 units across, and 17.71 s, about 300 units up; read by eye against the picture centre, to about 10 px) the hero sat up to about 50 px, about 110 units, from the centre, before, during or after the dash. The gate is therefore the half view less a 150-unit lag margin, which covers that offset with about 40 units to spare: a centre within 910 units across and 450 down of the hero's visible position. Round 1 used 760 by 400; Codex's review showed that box hid the southern circle of Megaera's cross volley (408 units south), and the hero then dashed into it.

A circle centred just beyond the gate can still reach 300 units across or 150 down into it. While any circle is drawn, the heuristic therefore rejects a dash whose nominal landings (0.75 and 1.0 of the dash) lie more than 610 units across or 300 down from the hero. With the 300-unit base dash a straight dash just fits; a longer dash (a boon) must turn diagonal.

The 1.3 overshoot (390 units) fits the inset only across and on the diagonals. Since round 3 (Codex review of fc52acb, lead decision) every dash choice ranks headings, while circles are drawn: first those whose landings all clear every drawn zone, then among them those whose whole landing range (0.75, 1.0 and 1.3) stays inside the inset, then the one whose overshoot lands farthest from the drawn circles, since a withheld circle belongs to a volley whose other circles may be drawn. A vertical dash is kept only when no heading inside the inset clears the drawn circles. That happens when the hero stands near a circle's centre: every horizontal or diagonal landing at 0.75 of the dash is then still in the strike ellipse, so the dash stays vertical and its overshoot can still reach an unseen circle centred 450 to 540 units away. A certain strike from the drawn circle is judged worse than a possible one from an unseen circle.

Since handoffs 166 and 171 the gate and the landing limits follow the picture the bridge sends (`cue_box`, `landing_box`); 910 by 450 and 610 by 300 hold where it is missing.

A circle partly cut by the screen edge still passes if its centre is inside the gate.

**What passes.** Only `kind`, `x`, `y` and `age`, for the three Fury kinds. No radius is exported. The heuristic uses the published 300 by 150 strike ellipse plus 30 units of clearance, as it already does for beam data.

## Bother grenade reticles

Since handoff 306 the rows of the single `GrenadierWeapon` reach the policy
from 0.20 s after the throw, inside the same box as the Furies' circles. The
check against clips asked for below is in that handoff.

The single-shot `GrenadierWeapon` request stages its target position. A
normal return from the original call and the matching native
`GrenadierWeapon` projectile event publish one row with
`kind = "GrenadierWeapon"`. Its place is the ring's: from the thrower along
the angle of the launch, as far as the target and the barrel's 55 units more
(all 69 recorded bombs ended within 14 units of that). The projectile's end
retires it; that event reports volley -1, so thrower and place decide. If the
event is missed the row goes 0.1 s after the time of the lob. See
`Game/Weapons/EnemyWeapons.sjson:1648-1672` and
`Game/Projectiles/EnemyProjectiles.sjson:3132-3176`.

The Bother mini-boss fires six grenades with spread from one request.
That request's destination cannot locate the six individual reticles.
Inferno-Bomber ordinary and elite lobs and clusters have no
`BlastWarningDecal` in their definitions. The lob has a projectile-attached
`GrenadierShadow`, and the elite and cluster inherit it
(`EnemyProjectiles.sjson:3562–3655`, `Game/Animations/Fx.sjson:27201–27217`).
The bridge omits warning rows for those attacks. In particular a cluster's
three native trajectories cannot be recovered from the request destination.

During a later normal-speed live check, compare a Bother room clip against
the JSONL. Check that each logged centre matches a decal in view while the
hero moves after release. Compare the first visible frame to the native
callback timestamp, the last visible frame to row retirement, and measure
the ellipse at several camera positions. Include consecutive throws,
blocked and missed shots, and room transitions. Record mismatches and
off-screen centres. Run a separate comparison for the Bother mini-boss and
the Bomber shadow to establish which visible coordinates can be exported
for each projectile. Keep all rows in `info` until confirmed, with drawn
size omitted until measured.
