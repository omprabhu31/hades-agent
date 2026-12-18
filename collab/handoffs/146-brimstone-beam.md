# 146: Stay out of a drawn Brimstone beam

Status: DONE
Owner: Grok (to 22a922c), then Claude (re-check fixes)
Base: `ac3ae42` (origin/main)

## Goal

While a Brimstone beam is drawn, the hero gets off it and stays off it, and attacks from where the beam is not.

## What a player sees

`HeavyRangedWeapon` (`Game/Projectiles/EnemyProjectiles.sjson`) is `Type = BEAM`, `DrawAsBeam`, graphic `EnemyLaserPreview` (chains to `EnemyLaser` in `Game/Animations/Fx.sjson`), `Range = 840`, `Fuse = 0.1`, `TotalFuse = 2.5`, `MaxAdjustRate = 16`, `AttachToOwner`. The weapon (`Game/Weapons/EnemyWeapons.sjson`) has `AutoLock`, `BarrelLength = 30` and `ReloadTime = 3.0`. The projectile has no `Thing.Points`. Contact is the hero's polygon (`Game/Units/PlayerUnits.sjson`, furthest vertex at (48, 8)).

`MaxAdjustRate` is radians at runtime: the Homing attribute writes `math.rad(90)` (`Scripts/EnemyData.lua`). The sjson value 16 is therefore 16 degrees per second. `EliteBeams` uses 9999 for a beam that stays on its target.

Lua cannot read the live segment (`docs/game_state_reference.md` section 3). A launch is recorded only when that crystal is drawn and inside the same on-screen inset as a trap, judged at the fire, not from the previous snapshot. The bridge then exports an estimate, not a measured ray: `est`, the crystal's current position, `estBearing` (the bearing to the hero at the launch) and `firedAt`. It does not turn the bearing or set a length. The policy builds the segment: turn `estBearing` toward the hero at 16 degrees per second for `firedAt`, and stop at the first wall with the same obstacle test the ballista bolts use. With no aligned map there is no known blocker, so the range stays 840. `CheckObstacleImpact` is why the wall cuts it. The row is dropped at `TotalFuse` (2.5 s) or when the projectile dies. The 0.15 s `beamFiredAgo` cue is unchanged when there is no estimate.

The hero steps off that estimate (body half-width `hypot(48, 8)`). The check is the swept step, not only its ends. A sword swing is kept when the hero is off the estimate and the beam needs longer than both the hit-1 attack lock (11 frames, 11/60 s) and the fuse still left. A non-dash exit is kept unless a replacement leaves the beam without entering lava or another hazard; a step that starts in lava is not thrown away for that alone. A dash already chosen is left as it is.

`HeavyRangedWeaponFork` and `HeavyRangedWeaponSplitter` are not this beam.

## Open-loop replay, live084-088

`tests/offline_brimstone_replay.py` on `live084`, `live085`, `live085b`, `live086`, `live087`, `live088`. Both policies are the new code. The old column is the recorded observation. The new column adds the same estimate the bridge exports: bearing from the crystal to the hero when the shot is first seen, not the shooter's facing, and the policy turns and clips it. Policies restart on each room visit (`name`, `depth`). "On the beam" means the hero is within the contact half-width of that estimate.

| Log | Brimstone decisions | Changed | Swings old -> new | Longest no-swing (with enemies) | Runs of 40 or more | On beam | Holds on beam |
| --- | ---: | ---: | --- | --- | --- | ---: | --- |
| live084 | 11451 | 1452 | 474 -> 366 | 243 -> 243 | 29 -> 46 | 1114 | 475 -> 0 |
| live085 | 0 | 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 | 0 -> 0 |
| live085b | 8822 | 689 | 371 -> 295 | 75 -> 130 | 23 -> 28 | 531 | 283 -> 1 |
| live086 | 3823 | 587 | 175 -> 127 | 235 -> 235 | 10 -> 16 | 421 | 178 -> 0 |
| live087 | 4837 | 455 | 175 -> 139 | 95 -> 279 | 15 -> 18 | 404 | 129 -> 0 |
| live088 | 6423 | 971 | 310 -> 262 | 103 -> 111 | 16 -> 21 | 717 | 185 -> 97 |
| total | 35356 | 4154 | 1505 -> 1189 | 243 -> 279 | 93 -> 129 | 3187 | 1250 -> 98 |

The longest on-beam hold is 43 -> 14. Decisions outside rooms that contain a `HeavyRanged` or `HeavyRangedElite`: 222840, changed 0. Swings there 8686 both ways. A no-swing run is consecutive decisions with enemies and no attack.

## Verification

`HADES_TEST_RUNTIME` pointed at the main checkout's `runtime`. After the estimate change, `nice -n 19` pytest on `tests/test_policy_heuristic.py` and the beam bridge tests: 291 passed. Pyflakes on `scripts` and `agent` clean. The game was not launched.

## Open

The bearing is the aim at the launch, then a turn the policy applies. It is not a read of the drawn graphic. Where the room map is not aligned, no wall is known and the range stays 840. Neither was checked live. Fork and splitter beams are not exported.

## Re-check of 22a922c (Claude, 2026-12-18)

Codex asked for three changes. Grok was out of usage, so Claude made them.

1. **Lava exits (P2).** `_brimstone_step_clear` judged only where a step started. With mapped lava the sidestep swapped a vetted exit `[3,0,0]` (out of the pool) for `[7,0,0]` (submerged the whole step), and another probe left one pool for another. Now `_off_brimstone` takes the incoming walk's submerged fraction as a limit when that walk starts in lava and crosses one pool. A replacement that starts in lava must stay in one pool (no re-entry) and be submerged no longer than that limit. The incoming walk itself is checked as before (`vetted=True`), since the lava guard already judged it.
2. **Steps that start on the beam (P2).** `crosses` accepted any step whose end was further from the line, so a step from (400, 40) to (400, -122) passed. Now, for each beam the hero starts in, the step must move away from it and must not cross its centreline within the segment (from the crystal to the wall, padded by the body half-width). Beams it does not start in are checked along the whole sweep. The committed side ranks only steps that pass.
3. **Replay gate (P3).** `tests/offline_brimstone_replay.py` now applies the bridge's `heroNear` gate (crystal within 800 by 400 of the hero). The log has no fire event, so the gate is judged once, at the first sample that shows the shot, and never again as that shot ages. A refused relaunch leaves the earlier record to age out, as in the bridge. The age of that sample is the timing error: median 0.03 s, max 0.06 s.

Tests added in `tests/test_policy_heuristic.py`: `test_a_step_that_starts_on_the_beam_does_not_cross_its_centreline`, `test_a_beam_sidestep_keeps_a_vetted_mapped_lava_exit`, `test_a_beam_sidestep_does_not_leave_one_pool_for_another` (mapped `lava_polygons`). Each was run against 22a922c's `heuristic.py` and failed there with the reviewer's probe (end at y = -122, submerged fraction 1.0, two pools crossed).

### Replay after the fixes, live084-088

Columns as above. On the beam and its holds use the gated estimate, so they are not comparable with the table above.

| Log | Brimstone decisions | Changed | Swings old -> new | Longest no-swing (with enemies) | Runs of 40 or more | On beam | Holds on beam (longest) | Launches kept / gated |
| --- | ---: | ---: | --- | --- | --- | ---: | --- | --- |
| live084 | 11451 | 976 | 474 -> 387 | 243 -> 243 | 29 -> 40 | 841 | 401 -> 3 (31 -> 1) | 35 / 14 |
| live085 | 0 | 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 | 0 -> 0 | 0 / 0 |
| live085b | 8822 | 588 | 371 -> 304 | 75 -> 130 | 23 -> 27 | 418 | 263 -> 0 (37 -> 0) | 18 / 9 |
| live086 | 3823 | 415 | 175 -> 130 | 235 -> 235 | 10 -> 15 | 322 | 178 -> 7 (43 -> 5) | 13 / 2 |
| live087 | 4837 | 265 | 175 -> 153 | 95 -> 95 | 15 -> 19 | 221 | 90 -> 0 (12 -> 0) | 12 / 7 |
| live088 | 6423 | 634 | 310 -> 278 | 103 -> 111 | 16 -> 19 | 430 | 121 -> 48 (15 -> 9) | 13 / 9 |
| total | 35356 | 2878 | 1505 -> 1252 | 243 -> 243 | 93 -> 120 | 2232 | 1053 -> 58 (43 -> 9) | 91 / 41 |

Outside rooms with a Brimstone: 222840 decisions, changed 0, swings 8686 both ways. 41 of 132 launches (31%) fail the gate at the closest sample. Swings still fall by 17% and runs of 40 or more decisions without a swing rise from 93 to 120; live085b's longest no-swing run grows from 75 to 130.

### Verification (Claude)

- `HADES_TEST_RUNTIME=<main checkout>/runtime nice -n 19 python -m pytest -q tests`: 2077 passed, 23 skipped.
- `python -m pyflakes scripts agent tests/offline_brimstone_replay.py`: clean.
- Replay command: `python tests/offline_brimstone_replay.py runtime/logs/live08{4,5,5b,6,7,8}.jsonl` (main checkout logs), output as tabled.
- The game was not launched or touched.

### Still open

The lava limit compares against the incoming walk only when that walk starts in lava and crosses one pool. A hero standing in lava with no walk (`move` 0) gets no exposure limit, only the one-pool rule. The outward rule uses the straight-line segment and the body half-width; it is not a read of the drawn graphic.

## Re-check of d3f4aa7 (Claude, 2026-12-18)

1. **Lava limit with two pools (P2).** At a 162-unit stride the lava guard's walk north cleared the first pool after 20 units and reached a second one beyond the guard's 105-unit check. Because that walk touched two pools, the beam guard dropped the limit and chose south, which stayed in the pool for the whole step (submerged 24.7% → 100%). The limit is now the incoming walk's total submerged fraction whenever it starts in lava, however many pools it touches. Replacements still must stay in one pool.
2. **Distance along the step (P3).** The outward rule compared only the start and end. With the segment ending at (840, 0), a step from (845, 40) to about (990, -32) first came within 38.0 of the tip (from 40.3). Now the distance to the segment must not fall below its starting value anywhere along the step. The rule checks half a unit in (distance to a segment is convex along a straight step, so that point settles it) and at 10-unit samples.

Tests: `test_a_beam_sidestep_keeps_the_exposure_limit_when_the_exit_touches_two_pools` and `test_a_step_that_starts_on_the_beam_never_closes_in_on_its_tip`. Both fail on d3f4aa7's `heuristic.py` (move 7; 39.8 < 40.3) and pass now.

Verification: full suite under `nice -n 19` 2079 passed, 23 skipped; pyflakes clean. Replay rerun on live084-088: one more changed decision in live084 (976 → 977, total 2879). Every other figure in the d3f4aa7 table is unchanged, and other rooms are still 0 changed. The game was not touched.
