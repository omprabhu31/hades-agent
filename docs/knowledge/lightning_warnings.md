# Fury lightning warnings

The bridge's logging-only `info` block includes `groundWarnings`, a list of rows with
`kind`, world coordinates `x` and `y`, and `age` in seconds of game time since
the launch event, rounded to 0.01 s. An in-run snapshot with no tracked
warning has an empty list.

The rows stay out of `obs`, so no policy can read them, until the live check
below confirms two things the files cannot: every row is inside the camera
view (the bridge has no camera check), and the native callback does not lag
the decal's appearance (Codex review, 2026-12-03). Moving the field into
`obs` is part of the 041 lightning work after that check.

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
encoded vector and the policy never see it.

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

## Bother grenade reticles

The single-shot `GrenadierWeapon` request stages its target position. A
normal return from the original call and the matching native
`GrenadierWeapon` projectile event publish one row with
`kind = "GrenadierWeapon"`. Matching death retires the row. A two-second
logging timeout bounds rows when the death coordinates differ or the event
is missed. This timeout is an estimate. See
`Game/Weapons/EnemyWeapons.sjson:1648–1672` and
`Game/Projectiles/EnemyProjectiles.sjson:3132–3176`.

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
