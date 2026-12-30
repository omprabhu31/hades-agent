# 356: The ground marks of the Hydra's lava spits

Status: CLOSED without merging, 30 December 2026 (code on `fix/356-hydra-spit-marks`). Only 38 of the 625 HP come from spits whose landing place can be known before they land, so the marks would give the policy too little.

## Goal

Record the ground marks (`BlastWarningDecal`) of the Hydra's lava spits (`HydraLavaSpit`, `HydraLavaSpitAccurate`, side and main Lavamakers) as logging-only rows so a live session can check whether each mark's place and time are known when it is drawn. The policy must not receive these rows.

## Context

In `live121` to `live132` (25 `B_Boss01` visits, `live122` empty), direct impacts from Hydra lava spits cost **625 HP** across 133 hits (plus 188 HP across 78 magma-pool burn ticks). All five weapons used in Heat 0 draw `BlastWarningDecal`, but none was exported in `info.groundWarnings`.

## Game data

Read-only inspection of `Scripts/WeaponData.lua`, `Scripts/EnemyAI.lua`, `Scripts/EnemyData.lua`, `Game/Weapons/EnemyWeapons.sjson`, `Game/Projectiles/EnemyProjectiles.sjson`, and `Game/Animations/Fx.sjson`:

- **Decal (`Fx.sjson:23565`):** `BlastWarningDecal` (`GUI\LobDecal`, `FX_Terrain`, `Loop = true`, `DieWithOwner = true`, `RotationSpeed = 60`, `PostRotateScaleY = 0.5`, `ScaleRadius = 430`, red). Both projectiles set `ReticleGraphic = "BlastWarningDecal"` (`EnemyProjectiles.sjson:1615`, inherited at `1663`).
- **Damage area (`EnemyProjectiles.sjson:1618-1620`):** `DamageRadius = 200.0`, `DamageRadiusScaleY = 0.75` (200 by 150 ellipse), `DamageLow = DamageHigh = 5`, `Type = "LOB"`, `LaunchAngle = 50`, `OffsetZ = 101`, `BarrelLength = 20`, `SpawnOnDetonate = "LavaPuddleLarge"`.
- **Two projectile classes:**
  - `HydraLavaSpit` (`EnemyProjectiles.sjson:1611`): `AutoAdjustForTarget = false`, `Speed = 600`, `SpeedVariance = 300`. Used by `HydraLavaSpit` (`Spread = 50`, `EnemyWeapons.sjson:877-893`, side `HydraHeadLavamaker` and main `HydraHeadImmortalLavamaker`), `HydraLavaSpit2` and `HydraLavaSpit3` (`Spread = 75`, `894-902`), and `HydraLavaSpitFrenzy` (`Spread = 50`, `903-906`, `PactDataStage3` only). `DoAttack` (`EnemyAI.lua:2408`) fires `AIFireTicksMin..Max` shots `0.1 s` apart (3–4 for `HydraLavaSpit`, 5–7 for `HydraLavaSpit2/3`) via `FireWeaponFromUnit` with `DestinationId = targetId`.
  - `HydraLavaSpitAccurate` (`EnemyProjectiles.sjson:1662`): `AutoAdjustForTarget = true`, `Speed = 1000`, `SpeedVariance = 0`. Used by:
    - `HydraLavaSpitExterior` (`EnemyWeapons.sjson:907-912`, `Spread = 30`): `ProcessAttackSlots` (`EnemyAI.lua:2462-2540`) fires 11 fixed map object IDs in `B_Boss01` (`554426..554436`, `WeaponData.lua:7730-7777`), `AttackSlotInterval = 0.05`, `AttackSlotPreFireWait = 0.1`.
    - `HydraLavaSpitInterior` (`EnemyWeapons.sjson:913-917`, `Spread = 0`): `ProcessAttackSlots` fires 9 fixed map object IDs in `B_Boss01` (`554437, 554438, 554440, 554441, 554443, 554444, 554448, 554446, 554447`, `WeaponData.lua:7779-7825`), `AttackSlotInterval = 0.15`, `AttackSlotPreFireWait = 0.15`, `InstantAngleTowardsTarget = true`.
- **Observable events:** `FireWeaponFromUnit` exposes `DestinationId`; `OnWeaponFired` exposes no projectile ID and can carry a zero target vector; `OnProjectileDeath` exposes `LocationX`, `LocationY`, `WeaponName`, `name`, `AttackerTable`, and `ProjectileVolley = -1` for all five weapons. No Lua C function (`docs/engine_cfuncs.txt`) reads a spawned projectile's random spread angle, random speed, or reticle position.

## Check on old logs (`live121`–`live132`, cuts from 348)

All 1,503 launches match 1,503 deaths one-to-one per weapon:

| Weapon | Projectile | Launches | Deaths (null xy) | Direct hits / HP | Pool hits / HP | Place known at launch? |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `HydraLavaSpit` (side 542, main 109) | `HydraLavaSpit` | 651 | 651 (0) | 91 / 417 HP | 47 / 148 HP | **No** (random spread ±25°, random speed) |
| `HydraLavaSpit2` (main) | `HydraLavaSpit` | 192 | 192 (0) | 16 / 80 HP | 6 / 7 HP | **No** (random spread ±37.5°, random speed) |
| `HydraLavaSpit3` (main) | `HydraLavaSpit` | 31 | 31 (0) | 4 / 20 HP | 1 / 1 HP | **No** (random spread ±37.5°, random speed) |
| `HydraLavaSpitExterior` (main) | `HydraLavaSpitAccurate` | 480 | 480 (132) | 14 / 70 HP | 17 / 23 HP | **No** (random spread ±15° at ~650–1,087 u) |
| `HydraLavaSpitInterior` (main) | `HydraLavaSpitAccurate` | 149 | 149 (0) | 8 / 38 HP | 7 / 9 HP | **Yes** (except slot 0 while turning; see below) |
| **Total** | | **1,503** | **1,503 (132)** | **133 / 625 HP** | **78 / 188 HP** | |

- **`HydraLavaSpit`, `HydraLavaSpit2`, `HydraLavaSpit3` (517 of 625 direct HP, 82.7%):**
  - Across 308 constant-angle `HydraLavaSpit` burst shots, `death.angle - burst.angle` spans −24.4° to +24.7° (p05 −21.7°, p95 +21.8°). FIFO pairs (`n = 651`): flight `dt` 0.603–1.577 s (med 1.101 s), distance 155.7–875.6 u (med 461.3 u). Two exact 1-shot bursts gave implied speeds 398 and 650 (implied `g` 1034.6 and 1012.1).
  - `HydraLavaSpit2` (`n = 192`): `death.angle - launch.angle` −37.9° to +37.4°, distance 152.6–868.1 u. `HydraLavaSpit3` (`n = 31`): −37.2° to +37.5°, distance 160.2–843.6 u.
  - Because the engine chooses both spread angle and speed natively, the mark's centre cannot be known at launch without guessing. These weapons (and `HydraLavaSpitFrenzy`) are **not** added to `GroundWarningWeapons`.
- **`HydraLavaSpitExterior` (70 of 625 direct HP, 11.2%):**
  - 45 salvos (42 full 11-slot salvos, plus salvos of 3, 7, and 8 slots). In the 42 full salvos, 128 deaths occurred on the launch tick (`dt` max 0.0000 s) with null `x, y` (slot 9: 42/42, slot 1: 40/42, slot 8: 30/42, slot 2: 16/42).
  - Non-null slots had median radial scatter `r_med` of 102–364 u around their slot centres (median distance 857.9 u, p90 1066.5 u). That is 4× to 14× wider than the 25-unit threshold, so `HydraLavaSpitExterior` is **not** added to `GroundWarningWeapons`.
- **`HydraLavaSpitInterior` (38 of 625 direct HP, 6.1%, 1.5 HP/visit):**
  - 140 of 149 shots (across 18 salvos) landed in 9 exact fixed clusters with `max_r` 0.57–2.64 u, even though the main head's position spanned 71 u in x (6333.9–6404.9) and 120 u in y (4527.2–4647.3) across visits.
  - Flight times: non-chilled normal (`n = 123`) 1.987–2.043 s (med 2.009 s); Demeter-chilled normal (`n = 17`, all in `live127/v2`) 2.145–2.239 s. Five shots in `live127/v2` ended simultaneously mid-flight (`dt` 0.511, 0.814, 1.117, 1.427, 1.733 s).
  - **Slot-0 caveat:** 4 of 18 salvos fired slot 0 while the head was still turning after `InstantAngleTowardsTarget`, landing 27.8, 157.8, 217.6, and 236.0 u from the slot-0 cluster `(5976.4, 4350.9)` (`ad` 2.2°–13.6°). All 8 direct `HydraLavaSpitInterior` hits (38 HP) occurred on slots 3–8 (5 of them at `(6536.x, 4700.x)`).

## Change

Following handoff 342, only `HydraLavaSpitInterior` (the sole weapon whose `DestinationId` locates its mark) is added for logging:

- `mod/AgentBridge.lua`:
  - Added local `HydraSpitWarnings` containing `HydraLavaSpitInterior = { projectile = "HydraLavaSpitAccurate", fuse = 2.3, queueLimit = 12, endSlack = 5.0 }` and registered it in `GroundWarningWeapons`. No new globals outside `AB`; no change to any wrapped function's arguments or return value; no cost when no Hydra is present.
  - `groundWarnings()` exports `kind`, `age`, `x`, `y`, `targetX`, `targetY`, `volley`, `owner`, `launchTime` for `HydraLavaSpitInterior` rows in `info.groundWarnings`.
  - `stageGroundWarning()` uses `queueLimit = 12` for the 9-slot salvo (still bounded).
  - `confirmGroundWarning()` validates `HydraLavaSpitAccurate` and sets `lasts = 2.3` (covering both normal ~2.00 s and Demeter-chilled ~2.24 s flights).
  - `OnProjectileDeath` records every `HydraLavaSpitInterior` death in `info.groundWarningImpacts` (bounded at 48, pruned after 1 s) and retires matching drawn rows within `endSlack = 5.0` units. An off-target slot-0 death records its impact and lets the launch row expire at `2.3 s`.
- `agent/env/lightning.py`: unchanged. `HydraLavaSpitInterior` is absent from `VISIBLE_AGE`, so `visible_lightning()` and `combat._policy_view()` drop it.
- `tests/test_bridge_mod.py`: added tests covering fuse/impact logging, off-target slot-0 impact and expiry, 9-slot deferred queueing, and confirming `HydraLavaSpit`, `HydraLavaSpit2`, `HydraLavaSpit3`, `HydraLavaSpitFrenzy`, and `HydraLavaSpitExterior` stay out of `groundWarnings`.
- `tests/test_fury_lightning.py`: added `HydraLavaSpitInterior` to the dropped-kinds check in `test_off_camera_spent_and_other_rows_never_reach_the_policy_view`.

## Verification

- `pytest -q tests/test_bridge_mod.py tests/test_fury_lightning.py tests/test_rockfall_rings.py tests/test_theseus_marks.py`: **332 passed in 1.11s**.
- `python -m pyflakes scripts agent`: clean.
- Re-ran the 3 new `HydraLavaSpitInterior` tests against `HEAD`'s `mod/AgentBridge.lua`: **3 failed** (0 rows emitted).

## Live check

Run a live session that includes a `HydraHeadImmortalLavamaker` visit (logging-only, policy unchanged):

1. Account for every `HydraLavaSpitInterior` strike from `groundWarningImpacts` (excluding simultaneous mid-flight clears, e.g. stage transitions), paired by order within owner and kind (since `ProjectileVolley` is `-1`).
2. Compare `groundWarningDiagnostics["<owner>:HydraLavaSpitInterior"]` (`request`, `published`, `desync`, `eventTarget`, `projectileDeath`).
3. Pass criteria for slots 1–8: centre (`x, y` vs `groundWarningImpacts`) within **25 units** (expected ≤ 3 u), launch-to-impact delay within **0.08 s** of **2.00 s** at normal speed (without Demeter chill). Explicitly record whether slot 0 deviates by >25 u when the head is turning at launch.
4. From the room clip aligned to the log, record the clip age at which the `BlastWarningDecal` ring is clearly drawn on clear floor, plus alignment uncertainty.

## What remains before the policy may use it

- The live check above has not run yet.
- Slot 0 can miss its `DestinationId` by 27.8–236.0 u while the head finishes turning; either confirm/exclude slot 0 or wait until the turn settles before placing a policy dodge on it.
- Even if `HydraLavaSpitInterior` is opened, it covers only **38 of 625 direct spit HP (6.1%)**. The remaining **587 HP (93.9%)** comes from `HydraLavaSpit`/`2`/`3` (517 HP) and `HydraLavaSpitExterior` (70 HP), whose landing centres are randomized natively inside the engine and cannot be predicted from launch data without guessing. Addressing those would require either a visual/pixel detector for drawn `BlastWarningDecal` rings or reactive avoidance around the Hydra head's firing pose and magma puddles.
