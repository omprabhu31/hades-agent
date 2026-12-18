# 146: Stay out of a drawn Brimstone beam

Status: DONE
Owner: Grok
Base: `ac3ae42` (origin/main)

## Goal

While a Brimstone beam is drawn, the hero gets off it and stays off it, and attacks from where the beam is not.

## What a player sees

`HeavyRangedWeapon` (`Game/Projectiles/EnemyProjectiles.sjson`) is `Type = BEAM`, `DrawAsBeam`, graphic `EnemyLaserPreview` (chains to `EnemyLaser` in `Game/Animations/Fx.sjson`), `Range = 840`, `Fuse = 0.1`, `TotalFuse = 2.5`, `MaxAdjustRate = 16`, `AttachToOwner`. The weapon (`Game/Weapons/EnemyWeapons.sjson`) has `AutoLock`, `BarrelLength = 30` and `ReloadTime = 3.0`. The projectile has no `Thing.Points`. Contact is the hero's polygon (`Game/Units/PlayerUnits.sjson`, furthest vertex at (48, 8)).

`MaxAdjustRate` is radians at runtime: the Homing attribute writes `math.rad(90)` (`Scripts/EnemyData.lua`). The sjson value 16 is therefore 16 degrees per second. `EliteBeams` uses 9999 for a beam that stays on its target.

Lua cannot read the live segment (`docs/game_state_reference.md` section 3). The bridge remembers a visible `HeavyRangedWeapon` fire inside `AgentBridge` (already in `SaveIgnores`), aims it at the hero, and turns that aim by at most 16 degrees per second. It exports `obs.beams` with origin, direction, length 840, age and `phase = "active"` until `TotalFuse` or `OnProjectileDeath`. The 0.15 s `beamFiredAgo` cue is unchanged for logs that have no beam row. `CheckObstacleImpact` is not applied, so a beam that stops on a wall is treated as the full 840.

The policy steps off the drawn segment (hero half-width `hypot(48, 8)`). A sword swing is kept when the hero is already off that segment and the beam, turning at 16 degrees per second, needs longer than the hit-1 attack lock (11 frames, 11/60 s) to reach the body. The escape step uses the walk this decision actually takes. It has to clear walls, lava, plates, fuses and the other live hazards. A non-dash escape is not replaced by a step into the hazard it was leaving. A dash already chosen is left as it is.

`HeavyRangedWeaponFork` and `HeavyRangedWeaponSplitter` are not this beam. `CheckObstacleImpact` stops the real beam on a wall; the export still uses the full range of 840.

## Open-loop replay, live084-088

`tests/offline_brimstone_replay.py` on `live084`, `live085`, `live085b`, `live086`, `live087`, `live088`. Both policies are the new code. The old column is the recorded observation (no beam row). The new column adds the row the bridge would export. Policies restart on each room visit (`name`, `depth`), so a beam room cannot change the next room. "On the beam" means the hero is within the contact half-width of the reconstructed segment.

| Log | Brimstone decisions | Changed | Swings old -> new | Longest no-swing (with enemies) | Runs of 40 or more | On beam | Holds on beam |
| --- | ---: | ---: | --- | --- | --- | ---: | --- |
| live084 | 11451 | 1009 | 474 -> 396 | 243 -> 243 | 29 -> 38 | 719 | 360 -> 0 |
| live085 | 0 | 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 | 0 -> 0 |
| live085b | 8822 | 560 | 371 -> 321 | 75 -> 138 | 23 -> 23 | 294 | 187 -> 0 |
| live086 | 3823 | 543 | 175 -> 134 | 235 -> 235 | 10 -> 14 | 364 | 148 -> 0 |
| live087 | 4837 | 351 | 175 -> 147 | 95 -> 158 | 15 -> 20 | 266 | 90 -> 0 |
| live088 | 6423 | 747 | 310 -> 274 | 103 -> 112 | 16 -> 20 | 524 | 127 -> 54 |
| total | 35356 | 3210 | 1505 -> 1272 | 243 -> 243 | 93 -> 115 | 2167 | 912 -> 54 |

The longest on-beam hold is 32 -> 6. Decisions outside rooms that contain a `HeavyRanged` or `HeavyRangedElite`: 222840, changed 0. Swings there 8686 both ways. A no-swing run is consecutive decisions with enemies and no attack. The 54 holds still on the beam are steps that would have entered a wall, lava or another hazard.

## Verification

`HADES_TEST_RUNTIME` pointed at the main checkout's `runtime`. After the swing-window change, `nice -n 19` pytest on `tests/test_policy_heuristic.py` and the beam bridge tests: 284 passed. Pyflakes on `scripts` and `agent` clean. The game was not launched.

## Open

The exported aim is the bridge's turn toward the hero, not a read of the drawn graphic. A wall can cut the beam short of 840. Neither was checked live. Fork and splitter beams are not exported.
