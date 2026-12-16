# Enemies and bosses, as damage sources

Heat 0, no God Mode, first game only. Health, armour and damage below are the unscaled script values. Pact ranks multiply them (`EnemyHealthShrineUpgrade` +15% per rank, max 2; `EnemyDamageShrineUpgrade` +20% per rank, max 5; `EnemySpeedShrineUpgrade` +20% per rank, max 2) and are all zero on the goal run. "Lead" is the drawn wind-up before the weapon fires: `PreAttackDuration + PreFireDuration` from `WeaponData[weapon].AIData`, overlaid on the unit's `DefaultAIData` by `GetWeaponAIData` (`Scripts/EnemyAI.lua:4493`). If both are unset, `AttackOnce` uses 0.5 s (`Scripts/EnemyAI.lua:1452`). A white flash (`PreAttackEndShake`) covers the last `min(0.5, PreAttackDuration)` seconds of that wind-up. `Fuse` on the projectile is further delay after the fire, and is itself drawn when the projectile has a graphic or a reticle.

Zagreus moves at speed 540 (`Game/Units/PlayerUnits.sjson`). Enemy speeds are the `Speed` on `Game/Units/Enemies.sjson`. Damage is `DamageLow`/`DamageHigh` on `Game/Projectiles/EnemyProjectiles.sjson`. Reach is the melee polygon's furthest point, in world units. The heuristic stands at 90-180 and swings at 200 (`agent/policy/heuristic.py:15-17`), which is inside several lunges.

## 1. Scope and sources

Included: every unit in `EnemySets.EnemiesBiome1` through `EnemiesBiome4`, the mini-boss list, the five Bone Hydra bodies and their side heads, the three Furies, Theseus, Asterius, Hades, and the adds those bosses summon. Excluded: Hades II pages (Melinoe, Chronos, Typhon, the Fields of Mourning, and the wiki's Cerberus fight), traps and lava (topic D), and Pact-only Extreme Measures moves except where a number is easy to confuse with Heat 0.

Wiki pages used as the infobox check, not as instructions: Wretched Thug, Numbskull, Wretched Witch, Wretched Lout, Wretched Pest, Brimstone, Wringer, Skullomat, Wretched Sneak, Doomstone, Bloodless, Bone-Raker, Inferno-Bomber, Slam-Dancer, Burn-Flinger, Wave-Maker, Spreader, Gorgon, Megagorgon, Dracon, Skull-Crusher, Longspear, Strongbow, Greatshield, Brightsword, Splitter, Nemean Chariot, Flame Wheel, Soul Catcher, Crawler, King Vermin, Gigantic Vermin, Satyr Cultist, Snakestone, Bother, Furies, Bone Hydra, Asterius/Combat, Hades/Combat. `Cerberus/Combat` is a Hades II page (Fields of Mourning, 21,500 HP) and is ignored.

Scripts and data: `Scripts/EnemyData.lua`, `Scripts/EnemySets.lua`, `Scripts/EnemyAI.lua` (`AttackOnce`, `AttackerFireWeapon`, `StagedAI`, `SkyAttackerAI`, `CalcEnemyWait`), `Scripts/WeaponData.lua`, `Scripts/RoomManager.lua` (`SetupEnemyObject`, `ApplyEliteAttribute`), `Scripts/RoomDataTartarus.lua`, `Scripts/EncounterData.lua` (`BossHydra`), `Scripts/Combat.lua` (`DoEnemyHealthBufferDeplete`), `Game/Projectiles/EnemyProjectiles.sjson`, `Game/Weapons/EnemyWeapons.sjson`, `Game/Units/Enemies.sjson`, `Game/Text/en/HelpText.en.sjson`. Bridge: `mod/AgentBridge.lua` `Sections.units`, `docs/game_state_reference.md` (health bars, telegraphs, projectiles).

## 2. How to read a unit

| Drawn | Script | What the agent may treat as seen |
| --- | --- | --- |
| Red bar fraction | `Health / MaxHealth` | Already exported as `hpFrac`. Exact points stay in `info.enemyHealth`. |
| Armour-coloured bar | `HealthBuffer / MaxHealthBuffer` | Exported as `armorFrac`. While the buffer is above 0 the unit is stun-immune (`Scripts/Combat.lua:1101`). The break plays `ArmorBreakPresentation` and applies `ArmorBreakStun`. |
| Boss bar, no number | `Health / MaxHealth`, plus `CurrentPhase` | Exported as `hpFrac` and `phase`. |
| Yellow outline, skull or attribute icon | `IsElite`, `EliteAttributes` | Exported. At Heat 0 the Pact never rolls Blink, Frenzy, Heavy Armor, Extra Damage, Homing, Vacuum, Beams, Molten, Disguise or the rest: `EliteAttributeCount` is the Benefits Package rank (`Scripts/RoomManager.lua:3942`). The armoured "Dire" units are separate spawns with their own `HealthBuffer`. |
| Charge pose, flash, ground decal, marker on Zagreus | `PreAttackAnimation`, `PreAttackFx`, `AttackWarningAnimation`, `AIChargeTargetMarker` | Not exported. There is no `IsTelegraphing` field. |
| Shot, beam, bomb reticle | projectile `Thing.Graphic`, `ReticleGraphic`, `Fuse` | `OnWeaponFired` stores `firedAgo` on the unit, and a shot row (name, shooter pose, age) in `info.shots` only. The policy never sees it. |

`firedAgo` is the swing or the launch, which is after the wind-up. It is the punish cue, not the dodge cue. `PostAttackDuration` is how long the unit is stuck in the recovery animation.

Wiki infoboxes put the elite's `HealthBuffer` in "armor" beside the base `MaxHealth`. That pair is right for the Dire spawn (the base spawn has no armour) wherever the table below matches. Damage disagreements are listed under each region and collected at the end.

Generator `DifficultyRating` is a hidden spawn weight. Kill order below follows damage to Zagreus, not that weight.

## 3. Tartarus

Elites start at biome depth 3 (`RequiredMinBiomeDepth`). Speeds are base, then elite.

| Script id | Name | HP | Armour | Speed | Hit | Lead | Then | AI range |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `HeavyMelee` | Wretched Thug | 160 | 480 | 250 / 360 | 10, reach 320, lunge 1000 | 0.40 + 0.13 flash, pose `EnemyWretchThugAttackCharge` | fuse 0.18, recover 1.5 s | 200 |
| `PunchingBagUnit` | Wretched Lout | 210 | 310 | 320 / 400 | 8, reach 134, lunge 4000 | 0.66 flash, `EnemyWretchGluttonAttackCharge` | fuse 0.24, recover 1.1 s | 600 |
| `LightRanged` | Wretched Witch | 80 | 120 | 380 / 520 | 5, shot speed 570, range 1200 | 0.50 (elite 0.25, then 3 shots) | recover 0.5 s | 1200 |
| `HeavyRanged` | Brimstone | 60 | 90 | 380 | beam 1 per fuse 0.1 s, `TotalFuse` 2.5 s, range 840, graphic `EnemyLaserPreview` | 0.5 default | beam holds, recover 3.0 s | 700 |
| `Swarmer` | Numbskull | 30 | 50 | 300 / 600 | 3, reach 64, lunge 1800 | 0.5 flash | recover 0.5 s | 350 |
| `DisembodiedHand` | Wringer | 140 | 230 | 490 / 780 | 5, reach 117, lunge 350 | 0.3 flash | on hit, teleports onto Zagreus (`HandGrabOnHit`) | 150 |
| `ThiefMineLayer` | Wretched Pest | 40 | 60 | 400 / 425 | mine, not the toss | toss lead 0.1 s | see mines | - |
| `LightSpawner` | Skullomat | 120 | elite 500+500 | - | none | spawns 3 Numbskulls, burst every 4.5 s, max 5 alive | kill the spawner | - |

The Thug's start range is 200, the same number as `attack_range`. His hitbox then lunges to about 320. Standing in the 90-180 band means the swing is already legal. Dash sideways on the charge pose. The 1.5 s recovery is the punish, and `firedAgo` near 0 is that moment.

The Lout starts from 600 and lunges at 4000, faster than Zagreus can walk out. The 0.66 s flash is the only dodge.

Brimstone dies in a few hits (60 HP) and soaks about one point per tenth of a second for 2.5 s if you stand in `EnemyLaserPreview`. Kill it before any armoured body. The wiki's "17 total" does not come out of `Fuse` 0.1 and `TotalFuse` 2.5; treat 1 per detonation as the script value and check a full soak live.

Mines: `MineToss` spawns a `BloodMine`. Blast is 5 damage, radius 300, `FuseDuration` 1.0 s, trigger distance 225, warning decal `BlastWarningDecal`, fuse anim `BloodMineActivated` (`Scripts/EnemyData.lua:26677`). The mine has `HideHealthBar`, so `Sections.units` files it as a nameless breakable: position only, no name, no fuse (`mod/AgentBridge.lua:179`).

Skullomat is gated on one completed run (`RequiredMinCompletedRuns = 1`).

Mini-bosses, not in the normal spawn set:

| Script id | Name | HP + armour | Attacks |
| --- | --- | --- | --- |
| `WretchAssassinMiniboss` | Wretched Sneak | 300 + 700 | Stab 8, lead 0.1 s, reach 233. Three darts of 4, lead 0.2 s, shot speed 3000. Both ranges are 9999, so he fires from anywhere he can see. |
| `HeavyRangedSplitterMiniboss` | Doomstone | 850 + 1325 | Eight beams, 1.5 per fuse 0.1 s, range 3000, recover 5 s. Wiki says 2 per tick and 34 total. Script damage is 1.5. |

Threat order, Tartarus: Brimstone, Witch, Lout, Thug, Skullomat, Sneak or Doomstone if they are the room, Pest's mines, Wringer, Numbskulls. Numbskulls are 3 damage and slow; they matter when they block a dash.

## 4. Asphodel

Elites from depth 2. Bloodless variants have `HealthBuffer = 0` on the base spawn, so the bar is red until the Dire version.

| Script id | Name | HP | Armour | Speed | Hit | Lead | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `FreezeShotUnit` | Gorgon | 150 | 280 | 300 / 400 | 2, homing speed 410 | 0.3, pose `EnemyMedusaHeadFire` | `FreezeStun` 6 s: no move, no attack, no dash. Icon `StatusIconPetrified`. Elite fires 5. |
| `HitAndRunUnitElite` | Megagorgon | 1200 | 2000 | 300 | same 2 and the same stun | 0.5 | Mini-boss. Projectile is named `FreezeShotNonHoming` and its `Type` is still `HOMING`. |
| `BloodlessSelfDestruct` | Slam-Dancer | 500 | 600 | 600 / 700 | 14, radius 340 | Waits for the charge animation, about 0.8 s in live059 | The blast is placed ahead of the attacker. A reposition move does 0. |
| `BloodlessGrenadier` | Inferno-Bomber | 500 | 700 | 400 / 550 | 12, radius 280, Y scaled by 0.58 | 0.3, pose `...Attack_Charge` | `GrenadierShadow` is attached to the projectile. Cluster throws 3. |
| `BloodlessPitcher` | Burn-Flinger | 350 | 400 | 600 | 10, radius 200, homing, fuse 1.4 | 0.8-1.8 flash | Long bomb. Walk off the marker. Elite shortens the wind-up to 0.8-1.0 and adds a volley. |
| `CrusherUnit` | Skull-Crusher | 420 | elite 500+1200 | 600 / 800 | touchdown 12, radius 380 | sky jump, then shadow | `SkyAttackerAI`: launch, hidden 0.8-1.5 s, shadow fade-in 1.0 s (`CrusherShadowFadeIn`), then `FallingCrusherShadow`. Grounded for 3.5 s (elite 2.0 s). That grounded window is the kill window. |
| `BloodlessWaveFist` | Wave-Maker | 430 | 450 | 250 | 7, shot speed 150, range 1300, wide | 0.8 flash | He recoils (lunge -1200). Sidestep the wave. The policy tracks the drawn charge and the moving wave corridor through release. Elite chains a second. |
| `BloodlessNakedBerserker` | Bone-Raker | 400 | 325 | 400 | 7 per swing | 0.5 opening flash, then brief combo poses | Up to six swings plus an ender (`WeaponCombo` on `BloodlessMeleeBerserkerCombo1`). Dodge the first flash and try a terrain-checked dash on the drawn PreFire2 follow-up. AI range 500. |
| `BloodlessNaked` | Bloodless | 310 | 250 | 350 | 9, reach 219, lunge 1800 | 0.42 + 0.1 flash | AI range 170. Wiki base damage 11. |
| `SpreadShotUnit` | Spreader | 150 | 225 | 380 | 5, five shots, shot speed 450 | 0.25 (elite 0.5, then a burst) | Mini-boss `SpreadShotUnitMiniboss` is 425+850 and fires radial, cone or cross patterns of the same 5. |
| `RangedBurrower` | Dracon | 120 | 180 | 0 (burrow) | 7, homing speed 550 | 0.3, plus a burrow move | Stays put. Elite fires 3. |

**Slam-Dancer.** `Scripts/WeaponData.lua` (`BloodlessGrenadierDive`) waits for
the visible charge animation and specifies `FireDuration = 0.32`. The weapon in
`Game/Weapons/EnemyWeapons.sjson` has `BarrelLength = 150`. Its projectile
inherits the lob's Y scale of 0.58, with `DamageRadius = 340` and an
immediate fuse in `Game/Projectiles/EnemyProjectiles.sjson`. At the bank,
project the blast ahead of the charging enemy towards Zagreus, with extra
lateral clearance for re-aiming. Use the observed release facing for the
short follow-through. Start with a dry walk that improves clearance and use
a certified dash when a late charge or blocked walk makes it worthwhile.

**Death lob.** `BloodlessSelfDestructDeathLob` inherits the vertical
`BloodlessPitcherDeathLob` projectile, with `LaunchAngle = 90`, a 200-unit
radius scaled by 0.58 on Y, and detonation on touchdown. The 0.05 s start
delay and the nominal (`2 × 1300 / 3500`) s flight give about 0.79 s.
live059 episode 39 shows an airborne lob after each of the first two kills.
The bridge drops the enemy row. Use the last seen position of a Slam-Dancer
whose health bar was at most one quarter when it disappeared. Retain the
padded blast for 0.95 s and let the other live cues constrain the escape.

**Spreader.** `Scripts/EnemyData.lua` (`SpreadShotUnit`) gives
`PreAttackDuration = 0.25` and holds the firing bearing. In the weapon
definition the barrel is 70 units and `ProjectileAngleOffset = 25` for five
pellets. The `SpreadShotWeapon` projectile moves at 450 units/s for up to
1,600 units (about 3.56 s). live059 episode 1 shows the purple fan spreading
across the bank. The visible facing of the first Spreader was 264.2° through
release at frame 736, consistent with a southward fan towards the hero.
Remember each released bearing and score the near-term travel of all five
pellets. A safe bank pulse or crossing can still proceed between volleys.
The elite inherits the same five-pellet weapon and charges for 0.5 s.
`Scripts/EnemyData.lua` sets three fire ticks 0.3 s apart. The policy tracks
each visible release. The mini-boss uses distinct firing patterns.

Threat order, Asphodel: Gorgon and Megagorgon (a 6 s petrify ends the room), Slam-Dancer, Inferno-Bomber, Burn-Flinger, Skull-Crusher while the shadow is out, Wave-Maker, Bone-Raker, Spreader, Bloodless, Dracon. Wiki Inferno-Bomber damage 14 is the Slam-Dancer's dive. The lob is 12. Wiki Gorgon and Megagorgon damage 1; the projectile is 2, and the stun is the real hit.

## 5. Elysium

Elites from depth 3. These are the first units that take a real number of seconds to kill.

| Script id | Name | HP | Armour | Speed | Hit | Lead | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ShieldRangedElite` | (crystal) | 350 | 350 | 380 | 0 | 1.05 flash | Pulse radius 650 makes other foes invulnerable for 5 s (`ShieldRanged` effect), cleared when the crystal dies. It self-destructs if it has no allies. Kill it before the pulse. |
| `ChariotSuicide` | Flame Wheel | 60 | 60 | 200 / 250 | 19, reach 179 | 0.5, pose `SuicideChariotAttackCharge`, flash | Same ram as the chariot. 60 HP, so one combo, but missing the sidestep is 19. |
| `Chariot` | Nemean Chariot | 1100 | 700 | 300 / 400 | 19, reach 179 | 0.5, pose `ChariotAttackCharge`, flash and shake | `RamRecoverTime` 2.0 s after the ram (`Scripts/EnemyData.lua:3162`). Setup distance 400. Sidestep the flash, hit during the stop. Wiki writes 18-19; the projectile is 19. |
| `ShadeSpearUnit` | Longspear | 850 | 500 | 500 / 700 | thrust 15, shot speed 6000, range 450 | 0.5 flash, pose `ShadeSpear_PreAttack` | AI range 230. The spear is too fast to dodge on reaction after it leaves. Dash on the pose. Leap is a gap-closer. Elite chains a second thrust. |
| `ShadeSwordUnit` | Brightsword | 700 | 400 | 500 / 575 | slash 10, reach 264, chains; overhead 13 | 0.42 + 0.1 flash | Also a side dash (lunge 2000, no damage projectile). |
| `ShadeShieldUnit` | Greatshield | 650 | 550 | 250 / 350 | slash 9, reach 300, lunge 2100; hunker shot 13 | slash 0.55 flash; hunker 0.35 | Slow. Elite chains into a spin. The shield blocks from the front (inferred from the facing and the wide melee; confirm live before coding a backstab rule). |
| `ShadeBowUnit` | Strongbow | 450 | 350 | 650 | 10, shot speed 3000, range 1200 | 1.35-1.8 plus 0.5 pre-fire | Marker `ShadeBowTargetMarker` is drawn on Zagreus. Leave the marker. Elite fires 3, super-elite 9. |
| `SplitShotUnit` | Splitter | 250 | 345 | 320 | orb 10, then 10 shards of 5 | 0.5 | `SpawnOnDeath` after the orb dies (fuse 2.1 s or on impact). Elite fires 3 orbs. |
| `FlurrySpawner` | Soul Catcher | 1100 | elite 2000+2400 | 315 | 18 homing pellets of 3, speed 200, fuse 15 | 1.0 flash | Pellets are slow. The body is the target. Elite is the Elysium mini-boss, recover 4 s instead of 5.5 s. |

Threat order, Elysium: the shield crystal if it is up, Flame Wheels (free damage if ignored), Longspear, Brightsword, Chariot when it flashes, Greatshield, Strongbow (the marker makes him the safest ranged foe), Splitter, Soul Catcher.

## 6. Styx

| Script id | Name | HP | Armour | Speed | Hit | Lead | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `SatyrRanged` | Satyr Cultist | 1300 | 1100 | 600 | dart 1, shot speed 2000, range 1000 | 0.8, pose `SatyrRangedAttack_Start` | Applies `StyxPoison`: amount 1, cooldown 0.13, duration 8 s, max 10 stacks, first tick after 0.5 s, icon `PoisonStatusFx`. Stacks do not refresh the duration. Elite fires 3. |
| `SatyrRangedMiniboss` | (mini-boss) | 1300 | 2500 | 600 | same dart | 0.35, then 5-7 shots at 0.07 s | A room of this is a poison stack, not a damage race. |
| `HeavyRangedForked` | Snakestone | 850 | 650 | 380 | beam 2 per fuse 0.1 s, range 1300 | 0.5 default | 3 beams, elite 5, mini-boss 12 and 4500 armour, range 1800, recover 5 s. |
| `ThiefImpulseMineLayer` | Bother | 500 | 500 | 400 / 500 | 25, radius 410, scaled 0.85 by 0.4 | 0.1 | Lob, `ReticleGraphic = BlastWarningDecal`. Mini-boss throws 6 and has 2500 armour. |
| `RatThug` | Gigantic Vermin | 1600 | 1400 | 390 | bite 25, radius 210 | 0.5 flash, pose `EnemyRatThugAttackBite_Start` | Also a poison shake (projectile damage 0; the pools are the poison). Mini-boss armour is 5500 and the shake throws 25-35 pellets. |
| `Crawler` | Crawler | 1 | - | 750 | 3, short reach, stun 0.2 s | 0.25 | One hit kills. Speed 750 is above Zagreus. Swing as they close. |
| `CrawlerMiniBoss` | King Vermin | 12000 | - | 750 | ram 22, reach about 130 | 1.5 flash, fx `CastDustBullRushLeft`, then lunge 3000 | `IsBoss`. Also howls out Crawlers and reburrows. The 1.5 s dust is the dodge. He is a boss bar. |

(Inferred) one Satyr stack, if `Cooldown` is the tick, is about 1/0.13 over 8 s, near 60 damage, and ten stacks overlap. That is why a Cultist outranks a 1600 HP vermin. Confirm the tick live before putting 60 in a reward weight; the fields themselves are the script.

Threat order, Styx: Satyr, then a Snakestone that has started a beam, then Bother grenades (walk off `BlastWarningDecal`), then Vermin, then Crawlers as free hits. In a mini-boss room the mini-boss is the room; the fodder (`EnemiesBiome4MiniBossFodder`) is Crawlers, Vermin, Satyrs, Snakestones and Bothers.

## 7. Bosses

Stage changes go through `StagedAI` (`Scripts/EnemyAI.lua:4217`). `EquipWeapons` adds. It does not clear the old set unless `UnequipWeapons` says so. `BossStageTransition` sets the boss invulnerable and plays the transition animation (`Scripts/RoomEvents.lua:1851`). Damage during that animation is wasted. Thresholds are fractions of the current bar.

### Megaera first

Until 6 kills on `Harpy`, the Tartarus boss room is `A_Boss01`, encounter `BossHarpy1` (`Scripts/RoomDataTartarus.lua:294`). `A_Boss02` and `A_Boss03` both require `RequiredKills = { Harpy = 6 }`. The agent will fight Megaera many times before it sees anyone else.

`Harpy`, display name "Megaera, the Fury". HP 4400 (Extreme Measures 1 raises it to 4800; not this run). Speed 600. No armour. Boss bar.

| From | Added move | Damage and tell |
| --- | --- | --- |
| 100% | `HarpyLunge`, `HarpyWhipWhirl` | Lunge 13, projectile range 700, lead 0.82 s, pose `FuryLungeCharge`, AI range 600, recover 1.2 s. The hitbox rides on her and is offset: X -30 to 125 along her facing, Y -50 to 150 across it (live032 hits sat on the +Y side). Her facing in the pose is the lunge axis (153 of 154 live032 lunges). Whirl 15, radius 550, lead 1.0 s, pose `FuryWhipWhirlCharge`, only if Zagreus is within 600, recover 0.3 s. |
| 75% | one of `HarpyLightning`, `HarpyBeam` | Lightning: 5 waves, 3-4 circles each, 9 damage, radius 300 (scale Y 0.5), fuse 0.75 s, graphic `FuryHellfirePreviewDecalDark`. Beam: 15 bursts at 0.25 s intervals, each with five 4-damage projectiles 35° apart. Speed 800, projectile range 2,000, AI engagement distance 1,200. The `FuryBeamCharge` pose lasts 0.5 s, then every tick re-aims the fan at the hero (`AIAngleTowardsPlayerWhileFiring`, `EnemyAI.lua:2380`). Barrel 90, spread 5°, and she is rooted while firing (`RootOwnerWhileFiring`). |
| 50% | `HarpySpawns` | 6 adds from the Tartarus pool (Thug, Witch), max 5 alive. Lead 0, fire 0.5 s. |
| 25% | the lightning or beam she did not roll earlier | She now has both. |

Plan:

1. Use the facing during the lunge pose to leave the offset lunge box (about -78 to 875 along and -75 to 200 across, with the hero's footprint). Keep moves out of it for the rest of the charge plus a 0.35 s release, to a game time fixed from the pose samples. In live032 the launch came 0.81-0.83 s into the charge, and hits came 0.03-0.23 s after launch. Attack from a clear position in reach. Move outside 550 for the whirl.
2. Lightning circles exist only after `OnWeaponFired`. The decal is the tell, for 0.75 s. The shot log records the shooter, not the circle. Exporting the decal position is the missing piece (section 8). Since handoff 091 the env passes drawn, on-screen circles to the policy and the heuristic steps or dashes out of them ([gates](lightning_warnings.md#session-071-gate-measurements)).
3. Beam volley: the fan follows the hero, so her pose-time facing says little about where later shots go. She keeps turning between ticks, and in live032 her facing after a launch was off the shot by a median of 5° (p90 14°). Keep the fans already fired, each a wedge between her facings at the decisions either side of the tick (ticks timed from the pose), as travelling hazards, and step off the line through the hero just before each tick. Walking clears a re-aimed centre shot from about 170 units out; closer, only a dash does. Between ticks she is rooted, so swing from a clear spot.
4. Adds are Thugs and Witches. Kill a Witch that is shooting. Leave Thugs if Megaera is in a 1.2 s lunge recovery; she is the bar.
5. She is invulnerable during `FuryShieldedStart`. Stop spending the call and the cast on that animation.
6. `firedAgo` on her, plus the 1.2 s lunge recovery, is the attack window. Two or three sword hits, then leave before the next charge.

Geometry sources are `Scripts/WeaponData.lua:4432,5507`,
`Game/Weapons/EnemyWeapons.sjson:3453` and
`Game/Projectiles/EnemyProjectiles.sjson:6327,6913`. Meg's fan is a set of
travelling projectiles. The heuristic reconstructs each fired fan from her
facing and the pose timing, and scores where those projectiles can be over
the next decision. Its clock is the elapsed bridge frames the env passes
with each step (`elapsed_frames`). The seconds per frame are calibrated
from visible pose ages: in live032 a frame was 0.052-0.054 s, not 0.05,
and the bridge interval can change. Ticks are timed from the pose age at
the charge samples. The walk checks are sized to 540 units/s times the
lower median of the last five decision lengths in the room. If Meg is
missing from one observation, the shots already fired keep their lanes.

Alecto (`Harpy2`, 4600 HP, enrage multiplies her waits by 0.65) and Tisiphone (`Harpy3`, 5200 HP, speed 850, lasso reach about 1100 into a lunge) use the same stage machine with their own weapons. Build them after Megaera is consistent. Their Extreme Measures HP (4900 and 5600) is not Heat 0. What the session 070 deaths actually took is in the Tisiphone section below.

#### Alecto rage blasts and chase lightning

`AlectoRageBuild_Start` chains to `AlectoRageBuild_Loop`
(`Game/Animations/CharacterAnim_EnemiesBosses_Furies.sjson:6444–6445, 6610–6622`).
In live069, frame 103721 showed the start pose at age 0.01 s and counted
a failed native `Loop` read. At frame 103722, 49 ms later, the pose cue
was gone and the first `HarpyBeamAlecto` shot and Alecto's `firedAgo` both
read 0.05 s. `AttackOnce` draws the configured rage start pose, then
launches `HarpyBuildRageBlast` as auxiliary fire. The engine chains the
start into the loop. The failed read had left the cue without a recognised
continuation, so the fire hook treated the blast as a release.

In live070b, frames 16034, 16265 and 16634 each introduced a
`HarpyBeamAlecto` shot and a `loopReadFailed` increment. None exported the
pose or counted a fallback. The macOS loader stores `ChainTo` as an
interned animation ID, while `GetBaseDataValue` reflects it as a string.
The previous bridge accepted the resulting string as a successor name
and queried `Loop` on it. The failed lookup left the auxiliary shot free
to clear the cue before the first observation.

The bridge uses the shipped start and loop pair for Alecto. The draw
hook supplies the start of the cue, and a replacement, stop or change
of the current main graphic ends it. `HarpyBuildRageBlast` preserves that
pose and its original age. The policy keeps its 235-unit close-range
escape zone for 3.4 game seconds from the start of the pose.

At normal speed, compare consecutive samples against a room clip of a
full rage build and an early interruption. Check that `windup.ago` keeps
increasing during the loop and that the cue ends when the graphic
changes. In `info.windupDiagnostics`, `loopFallback` counts use of the
shipped pair at the draw and `loopObserved` counts samples of the loop
graphic. Alecto's draw should add no `loopReadFailed` or `loopResolved`
entries. `rageGraphicChanged` lists, comma-separated, each distinct graphics
name that ended a rage cue under native polling in the room. `graphicReadFailed` indicates the draw and stop hooks are
carrying the cue lifetime. `info.shots` records projectile launches and
the hit and damage ledgers record weapon names for attribution.
`WeaponData.lua` gives the rage blast five volleys 0.75 s apart,
and `EnemyWeapons.sjson` gives each volley ten spokes. The final 0.4 s allows
the last volley to leave the close-range zone. At the closest overlaps,
multiple spokes can hit at once. If the policy has an escape heading, it
releases sword attacks and specials within the rage zone or within 95 units
of Alecto during ordinary close combat. With no sampled rage pose, the
existing 120-unit spacing still supplies the escape heading. The shared
guard still checks traps, fuses and mapped terrain.

Chase lightning accounted for 315 raw damage in five post-058 deaths.
Both lightning variants use `HarpyLightningAlecto`, which inherits the floor
ellipse and 0.75 s fuse from `HarpyLightning`. A future response needs the
centre and elapsed age of every on-screen decal, for both variants, verified
against the actual appearance and detonation. The policy could then walk
along the short axis when there is time and use its joint dash check near
release, including overlapping circles and trap-safe landings. The bridge's
diagnostic ledger accounted for the ordinary variant's 18 hits in those
fights. The enraged variant dealt 17 hits while its warning source was
suppressed. The bridge handles the first equip counter for that source
and keeps the exported decals in the diagnostic log. See the
[lightning warning checks](lightning_warnings.md#live-check). The saw
departure guard uses its charge pose. Its
subsequent homing path needs on-screen projectile positions.

Since handoff 091 both chase variants reach the policy once the ring is
drawn (0.30 s, the strict gate) and on screen, and the heuristic steps or dashes out of them
([gates](lightning_warnings.md#session-071-gate-measurements)).

#### Tisiphone, session 070

`Harpy3` opens with `HarpyWhipLasso` and `HarpyWhipCombo1`, and the first stage also rolls `HarpyLightningLine` or `HarpySlowBeam360` (`Scripts/EnemyData.lua:15276`, `:15293`). The 0.66 and 0.33 thresholds are later transitions, including the arena shrink. Heat 0 damage on the hits below matched the projectile values with no mitigation.

In live070b (sword, 96/150, one Death Defiance) the raw ledger was 174, of which 171 removed HP. The ring (`HarpySlowBeam360`, 4 a hit) was 40 of that and the killing hit, two orbs at 61.7 game seconds that took the last 6 HP. The whip chain was 72, the lunge's side beams (`HarpyLungeSurgeBeam`, projectile `HarpyBeamTisiphone`) 28 and the blow that spent the Death Defiance, the lasso 21, and the lunge body 13. Lightning circles were published five times and hit nothing. Boss bar ended at 0.43.

In live070d (sword, entered on 7/175) the raw ledger was 105, of which 95 removed HP. The first circle (`HarpyLightningLine`, 9) spent the Death Defiance. After the 88 HP revive the whip chain was 71 and `HarpyWhipCombo3` (11, radius 450) was the killing hit at 21.7 game seconds. One lasso and one side beam added 7. Boss bar ended at 0.67. This was not a full-HP fight.

Cues, from the observation log:

- `TisiphoneWhipLassoCharge` is drawn (`CharacterAnim_EnemiesBosses_Furies.sjson:2605`) and was in `obs` for the whole 1.0 s before every lasso hit. In session 070 the heuristic had no case for it, and the agent stood and attacked. The hitbox graphic is `null`. The 0.75 s root plays `ZagreusStun` and is not an observation field. In the 0.75 s after each live070b lasso the hero moved 8 to 36 units.
- `Fury3BeamCharge` is drawn (`:1223`) and was in `obs` through every combo opener (still showing after 0.55 s, ages up to about 0.8 s). It is also the ring's 0.5 s charge, and those charges disappeared by age 0.50. Before 085 the heuristic only special-cased Meg's `FuryBeamCharge`, so it ignored both. Ring hits then arrived 1.1 to 2.1 s after the pose ended, with no wind-up in `obs`. The green orbs are on screen. Their positions are only in the logging-only shot list.
- `Fury3LungeCharge` is drawn (`:670`). Before 086 it was a generic 1200-reach sidestep. It was in `obs` before the side-beam hits and the one 13-damage lunge, and the agent did move: the sidestep carried him across her line, which is where the side beams go. The side beams are the drawn `FuryBeamEmitterTisiphone` projectiles fired with the lunge, not the lunge box.
- `HarpyLightningLine` has no pre-attack pose (`Scripts/WeaponData.lua:6688`). The decal `FuryHellfirePreviewDecalDarkTisiphone` is drawn. Each of the three live070d hits had a logging-only `HarpyLightningTisiphone` row at age 0.70 to 0.75 s inside the 300 by 150 damage ellipse. That list is not in `obs`. Since handoff 091 the env passes rows aged 0.35 s or more with an on-screen centre to the policy, and the heuristic steps or dashes out ([gates](lightning_warnings.md#session-071-gate-measurements)).

Ring geometry (handoff 085). `HarpySlowBeam360` fires three ticks 0.9 s apart, start to start (`FireTicks = 3`, `FireCooldown = 0.9`, `Scripts/WeaponData.lua:5743`). Each tick launches 36 orbs one at a time, 0.025 s and 10 degrees apart (`ProjectileInterval`, `ProjectileAngleOffset`, `Game/Weapons/EnemyWeapons.sjson:3473`), so a tick takes 0.875 s and is a spiral rather than a solid ring. In the shot ledger the first orb of a tick leaves along her facing about 0.03 s after the last charge sample, and she does not move while firing. Fitting the eight live070b ring hits against orbs turning clockwise (decreasing angle) from her facing put each hit within 14 to 78 units of a predicted orb, against 69 to 235 units for the other sense. The hits all came from the first few orbs of a tick, the ones aimed near where the hero stood when she started the charge. Inside about 460 units, neighbouring orbs are closer together than one orb plus the hero, so there is no gap to stand in there.

What the heuristic does (085): while `Fury3BeamCharge` is drawn it keeps 520 units from her (combo3's 450 radius plus the hero) and holds fire. A charge last sampled at 0.50 s or later keeps that disc for 1.6 s after it ends, and the short combo2 charge for 0.8 s. A charge last sampled between 0.35 and 0.52 s starts the reconstructed ring: each orb's path over the next decision, from her position and facing at the charge, plus the 460-unit core until the last tick's orbs have passed it. `TisiphoneWhipLassoCharge` is a sidestep cue out to 1100. Because she tracks the hero through the charge, the hero walks across her line and dashes only once the pose is 0.75 s old. Proposal 5 (lightning centres) from handoff 084 is still open.

Whip lunge (handoff 092). Combo1 and combo2 are not a stationary circle. Both use one attached trapezoid, 460 forward and 210 to either side at the far end, with a null graphic (`EnemyProjectiles.sjson`, the `HarpyWhipCombo1` points; combo2 inherits it). She stands still through `Fury3BeamCharge` and does not turn (`AITrackTargetDuringCharge` is unset). In the session 070 and 071 fights she then travelled 410 to 610 units along that facing in the next 0.4 s, and the box travelled with her. Backing straight away stays on that line, so a hero already near 520 still took combo1. Combo2 aims once more and lunges again. Combo3 does not aim (`SkipAngleTowardTarget`); it is the 450-radius burst about 0.55 s after the short charge. The fire pose `Fury3WhipWhirlFire` is drawn and is not in `obs`.

What the heuristic does (093): during `Fury3BeamCharge` the 520 disc is joined by the slash corridor along the facing she shows (230 to either side, 1100 long), and the step is scored by the walk out of both, so from the first sample the hero leaves her line while still gaining distance. Among equally good headings the one farther from her wins. Until the age rules the ring out (0.52 s), inside the 460 ring core every step gains distance from her, and from outside it no step ends in it. While the dash would recover before combo2's charge can show (1.0 s after the long charge's, the earliest of 31 chains measured in sessions 070 and 071), the charge may dash: every landing (0.75, 1.0 and 1.3 of the dash) keeps that ring rule, and the landings leave the slash corridor if any heading's do, ranked below clearing every other hazard (lightning, for one). Later in the charge, and in the 1.6 s hold after a long one, the hero walks. The corridor is kept for 0.5 s after the charge, through her lunge. A charge within 1.3 s of a long one, sampled at 0.14 s or younger (combo2's charge was last seen at 0.09 s at most), is combo2: its zone adds the 470 burst anywhere along a 610 lunge on the new facing, and the hero dashes off that line if the dash is ready (walks otherwise) and keeps walking off it through the 0.8 s hold that covers combo3. In a closed-loop counterfactual on sessions 070 and 071 (handoff 093 Report, round 2) the hero cleared 37 of the 55 whip hits (357 of 519 raw), against 20 (197) for the 085 policy. He was inside the ring core at the ring's start on 5 of 21 ring-length charges, against 1 for the 085 policy, whose early dash went straight out.

Side-beam geometry (handoff 086). The lasso chains into `HarpyLassoLunge`: `Fury3LungeCharge` for 0.7 s with her facing fixed (`AITrackTargetDuringCharge = false`, `Scripts/WeaponData.lua:4884`). On release she lunges along that facing (`SelfVelocity` 4000) and starts the dumb-fire `HarpyLungeSurgeBeam` (`DumbFireWeapons`, run by `DumbFireAttack` in `Scripts/EnemyAI.lua`): 8 ticks (`FireTicks = 8`, `FireCooldown = 0.02`), each two `HarpyBeamTisiphone` beams at +90 and +270 degrees to her facing (`ProjectileAngleStartOffset = 90`, `ProjectileAngleOffset = 180`, `Game/Weapons/EnemyWeapons.sjson:3483`), speed 800, range 2000, 4 damage (`HarpyBeam`, `EnemyProjectiles.sjson:6913`). Each tick fires from where she is on the lunge. In the shot ledger the origins were 97 to 105 units apart (about 0.025 s at her lunge speed), the first at her charge position, the eighth about 707 units along her line. So the beams form two walls, one each side of the lunge line, spanning her start to about 707 units ahead, moving outwards at 800. A wall outruns a walk or a dash sideways. The ways out are behind her start or past the far end of the walls, off the lunge itself (she travelled 986 to 1381 units on an unblocked lunge). All eight hits (seven in live070b, one in live070d) were 27 to 382 units along her line and 168 to 410 to the side, 0.22 to 0.50 s after the release, within 40 units of the rebuilt beam front (the hit ledger lags a frame). The "distance 900 and more" in the 084 table is to where she ended, not to the beams. The ring has a conditional side volley (`RageDumbFireWeapons`, `Scripts/WeaponData.lua:5756`). It can fire only if Tisiphone is enraged at release (`Scripts/EnemyAI.lua:1565`). The installed Heat 0 encounter defines no Tisiphone rage trigger. Her 66% and 33% thresholds lead to shielded arena transitions (`Scripts/EnemyData.lua:15288–15348`, `Scripts/RoomPresentation.lua:5160`). Alecto has a separate rage meter and permanent enrage (`Scripts/EnemyData.lua:13148–13162, 13259–13266`). See handoff 087.

What the heuristic does (086): the generic sidestep no longer runs for her lunge. From the first `Fury3LungeCharge` sample it scores the lunge box (HarpyLunge's, as for Alecto, with the front at 1550) until 0.35 s after the release, and the walls tick by tick (round 2): tick i fires 0.025 s after the one before, from 101 units further along her line unless she is seen stopped short, so a point is threatened only by the bands (padded by 55) it lies in whose beams have not yet passed its distance from her line. Until she is seen after the release, any tick may have fired from anywhere between her start and its unblocked origin; each sighting narrows that. Inside the walls, the escape is ranked by the time to spare walking out past either end of the bands before their beams arrive, so late in the charge the far end, whose beams fire up to 0.175 s later, can win over the back. Both zones are urgent from the first sample, so a dash out is allowed early: her facing does not change during the charge. The walls are scored only while a band still to pass is within reach of a candidate step (the longest dash landing or the walk guard), and while they are, a route heading that earlier failed to move the hero gives way to the nearest heading the guard verifies instead of a hold (round 3).

A weapon-total scan of the other heuristic logs (sessions 058, 059 and 069) has the same sources. The ring is the usual largest, and lightning is the largest in two 059 deaths. Those fights were not joined to inputs. Cardinal lightning and the support sisters did not appear in the two session 070 fights.

### Bone Hydra

`BossHydra` picks one immortal body (`Scripts/EncounterData.lua:3736`): dart, lava, summoner, slammer or wave. All five have 6000 HP, speed 1500, and the same lunge: 16 damage, reach 229, lunge speed 8000, lead 1.5 s, flash, pose `EnemyHydraLungePreAttack`. The slam projectile is 0 damage. Side heads are 410 HP + 410 armour, two types, and they are not the variant that was chosen as the body. Killing the body wipes the room (`WipeEnemiesOnKill`).

Stages at 66% and 33% play `EnemyHydraTaunt` and add an untethered lunge. The body's extra weapon:

| Body | Extra |
| --- | --- |
| Dart | 5 homing darts of 7, speed 550 |
| Lava | 3-4 lobs of 5, radius 200. The puddle is the hazard. |
| Summoner | adds, plus `HydraCrusher` 12, radius 380, falling (`SKY`) |
| Slammer | more slams (0 on the projectile) |
| Wave | roar, 3-5 waves of 11, shot speed 300, lead 1.1 s, pose `EnemyHydraRoarPreAttack` |

Plan: the 1.5 s lunge flash is a sidestep, then hit the head while it recovers (0.25 s on the lunge itself; the slam's recover is 3 s). Kill a lava or wave side head when it starts its pose. Dart heads are chip. The summoner's falling crusher uses the same "leave the shadow" rule as the Skull-Crusher. The body is the clear condition, so go back to it once the dangerous head is down.

### Theseus and Asterius

Same room. Theseus 9000 HP, speed 300. Asterius 14000 HP, speed 475. No armour at Heat 0. (Extreme Measures 3 is `Theseus2` 12000 and `Minotaur2` 16000.)

Theseus, until 50%: spear throw 20, shot speed 4000, lead 1.35-1.8 s, marker `TheseusSpearTargetMarker` on Zagreus, then the spear returns; spin 17, radius 400, lead 0.6 s, fx `TheseusSpinPreview`. At 50% he runs `TheseusGodAI` once: the god is one Zagreus has not taken this run (`SelectTheseusGod`), the pose is `Theseus_WrathStart`, and the circles use `TheseusGodPowerPreviewDecal_<God>`. The Zeus bolt is 10 damage, radius 250, fuse 0.75 s, 30 ticks at 0.15 s. He then keeps that god's passive. Duo throws with Asterius cancel if the partner is dead.

Asterius from the start: axe combo 18, reach about 380, lead 0.8 s, pose `MinotaurAttackSwings_PreAttack`, and it chains. Bull rush: lead 0.7 s, pose `Minotaur_BullRushCharge`, then a speed buff and `MinotaurBullRushRam` for 23, cleared when he hits something. Stages at 50% and 20% are taunts, not new weapons.

Plan: kill Asterius while Theseus is still above 50%. The spear marker and the spin preview are slow tells; the bull rush is the one that kills. Dash perpendicular to the rush, not along it. Once Asterius is down, Theseus's duo moves drop out, and his god call at 50% is a decal test on an empty arena. Leave every `TheseusGodPowerPreviewDecal`.

### Hades

`Hades`. HP 17000 per bar, two phases at Heat 0 (`Phases = 2`). Speed 600. Extreme Measures 4 is a third phase at 22000 and is out of scope, including `HadesCerberusAssist`. There is no Cerberus boss on this run. The companion and the House dog are not enemy damage.

Phase 1, bar of 17000:

| Band | Kit |
| --- | --- |
| 100-66% | Invisibility (pose `HadesBattleInvisibility`, fade out 1.0 s, fade in 0.3 s, reappear anim `HadesReappear`), bident strike 30 (lead 0.35 s, lunge 1500, AI range 350), spin 40 (radius 600, lead 0.6 s, fx `HadesSpinPreview`), cast 25 homing (lead 0.5 s, shot speed 1250). |
| 66-33% | Invulnerable transition, then `HadesSpawns`: up to 6 super-elite adds, difficulty budget 500, pose `HadesBattleSpawn_Start`, lead 0.65 s. |
| 33-0% | Same spawns, plus a bident combo. |

Phase 2 refills the bar (`HadesPhaseTransition`, vfx `HadesFlameAura`). He drops invisibility and the plain strike, and gains:

| Band | Kit |
| --- | --- |
| 100-50% | Cast beam: lead 2.0 s, pose `HadesBattleCastBeam_Start`, flash, then 20 damage per fuse 0.1 s for `TotalFuse` 3.0 s, range 2200, graphic `HadesLaserPreview`. Also a wrath (circles on fixed map points, lead 0.6 s) and an arc combo. |
| 50-0% | Permanently enraged (waits times 0.8). The beam becomes the 360 version. A mobility combo. |

The adds are the super-elite rows of `EnemiesHadesLarge` and `EnemiesHadesSmall` (armour in the thousands, the same moves as the region tables). Max 6. They are a screen hazard. The bar is Hades.

Plan: phase 1 is the bident (sidestep on the 0.35 s pose) and the spin preview (leave the circle). When he vanishes, he is not a target; the reappear anim is the moment to face him. Do not chase adds. Phase 2's beam is the run-ender: 2.0 s of charge is enough to be off the line before a 20-per-tick laser. Dash across the beam once and stay off it. The 360 version means leave melee range for those 3 s.

### Charon

Robbing the shop spawns `Charon`, 16500 HP, speed 1000, with a 50-damage back swing and radial pushes. He is optional. The macro should not take that fight on a clear attempt.

## 8. For the agent

### Perception

Already exported, and enough to act on: `name`, position, `angle`, `hpFrac` or `armorFrac`, `boss`, `phase`, `elite` and `eliteAttrs`, `firedAgo`, line of sight when the engine returns a boolean. Boss fraction and phase are the stage keys above. `firedAgo` near 0 means the recovery window has started; pair it with the recover column.

Not exported, and drawn:

| Tell | Where it is drawn | Script fields | Why it is first |
| --- | --- | --- | --- |
| Melee charge pose and white flash | On the unit, before `OnWeaponFired` | `AIData.PreAttackAnimation`, `PreAttackEndShake`, `PreAttackDuration`, `PreFireDuration` | Thug, Lout, Bone-Raker, shades, Megaera's lunge and whirl, Asterius's axe and rush, Hades's bident. `firedAgo` is late for all of these. |
| Ground circle during `Fuse` | Projectile graphic, after the fire | `Thing.Graphic` plus `Fuse`, `DamageRadius` | `FuryHellfirePreviewDecalDark` (0.75 s, radius 300), `TheseusGodPowerPreviewDecal_*`, `HadesSpinPreview`, `TheseusSpinPreview`. |
| Marker on Zagreus | Attached to the hero | `AIChargeTargetMarker` | `TheseusSpearTargetMarker`, `ShadeBowTargetMarker`. |
| Bomb reticle | Landing point | `ReticleGraphic = BlastWarningDecal` | Bother and its mini-boss volley. The decal and damage footprint need separate measurements. Inferno-Bomber lobs and clusters attach `GrenadierShadow` instead. |
| Mine | The mine unit | `FuseWarningAnimation`, `FuseDuration` 1.0, `FuseWarningWeapon` | `BloodMine` / `ImpulseMine`. Today they are nameless breakables. |
| Beam | The beam itself | projectile `Type = BEAM`, `Range`, `Fuse`, `TotalFuse` | Brimstone, Snakestone, Doomstone, Hades cast beam. The graphic is both the tell and the hit. |
| Skull-Crusher shadow | Under the landing spot | `PreAttackFx = FallingCrusherShadow`, `ShadowAnimationFadeInName` | 1.0 s fade-in, then the 3.5 s grounded punish. |
| Petrify and poison icons | On Zagreus | effect `FrontFx` | `StatusIconPetrified`, `PoisonStatusFx`. Visible status, not an enemy field. |

The bridge records draw calls at `SetAnimation` / `CreateAnimation` inside `AttackOnce` (`Scripts/EnemyAI.lua:1428–1440`) and projectile spawns for `Fuse` graphics. Matching stop calls and ordinary weapon fire clear the wind-up. Alecto uses the shipped animation pair without reading `ChainTo`. `GetAnimationName` checks the current main unit graphic and still needs a live check. An unavailable graphic read leaves the existing draw and stop hooks in control. The policy times the pose from its recorded draw.

`enemy.WeaponName` is the weapon he has selected, including between swings, so it is not by itself a tell.

#### Spawn circles (handoff 071)

An encounter spawn (`HandleNextSpawn`, `Scripts/RoomEvents.lua`) calls `SpawnUnit` with `DoActivatePresentation = true`, except for the pre-spawned first wave. `SetupEnemyObject` adds the unit to `ActiveEnemies` straight away (`Scripts/RoomManager.lua`), but the engine first draws the spawn circle and only then raises `OnActivationFinished`, which sets `unit.ActivationFinished` and starts its AI. Before handoff 071 the bridge listed these units as enemies the moment the circle appeared, with name and health, so the heuristic swung and cast at empty floor.

Live069 (223 room visits, `runtime/logs/live069.jsonl`, fires matched to hits through the bridge's fire and hit ledger):

- New mid-room units first moved a median 2.03 s after being listed (n = 1902; a second cluster at 0.05-0.2 s is units spawned without a circle).
- Primary sword fires while every listed enemy was a fresh, unmoved mid-room unit listed under 1.75 s earlier: 187, of which 40 hit (21%). Casts: 81, of which 23 hit (28%). From 1.75 s on the hit rate jumps (sword 63-100%, casts 78-100%). Baseline at drawn enemies: sword 90% (n = 6247), casts 67% (n = 1088).
- Fires with nothing at all listed were not the problem: 206 fire events in combat (131 of them sword or cast fires), every sword and cast fire within 0.4 s of the last enemy dying (combo follow-through and inputs already sent).

The bridge exports `obs.spawns` rows (`id`, `x`, `y`, `age`) for the four recognised ground rune effects during their nominal two-second animation. It also exports a cue while the forked Brimstone's burrow pose is drawn before activation. Activation, death, removal and map load clear the cue. An unsupported entrance or an expired rune stays in `info.spawning` until activation or removal, with exact health in `info.enemyHealth` for reward. Pre-placed units and spawns with `DoActivatePresentation = false` enter the usual enemy path. The bridge uses the recognised presentation assets and the same world coordinates as `obs.enemies`. It cannot confirm viewport clipping.

With cues and no attackable enemy, the heuristic holds fire and aims for a 200-320 unit standoff. It avoids crossing into new cue radii over a guarded walk. For overlapping radii it compares endpoint distances, preferring a step that improves each overlap and falling back to the largest gain in minimum clearance. The wait still goes through walking navigation, with the cue clearance checked again alongside traps, lava and mapped terrain before input. The hero steps out of a hazard within the standoff band when a clear heading is available.

#### Rendered-ray avoidance follow-up

The bridge exports a 0.15 s firing cue for the visible single-beam Brimstone shot.
The encoder and heuristic use the same cue for regular and elite Brimstones. The
heuristic keeps moving on the side of the initial bearing chosen by the first
clear sidestep or trap exit, for as long as a clear step allows it. Observation
schema v4 can encode optional rendered ray rows. Actual segments, clipping and
tracking still need a verified exporter.

- **Elite Witch.** `LightRangedElite` draws `EnemyWretchCasterAttackCharge` for
  0.25 s and fires three times 0.15 s apart. It inherits 1200 range and has
  Spread 20 (EnemyData.lua, EnemyWeapons.sjson). The heuristic starts crossing
  at the charge, refreshes the line from the visible facing on release and
  tracks the cue through 0.7 s after the latest release. It can swing at a
  faced enemy within sword reach during the escape.
- **Doomstone.** `HeavyRangedWeaponSplitter` fires eight rays 45° apart at
  0.25 s intervals and inherits a 2.5 s projectile lifetime (EnemyWeapons.sjson,
  EnemyProjectiles.sjson). The visible fire cue and enemy facing give a
  candidate axis. The heuristic guards the gap between spokes and can turn or
  swing from it. The 4.25 s window covers the stagger and fuse. Generic fire
  cues also mark fragment spawns, which reset the cue without firing rays
  (task 059: treating each reset as a volley stacked up to nine patterns and
  kept the hero dodging on about 95% of steps). The heuristic keeps one
  bounded pattern per origin and axis until it expires, ignores cues from a
  moving stone, and re-arms a cue at the same pose only after the previous
  pattern has expired and the previous cue is at least 1.5 s old. A same-pose
  volley sooner than that still looks like a fragment spawn. New fragment
  entries can arrive after the spawn cue and can coincide with a real volley. A visible HP
  drop triggers a fresh escape attempt even when the predicted gap is safe.
  Fragment positions alone still do not reconstruct their beam paths.
- **Elite Inferno-Bomber.** The cluster can launch within 300 after 0.5 s
  of `Enemy_BloodlessGrenadierIdle` (WeaponData.lua). EnemyWeapons.sjson
  configures three bombs 120° apart. The bridge filters the idle pose and
  omits bomb reticles. The heuristic classifies a generic fire cue once,
  at the estimated launch position. A recent drawn lob charge excludes the
  cluster reflex. Large recent source movement also excludes the stationary
  cluster wind-up. For a possible cluster, guard a 280 × 162.4 ellipse
  around the launch position for 1.3 s. If a fresh cluster cue catches the
  hero inside, let the shared movement guard consider a dash.
- **Inferno-Bomber lobs.** Ordinary and elite Bombers share the drawn charge.
  Within 600 units the hero can close or swing during the charge and save
  the dash for release. After release, guard a padded ellipse centred on the
  hero's estimated position at launch. Rank fully clearing dash landings by
  distance to the Bomber. Walk towards an exit that keeps sword range when
  it costs at most one extra pulse, then close again or swing from safety.
  A newer cluster cue takes precedence over an older lob estimate from the
  same enemy.

Overlapping cues share one movement choice, including a recent Brimstone
line. Walking guards use the measured 2:1 world diagonal, with checks for
visible traps, lit fuses and lava. Normal combat and routing resume when
their proposed step clears the active hazards. When a Doomstone spoke
blocks every improving walk, try a terrain-checked dash or hold. If a
combat turn would re-enter an active zone, aim in place.

Use multi-decision tests that advance position and facing. Handoff 037 review round 3
found four cases to reproduce when adding ray avoidance:

- Near-side target reversal with the hero at (100, 254), HeavyRanged at (100, 244)
  and a horizontal ray from (-400, 200) with length 1200.
- Two-decision oscillation with the hero at (-100, 310) and a same-side target
  at (350, 210).
- Missed turn around the endpoint when the origin moved each decision and
  exact origin equality reset the detour.
- Two stalled decisions blacklisting the only forward options and stranding the hero.

### Decisions

Name-keyed rules, evaluated before the nearest-enemy attack. Distances are world units.

1. If a warning decal, marker or beam graphic overlaps Zagreus, dash perpendicular to the nearest foe, or out of the circle. No attack that decision.
2. If the nearest foe's charge pose is in the melee set (Thug, Lout, Bloodless, Bone-Raker, shades, Megaera lunge/whirl, Asterius, Hades bident), dash sideways. Do not hold the 90-180 band against a unit whose AI range is at least 200.
3. Else if `firedAgo` is under the recover time for that name, step to `attack_range` and swing. Thug 1.5 s, Lout 1.1 s, Megaera lunge 1.2 s, Chariot 2.0 s, Skull-Crusher 3.5 s, Hades bident 0.8 s.
4. Kill order when several are in reach: anyone whose bar is armour-coloured and who is not in the priority list waits. Priority: shield crystal, Gorgon, Satyr, Brimstone, Snakestone, Witch, bomber and Bother if a reticle is down, Lout, Skullomat, spawners, then nearest.
5. Boss rules in section 7 override the trash order. Do not spend attacks on an invulnerable transition. On Theseus and Asterius, weight Asterius until he is dead or Theseus drops through 50%. On Hydra, the body is the clear, side heads are interrupts. On Hades, the beam and the spin outrank the adds.

### Learning

Reward and metrics may use hidden numbers. Observation may not.

- Damage taken, split by attacker `Name` and by projectile name (`info.shots` already has the name). A beam tick and a poison tick should cost more per point than a Numbskull, because they come in runs. Log the sum per room.
- A petrify or a stun that overlaps an enemy swing is the failure to learn. The icon is visible; the remaining duration is not, so the observation is "icon on", and the reward can use the hidden effect timer.
- Armour break is a good event: the first hit that empties `HealthBuffer`. After it, the red fraction is the real bar. Shaping a small bonus teaches the policy to finish a stunned Dire foe.
- Boss `hpFrac` crossing 0.75, 0.50, 0.25 (Megaera) or 0.66 and 0.33 (Hydra, Hades) is a metric, not a reward spike. The policy needs the fraction, which is already on the boss.
- What the network still lacks, in order: a telegraph bit and a decal-overlap bit, enemy `name` (so the kill order is learnable; nearest-slot position alone hides Brimstone behind a Thug), `armorFrac` separate from `hpFrac`, and `firedAgo` on the enemy slot (already on the raw observation; confirm the encoder keeps it). Projectile identity can stay in the reward until decals exist. Hidden exact HP must stay in `info`.

## 9. Top 10

Ranked by expected effect on a Heat 0 clear with the current sword heuristic. Effort is S (a table or a hook), M (a mod field plus a policy change), L (a boss-specific policy).

1. Sidestep table for charge poses, and stop camping at 90-180 against Thug and Lout. The Thug's AI range is the heuristic's attack range. S, and it is the Tartarus death.
2. Export the pre-fire pose and flash as a per-enemy flag, from the `AttackOnce` animations. M. Without it, rule 1 can only be distance-based.
3. Kill order by `name`: Brimstone, Witch, Gorgon, Satyr, shield crystal, spawners, then nearest. S. The heuristic currently hits the nearest body.
4. Treat `BloodMine` as a mine. Treat `BlastWarningDecal` as a dodge where the projectile defines it, including Bother grenades. For Inferno-Bombers, watch the throw pose and release.
5. Megaera plan in section 7: lunge, whirl, lightning decal, ignore adds during her recovery. M. She is the only Tartarus boss for the first six kills.
6. Use `firedAgo` as the punish window with the recover times above. S. The field is already on the observation.
7. Export boss `hpFrac` thresholds into the macro so the policy changes kit at 75/50/25 and at the Hydra and Hades cuts. S, the fraction is already exported.
8. Petrify and poison icons in the observation, with a large penalty in the reward. M. Asphodel and Styx are otherwise a slow loss the sword heuristic will not see coming.
9. Hydra: dodge the 1.5 s lunge, interrupt lava and wave heads, DPS the body. M, after Megaera.
10. Theseus and Asterius, then Hades's 2.0 s beam. L. Asterius before Theseus hits 50%; never stand in `HadesLaserPreview`. Leave Hades's super-elite adds.

## 10. Open questions

- A full beam soak. Script says Brimstone 1, Doomstone 1.5, Hades beam 20, each per `Fuse` 0.1 s for `TotalFuse` 2.5 s or 3.0 s. Wiki totals (17, 34) do not match that arithmetic. One live soak settles the reward weight.
- `StyxPoison` tick. Fields are amount 1, cooldown 0.13, duration 8, max 10. The per-stack total above is inferred.
- Skull-Crusher lead is the shadow animation (`PreAttackWaitForAnimation`), plus the 1.0 s fade-in. There is no single `PreAttackDuration` that is the tell.
- Greatshield facing. The front-block claim is inferred. Confirm before a backstab rule.
- Theseus's other seven god calls. Zeus is tabulated. The decal name is per god; the damage is not copied here.
- Chariot ram speed. Recover is 2.0 s. The speed buff is the effect `RamBerserk`; its modifier was not read off the chariot weapon.
- Confirm `GetAnimationName` and the asset fallback for Alecto's rage loop against the normal-speed clip and `info.windupDiagnostics`.

## Wiki against the scripts

Boss bars match: Megaera 4400 and 4800 with Extreme Measures, Hydra body 6000, side heads 410+410, Asterius 14000 and 16000 with Extreme Measures, Hades 17000 a bar and 22000 with Extreme Measures 4. Trash HP matches the base `MaxHealth`, and wiki "armor" matches the elite `HealthBuffer`.

Damage that does not match:

| Unit | Wiki | Script |
| --- | --- | --- |
| Bloodless | 11 | `BloodlessMelee` 9 |
| Gorgon, Megagorgon | 1 | `FreezeShotWeapon` 2, plus a 6 s petrify |
| Inferno-Bomber | 14 | lob 12; 14 is `BloodlessGrenadierDive` on the Slam-Dancer |
| Brimstone | 1, and 17 total | 1 per fuse 0.1 s, `TotalFuse` 2.5 s |
| Doomstone | 2 per tick, 34 total | 1.5 per fuse 0.1 s, same `TotalFuse` |
| Nemean Chariot | 18-19 | 19 |

Bone-Raker "7 per swipe" matches `BloodlessMeleeBerserker`. Satyr dart 1, Crawler 3, Bother 25, Burn-Flinger 10 and Thug 10 match.

The `HeavyArmor` comment in `Scripts/EnemyData.lua:157` says 50% armour. The override is `HealthMultiplier = 1.5`, and `SetupEnemyObject` applies that to both `MaxHealth` and `HealthBuffer`. It also does not roll at Heat 0.
