# 146: Stay out of a drawn Brimstone beam

Status: DONE
Owner: Grok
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
