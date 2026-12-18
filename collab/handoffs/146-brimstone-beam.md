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

The policy steps off that segment (hero half-width `hypot(48, 8)`) and keeps the same side while standing still would let the turn catch the hero before the fuse ends. Once standing is clear for the rest of the fuse, the ordinary attack runs. A dash already chosen is left as it is.

## Open-loop replay, live084-088

`tests/offline_brimstone_replay.py` on `live084`, `live085`, `live085b`, `live086`, `live087`, `live088`. Both policies are the new code. The old column is the recorded observation (no beam row). The new column adds the row the bridge would export. Policies restart on each room visit (`name`, `depth`), so a beam room cannot change the next room. "On the beam" means the hero is within the contact half-width of the reconstructed segment.

| Log | Brimstone decisions | Changed | Swings old -> new | On beam | Holds on beam old -> new | Longest hold on beam old -> new |
| --- | ---: | ---: | --- | ---: | --- | --- |
| live084 | 11451 | 1525 | 474 -> 362 | 719 | 360 -> 0 | 24 -> 0 |
| live085 | 0 | 0 | 0 -> 0 | 0 | 0 -> 0 | 0 -> 0 |
| live085b | 8822 | 791 | 371 -> 293 | 294 | 187 -> 0 | 26 -> 0 |
| live086 | 3823 | 619 | 175 -> 126 | 364 | 148 -> 0 | 32 -> 0 |
| live087 | 4837 | 485 | 175 -> 131 | 266 | 90 -> 0 | 15 -> 0 |
| live088 | 6423 | 944 | 310 -> 258 | 524 | 127 -> 0 | 19 -> 0 |
| total | 35356 | 4364 | 1505 -> 1170 | 2167 | 912 -> 0 | 32 -> 0 |

Decisions outside rooms that contain a `HeavyRanged` or `HeavyRangedElite`: 222840, changed 0. Swings there 8686 both ways. The longest hold inside brimstone rooms stays 2014 (it is not on the beam).

## Verification

`HADES_TEST_RUNTIME` pointed at the main checkout's `runtime`. `nice -n 19` pytest: 2065 passed, 23 skipped. Pyflakes on `scripts` and `agent` clean. The game was not launched.

## Open

The exported aim is the bridge's turn toward the hero, not a read of the drawn graphic. A wall can cut the beam short of 840. Neither was checked live.
