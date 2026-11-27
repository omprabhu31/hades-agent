# Hazards and survival (Hades, Heat 0)

How environmental damage, debuffs and healing work, and what the agent should do about them. First game only. Numbers are Heat 0 with God Mode off. Pact multipliers (`TrapDamageShrineUpgrade`, `EnemyDamageShrineUpgrade`, `HealingReductionShrineUpgrade` in `Scripts/RunManager.lua:19`) are not applied here.

## 1. Scope and sources

Wiki (local dump, summarised, Hades II pages ignored): `Gameplay_mechanics.wiki` (traps), `Tartarus.wiki`, `Asphodel.wiki`, `Elysium.wiki`, `Temple_of_Styx.wiki`, `Well_of_Charon.wiki`, `Athena_Boons_Hades.wiki` (Sure Footing), `Chambers_and_Encounters.wiki`.

Scripts, which win when the wiki is vague or wrong:

- Trap units: `Scripts/EnemyData.lua` from `BaseTrap` at line 26229 through `LavaTileTriangle02` at 27598.
- Trap timing and tells: the same blocks (`PreAttackDuration`, `FuseDuration`, animations).
- Player-facing damage, radii, speeds, stuns, poison and lava: `Game/Projectiles/EnemyProjectiles.sjson` (the trap block starts at line 7724) and `Game/Weapons/EnemyWeapons.sjson` (line 4122). Lua `Scripts/WeaponData.lua` has presentation flags, not the damage numbers.
- How a fuse is drawn: `Scripts/Combat.lua:3676` (`ActivateFuse`) and `Scripts/CombatPresentation.lua:3631`.
- What counts as trap damage: `Scripts/Combat.lua:455` (`DamageType == "Neutral"`).
- Healing: `Scripts/ObstacleData.lua:679` (fountains), `Scripts/ConsumableData.lua` (food, hearts, Kiss of Styx), `Scripts/Interactables.lua:861` and `:912`, `Scripts/MetaUpgradeData.lua` (Death Defiance, Chthonic Vitality), `Scripts/TraitData.lua` (well items, Sure Footing, Premium Vintage), `Scripts/StoreData.lua` (Charon's healing offers), `Scripts/NPCData.lua:909` (Patroclus).
- Where traps are turned on: `Scripts/EnemySets.lua:617`, `Scripts/RoomEvents.lua:302` (`RandomizeTrapTypes`), `Scripts/RoomDataTartarus.lua:60`, `Scripts/RoomDataAsphodel.lua:57` and `:80`, `Scripts/RoomDataElysium.lua:58`, `Scripts/RoomDataStyx.lua:36`.

Agent code checked, not changed: `mod/AgentBridge.lua` (units at line 163, `onLava` at 131, shots at 739), `docs/game_state_reference.md` section 3, `agent/env/observations.py` (`MAX_TRAPS = 4`), `agent/policy/heuristic.py` (enemies only), `agent/macro/driver.py:55` (swing at anything that stalls the walk), `agent/macro/rules.py:36` (`DOOR_PRIORITY`).

## 2. Facts

### 2.1 What the bridge calls a trap

`Sections.units` lists an `ActiveEnemies` entry as a trap only when `ToggleTrap` is true. `BaseTrap` sets `HideHealthBar`, `DamageType = "Neutral"` (via `IsNeutral`), and `NonPlayerMultiplier = 20`, but it does not set `ToggleTrap`. Anything with a hidden bar and no `ToggleTrap` is filed as a breakable, with no name.

| Unit | `ToggleTrap` | Bridge list today | Why it matters |
| --- | --- | --- | --- |
| `SpikeTrap`, `AxeTrap`, `AxeTrapTrigger`, `DartTrap`, `PhalanxTrap`, `PhalanxTrapPassive`, `ArcherTrap`, `SawTrap`, `GasTrapPassive`, `PoisonTrap`, `SpikeCube` | yes | trap (name, position, `disabled`, `firedAgo`) | The ones the policy can already see. |
| `BlastCubeFused`, `BlastCubeFusedRegenerating` | no | breakable, no name | A sword swing calls `OnDamaged` / `OnHit` and starts the fuse. |
| `BloodMine`, `ImpulseMine`, `GunBombUnit` | no | breakable, no name | Same fuse path. `GunBombUnit` is the player's own Lucifer bomb (`FuseDuration` 0.2). |
| `LavaSplash`, `LavaTile` and the two triangle tiles | no | breakable, no name | `LavaSplash` also has no `ToggleTrap`. Standing in the tile is only visible as `hero.onLava`. |
| `DartTrapEmitter` | no, and no `HideHealthBar` | enemy, if it is in `ActiveEnemies` | Wall cannon. The sjson unit is invulnerable (`Game/Units/Enemies.sjson:4249`, parent `SpikeCube`). The heuristic will walk up to it. |
| `ReflectiveMirror` | no | breakable | Hit it and it fires back (`FuseDuration` 0.6, then respawns after 4.0). |

`firedAgo` is recorded only for ids already in the trap or enemy list (`AgentBridge.lua:744`). A barrel's explosion and a lava tile's ticks never set it. Shots are kept for 2 seconds in `info.shots` and are not copied into the policy observation (`game_state_reference.md` section 3; review 016).

Disabled traps play `DisabledAnimation` and set `AIDisabled` or `DisableAIWhenReady` (`Scripts/RoomManager.lua:5931`). The room clears them when the encounter ends. Athena's Divine Dash / Holy Shield style trap-disable is a visible greyed trap, already the `disabled` bit.

### 2.2 Damage to Zagreus

Player damage is the projectile `DamageLow`. Enemies eat that times `NonPlayerMultiplier` (20 unless the unit overrides it). That is why the wiki's "traps hurt foes much more" is true, and why luring a pack onto a plate is worth it once the hero is clear.

| Hazard | Player hit | Foes | Tell, then hit | Size and motion | After the hit |
| --- | --- | --- | --- | --- | --- |
| Spike plate `SpikeTrap` | 5 | 100 | `SpikeTrapPreFire`, 0.2 s, then 2.0 s cooldown. Arms when someone is within 100. | Plate underfoot. | Player locked in place 0.35 s but can still attack. |
| Styx axe `AxeTrap` | 30 | 600 | `AxeTrapActivated`, 0.3 s windup, 1.0 s down, 0.5 s cooldown. | Ceiling blade. Collision polygon is about 200 units across (`Enemies.sjson:3343`). | Same 0.35 s root as the spike. One hit is a large fraction of early HP. |
| Axe plate `AxeTrapTrigger` | fires `AxeTrapWeapon` | as the axe | Looks like a dart plate (`DartTrapPreFire`, 0.2 s). `LinkedEnemy = "DartTrapEmitter"`. | Pressure plate, arm range 100. | Treat the plate and the blade as one hazard. |
| Dart plate + `DartTrapEmitter` | 3 per dart, 3 darts, 0.15 s apart | about 100 each (emitter multiplier 33.33) | Plate tell 0.2 s, then the wall cannon fires immediately. Cooldown 2.0 s. | Dart speed 2500, range 4000. | 0.25 s impact filter. Three darts are 9 damage if all connect. |
| Hoplite spear `PhalanxTrap` | 12 | 60 (multiplier 5, not 20) | `PhalanxTrapPreAttack` and a flash, 0.5 s. Spear stays out 1.5 s. Cooldown 2.0 s. | Spear graphic, range 150, speed 2500. `AttackDistanceScaleY` 0.7. | Root 0.35 s, attack still allowed. |
| Elysium ballista `ArcherTrap` | 20 | 600 | `ArcherTrapPreAttack` plus an end shake, 2.0 s. Cooldown 3.0 s. | Bolt speed 500, range across the room, stops on the first unit or wall. | Root 0.25 s, attack allowed. |
| Styx saw `SawTrap` | 20 | 600 | `SawTrapPreAttack`, 0.5 s. Cooldown 2.5 s. | Speed 700, pierces units, dies on walls. | Same 0.25 s root. |
| Spike urn `SpikeCube` | 6 in a radius 200 | 120 | `LobWarningDecal` at radius 210, then it retaliates on contact. | Ellipse, scale Y 0.78. | 0.3 s root and disarm. |
| Tartarus barrel `BlastCubeFused` | 10 | 500 | Yellow flash and `BlastWarningDecal` for `FuseDuration` 1.5 s. Decal is scaled to the blast radius (`CombatPresentation.lua:3642`). | Radius 400, scale Y 0.5. | 0.7 s full lock (no move, no attack). Any damage starts it (`OnDamagedFunctionName`). Does not regrow. |
| Phoenix egg `BlastCubeFusedRegenerating` | 15 | about 500 (multiplier 33.33) | Same decal, fuse 2.0 s. | Radius 450. | Same 0.7 s lock. Any hit starts it (`OnHitFunctionName`). Sleeps 6.0 s, then regrows. |
| Bloodstone mine `BloodMine` | 5, radius 300 | foes are stunned 1.0 s, not the usual 20x | `BloodMineActivated` plus decal, fuse 1.0 s. Wakes 1.5 s after landing. | Triggers at 225. Dies after 15 s if not tripped. | Player root 0.2 s. |
| Satyr impulse mine `ImpulseMine` | 15, radius 300 | stun on foes | `ImpulseMineActivated`, fuse 1.0 s. | Triggers at 50. Expires after 10 s. Drag aura slows the hero to 0.30 speed while inside radius 410. | Root 0.2 s. |
| Magma tile `LavaTile` | starts at 0, then +0.5 per consecutive hit, rounded down | 5x the player's tick | The floor is the tell. No separate pre-attack (duration 0). | Tick spacing 0.19 s, hit immunity 0.18 s, ramp window 0.8 s. `IgnoreDodge`. | Speed 0.5 for 0.5 s (`LavaSlow`). Sets `hero.OnLava`. |
| Magma puddle `LavaPuddleLarge` | starts at 0.5, then +0.5 per hit, same rounding and tick | from the splash unit, multiplier 20 on the lob | Lob shows `BlastWarningDecal`. The splash unit aims for 4.0 s, then throws. | Puddle radius 150, scale Y 0.6, lasts 8 s. Lob itself is 2 damage, radius 200. | Slow effect is present but its modifier is 1, so it does not slow. Still sets `OnLava` while the effect holds. |
| Smoke `GasTrapPassive` | 0 | 0 | Idle and pre-attack are the same animation (`GasTrapActivated`), so there is no distinct tell. Windup 3.0 s. | Cloud radius 550, scale Y 0.58, expands at blast speed 75. Cooldown 15 to 20 s. | Screen blur and the `SmokeTrap` grade while inside, plus 0.5 s (`CombatPresentation.lua:2904`). |
| Poison vent `PoisonTrap` | 0 on the cloud, then Styx poison | cloud damage 0 | `GasTrapPoisonActivated` is distinct from the idle, 1.5 s. | Radius 425, scale Y 0.58. Cooldown 15 s. | See poison below. |
| Freeze weapon `FreezeTrapWeapon` | 0 | 0 | `RadialNovaFreezeTrap`. | Radius 250, scale Y 0.58. | Full freeze 6.0 s. No `FreezeTrap` unit exists in `EnemyData.lua`. Do not plan on it until a live room shows it. |

Computed from the poison effect, not printed as DPS. `StyxPoison` (`EnemyProjectiles.sjson:8236` and the satyr dart at 9938): 1 damage every 0.13 s, duration 8 s, stacks, max 10, duration does not refresh. Vent delay before the first tick is 0.85 s. Satyr dart delay is 0.5 s, plus 1 impact damage, speed 2000, range 1000. One stack is about 7.7 damage per second. Ten stacks are about 77 per second. That empties a health bar in a few seconds. Ticks set `IgnoreInvulnerabilityFrameTrigger`, and so does lava (`WeaponData.lua:15186` and `16981`). A dash's invulnerability does not stop either.

`NonPlayerMultiplier` is on the attacker, so it does not change Zagreus's number. Sure Footing does. `TrapDamageTrait` (`TraitData.lua:3215`) stores a taken-multiplier of 0.40 at common. `SourceIsMultiplier` turns rarity into 0.40 / 0.25 / 0.10 / about 0.049 (60 / 75 / 90 / 95 percent less), matching the wiki. It applies only when the attacker's `DamageType` is `"Neutral"` (`Combat.lua:455`). Every `BaseTrap` is Neutral, including lava tiles, barrels and mines. Bronze Skin is the paired boon for non-Neutral hits (foes), 5 percent less at common.

### 2.3 Where each hazard lives

`RandomizeTrapTypes` (`RoomEvents.lua:302`) only swaps inactive `TrapPadDisabled` and `TrapFissureDisabled` pads into one type from `TrapOptions`. Tartarus's option list is only `SpikeTrap`. Asphodel's and Elysium's lists are only `GasTrapPassive`. A fraction of pads (0 to 1, or all of them in `RandomizeTrapTypesAll` rooms) wake up. Darts, axes, saws, ballistas, spears and barrels are placed on the map as their own types. They are not this random roll.

| Region | What is actually on the floor | Notes for a route |
| --- | --- | --- |
| Tartarus | Spike plates, dart plates and wall cannons, explosive barrels, sometimes smoke fissures. | Plates arm at 100 units. Barrels are the walker's problem: a stall swing fuses them. |
| Asphodel | The same barrels. Magma is the biome. `BaseAsphodel.HazardData` spawns `LavaSplash` every 10 s, 4 or 5 per burst (`RoomDataAsphodel.lua:80`). Smoke pads from the randomizer. | The river is permanent tiles. Puddles are the 8-second patches on the islands. |
| Elysium | Pre-placed ballistas, phoenix eggs, hoplite spears. Smoke only if a room still has a fissure pad. | Eggs regrow. A ballista across an egg will set the egg off. Spear rows own the walls. |
| Temple of Styx | Axes (some on plates, some on a loop), saws, poison vents. Cure pools in every chamber. | Axes are the burst death. Poison is the attrition death. Mini-boss rooms add saws, plates, or poison puddles on top. |

Asphodel hazard spawns pause when a wave sets `PauseHazards` (`RoomEvents.lua:556`). They stop when the encounter completes, and the clear also expires `PoisonPuddle`, `PoisonPuddleSmall`, `LavaPuddleLarge`, `LavaSplash`, `PoisonTrapWeapon` and `ArcherTrapWeapon` (`RoomEvents.lua:895`).

Falling rubble is fired from the hero at the obstacle (`Combat.lua:1740`). Tartarus rubble is 30 damage, radius 190, and does not hit its owner (`AffectsSelf = false`). The large variant is 300, radius 275. Elysium rubble is 150, radius 200. These obstacles live in `ActiveObstacles`, not in the bridge's breakable list, so the agent cannot see a pillar to drop it on purpose yet.

Foes reuse the same projectiles. They are not `ToggleTrap`, so they show up as enemies, and the hazard is the projectile or the puddle they leave:

| Source | What it leaves | Player numbers |
| --- | --- | --- |
| `LavaSplash` (the Asphodel spawner, and the Hydra's lava head uses the same puddle) | Lob of 2, then `LavaPuddleLarge` for 8 s | Same ramp as the river puddle. The lob's warning decal is `BlastWarningDecal`. |
| Satyr dart `SatyrRangedWeapon` | One dart, elite spread of three | 1 impact plus Styx poison (first tick after 0.5 s, not the vent's 0.85 s). Speed 2000, range 1000. |
| Rat shake `RatPoisonShake` | `PoisonPuddleSmall`, radius 75, for 15 s | The small pool carries the Styx poison effect. The big `PoisonPuddle` from `RatDeathPuddle` is radius 175, lasts 15 s, and has no poison effect and 0 damage in the projectile. |
| Bloodless / satyr mine layers | `BloodMine` or `ImpulseMine` | Same fuse and blast as the trap rows above. The mine is a separate unit, filed as a nameless breakable. |
| Burn-Flingers and Inferno-Bombers | Their own bombs, plus a bomb on death | Not the barrel. They are real enemies with health bars. The dropped bomb is the fuse unit to walk away from, not a target. |

Inferred tick sequence for a magma tile, if the engine does `floor(0.5 * (hit - 1))` and a hit lands every 0.19 s. This is the reading of `Damage`, `DamagePerConsecutiveHit` and `RoundDamageDown` on `LavaTileWeapon`. It is not a logged fight.

| Hit | Time if the gap is 0.19 s | Damage that tick | Total so far |
| --- | --- | --- | --- |
| 1 | 0.00 s | 0 | 0 |
| 2 | 0.19 s | 0 | 0 |
| 3 | 0.38 s | 1 | 1 |
| 5 | 0.76 s | 2 | 4 |
| 8 | 1.33 s | 3 | 12 |
| 16 | 2.85 s | 7 | 56 |

Leaving for 0.8 s or more drops the consecutive window and the next step starts again at 0. A dash that stays on the tile does not reset it, and the tick ignores dodge. A puddle uses the same step but starts at 0.5, so the first rounded-down hits become painful sooner. Sure Footing at common multiplies each of those ticks by 0.40 before the round, which is why the first second on a tile can look free.

### 2.4 Debuffs on Zagreus, and how they are drawn

| Debuff | Drawn | Script flag that matches the drawing | Hidden |
| --- | --- | --- | --- |
| Styx poison | Green vignette `PoisonVignetteLoop`, poison colour grade, choking sound. Cure pools gain `CureFountainLighting` while it is up (`CombatPresentation.lua:2928`). | `ScreenAnchors.PoisonVignette ~= nil`. Not exported. | Stack count. `PoisonStatusFx` is on the body, not a number. Remaining duration. |
| Magma | Orange vignette once a tick deals more than 0. The hero is visibly slower on a tile. | `hero.OnLava`, already exported. Vignette is `ScreenAnchors.LavaVignette`. | The consecutive-hit ramp. |
| Smoke | Full-screen blur and the smoke grade. | No flag. The presentation is a thread, not a table. | Nothing useful. It deals 0. |
| Trap root / disarm | The hero stops. Some roots still allow an attack (spikes, axes, darts' plate, ballista, saw). Barrel, spike-urn and freeze do not. | No exported stun bit. The animation is the tell. | Remaining time. |
| Mine slow | Hermes-style slow FX on the body (`HermesSlowFront`). | Effect name `ZagreusMineSpeedPenalty`. Not a drawn stack. | Multiplier 0.30 (impulse) or 0.50 (elite vacuum). |
| Death Defiance pips | Empty or filled life pips under the health bar. | `hero.lastStands` while the HUD is up. | Which pip is Stubborn Defiance versus a Kiss of Styx charge. The heal percent is not on the pip. |

Poison is cleared by a cure pool, by a Death Defiance proc (`Combat.lua:1462`, and poison is blocked for 0.75 s after), by the room's last required kill (`RoomEvents.lua:896`), and by leaving the room. A pool's cooldown is 3.0 s and it plays `PoisonCureFountainEmpty` while it is down (`ObstacleData.lua:802`).

Hangover, Chill, Weak and the other curse icons in `game_state_reference.md` are effects Zagreus puts on foes. They are not incoming debuffs. Chaos's "take more damage" curse is a trait on the boon tray, not an environmental effect. It is out of scope here except as a reason to be more careful for a stated number of rooms.

### 2.5 Healing and the other ways to not die

All of these pass through `CalculateHealingMultiplier()` (`Scripts/MetaUpgrades.lua:69`), which is 1 at Heat 0 unless a boon multiplies healing. God Mode is a separate ceil-multiplier on incoming damage (`Combat.lua:764`) and must stay off for any clear that counts.

| Source | Amount | When it is available | Forced? |
| --- | --- | --- | --- |
| Fountain, Tartarus, Asphodel, Styx | 20% of max HP | Fountain chambers, and the one Styx storage room. | Yes. `BlockExitUntilUsed`. Spent animation `HealthFountainEmpty` (biome suffix). |
| Fountain, Elysium | 40% | Same. | Yes. |
| Contractor `HealthFountainHeal1` and `Heal2` | +10% each, added to whichever fountain is used | Gems, after the Tartarus fountain upgrade exists. | Permanent. |
| Dionysus Premium Vintage `FountainDamageBonusTrait` | Overrides the fraction to 100%, then a stacking damage bonus | Boon, needs the fountain contractor item. | Drink still opens the room. |
| Chamber food `RoomRewardHealDrop` | 40% | A lit door, or Sisyphus, who drops this item. | Collecting it is what opens the room. |
| Charon food `HealDropRange` | 21% to 39%, price 1 obol per percent | Shop and well pool (`StoreData.lua` healing offers). | No. |
| Minor drop `HealDropMinor` | 10 HP flat | Asphodel healing urns (`BreakableAsphodelHeal`), and the well's kill-heal item (15% chance, cap 2, for 3 encounters, 25 obols). | No. |
| Centaur Heart `RoomRewardMaxHealthDrop` | +25 max HP (shop base price 125) | Door or shop. Elite Styx wings override `AddMaxHealth` to 50 (`RoomDataStyx.lua:78`). | The pickup blocks the exit. |
| Onion `RoomRewardConsolationPrize` | 1% | Bad-luck reward. | It still blocks the exit. |
| Death Defiance | 50% heal, clears poison, brief invulnerability | Mirror, up to 3. Current run plan has 1. Pips are on the HUD. | Automatic at 0 HP. |
| Stubborn Defiance (the other mirror side) | 30% heal, one charge that refills each room | Not the current talent. | Replaces the stack of Defiances. |
| Chthonic Vitality `DoorHealMetaUpgrade` | +1 HP per rank on each chamber change (`RoomManager.lua:1850`) | Flat, not a percent. Rank 3 is +3. | Automatic. |
| HydraLite `TemporaryDoorHealTrait` | 10% of max HP on entering a chamber, 3 chambers, 45 obols | Well. | Buy. |
| Patroclus HydraLite | 30% for 5 chambers (`TemporaryDoorHealTrait_Patroclus`) | His healing choice. | One of three choices. |
| Kiss of Styx `LastStandDrop` | Restores one Death Defiance charge (that charge heals 50%) | Well and Charon, 200 obols. Only if a charge is missing, and only on the Death Defiance side of the mirror. | Buy. |
| Patroclus, Death Defiance side | Refills every missing charge (the call asks for 100 and `AddLastStand` stops at the max) | His first choice. Each restored charge still heals 50% on use. | Best survival pick in Elysium when any pip is empty. |
| Touch of Styx | +10% heal on the Stubborn proc, 15 encounters, 55 obols | Well, only if Stubborn Defiance is the selected talent. | Skip on this save. |
| Patroclus, Stubborn side | +50% on that proc for 15 encounters | Only if Stubborn is selected. | Not this save. |
| Stygian Shard | Foes take 6x from rubble weapons and from Neutral attackers, 6 encounters, 35 obols | Well. | Offensive, not a heal. The wiki's "until the next boon" is the script's 6 encounters. |

Wells: Tartarus chance 0.30, at least 3 rooms since the last, not on the first run. Asphodel and Elysium 0.35, same gap. Styx 0.20, gap of 6. The stairway after a boss forces one (`ForceWellShop` in the Tartarus and Asphodel post-boss rooms). The well stays locked until the room is clear (`WellShopBlockedByEncounter`).

## 3. For the agent

### 3.1 Perception

Visible, and what to export. Hidden values stay in the reward log.

| Thing on screen | Already exported | Add, visible only |
| --- | --- | --- |
| Spike, axe, dart plate, spear, ballista, saw, smoke vent, poison vent | Trap row: id, name, position, disabled, firedAgo. The encoded vector keeps four traps and drops the name (`observations.py` `TRAP_FIELDS`). | Keep the name in the raw observation (it is already there). Put a class bit in the vector: plate, projectile, cloud. Four slots are not enough in an axe room. Raise the cap or keep the nearest armed plate plus the nearest live projectile. |
| Barrel, egg, mine | Nameless breakable. | Name, and `fusing` when `FuseActivated` is true. That flag is set in the same function that starts the flash and the decal (`Combat.lua:3681`). Do not export `FuseDuration` or a countdown. The decal has no clock. |
| Warning decal | Not exported. Projectiles are not listed. | A boolean on the fusing unit is enough, because the decal is centred on it and scaled to `DamageRadius`. For darts, saws and bolts, promote `info.shots` rows whose name is `DartTrapWeapon`, `SawTrapWeapon` or `ArcherTrapWeapon` into the policy observation. Origin, angle and age are the drawn shot. Do not invent a position after launch. |
| Magma | `hero.onLava`. | Also the vignette if `OnLava` is ever late. Tile units can stay out of the enemy list. |
| Poison | Not exported. | `poisoned` from `ScreenAnchors.PoisonVignette ~= nil`. |
| Cure pool | Not exported. It is an obstacle, not a pickup. | Id, position, and `ready` from the animation (`PoisonCureFountainFull` versus `PoisonCureFountainEmpty`) or from the cooldown the game already uses to swap that animation. |
| Health fountain | Not exported. | Id, position, biome name, and `spent` when the animation is the empty one. The heal percent is in the use text once the prompt is up. Export the prompt text, not a raw `HealFraction`, unless that text is showing (`game_state_reference.md` on fountains). |
| Food, heart, well, shop item | Pickups have a position and a blocking bit. Consumables have no name. | The consumable's `Name` (`RoomRewardHealDrop`, `RoomRewardMaxHealthDrop`, and so on). The icon is the drawn part. The price tag in a shop is drawn. |
| HUD | HP, max HP, money, last-stand count, while the HUD is up. | Nothing more. Do not export exact `Health` below the bar, stack counts, or effect timers. |

`DartTrapEmitter` should not be an enemy. It has no health bar. Either give the Lua unit `HideHealthBar` in the export filter (the sjson already marks the family invulnerable) or class it with `DartTrap` as a trap. Attacking it does not stop the darts.

### 3.2 Decisions

The heuristic (`heuristic.py`) looks only at `enemies`, stands 90 to 180 units away, and attacks inside 200. Trap plates arm at 100, axe and barrel blasts are much wider, and lava ignores the dash. The macro walker (`driver.py:55`) swings at the stall point whenever progress drops under 5 units for 0.4 s. Pots are a fair target. Barrels, eggs and mines are not.

Avoidance, in order, for both the heuristic and the walker:

1. If `onLava` or the lava vignette is up, dash off the tile before any attack. Prefer a direction that increases distance from the nearest `LavaTile` or `LavaSplash`. Do not finish a combo on the river. The ramp window is 0.8 s, so a short hop off is not a reset if you land back in it.
2. Never fire at a unit named `BlastCubeFused`, `BlastCubeFusedRegenerating`, `BloodMine`, `ImpulseMine` or `GunBombUnit`, unless a real enemy is inside the blast and the hero is outside the radius (400, 450, 300, 300). The walker, on a stall, sidesteps only when the blocker is one of these names.
3. If a plate (`SpikeTrap`, `DartTrap`, `AxeTrapTrigger`) is within 120, or an `AxeTrap` is within 160, and it is not `disabled`, dash away before attacking a foe. `firedAgo` under 0.3 s means the hit is already happening: dash, do not trade.
4. Do not cross a dart, saw or bolt lane. Until shots are in the policy observation, treat the emitter or the `ArcherTrap` / `SawTrap` position plus its facing as a line, and path around it. A 2.0 s ballista tell is long enough to walk off the line. A 0.5 s saw tell is not, so stay off the lane the whole fight.
5. Smoke is a miss, not damage. Do not spend a dash on it unless it hides an axe or a saw.
6. Poison: if `poisoned` and a ready cure pool is in the room, go there before chasing the next foe. A pool on cooldown (3 s, empty animation) is not worth standing on. After the room's kills are done the poison is cleared for you, so do not detour to a pool once the doors are lit unless a vent is still armed.
7. Pots named like `Breakable` are safe to break. Asphodel `BreakableAsphodelHeal` is worth a swing (10 HP). High-value urns are a coin bonus, not a heal.

Distances are in world units, the same space as `hero.x` and the heuristic's `attack_range` of 200. A plate's arm radius in the script is 100 (`AIAttackDistance`). The extra 20 is slack for a 0.05 s observation and the 0.2 s spike tell. The axe's extra reach is the blade's footprint, not the plate.

| Situation | Threshold | Action | Do not |
| --- | --- | --- | --- |
| `onLava` | any | Dash toward the side with no `LavaTile` / `LavaSplash` | Attack, or dash along the river |
| `BlastCubeFused` not yet fusing | hero inside 450, or the walker is stalled on it | Sidestep. Attack only if a foe is inside 400 and the hero is outside 450 | Default stall swing |
| Same unit, `fusing` true | decal is up, 1.5 s | Be outside 450 before it ends. 400 is the script radius. 450 leaves the ellipse's long axis | Stand in the decal to finish a foe |
| Phoenix egg | same, radius 450, fuse 2.0 s, and it comes back after 6 s | Treat the tile as permanently unsafe | Farm it from inside the decal |
| `SpikeTrap` or dart plate, not disabled | distance under 120 | Step out, then resume the foe | Trade, the plate hits for 5 or starts a 9-damage volley |
| `AxeTrap`, not disabled | distance under 160, or `firedAgo` under 0.5 s | Dash clear. 30 damage is not a trade at Heat 0 HP | Walk under a looping axe to reach a door |
| `SawTrap` or `ArcherTrap` | the lane crosses the hero, or a matching shot is under 1 s old | Path around. Bolt speed 500 and saw speed 700 both cross a room inside the 2 s shot memory | Stand on the line during the 2.0 s ballista shake |
| `poisoned` and a ready pool | pool exists | Walk to it, interact, then return. Pool cooldown is 3 s | Spend a dash i-frame and hope the ticks stop |
| HP fraction under 0.25, room not clear | a cure, food, or fountain is drawn | Disengage to that object | Spend the last Defiance on a plate |

Charon's healing shelf (`StoreData.lua` `RoomShop.HealingOffers`, one offer per shop) is weighted, so a buy rule should read the card, not assume the roll. Food `HealDropRange` appears twice at weight 1. Kiss of Styx is weight 2 but only if a Defiance charge is missing. HydraLite (`TemporaryDoorHealTrait`) and the kill-heal urn trait are weight 1. The Stubborn heal upgrade is weight 0.5 and should be ignored on this save. Empty-heart and self-damage offers are weight 0.2. Skip those. A world shop (`WorldShop`) puts a 40% food in the second group at weight 2.5, against darkness, keys, gems and nectar, so when HP is under half that column is the buy.

Death Defiance's presentation slows the simulation and locks combat controls (`Combat.lua:1452`, `PlayerLastStandPresentationStart`). The agent should not queue attacks during that beat. The pip count drops by one and the bar refills to 50% (plus any `LastStandHealFraction` from a well item). After the last pip the game prints a last-chance hint. That hint is the cue to play the rest of the biome for food and fountains, not for a harder door.

Doors (`rules.py` `DOOR_PRIORITY` has no `RoomRewardHealDrop`, so food currently scores 0 and loses to every named reward):

| Visible state | Take first | Why |
| --- | --- | --- |
| HP fraction under 0.35, or last stands 0 and HP under 0.50 | `RoomRewardHealDrop`, then a fountain room if you can tell, then `Shop`, then `RoomRewardMaxHealthDrop` | 40% food is the only door that refills the bar. A shop can be food (21 to 39%) or a Kiss (200 obols) when a Defiance pip is empty. |
| HP fraction at or above 0.70 and at least one Defiance | Keep today's order: boon, hammer, pom, heart | Hearts still matter early because max HP is low. They matter less once the bar is large and full. |
| Any fountain in the current room, any HP | Drink it | The exit will not open until you do. Premium Vintage makes this a full heal. |
| Styx, poisoned, doors not yet lit | Cure, then fight | A Defiance proc wasted on poison ticks is the run. |
| Well or Charon, money at least 200, Defiance charges missing, boss or Styx ahead | Buy Kiss of Styx before a damage boon | One extra 50% heal beats a common boon at that point in the run. |
| Well, HP not full, several chambers left in the biome | HydraLite at 45 obols | 10% three times is a lot for the price. Skip Touch of Styx on a Death Defiance save. |
| Elysium, Patroclus, any Defiance pip empty | Refill the pips | The 30% room-heal is the pick only when every pip is already full. The weapon buff is third. |

In combat at low HP, disengage under 0.25 HP if a cure, a food pickup or a cleared-room fountain is on screen. Do not spend the last Defiance on a spike or an axe. Those are the deaths a dash prevents.

Using the room against the foes, once avoidance works: a barrel or an egg with a pack inside and the hero outside is a free 500-class hit on them and only 10 or 15 on him if he clips the edge. Spike plates do 100 to a grounded foe and 5 to him. Saws and ballistas do 600 to foes and 20 to him. Floating foes (the wiki's note, and several Asphodel and Styx units) do not arm plates. Do not count on a plate for those. Stygian Shard makes this 6x on the foes for 6 encounters and is a good well buy when the room has plates or barrels.

### 3.3 Learning

Reward and metrics may use hidden numbers. The policy observation may not.

- Log every hero hit in the reward channel, not in `obs`. The bridge has no hero-damage hook today, so a trap death and a foe death look the same in the episode summary. Suggested reward-only record, one row per hit, grouped per room and per episode:

| Field | Source | Use |
| --- | --- | --- |
| `sourceWeapon` | `triggerArgs.SourceWeapon` on the hero damage path (`Combat.lua:1145`) | Bucket key. |
| `effect` | `triggerArgs.EffectName` | Separates a poison tick (`StyxPoison`) from the vent's 0-damage cloud. |
| `attacker` | Attacker name | `SpikeTrap`, `AxeTrap`, `LavaTile`, `SatyrRanged`, a real foe, or the hero (rubble is fired from him). |
| `neutral` | Attacker `DamageType == "Neutral"` | The same test Sure Footing uses. True means a trap, a barrel, a mine or a lava tile. |
| `amount` | `DamageAmount` | Hidden exact number. Fine for a metric, not for `obs`. |
| `hpAfter`, `lastStandsAfter` | The bar and the pips, which are visible | So a 5-damage spike at 12 HP is not scored like a 5-damage spike at full HP. |

Bucket the sums as foe, spike, axe, dart, saw, ballista, spear, barrel, mine, lava, poison, rubble, other. Report each as a fraction of HP lost that episode, plus the killing blow's bucket. A run that reaches Hades with half its lost HP in the axe and poison buckets is a survival failure even if the win rate moved.
- Shaping: a penalty equal to the fraction of HP lost to a Neutral attacker, and a larger one when the killing blow is a trap or lava. A small penalty for frames with `onLava` or `poisoned`. A bonus for drinking a fountain or a cure pool, and for picking up `RoomRewardHealDrop` below half HP. Do not bonus poison ticks that the room-clear already removed.
- Death Defiance: a large penalty when the last pip is spent, and a smaller one for an earlier pip. No penalty for the heal itself. That teaches the policy to spend a pip rather than die, and to avoid spending the last one on a plate.
- The observation the policy needs, on top of today's vector: `onLava`, `poisoned`, a few named hazards with a fusing bit, and the dart/saw/bolt shots (origin, angle, age). HP fraction and last stands are already there. Without the hazard rows the policy cannot tell a pot from a barrel, which is the walker's current failure. Trap `firedAgo` is already in the attack block for the four nearest `ToggleTrap` units. It does not cover barrels.

## 4. Top 10 recommendations

Ranked by expected effect on a Heat 0 clear. Effort is S, M or L.

1. Stop the walker attacking fuse hazards (S). In `driver.py`, if the stall blocker is a `BlastCubeFused`, a regenerating egg, a `BloodMine` or an `ImpulseMine`, sidestep and do not swing. This is the current Tartarus and Asphodel death: the sword lights the barrel that was in the doorway. Needs the breakable's name, which the bridge does not send yet, so the export in item 2 is the other half of the same change.
2. Export hazard class on the breakable row (S). Name, position, and `fusing` from `FuseActivated`. Keep pots as breakables. Move `DartTrapEmitter` out of the enemy list. No hidden timers.
3. Damage-by-source log (S). One reward-channel record per hero hit, as in section 3.3. Until this exists, trap and lava deaths cannot be counted apart from foe damage.
4. Lava reflex (S). Heuristic: if `onLava`, dash off before the attack branch. The ramp is what kills, and dash invulnerability does not stop it. Asphodel is the second biome on every clear.
5. Plate and axe standoff (M). If the nearest armed `SpikeTrap` or `AxeTrap` is inside 120 or 160, step out before attacking the nearest foe. Axes are 30 damage on a 0.3 s tell. This is the Styx survival rule, and it is the same code as the Tartarus spike rule.
6. HP-dependent doors and a named food pickup (M). Add `RoomRewardHealDrop` to the door table and put it first under 0.35 HP, or when no Defiance remains and HP is under 0.50. Export the consumable name so food, hearts and onions are not the same pickup. Today's table ranks food at 0.
7. Projectile lanes in the policy observation (M). Copy `DartTrapWeapon`, `SawTrapWeapon` and `ArcherTrapWeapon` shots from the existing log into the vector (origin, angle, age). The heuristic then treats that line as blocked. Four nameless trap slots cannot represent a saw crossing the room.
8. Poison bit and cure pools (M). Export `poisoned` and each `PoisonCureFountainStyx` with a ready bit. Macro: while poisoned and the room is still in combat, walk to a ready pool. This is the difference between arriving at Hades and arriving there on the last pip.
9. Fountain export, and always drink (S). The exit is already locked until the drink. The agent still needs the fountain's position or it only finds it by wandering. Read spent versus full from the animation.
10. Well and Patroclus rules (S once the menus are driven). Kiss of Styx when a pip is empty and money is at least 200. HydraLite when HP is not full. At Patroclus, refill Defiance if any pip is empty, otherwise take the 30% room heal. Skip Touch of Styx on this mirror loadout. Sure Footing, when it appears on a boon card, is worth more than a small attack boon until barrels and axes are solved. That scoring belongs with the boon table, not a new system.

## 5. Open questions

- Whether a foe's projectile can start `BlastCubeFused`. `OnDamagedFunctionName` runs for every non-hero victim (`Combat.lua:805` and `:989`) with no attacker check. The wiki says only Zagreus can light a Tartarus or Asphodel barrel. Live check: let a foe shoot a barrel.
- Sure Footing and magma puddles. The wiki says the boon does not cover fireball puddles, and that it lets you stand in the river briefly. The script marks both `LavaTile` and `LavaSplash` as Neutral, so both should take the 0.40 multiplier. The "briefly" is probably just `RoundDamageDown` on the first ticks, not a real immunity. Confirm on a tile and on a puddle.
- Magma ramp versus the wiki. The wiki says magma starts at 1 per tick and that a dash resets it. The tile starts at 0 and adds 0.5, rounded down, and the window is 0.8 s with no dash-specific clear (`EnemyProjectiles.sjson:8730`). The puddle starts at 0.5. The puddle's slow modifier is 1 (no slow). The tile's is 0.5. Watch one standing tick sequence before tuning a reward.
- `DartTrapEmitter` in `ActiveEnemies`. The Lua unit has neither `ToggleTrap` nor `HideHealthBar`, so the bridge will call it an enemy if the game registers it. Confirm with one dumped observation from a dart room.
- `PoisonPuddle` (the large rat-death pool) deals 0 and has no `StyxPoison` block. `PoisonPuddleSmall` does. If a Gigantic Vermin's big pool still poisons in game, the effect is applied somewhere this pass did not find.
- `FreezeTrapWeapon` has a 6 s freeze and no unit. Ignore until a room actually spawns it.
- Elysium's `TrapOptions` is `TrapsBiome2`, which is only `GasTrapPassive`. If an Elysium map still has fissure pads, they become smoke. Most Elysium traps are pre-placed and are not this list. Confirm on one `C_Combat` room whether any smoke vents appear.
- The Styx storage fountain. The wiki says it heals more than any other fountain. `HealthFountainStyx.HealFraction` is 0.20, the same as Tartarus and Asphodel. Elysium is 0.40. No second Styx fountain type showed up in `ObstacleData.lua`.
- Shop food's exact roll (21 to 39) is the base range. A live price tag is the drawn value and should be what a buy rule uses, once the shop screen is exported.
