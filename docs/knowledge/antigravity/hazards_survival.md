# Hazards, Debuffs, and Survival (Hades)

## 1. Scope and sources

This digest covers traps, environmental hazards, Zagreus debuffs, and healing/survival mechanics for Hades (2020; all Hades II content ignored) at Heat 0 without God Mode, tailored to the current Stygian Blade agent (`AGENTS.md`, `docs/plan.md`, `README.md`, `docs/game_state_reference.md`, `mod/AgentBridge.lua`, `agent/policy/heuristic.py`, `agent/macro/driver.py`, `agent/macro/rules.py`, `agent/env/combat.py`, `agent/env/observations.py`, `scripts/run_agent.py`). All distances are in world units and all times are in seconds of game time.

**Wiki pages used** (`runtime/wiki/hades.fandom.com/pages/`):
- Biome and hazard pages: `Tartarus.wiki`, `Asphodel.wiki`, `Elysium.wiki`, `Temple_of_Styx.wiki`, `Status_effects.wiki`
- Healing, survival, and reward pages: `Health.wiki`, `Death_Defiance.wiki`, `Well_of_Charon.wiki`, `Patroclus.wiki`, `Sisyphus.wiki`, `Dionysus_Boons_Hades.wiki`, `Chamber_Reward.wiki`, `Damage_Calculation.wiki`

**Game scripts used (ground truth)**:
- Trap and hazard units: `Scripts/EnemyData.lua` (`BaseTrap` 26229-27599, `ThiefMineLayer` 1229-1350, `HadesAmmo` / `HadesTombstone` 17585-17635), `Scripts/EnemyAI.lua`, `Scripts/EnemySets.lua`, `Game/Weapons/EnemyWeapons.sjson`, `Game/Projectiles/EnemyProjectiles.sjson`
- Combat, debuffs, and healing: `Scripts/Combat.lua`, `Scripts/CombatPresentation.lua`, `Scripts/Powers.lua`, `Scripts/WeaponData.lua`, `Scripts/HeroData.lua`, `Scripts/ObstacleData.lua`, `Scripts/ConsumableData.lua`, `Scripts/Interactables.lua`, `Scripts/TraitData.lua`, `Scripts/MetaUpgradeData.lua`, `Scripts/MetaUpgrades.lua`
- Rooms, shops, and reward stores: `Scripts/RoomEvents.lua`, `Scripts/RoomManager.lua`, `Scripts/RoomPresentation.lua`, `Scripts/RunManager.lua`, `Scripts/LootData.lua`, `Scripts/StoreData.lua`, `Scripts/NPCData.lua`, `Scripts/RoomData*.lua`

## 2. Facts with numbers

### 2.1 Traps and environmental hazards by region

All `BaseTrap` units (`Scripts/EnemyData.lua:26229`) inherit `IsNeutral`, set `RequiredKill = false`, `HideHealthBar = true`, and `OutgoingDamageModifiers` (`NonPlayerMultiplier = 20.0` unless overridden). At Heat 0, `TrapDamageShrineUpgrade` (Heightened Security, `5x` trap damage in `Scripts/MetaUpgradeData.lua:686-695` and `Scripts/RunManager.lua:25`) is inactive.

| Region | Hazard (`EnemyData` / Projectile ID) | Hero Dmg | Non-Player Mult | Wind-up / Fuse / Cooldown (s) | Trigger / Range / Radius | Drawn cues (`Animation` / `Decal`) |
| --- | --- | --- | --- | --- | --- | --- |
| Tartarus | Spike plate (`SpikeTrap` / `SpikeTrapWeapon`) | 5 | 20x | Pre 0.2, CD 2.0 | Trig 100, Reset 110, `ScaleY` 0.5 | `SpikeTrapPreFire` shake, `SpikeTrapPressed` |
| Tartarus | Dart plate + cannon (`DartTrap` -> `DartTrapEmitter` / `DartTrapWeapon`) | 3 (x3 burst) | 33.33x | Plate pre 0.2, CD 2.0; Emitter 3 ticks @ 0.15 | Plate trig 100, Reset 110; Dart speed 2500, range 4000 | `DartTrapPreFire`, `DartTrapEmitterFire`, `DartTrapWeapon` |
| Tartarus, Asphodel | Explosive urn (`BlastCubeFused` / `BlastCubeExplosion`) | 10 | 50x | Fuse 1.5 (on damage) | Radius 400 (`ScaleY` 0.5) | `BlastCubeLit`, yellow flash, `BlastWarningDecal` |
| Tartarus | Falling rubble (`TartarusRubble02*` / `RubbleFall`, `RubbleFallLarge`) | 30 / 300 (6x w/ Shards) | Neutral / rubble | Instant on pillar break | Around destroyed pillar | Pillar crack stages, dust/debris |
| Tartarus, Styx (miniboss) | Blood mine (`BloodMine` / `BloodMineBlast`, from `ThiefMineLayer`) | 5 (0.1 falloff) | FriendMult 0 (1.0 s stun) | Wake 1.5, Fuse 1.0, Expire 15.0 | Trig 225, Radius 300 | `BloodMineActivated`, yellow flash, `BlastWarningDecal` |
| Asphodel | Magma floor (`LavaTile`, `LavaTileTriangle01/02` / `LavaTileWeapon`) | 0, then +0.5/hit floored | 5x | Tick 0.19 (`Immunity` 0.18), Window 0.8 | `PointInPolygon`, `MaxVictimZ = 1`, `IgnoreDodge` | Orange/red glow, sizzle + `LavaVignette` |
| Asphodel | Magma fireball + puddle (`LavaSplash` -> `LavaPuddleLarge`) | 2 (lob); 0.5 + 0.5/hit floored (puddle) | 20x (`LavaSplash`) | Pre 4.0, CD 2.0; Puddle fuse 0.2, life 8.0, tick 0.19 | Splash rad 200 (`ScaleY` 0.75); Puddle rad 150 (`ScaleY` 0.6) | `BlastWarningDecal` reticle, `LavaPuddleLarge` |
| Asphodel, Elysium (pads) | Smoke vent (`GasTrapPassive` / `SmokeTrapWeapon`) | 0 | n/a | Wake 5-15, Pre 3.0, CD 15-20 | Radius 550 (`ScaleY` 0.58), `Immunity` 0.48 | `GasTrapActivated`, `SmokeTrapIn`, screen blur |
| Elysium | Phoenix egg (`BlastCubeFusedRegenerating` / `BlastCubeExplosionElysium`) | 15 | 33.33x | Fuse 2.0 (on hit), Dormant 6.0, revives | Radius 450 (`ScaleY` 0.5) | `BlastCubeFusedRegeneratingLit`, `BlastWarningDecal` |
| Elysium | Ballista (`ArcherTrap` / `ArcherTrapWeapon`) | 20 | 30x | Pre 2.0, Fire 0.3, Post 0.5, CD 3.0 | Passive line bolt, Speed 500, Range 9999 | `ArcherTrapPreAttack` shake + flash, `ElysiumBallistaLoop` |
| Elysium | Hoplite wall statue (`PhalanxTrap` / `PhalanxTrapWeapon`) | 12 | 5x | Pre 0.5 (0.6 passive), Fire 1.5, CD 2.0 | Offset 120, trig 100 (`ScaleY` 0.7), spear range 150, speed 2500 | `PhalanxTrapPreAttack` flash, `PhalanxTrapSpear` |
| Styx | Guillotine axe (`AxeTrap` / `AxeTrapWeapon`; `AxeTrapTrigger` chain) | 30 | 20x | Axe pre 0.3, post 1.0, CD 0.5; Plate pre 0.2, CD 2.0 | Plate trig 100, Reset 110; Axe hitbox ~242x121 | `AxeTrapActivated` shadow/shake, `DartTrapPreFire` |
| Styx | Snake saw (`SawTrap` / `SawTrapWeapon`) | 20 | 30x | Pre 0.5, Fire 0.3, Post 0.5, CD 2.5 | Speed 700, Range 9999, pierces units | `SawTrapPreAttack` shake + flash, `SawTrapProjectile` |
| Styx | Poison vent (`PoisonTrap` / `PoisonTrapWeapon`) | 0 direct (+`StyxPoison`) | n/a | Wake 5-15, Pre 1.5, CD 15.0 | Radius 425 (`ScaleY` 0.58), `Immunity` 0.80 | `GasTrapPoisonActivated`, `PoisonTrapIn` cloud |
| Styx | Satyr dart & rat pools (`SatyrRangedWeapon`, `RatPoisonShake` -> `PoisonPuddleSmall`, `RatDeathPuddle` -> `PoisonPuddle`) | 1 (dart); 0 (puddle) + `StyxPoison` | 20x / enemy | Puddle life 15.0, tick 0.19 | Dart speed 2000, range 1000; Puddle rad 175 (`Small` 75, `ScaleY` 0.6) | `SatyrDart`, `PoisonPoolIn` / `PoisonPoolSmall` |
| Tartarus (miniboss), Styx | Pulse mine (`ImpulseMine` / `ImpulseMineBlast` + `ImpulseMineDrag`) | 15 | 20x | Wake 1.5, Fuse 1.0, Expire 10.0 | Trig 50, Blast rad 300; Drag rad 410 (`ScaleY` 0.6) | `ImpulseMineActivated`, yellow flash, `BlastWarningDecal`, `HermesSlowFront` |

#### Regional trap placement and Surface (Hades) hazards

- **Randomised vs fixed traps**: `RandomizeTrapTypes` (`Scripts/RoomEvents.lua:302`, `Scripts/RoomData.lua:82`) activates a random fraction (`0.0`-`1.0`, or `1.0` in `RandomizeTrapTypesAll`) of `TrapPadDisabled` and `TrapFissureDisabled` markers using `EnemySets.TrapsBiome1` (`SpikeTrap`, `Scripts/EnemySets.lua:617`) in Tartarus and `EnemySets.TrapsBiome2` (`GasTrapPassive`, `Scripts/EnemySets.lua:622`) in Asphodel and Elysium. `DartTrap`, `BlastCube*`, `ArcherTrap`, `PhalanxTrap`, `AxeTrap`, `SawTrap`, and `PoisonTrap` are placed directly on room maps.
- **Unused trap units in `EnemyData.lua`**: `SpikeCube` (`EnemyData.lua:26435`, `SpikeWallWeapon`, 6 dmg) and `BannerSupport` (`EnemyData.lua:26546`) exist in `EnemyData.lua` with no Heat 0 biome pool references.
- **Asphodel magma bursts and ramp**: `BaseAsphodel.HazardData` (`Scripts/RoomDataAsphodel.lua:80-88`) spawns `LavaSplash` every `10` s (`4`-`5` projectiles, `0.1` s stagger). On `LavaTileWeapon`, hits within `ConsecutiveHitWindow = 0.8` s ramp `floor(0 + 0.5 * n)` every `0.19` s (`0, 0, 1, 1, 2, 2, 3...`), reaching 12 total dmg after 8 ticks (~1.33 s) and 56 after 16 ticks (~2.85 s) (inferred from `EnemyProjectiles.sjson` `LavaTileWeapon`). `LavaPuddleLarge` starts at `Damage = 0.5`, so tick 1 already deals `1` dmg.
- **Surface (Hades fight) cast (`HadesCast` -> `HadesAmmo`)**: `HadesCast` (`EnemyProjectiles.sjson`) fires a homing bloodstone (`Speed = 1250`, `DamageLow = 25`, `0.2` s `ZagreusOnHitStun`). Lodging applies Hades's `2x` outgoing damage modifier (Boiling Blood), while missing spawns `HadesAmmo` (`EnemyData.lua:17585`, 250 HP, `PreAttackDuration = 5.0`, `DisplayAttackTimer = true`). If not destroyed within 5 s, `HadesAmmo` fires `HadesAmmoWeapon` (`DamageLow = 20`, `DamageRadius = 1600`, `ScaleY = 0.5`, `BlastSpeed = 875`, `HollowBlastRadiusBand = 40`).
- **Surface (Hades fight) green urns (`HadesTombstone`)**: `HadesTombstone` (`EnemyData.lua:17620`, `HideHealthBar = true`, 1 HP) spawns `HadesGraspingHands` when broken (`EnemyProjectiles.sjson`: `DamageLow = 30`, `DamageRadius = 380`, `ScaleY = 0.55`, `Fuse = 0.3`, applies `1.0` s `GraspingHands` full root + disarm with `DionysusStunnedFx`).

### 2.2 Debuffs on Zagreus and how they are drawn

| Debuff (`EffectData` / `SJSON`) | Source | Gameplay effect | Duration / Stacking | Drawn cue on screen |
| --- | --- | --- | --- | --- |
| `StyxPoison` | `PoisonTrapWeapon`, `PoisonPuddleSmall`, `SatyrRangedWeapon` | 1 dmg every `0.13` s (`~7.69` DPS/stack) after `InitialDelay` (`0.85` s vent/puddle, `0.5` s Satyr dart); `NoRallyStore = true`, `IgnoreInvulnerabilityFrameTrigger = true` (`WeaponData.lua:16975-16991`) | `8` s (`ExtendDurationOnReapply = false`), `Stacks = true`, `MaxStacks = 10` | `ScreenAnchors.PoisonVignette` (`PoisonVignetteLoop`), `Poison` colour grade, `CureFountainLighting` on `PoisonCureFountainStyx`, `PoisonStatusFx` on Zagreus (`CombatPresentation.lua:2928-2970`) |
| `LavaSlow` + burn | `LavaTileWeapon`, `LavaPuddleLarge` | `Modifier = 0.5` move speed on tiles (`1` on `LavaPuddleLarge`); consecutive ticks `floor(base + 0.5*n)` every `0.19` s, `IgnoreDodge = true` | `0.5` s slow (`LavaSlowClear` runs `EndLavaPresentation` on exit) | `ScreenAnchors.LavaVignette` (`LavaVignetteSpawner`), `Team02` colour grade (`CombatPresentation.lua:2972-2992`), `Immolation` sparks |
| Smoke blur (`SmokeTrapWeapon`) | `GasTrapPassive`, `EliteSmoke` | 0 dmg; visual obscuration only | `clearDelay = 0.5` s refreshed in cloud, `0.3` s fade | `Blurry` fullscreen bloom + `SmokeTrap` colour grade (`CombatPresentation.lua:2904-2926`) |
| `ZagreusMineSpeedPenalty` | `ImpulseMineDrag` (`EnemyWeapons.sjson:4348`) | `Modifier = 0.30` speed, `BlinkRangeMultiplier = 0.8` inside `410` radius (`ScaleY` 0.6) | `0.31` s refreshed continuously while in aura | `HermesSlowFront` / `HermesSlowBack` aura on Zagreus |
| Hit-stun (`ZagreusOnHitStun`, `OnHitStunPlayer`, `OnHitStun`, `GraspingHands`) | `SpikeTrap`, `AxeTrap`, `PhalanxTrap`, `ArcherTrap`, `SawTrap`, `BloodMine`, `BlastCube*`, `SatyrRangedWeapon`, `HadesGraspingHands` | `DisableMove = true`, `DisableRotate = true` (`BlastCube*` `OnHitStun` and `GraspingHands` also set `DisableAttack = true`) | `0.2`-`0.35` s (`0.7` s on `BlastCube*`; `1.0` s on `GraspingHands`) | `ZagreusOnHit` / `ZagreusStun` animation (`DionysusStunnedFx` on hands) |
| Petrified (`FreezeStun`) | `FreezeShotWeapon` (Gorgon / Megagorgon, 2 dmg) | `DisableMove`, `DisableRotate`, `DisableAttack`, `DisableDodge` | `6.0` s nominal; each input cuts `1.3` s (`HeroData.lua:41`), `0.25` s block after | `StatusIconPetrified` front FX, stone visual |
| Post-hit i-frames + `RallyHealth` | `CheckInvulnerabilityFrameTrigger` (`Combat.lua:1257`) | Cumulative dmg `>= max(0.25 * MaxHealth, 10)` in `0.6` s grants `1.3` s invulnerability (`HeroData.lua:29-32`). `RallyHealth.Store` banks `100%` of dmg taken (`0.5x` on repeat hit), decaying over `1.3` s after `0.04` s hold (`HeroData.lua:17-25`) | `1.3` s i-frames; `1.3` s rally decay | White flash (`InvulnerabilityFramePresentationStart`) and white rally segment on HUD HP bar |

Encounter completion (`Scripts/RoomEvents.lua:895-897`) expires hazard projectiles (`PoisonPuddle`, `PoisonPuddleSmall`, `RatPoisonShake`, `RatDeathPuddle`, `LavaPuddleLarge`, `LavaSplash`, `PoisonTrapWeapon`, `ArcherTrapWeapon`), kills `LavaSplash` units, and clears `StyxPoison` and `DamageOverTime`. `DisableRoomTraps` (`Scripts/RoomManager.lua:5956-5962`) disables `ToggleTrap` units and expires `SmokeTrapWeapon` (note: `SawTrapWeapon` and already-lit `BlastCube*` are not expired by `RoomEvents.lua:895`).

### 2.3 Healing, Death Defiance, and survival sources

At Heat 0 (`HealingReductionShrineUpgrade = 0`), `CalculateHealingMultiplier()` (`Scripts/MetaUpgrades.lua:69-71`) equals `1.0 * Demeter TraitHealingBonus`. `CheckLastStand` (`Scripts/Combat.lua:1444-1504`) heals via `LastStandHealFraction` or flat `HealAmount` directly, bypassing `CalculateHealingMultiplier()`, and `Combat.lua:438-466` separates `TrapDamageTakenMultiplier` (`DamageType == "Neutral"`, Athena's Sure Footing) from `NonTrapDamageTakenMultiplier` (foes, e.g. Bronze Skin, Weak, Positive Outlook).

#### Base HP, Mirror of Night, and Keepsakes

| Category | Source (script ID) | Value / Effect | Cost / Availability / Script ref |
| --- | --- | --- | --- |
| Base HP | `HeroData.DefaultHero.MaxHealth` | `50` HP | `Scripts/HeroData.lua:6` |
| Mirror | `HealthMetaUpgrade` (Thick Skin) | `+5` Max HP / rank (`10` ranks = `+50` Max HP) | `40`-`85` Darkness/rank (`Scripts/MetaUpgradeData.lua:11-29`) |
| Mirror | `DoorHealMetaUpgrade` (Chthonic Vitality) | `+1/2/3` HP on leaving room (`CheckDoorHealTrait`) | `10, 20, 40` Darkness; blocked entering `D_Boss01` (`RoomDataSurface.lua:17`, `RoomManager.lua:1843`) |
| Mirror (alt) | `DarknessHealMetaUpgrade` (Dark Regeneration) | Heal `30%` / `60%` of Darkness picked up | `30, 60` Darkness (`MetaUpgradeData.lua:71-81`, `RoomManager.lua:3376`) |
| Mirror | `ExtraChanceMetaUpgrade` (Death Defiance) | Up to `3` charges; `50%` Max HP heal + `1.0` s invuln + clears/`0.75` s blocks `StyxPoison` | `30, 500, 1000` Darkness (`MetaUpgradeData.lua:399-414`, `Combat.lua:1444-1494`) |
| Mirror (alt) | `ExtraChanceReplenishMetaUpgrade` (Stubborn Defiance) | `1` charge/chamber; `30%` Max HP heal | `600` Darkness (`MetaUpgradeData.lua:429-450`) |
| Keepsakes | `MaxHealthKeepsakeTrait` (Old Spiked Collar, Cerberus) | `+25` / `+38` (`37.5`) / `+50` Max HP | `Scripts/TraitData.lua:19056-19090` (currently equipped) |
| Keepsakes | `ReincarnationTrait` (Lucky Tooth, Skelly) | `+1` DD slot restoring `50` / `75` / `100` flat HP | `TraitData.lua:17364-17403`; removed if swapped between biomes |
| Keepsakes | `ShieldAfterHitTrait` (Broken Spearpoint, Patroclus) | `1.0` / `1.25` / `1.5` s invulnerability after hit (on cooldown) | `TraitData.lua:18092-18131`, `Combat.lua:2704-2718`; strong vs Styx poison/beams |
| Keepsakes | `LifeOnUrnTrait` (Harpy Feather Duster, Dusa) | `3%` / `4.5%` / `6%` chance `Breakable` urns drop `HealDropMinor` (`+10` HP) | `TraitData.lua:17269-17287` (`BaseValue = 0.03`, `DropCap = 1`) |

#### Fountains, Food, Wells, and Patroclus

| Category | Source (script ID) | Value / Effect | Cost / Availability / Script ref |
| --- | --- | --- | --- |
| Fountains | `HealthFountain`, `HealthFountainAsphodel`, `HealthFountainElysium`, `HealthFountainStyx` | `20%` Max HP (`HealthFountain`, `Asphodel`, `Styx`); `40%` (`Elysium`); `+10%` each via Contractor `HealthFountainHeal1/2` | `ObstacleData.lua:679-765`, `RunManager.lua:2536-2543`; post-boss stairways spawn generic `HealthFountain` (`RoomDataTartarus.lua:636`, `Asphodel:541`, `Elysium:766`) |
| Styx Cure | `PoisonCureFountainStyx` (Mandragora Curing Pool) | Clears `StyxPoison` + `0.75` s immunity; `3.0` s cooldown | `ObstacleData.lua:802-810`, `Interactables.lua:912-921`; 1-3 per Styx chamber |
| Food / Hearts | `RoomRewardHealDrop` (Gyros), `HealDropRange`, `HealDropMinor`, `RoomRewardMaxHealthDrop` | `RoomRewardHealDrop`: `40%` Max HP (`50` Obol); `HealDropRange`: `21`-`39%` (`1` Obol/`%`); `HealDropMinor`: `+10` HP (`30` Obol); Centaur Heart: `+25` Max & current HP (`125` Obol; `+50` in elite Styx) | `ConsumableData.lua:33-75, 145-154, 602-668`; Sisyphus drops `RoomRewardHealDrop` (`Interactables.lua:615`) |
| Well of Charon (`RoomShop`) | `LastStandDrop` (Kiss of Styx); `TemporaryDoorHealTrait` (HydraLite); `TemporaryWeaponLifeOnKillTrait` (Eye of Lamia); `TemporaryLastStandHealTrait` | Refill `1` DD (`200` Obol); `10%` HP/room for `3` rooms (`45` Obol); `15%` kill drop `HealDropMinor` for `3` enc, cap `2` (`25` Obol); `+10%` Stubborn heal for `15` enc (`55` Obol) | `StoreData.lua:3-54`, `TraitData.lua:19777-19920`; `EmptyMaxHealthDrop` (`+25` Max HP, no heal, `100` Obol) |
| Patroclus (`C_Story01`) | `LastStand` (Kiss Premium) / `UpgradedTemporaryLastStandHealTrait` / `TemporaryDoorHealTrait_Patroclus` | Refill all empty DD slots / `+50%` Stubborn heal (`15` enc) / `30%` HP/room for `5` rooms (or `+60%` Attack `10` enc) | `NPCData.lua:915-945`, `TraitData.lua:19850-19919` |

#### Survival Boons and Daedalus Hammer

| Source (God / Type) | Script ID (In-game Name) | Value / Effect (Common -> Heroic / Pom notes) | Script ref |
| --- | --- | --- | --- |
| Athena | `TrapDamageTrait` (Sure Footing) | `-60%` / `-75%` / `-90%` / `-95.1%` (`0.4 * 1.585`) `Neutral` trap damage (`DamageType == "Neutral"` only) | `TraitData.lua:3215-3260` |
| Athena | `LastStandHealTrait` (Last Stand) | Refills `1` Death Defiance slot + `+10%` / `+12%` / `+14%` / `+16%` heal on future DD triggers | `TraitData.lua:3261-3310` |
| Dionysus | `DoorHealTrait` (After Party) | Floors HP to `30%` / `40.2%` / `50.1%` / `60%` of Max HP after combat | `TraitData.lua:11821-11869` |
| Dionysus | `FountainDamageBonusTrait` (Strong Drink) | Fountains restore `100%` HP + `+3%` / `+4%` / `+5%` / `+6%` all damage per fountain drunk | `TraitData.lua:11789-11820` |
| Dionysus | `DionysusMaxHealthTrait` (Premium Vintage) | Grants `1` Nectar and `+20` / `+25` / `+30` / `+35` Max HP on Nectar pickups (`Health` boon, non-healing instant bonus) | `TraitData.lua:11872-11920` |
| Aphrodite | `LowHealthDefenseTrait` (Positive Outlook) | `10%` / `15%` / `20%` / `25%` damage reduction while `HP <= 40%` Max HP | `TraitData.lua:13332-13386` |
| Demeter | `HealingPotencyTrait` (Nourished Soul) | `+30%` / `+32.5%` / `+34.5%` / `+36.75%` healing potency (`TraitHealingBonus`) + instant `RoomRewardHealDrop` | `TraitData.lua:14628-14675` |
| Hermes | `RushRallyTrait` (Quick Recovery) | Dashing recovers `30%` / `40%` / `50%` / `60%` of banked `RallyHealth` | `TraitData.lua:15900-15948` |
| Athena + Demeter (Duo) | `NoLastStandRegenerationTrait` (Stubborn Roots) | Regenerates `+1` HP every `0.8` s while at `0` Death Defiance charges | `TraitData.lua:22005-22040` |
| Stygian Blade Hammer | `SwordCursedLifeStealTrait` (Cursed Slash) | Restores `+2` HP per Sword attack hit, at the cost of `-60%` Max HP | `TraitData.lua:36053-36081` |

### 2.4 When healing food (`RoomRewardHealDrop`) can be a lit-door reward

`RoomRewardHealDrop` is absent from both `RewardStoreData.RunProgress` and `RewardStoreData.MetaProgress` (`Scripts/LootData.lua:20594-20972`). `DoUnlockRoomExits` (`Scripts/RoomManager.lua:4859, 4907`) chooses a store via `ChooseNextRewardStore` (`RoomManager.lua:4829-4850`) and loops over exit doors calling `ChooseRoomReward(CurrentRun, room, rewardStoreName, rewardsChosen, ...)` (`Scripts/RunManager.lua:1544-1626`):
1. `IsRoomRewardEligible` (`RunManager.lua:1519-1526`) rejects any store item where `not reward.AllowDuplicates` and `reward.Name` already appears in `previouslyChosenRewards` (earlier doors in the same room).
2. If no entry in `run.RewardStores[rewardStoreName]` is eligible, `ChooseRoomReward` refills the store with a copy of `RewardStoreData[rewardStoreName]` up to two times (`NumStoreRefills < 2`), and on the third empty pass (`args.NumStoreRefills >= 2`, `RunManager.lua:1607-1611`) returns `"RoomRewardHealDrop"` as a final fallback.
3. `RunProgress` has three `Boon` entries with `AllowDuplicates = true` and no requirements, so `RunProgress` never exhausts unless a room bans `Boon`.
4. `MetaProgress` has zero `AllowDuplicates = true` entries. On **Run 1** (`CompletedRuns == 0`), `GemDrop`, `GiftDrop`, and all Contractor `*RunProgress` upgrades fail `GameStateRequirements`, leaving only two distinct reward names (`RoomRewardMetaPointDrop` and `LockKeyDrop`). In a **3-exit** `MetaProgress` room on Run 1, Doors 1 and 2 consume those two names and Door 3 exhausts both refills and falls back to `RoomRewardHealDrop`. Once `CompletedRuns >= 2` (or `>= 1` with elite `GemDrop` unlocked at `BiomeDepth >= 3`, `Exits >= 2`), `MetaProgress` has 3+ distinct reward types, so `RoomRewardHealDrop` door rewards do not occur naturally on our 20+ attempt save.

### 2.5 Wiki vs script disagreements

1. **Where 3-exit rooms exist (`Health.wiki:37`)**: Wiki claims food door rewards occur only in Asphodel or a Chaos Gate because "they are the only levels of the underworld that have 3 exit rooms". In the scripts, `RoomSecret01`-`03` (`Scripts/RoomDataSecrets.lua:224, 251, 278`) all have `NumExits = 1`, whereas `RoomChallenge01` (`Scripts/RoomData.lua:299`, Erebus, forced `RunProgress`) and Elysium `C_Combat03` (`Scripts/RoomDataElysium.lua:113`) also have `NumExits = 3` alongside Asphodel `B_Combat04` and `B_Combat21` (`Scripts/RoomDataAsphodel.lua:172, 303`).
2. **Who can detonate `BlastCubeFused` (`Tartarus.wiki:41`, `Asphodel.wiki:26`)**: Wiki says barrels can only be set off by Zagreus; `EnemyData.lua:26596` sets `OnDamagedFunctionName = "ActivateFuse"` (no hero-only guard), and `BlastCubeFusedRegenerating` (`EnemyData.lua:26665`) sets `OnHitFunctionName = "ActivateFuse"`.
3. **Magma tick ramp and dash reset (`Asphodel.wiki:28`)**: Wiki says magma starts at `1` dmg/tick and dashing resets it; `EnemyProjectiles.sjson` `LavaTileWeapon` starts at `Damage = 0`, `+0.5/hit`, `RoundDamageDown = true` (first 0.38 s is `0` dmg), `ConsecutiveHitWindow = 0.8` s, and `IgnoreDodge = true` (dashing inside magma does not block or reset ticks).
4. **Styx sack fountain heal (`Temple_of_Styx.wiki:48`)**: Wiki says the Styx storage room fountain heals more than any other fountain; `ObstacleData.lua:748-765` gives `HealthFountainStyx.HealFraction = 0.20` (equal to Tartarus/Asphodel, below Elysium's `0.40`).
5. **Well of Charon values (`Well_of_Charon.wiki`)**: Wiki lists Life Essence as 22-38% HP (`ConsumableData.lua:45-46` is 21-39%), Tinge of Erebus as 12-26 Darkness (`ConsumableData.lua:87-88` is 20-30), Gaea's Treasure as 11-14 Gems at 350% (`ConsumableData.lua:104-105` is 10-15 at 2.5x), and Stygian Shard as "6 Encounters next Boon" (`TraitData.lua:19634` is `RemainingUses = 6`).
6. **Curing pool cooldown (`Temple_of_Styx.wiki:41`)**: Wiki says "about 3 seconds"; `ObstacleData.lua:807` sets `CooldownDuration = 3.0`, plus `0.75` s `BlockEffect` (`Interactables.lua:916`).

## 3. For the agent

### a. Perception

Audit of `mod/AgentBridge.lua` (`Sections.units` 164-221, `Sections.hero` 114-148, `Sections.pickups` 254-274) and `docs/game_state_reference.md` under `AGENTS.md` rule 5 (visible information only):

- **Hazards misfiled as `obs.breakables` (`AgentBridge.lua:174-180`)**:
  - `Sections.units` exports `ToggleTrap` units into `obs.traps`, and `e.HideHealthBar or name:sub(1, 9) == "Breakable"` into `obs.breakables` as bare `{ id, x, y }`.
  - Consequently, `BlastCubeFused`, `BlastCubeFusedRegenerating`, `BloodMine`, `ImpulseMine`, `LavaSplash`, `LavaTile*`, `HadesTombstone`, and `PassiveRoomWeapon` are all lumped into `obs.breakables` with no `name`, `fusing`, or `radius`.
  - Furthermore, `ActivateFuse` calls `Kill(enemy, { SkipDestroy = enemy.PostFuseRevive })` (`Combat.lua:3689`), which deletes `ActiveEnemies[id] = nil` (`Combat.lua:3310`) before setting `enemy.IsDead = false` 6.0 s later, so revived phoenix eggs may drop out of `ActiveEnemies` (verify live).
- **`DartTrapEmitter` exported as an enemy**:
  - As established in live logs by the lead, `DartTrapEmitter` (`EnemyData.lua:27151`) has neither `ToggleTrap` nor `HideHealthBar`, so `AgentBridge.lua:181-210` puts it in `obs.enemies`, causing `heuristic.py` to chase immovable wall cannons.
  - Fix: filter `e.Type == "Trap"` (or `e.Name == "DartTrapEmitter"`) out of `obs.enemies` into `obs.traps`.
- **Visible script fields the bridge should export (and what stays hidden)**:
  - **Named breakables and typed hazards**: Include `name = tostring(e.Name)` on all breakables/hazards. Keep `disabled = (e.AIDisabled or e.DisableAIWhenReady) == true` and `firedAgo = AB.FiredAgo(id)` on `ToggleTrap` units. Never export `PreAttackDuration`, `PostAttackCooldown`, `FuseDuration`, or `ExpirationDuration` (hidden AI timers).
  - **Fuse state and radius**: For `BlastCube*` and `*Mine`, export `radius = GetProjectileProperty({ Id = id, WeaponName = e.FuseWarningWeapon, Property = "DamageRadius" })` (matches the drawn decal scale, `CombatPresentation.lua:3643`). Set `fusing = true` ONLY while `BlastWarningDecal` / `FuseAnimation` is drawn (remember `Combat.lua:3681` sets `FuseActivated = true` `0.05` s before the decal appears and leaves it `true` during the `6.0` s dormant phase of `BlastCubeFusedRegenerating`!).
  - **Zagreus debuffs and rally**: `obs.hero.onLava` (`hero.OnLava == true`, `AgentBridge.lua:131`) is already exported. Add `obs.hero.poisoned = (ScreenAnchors and ScreenAnchors.PoisonVignette ~= nil)` (`CombatPresentation.lua:2935-2965`) and `obs.hero.rallyFrac = frac2(hero.RallyHealth and hero.RallyHealth.Store, hero.MaxHealth)` when `obs.hud` is true.
  - **Named consumables and `obs.interactables`**: Add `name` (visible item sprite: `RoomRewardHealDrop`, `HealDropMinor`, `RoomRewardMaxHealthDrop`, `Money`) to `ConsumableItems` in `Sections.pickups`. Add `Sections.interactables` scanning `MapState.ActiveObstacles` for `HealthFountain*`, `PoisonCureFountainStyx`, `WellShop`, and `SellTraitShop`, exporting `{ id, name, x, y, useable = IsUseable({ Id = id }), ready = o.ReadyToUse == true }` (`UseableOff`/`UseableOn` matches the `PoisonCureFountainEmpty` / `PoisonCureFountainFull` swap, `Interactables.lua:918-927`).

### b. Decisions

#### Combat heuristic (`agent/policy/heuristic.py`)

`HeuristicPolicy._choose` currently ignores `traps`, `breakables`, `onLava`, and `firedAgo`, tapping one button every `0.1` s step (`IDLE` inserted on repeated buttons). Apply these ranked overrides before `nearest_units(hero, enemies)`:
1. **Lava escape (Priority 1)**: If `hero.get("onLava")`, immediately return `(dir_to_dry_ground, DASH, aim)`. Never finish a sword combo on magma; dashing off within `0.38` s keeps `LavaTileWeapon` at `0` dmg and lets the `0.8` s `ConsecutiveHitWindow` expire.
2. **Styx poison cleanse (Priority 2)**: If `hero.get("poisoned")` and a `PoisonCureFountainStyx` in `obs.interactables` has `useable == True` within `500` units (or anywhere in the room if `hp / maxHp < 0.60`), override kiting to dash/walk toward it and tap `interact` (range ~`150`). At 5 stacks, 1 s of poison costs ~`38.5` HP.
3. **Armed bomb / mine evasion (Priority 3)**: If any `BlastCubeFused` (`460` u), `BlastCubeFusedRegenerating` (`510` u), `BloodMine` (`360` u), or `ImpulseMine` (`460` u due to `410`-radius drag aura) has `fusing == True` (or `ImpulseMine` is active within `460` u), forbid `ATTACK` toward it and return `(away_from_hazard, DASH if dist < 0.75 * threshold else MOVE, aim)`.
4. **Trap plate and lane standoff (Priority 4)**: Exclude `DartTrapEmitter` from `enemies`. If an active (`not disabled`) `SpikeTrap` / `DartTrap` / `AxeTrapTrigger` is within `130` u or `AxeTrap` is within `170` u, step/dash clear before attacking (`AxeTrap` deals `30` dmg). If an active `ArcherTrap` or `SawTrap` has `firedAgo < 0.6` s (inferred; 500-700 u/s), sidestep perpendicular to its facing.
5. **Low-HP defensive kiting (Priority 5)**: When `hp / maxHp < 0.35` (or `lastStands == 0` and `hp / maxHp < 0.50`), widen `preferred_min` from `90` to `150` and `preferred_max` from `180` to `260`, preferring `CAST` (`160`-`550` u) when `castAmmo > 0`.

#### Macro walker (`agent/macro/driver.py`) and door rules (`agent/macro/rules.py`)

1. **Fix `Macro.walk_to` blind stall-swing (`agent/macro/driver.py:53-65`)**:
   - Currently, any progress `last_d - dist < 5` units over `0.4` s aims at `(x, y)` and calls `self.c.tap("attack", hold_s=0.06)` before alternating a 90-degree sidestep.
   - Change `walk_to` to inspect `obs.get("hazards")` and typed `obs.get("breakables")`: swing ONLY if a plain `Breakable*` urn is within `140` u along the walk direction and NO `BlastCube*` or `*Mine` lies within `220` u; otherwise skip the swing and go straight to the 90-degree sidestep / `detour_points`.
2. **Post-combat survival routing (`scripts/run_agent.py` + `Macro`)**:
   - **Fountains (`HealthFountain*`)**: Always walk to and interact when `useable == True` and (`hp < maxHp` or in a Reprieve / stairway room where `BlockExitUntilUsed = true`).
   - **Well of Charon (`WellShop`)**: Open when `ready == True` and (`money >= 200` with missing DD, or `money >= 45` with `hp / maxHp < 0.65`); buy `LastStandDrop` (`200` Obol) > `HealDropRange` (`21`-`39` Obol) > `TemporaryDoorHealTrait` (`45` Obol) > `TemporaryWeaponLifeOnKillTrait` (`25` Obol). Skip `TemporaryLastStandHealTrait` and `DamageSelfDrop`.
   - **Charon `WorldShop` & `Patroclus`**: Buy `RoomRewardHealDrop` (`50` Obol, `40%` HP) when `hp / maxHp < 0.70` and `money >= 50`. At Patroclus (`C_Story01`), pick `Kiss of Styx Premium` if any DD pip is empty, else `HydraLite Gold` (`30%` x 5 rooms) if `hp / maxHp < 0.75` or entering Styx, else `Cyclops Jerky Select`.
3. **HP-aware `choose_door` (`agent/macro/rules.py:36-73`)**:
   - Add `"RoomRewardHealDrop"` to `DOOR_PRIORITY` (`11` at low HP, `4` at full HP).
   - When `hp / maxHp < 0.45` or (`lastStands == 0` and `hp / maxHp < 0.65`): set `Story` (`11`, zero-combat Sisyphus/Eurydice/Patroclus), `RoomRewardMaxHealthDrop` (`10`, `+25` current & max HP), and `Shop` (`9` if `money >= 50`) ahead of `StackUpgrade` (`7`) and `Devotion` (`2`).
   - When `hp / maxHp >= 0.80` and DD full: retain `Boon` (`10`) > `WeaponUpgrade` (`9`) > `StackUpgrade` (`8`) > `RoomRewardMaxHealthDrop` (`7`).

### c. Learning

1. **Damage-by-source metric (`info.damageBySource`)**:
   - `CurrentRun.DamageRecord` (`Combat.lua:1209-1211`) records cumulative run damage per `AttackerName`. For per-chamber attribution in hidden `info` (`AGENTS.md` rule 5), add a read-only `OnHit` / `DamageHero` observer (or diff `CurrentRun.DamageRecord` + `StyxPoison` ticks) and bin into: `enemy`, `spike`, `axe`, `dart`, `saw`, `ballista`, `spear`, `blast` (`BlastCube*`, `*Mine`, `RubbleFall*`), `lava` (`LavaTile*`, `LavaSplash`, `LavaPuddleLarge`), `poison` (`EffectName == "StyxPoison"`), and `hadesHazard` (`HadesAmmoWeapon`, `HadesGraspingHands`).
   - Track per-episode sums in `EpisodeMetrics` (`scripts/run_agent.py:37`) and aggregate in `RunRecorder.write_summary` (`agent/runs.py:127`) so evaluation reports separate combat damage from trap/lava/poison damage.
2. **Reward shaping (`agent/env/combat.py:138-163`)**:
   - Retain `hero_damage_weight = 2.0 * dmg / maxHp` and add a small residency penalty using hidden `info` / `onLava` / `poisoned` (computed inside `_combat_reward` only): `-0.02` per step on `onLava`, `-0.01` per step `poisoned` while a `useable` `PoisonCureFountainStyx` exists, and `-0.5` if a `LastStand` pip is spent on a `Neutral` trap/lava hit.
   - Do not reward drinking at a cure pool (would encourage entering poison to farm cures), and do not penalise trap kills on enemies (20x-50x multiplier is free damage).
3. **Observation vector needs (`agent/env/observations.py`)**:
   - Expand `HERO_FIELDS` (`4 -> 7` floats) with `onLava`, `poisoned`, and `rallyFrac`.
   - Replace nameless `BREAKABLE_FIELDS` / 4-slot `TRAP_FIELDS` with `MAX_TRAPS = 8` typed trap/hazard slots: `(dx, dy, disabled, fusing, radius / POSITION_SCALE, isExplosive, isLane, present)` plus `firedAgo` in `encode_attacks`, and remove `DartTrapEmitter` from `obs.enemies`.

## 4. Top 10 recommendations (ranked by effect on beating Hades at Heat 0)

1. **Reclassify hazards & remove `DartTrapEmitter` from enemies (`mod/AgentBridge.lua`, Effort: S)**
   - Split `BlastCube*`, `*Mine`, `Lava*`, and `HadesTombstone` out of `obs.breakables` into typed hazards with drawn-only `fusing` and `DamageRadius`, and filter `DartTrapEmitter` out of `obs.enemies`.
   - Stops `heuristic.py` and PPO from chasing immovable wall cannons and hitting armed explosives.
2. **Guard `Macro.walk_to` stall-swings (`agent/macro/driver.py`, Effort: S)**
   - Only swing at confirmed `Breakable*` urns when no explosive hazard lies within `220` u; otherwise go straight to the 90-degree sidestep.
   - Eliminates self-inflicted barrel, phoenix egg, and mine hits during room traversal.
3. **Export `obs.interactables` and `obs.hero.poisoned` (`mod/AgentBridge.lua`, Effort: S)**
   - Expose `HealthFountain*`, `PoisonCureFountainStyx`, and `WellShop` with `useable` / `ready`, plus `ScreenAnchors.PoisonVignette ~= nil` and `RallyHealth`.
   - Unlocks Styx poison cleansing and post-combat healing strictly within `AGENTS.md` rule 5.
4. **Add hazard overrides to `agent/policy/heuristic.py` (Effort: M)**
   - Implement `onLava` dash-escape, `PoisonCureFountainStyx` cleanse, armed-bomb evasion, plate/axe standoffs, and low-HP kiting.
   - Immediately cuts Asphodel/Styx trap deaths and produces cleaner BC teacher trajectories.
5. **Log `info.damageBySource` per episode (`mod/AgentBridge.lua`, `scripts/run_agent.py`, `agent/runs.py`, Effort: S)**
   - Separate enemy, trap, blast, lava, and poison damage in `episodes.jsonl` and `summary.json`.
   - Makes survival bottlenecks measurable across runs.
6. **Add `Macro` handlers for Fountains, Wells, Charon food, and Patroclus (`agent/macro/driver.py`, `scripts/run_agent.py`, Effort: M)**
   - Drink fountains, buy `LastStandDrop` / `HealDropRange` / `TemporaryDoorHealTrait` / `RoomRewardHealDrop`, and pick Patroclus `Kiss of Styx Premium` / `HydraLite Gold`.
   - Adds roughly +100-300 effective HP and refilled Death Defiance charges per run.
7. **Make `choose_door` HP- and DD-sensitive (`agent/macro/rules.py`, Effort: S)**
   - Add `RoomRewardHealDrop` and boost `Story`, `Shop`, and `RoomRewardMaxHealthDrop` when `hp / maxHp < 0.45` or `lastStands == 0`.
   - Routes low-HP runs into safe recovery rooms before boss fights.
8. **Update `observations.py` and re-collect BC trajectories (Effort: M)**
   - Add `onLava`, `poisoned`, `rallyFrac`, and typed hazard features (`fusing`, `radius`) to the observation vector, then refresh BC datasets.
   - Lets learned BC and PPO policies perceive hazards directly.
9. **Prioritise survival Mirror ranks & keepsakes (`agent/macro/mirror.py`, `agent/macro/house.py`, Effort: M)**
   - Invest Darkness in `Death Defiance` ranks 2-3 and `Thick Skin`, and equip `Lucky Tooth` or `Broken Spearpoint` for Styx and Hades.
   - Raises effective run HP buffer enough to survive Styx poison bursts and Hades hits.
10. **Add `onLava` / `poisoned` residency shaping (`agent/env/combat.py`, Effort: S)**
    - Penalise lingering on magma past the `0.38` s grace window and staying poisoned near a ready cure pool once `damageBySource` confirms hazard losses.
    - Shapes PPO away from slow environmental attrition without discouraging trap kills on enemies.

## 5. Open questions to verify live

1. **`BlastCubeFusedRegenerating` in `ActiveEnemies` after first detonation**: Verify live in Elysium whether `Kill(..., { SkipDestroy = true })` (`Combat.lua:3310, 3689-3695`) drops revived phoenix eggs from `ActiveEnemies`, requiring `GetIdsByType({ Name = "BlastCubeFusedRegenerating" })` instead.
2. **Styx `PoisonCureFountainStyx` `IsUseable` state**: Confirm `UseableOff` / `UseableOn` (`Interactables.lua:918-927`) makes `IsUseable({ Id = id })` return `false` during its 3.0 s cooldown.
3. **Consumable `Name` lookup in `Sections.pickups`**: Check live whether `MapState.ActiveObstacles[id].Name` exposes `RoomRewardHealDrop`, `HealDropMinor`, and `Money` for `ConsumableItems` ids.
4. **Magma tile first-damage tick and dash reset**: Verify in Asphodel clips that `LavaTileWeapon` deals `0` dmg for the first two hits (`0.00` s, `0.19` s) and resets only after `0.8` s off magma (`EnemyProjectiles.sjson`).
5. **`PoisonPuddle` vs `PoisonPuddleSmall` in Styx**: Confirm live whether Gigantic Vermin death puddles (`PoisonPuddle`, which lacks an inline `StyxPoison` block in `EnemyProjectiles.sjson`) inflict poison or only `PoisonPuddleSmall` (`RatPoisonShake`) does.

## 6. Disagreements with the other passes

1. **Dionysus Premium Vintage vs Strong Drink (`docs/knowledge/hazards_survival.md:130, 207`)**
   - *First pass claim*: **Premium Vintage** gives `100%` fountain healing plus stacking fountain damage (`FountainDamageBonusTrait`), and unlocks fountain heals.
   - *Script settlement*: `Scripts/TraitData.lua:11789-11888` defines `FountainDamageBonusTrait` as **Strong Drink** (`Boon_Dionysus_13`), whereas `DionysusMaxHealthTrait` (**Premium Vintage**, `11872-11888`) grants Nectar and `+20` to `+35` Max HP on Nectar pickups.
2. **Well of Charon (`RoomShop`) vs Charon's in-room shop (`WorldShop`) (`docs/knowledge/hazards_survival.md:197`)**
   - *First pass claim*: Treats `StoreData.RoomShop` (`HealDropRange`, `LastStandDrop`) as Charon's in-room shop shelf.
   - *Script settlement*: `Scripts/StoreData.lua:3-80` (`RoomShop`) is the **Well of Charon** (`UseWellShop` in `Scripts/Interactables.lua:436`); `StoreData.lua:81-164` (`WorldShop`, `D_WorldShop`) is Charon's in-room shop carrying `RoomRewardHealDrop` and `RoomRewardMaxHealthDrop`.
3. **Using `FuseActivated == true` directly as drawn fuse truth (`docs/knowledge/hazards_survival.md:158`)**
   - *First pass claim*: Exports `fusing = (e.FuseActivated == true)` directly to represent the drawn warning circle.
   - *Script settlement*: `Scripts/Combat.lua:3681-3695` + `Scripts/CombatPresentation.lua:3632-3650` set `FuseActivated = true` `0.05` s *before* `BlastWarningDecal` spawns, and on `BlastCubeFusedRegenerating` leave `FuseActivated = true` throughout the `6.0` s `FuseDormantDuration` after `PostActivatFusePresentation` clears the decal.
4. **`IgnoreInvulnerabilityFrameTrigger` vs dash invulnerability (`docs/knowledge/hazards_survival.md:64`)**
   - *First pass claim*: Cites `IgnoreInvulnerabilityFrameTrigger` as why dash i-frames cannot stop `StyxPoison` or magma ticks.
   - *Script settlement*: `Scripts/Combat.lua:1166-1169` uses `IgnoreInvulnerabilityFrameTrigger` only to suppress triggering post-damage `1.3` s i-frames (`CheckInvulnerabilityFrameTrigger`); invulnerability blocking runs at `Combat.lua:732-737`. Magma separately sets `IgnoreDodge = true` (`EnemyProjectiles.sjson` `LavaTileWeapon` and `LavaPuddleLarge`).
5. **`BloodMine` trap-damage classification (`docs/knowledge/hazards_survival.md:66, 228`)**
   - *First pass claim*: Groups all mines under `DamageType == "Neutral"` so Athena's Sure Footing reduces both `BloodMine` and `ImpulseMine`.
   - *Script settlement*: `Scripts/EnemyData.lua:26684` explicitly sets `BloodMine.DamageType = "Enemy"`, so `TrapDamageTakenMultiplier` (`Scripts/Combat.lua:455-456`) applies to `ImpulseMine` (`EnemyData.lua:26717`, inheriting `BaseTrap` `IsNeutral`) but NOT to `BloodMine`.
6. **Promoting `info.shots` into policy `obs` for trap projectiles (`docs/knowledge/hazards_survival.md:159`)**
   - *First pass claim*: Recommends promoting `info.shots` (`DartTrapWeapon`, `SawTrapWeapon`, `ArcherTrapWeapon`) directly into policy `obs` as hazard lanes.
   - *Script settlement*: `mod/AgentBridge.lua:739-755` + `Scripts/Combat.lua:2259, 2285` record only shooter pose at fire time; `ArcherTrapWeapon` stops on obstacle impact while `SawTrapWeapon` penetrates (`EnemyProjectiles.sjson`), so origin and angle alone do not capture blocked vs continuing projectiles.
7. **Rewarding `PoisonCureFountainStyx` interaction (`docs/knowledge/hazards_survival.md:233`)**
   - *First pass claim*: Proposes a positive reward bonus for drinking at a `PoisonCureFountainStyx` curing pool.
   - *Script settlement*: `Scripts/Interactables.lua:912-921` (`UseStyxFountain`) allows drinking even when unpoisoned (3.0 s cooldown), so a per-use reward risks pool-farming or stepping into poison to farm cures; penalising poison ticks/residency avoids that exploit.
8. **Whether Death Defiance uses `CalculateHealingMultiplier()` (`docs/knowledge/hazards_survival.md:123`)**
   - *First pass claim*: Groups all `Heal*` sources under `CalculateHealingMultiplier()`, implying Death Defiance heals scale the same way.
   - *Script settlement*: `Scripts/Interactables.lua:889` (`HealFountain*`) and food drops scale via `CalculateHealingMultiplier()`, whereas `CheckLastStand` / `PlayerLastStandHeal` (`Scripts/Combat.lua:1456-1504`) heals `LastStand.HealFraction` (or `HealAmount`) directly without calling `CalculateHealingMultiplier()`.
9. **`ImpulseMine` drag aura (`docs/knowledge/hazards_survival.md:56-57`)**
   - *First pass claim*: Describes `ImpulseMine` only by its `50`-unit trigger and `300`-radius blast.
   - *Script settlement*: `Game/Weapons/EnemyWeapons.sjson:4348` + `Game/Projectiles/EnemyProjectiles.sjson` (`ImpulseMineDrag`) attach a continuous `410`-radius (`ScaleY = 0.6`) `ZagreusMineSpeedPenalty` aura (`Modifier = 0.30` speed, `BlinkRangeMultiplier = 0.8`) around active pulse mines.
10. **Fountain heal fractions across biomes (`docs/knowledge/hazards_survival.md:127` vs `docs/knowledge/codex/hazards_survival.md:90, 105, 273`)**
    - *Other passes*: First pass lists post-boss fountains at `20%` vs Elysium at `40%` without splitting `HealthFountain` from `HealthFountainElysium`; Codex also notes the wiki claim that the Styx fountain heals more.
    - *Script settlement*: `Scripts/ObstacleData.lua:679-765` sets `HealthFountainElysium` (`C_Reprieve01`) to `HealFraction = 0.40`, whereas all three post-boss stairway rooms (`RoomDataTartarus.lua:636`, `RoomDataAsphodel.lua:541`, `RoomDataElysium.lua:766`) spawn `Template = "HealthFountain"` (`0.20`), and `HealthFountainStyx.HealFraction` is `0.20` (all plus Contractor `HealthFountainHeal1/2` via `RunManager.lua:2536-2543`).
11. **Tracking `PoisonCureFountainStyx` availability (`docs/knowledge/hazards_survival.md:162` vs `docs/knowledge/codex/hazards_survival.md:154, 268`)**
    - *Other passes*: Codex cites `PoisonCureFountainStyx` cooldown vs reading `Useable` / rendered full-empty state.
    - *Script settlement*: `Scripts/ObstacleData.lua:806-809` + `Scripts/Interactables.lua:918-927` (`UseStyxFountain`) call `UseableOff` / `UseableOn` and swap `OnCooldownAnimation = "PoisonCureFountainEmpty"` / `IdleAnimation = "PoisonCureFountainFull"` for the `3.0` s cooldown; reading `IsUseable` or the drawn animation honours `AGENTS.md` rule 5 without touching hidden timers.
