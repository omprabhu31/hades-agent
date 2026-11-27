# Weapons and combat (Hades, Heat 0)

How the six Infernal Arms hit, how long each move commits Zagreus, and what the current sword agent should do with that. First game only. Numbers are the un-upgraded weapon at Heat 0. Pact damage multipliers are not applied.

The agent today is a sword tap. `HeuristicConfig.attack_range` is 200 (`agent/policy/heuristic.py:17`). One combat step holds a button for 0.1 s of game time and the heuristic then forces a release. Almost every move that needs a longer charge does not fire.

## 1. Scope and sources

Wiki (local dump, summarised, Hades II pages ignored): `Stygian_Blade.wiki`, `Eternal_Spear.wiki`, `Shield_of_Chaos.wiki`, `Heart-Seeking_Bow.wiki`, `Twin_Fists.wiki`, `Adamant_Rail.wiki`, `Damage_Calculation.wiki`. The dump's `Armor.wiki` is Hades II. Hades I armour is the script below, plus the yellow outline described on `Armored_enemies.wiki`.

Damage, range, charge and recovery are not in `Scripts/WeaponData.lua`. That file is presentation, sounds and unlock costs. The numbers are in `Game/Weapons/PlayerWeapons.sjson` and `Game/Projectiles/PlayerProjectiles.sjson`. Where this note says "the script", it means those files plus the Lua that consumes them. Those win over the wiki when they disagree. A figure marked (inferred) was calculated from those fields, not printed as a result.

Scripts and data used:

- Moves: `Game/Weapons/PlayerWeapons.sjson`, `Game/Projectiles/PlayerProjectiles.sjson`. Hero speed 540 is `Game/Units/PlayerUnits.sjson` (`Speed` on `_PlayerUnit`).
- Unlock costs: `Scripts/WeaponData.lua` (`BaseUnlockableWeapon` at line 4, each weapon below).
- Aspect costs and trait names: `Scripts/WeaponUpgradeData.lua`. Rank scaling: `Scripts/TraitScripts.lua:345` (`GetProcessedValue`), `Scripts/UpgradeChoice.lua:605` (`GetRarityKey`), `Scripts/WeaponUpgradeScripts.lua:135`.
- Hammer and aspect numbers: `Scripts/TraitData.lua` at the lines cited below. Display names: `Game/Text/en/HelpText.en.sjson` from line 2564.
- Linked weapons: `Scripts/WeaponSets.lua:141` and `Scripts/RunData.lua:159`. Property copies: `Scripts/UpgradeManager.lua:78`.
- Damage and armour: `Scripts/Combat.lua:393` (`CalculateDamageMultipliers`), `:723` (`Damage`), `:1063` (`ProcessHealthBuffer`), `Scripts/UtilityScripts.lua:973` (`round`).
- Mirror talents that change a hit: `Scripts/MetaUpgradeData.lua` (Shadow Presence at 268, Infernal Soul at 160, Greater Reflex at 215, Privileged Status at 362, First Strike at 282).
- What the bridge already exports: `mod/AgentBridge.lua` (hero at 113, units at 163) and `agent/env/observations.py`.

Agent code was read, not changed. The heuristic returns only attack, cast, dash and idle. `SPECIAL` is already a legal button (`agent/env/actions.py:11`) and is never selected. Call is not a button.

## 2. Facts

### 2.1 What one decision can fire

`CombatConfig.frames_per_step` is 2 (`agent/env/combat.py:57`). A bridge frame is 0.05 s of game time (`agent/env/observations.py:31`). One step is 0.1 s. `HeuristicPolicy.act` replaces a repeated button with idle (`heuristic.py:48`), so a mash is 0.1 s down, 0.1 s up, 0.1 s down.

`ChargeTimeFrames` is treated here as a 60 Hz clock (inferred). The sword's first hit is 4 frames. The sword heuristic records 3.9 to 8.3 kills per chamber (`README.md`), so some attack does connect inside the 0.1 s hold, and a frame is shorter than 0.025 s. At 60 Hz, 4 frames is 0.067 s. Every "seconds" figure below that started as a frame count uses that clock. Confirm it live before treating a borderline charge as safe.

A move with `FireOnRelease` false does not fire until its charge completes. A move with `FireOnRelease` true and `MinChargeToFire` above 0 does not fire if the button is released too early. Walk speed is 540.

| Distance | What it is | Walk time at 540 |
| --- | --- | --- |
| 90 to 180 | Heuristic preferred band | 0.17 s to 0.33 s, inside the blade |
| 200 | `attack_range` | 0.37 s |
| 260 | Sword hit 1 reach | 0.48 s |
| 300 to 400 | Dash | 0.56 s to 0.74 s of walking, covered in 0.21 s |
| 430 | Spear jab | 0.80 s |
| 710 | Rail bullet | 1.31 s |

| Charge that must finish | Time | Fits a 0.1 s tap? |
| --- | --- | --- |
| Sword hit 1, 4 frames | 0.067 s | Yes. You can also walk during it (`DisableMove` false). |
| Sword hit 2, 10 frames | 0.167 s | No. The release arrives first. |
| Sword hit 3, `ChargeTime` 0.3 | 0.30 s | No, and it roots you. |
| Sword special, charge 0.3, `MinChargeToFire` 1 | 0.30 s | No. |
| Spear jab, 7 frames | 0.117 s | Barely over. Likely misses (inferred). |
| Bow shot, `MinChargeToFire` 0.2, release to fire | 0.20 s minimum | No. |
| Fist opener, `ChargeTime` 0.16 | 0.16 s | No. Later fist hits are 0.08 s, but they never start. |
| Cast, 13 frames, roots you | 0.22 s | No (inferred). The heuristic still presses it. |
| Rail bullet, 4 frames, cooldown 0.1 | 0.067 s | One bullet. The spray needs the button held. |
| Shield bash, `ChargeTime` 0 | 0 | Yes. The block needs the button held. |

Controls, from the weapon `Control` field: attack is `Attack2`, special is `Attack3`, cast is `Attack1`, dash is `Rush`. The six base ids are `SwordWeapon`, `SpearWeapon`, `ShieldWeapon`, `BowWeapon`, `FistWeapon`, `GunWeapon` (`WeaponSets.lua:39`).

The heuristic's order, before the forced release, is: dash away if closer than 95 and hit in the last 3 steps; otherwise walk out below 90, walk in above 180, or walk to face if the aim is more than 45 degrees off; then cast if ammo remains and distance is 160 to 550; then attack if distance is at most 200 and facing is inside 45 degrees (`heuristic.py:67`). Cast is checked before attack, so a foe at 180 is cast at, not swung at. Special is never returned.

Recovery that matters once a move does fire. Spear jab locks movement for 12 frames, attack for 19 and rotation for 22 (0.20 s, 0.32 s, 0.37 s). Sword hit 1 does not lock movement. Fist hits lock attack for 5 frames (0.08 s) and leave movement free, but the opener never gets that far on a tap. Rail bullets lock movement for 4 frames uncancelable. None of those locks is visible as a number.

### 2.2 Damage, crits, backstab, armour

`Damage` (`Combat.lua:753`) does `round(DamageAmount * multipliers) + additive`. `round` is `floor(x + 0.5)`. A multiplier of 1 or more is added into one bucket (`damageMultipliers` starts at 1, then `+= multiplier - 1`) unless the modifier is flagged `Multiplicative`. A multiplier below 1 is multiplied into a separate product unless flagged `Additive`. The two buckets are then multiplied. Flat additions (Hoarding Slash's gold) are applied after the round, so percent bonuses and crits do not scale them.

The base projectile's `CriticalHitMultiplier` is 3 (`PlayerProjectiles.sjson`, `1_BaseDamagingProjectile`). Lua does not multiply by that field again. (Inferred) the engine applies it to `DamageAmount` before `Damage()` runs. Base crit chance is 0. Chance bonuses add. Whether the engine rounds the critted base before Lua is not in the scripts.

Each Mirror rank inserts another copy of the same outgoing modifier (`UpgradeManager.lua`, `ApplyMetaUpgrade`). Copies of a 1.1 multiplier add, so five ranks are `1 + 0.1 * 5`, not `1.1 ^ 5`.

Shadow Presence (`BackstabMetaUpgrade`, `MetaUpgradeData.lua:268`) is `HitVulnerabilityMultiplier` 1.1 per rank, five ranks, costs 10/15/20/25/30 Darkness. The current save has all five, so +50% when the engine sets `triggerArgs.HitVulnerability` (`Combat.lua:467`). No rank owned means a rear hit is not bonus damage. The floating "Backstab" text is drawn only when a multiplier above 1 exists. Projectiles with `UseVulnerability` false cannot backstab: sword special, cast, dash body (the dash projectile's damage is 0 anyway), spear spin, rail grenade.

Shadow Slash adds another `HitVulnerabilityMultiplier` of 3 in the same additive bucket, and only on `SwordWeapon`, `SwordWeapon2` and `SwordWeapon3` (`ExcludeLinked` true, `TraitData.lua:22212`). Five Mirror ranks plus the hammer are `1 + 2.0 + 0.5 = 3.5`, not `3 * 1.5`.

Privileged Status (`VulnerabilityEffectBonusMetaUpgrade`, line 362) costs 50 and 500. `PerVulnerabilityEffectAboveMinMultiplier` is 1.20 and `MinRequiredVulnerabilityEffects` is 2. The check (`Combat.lua:720`) applies once the enemy has at least two different curse effects. It does not add another 20% for a third curse. Two ranks are +40%. Not owned on this save. The indicator is drawn only if the talent is owned.

First Strike is +15% per rank (`HitMaxHealthMultiplier` 1.15) on attack and special when the target is at full life and full armour. Not owned on this save.

Armour is `enemy.HealthBuffer`. While it is above 0 the bar shows `HealthBuffer / MaxHealthBuffer` and plays `EnemyHealthBarArmor` (`CombatPresentation.lua:96` and `:638`). `DoEnemyHealthBuffered` sets `ImmuneToStun`, so an armoured foe does not stagger. `ProcessHealthBuffer` subtracts the hit from the buffer. If the hit does not break it, health is untouched. The breaking hit sets leftover health damage to 0, rewrites `DamageAmount` to the buffer that was left, and still returns protected, so that hit also deals no health damage. Overflow is lost. Keep hitting until `armorFrac` disappears. `HitShields` (Damage Control) is different: each shield absorbs one hit regardless of damage, and the bar shows a full fraction. The bridge already exports `armorFrac` instead of `hpFrac` while the buffer holds, and exports `shields` for the other case (`AgentBridge.lua:194`).

`HealthBufferDamageMultiplier` is applied in `CalculateDamageMultipliers` (`Combat.lua:550`) before the buffer is consumed. Breaching Slash sets it to 4 on the physical weapons, and linked weapons are included because the modifier does not set `ExcludeLinked` (`RunData.lua:167`, `TraitData.lua:20247`). That is +300% against armour on the combo and the dash-strike. Crits can further scale armour damage via `CriticalHealthBufferMultiplier` inside `ProcessHealthBuffer`. `IgnoreHealthBuffer` on a Lua weapon is what skips the buffer. Spear spin has `UseArmor` false on the projectile. What that engine flag does to health versus armour is not spelled out in Lua. Do not treat the spin as an armour bypass until a live hit shows it.

### 2.3 Dash, cast, Call

Dash is `RushWeapon`, type `BLINK`. `BlinkDuration` 0.21 s, `WeaponRange` 300, `BlinkMaxRange` 400. The projectile's range is 250 and its damage is 0, so the dash body does not hit. Invulnerable and immune to force for 0.24 s. One charge, recharges in 0.74 s (`ClipRegenInterval`), cooldown 0.05 s. After the blink, move is locked for 12 frames (0.20 s, cancelable) and speed is 0.65 for 15 frames. Which of 300 and 400 is the distance on a clear path is not computed in Lua. (Inferred) 400 is the cap. Greater Reflex adds one charge for 50 Darkness. A dash of 400 covers about 0.74 s of walking in 0.21 s.

Dash-strike control windows are 0.45 s on sword, spear, shield, bow and rail, and 0.3 s on the fists. An attack on the next 0.1 s step is inside 0.45 s, so a sword dash-strike should connect if both buttons are chosen on successive steps. Verify live. The sword dash-strike is 30 damage, charge 0 frames, `SelfVelocity` 400, `AutoLockRange` 250, `UseVulnerability` true. It can backstab. The heuristic never tries to.

Cast is `RangedWeapon`. Damage 50, homing, range 1100, speed 900, `NumPenetrations` 0 so it sticks, `UseVulnerability` false, `UseArmor` true. `MaxAmmo` 1. Infernal Soul adds 1 per rank (costs 20 and 80), so three stones. Stygian Soul is the other side of that Mirror pair: regenerating ammo, not a larger clip. Charge is 13 frames (0.22 s at the inferred clock), then move and attack are locked for 24 frames (0.40 s). It shoves Zagreus backward (`SelfVelocity` -320). `StoreAmmoOnHit` is 1 and `AmmoDropDelay` is 16 (`WeaponData.lua:30`). `DropStoredAmmo` waits that long (`Combat.lua:2053`). The only Lua caller that drops a lodged stone early is the dislodge boon. An immediate return on kill is not a second Lua path. Verify live before writing a rule that depends on it.

The God Gauge limit is 100 (`RunManager.lua:76`). A Call boon sets `SuperCost`, often 25, so four pips. With no Call, `SuperCost` is nil, `IsSuperValid` is false, and the bridge exports no pips. Spending a full bar calls the Greater Call. Wrath from damage uses `Hero.Super.DamageDealtMultiplier` 0.01, and damage taken uses `DamageTakenMultiplier` 60 (`HeroData.lua:13`). Raw meter points are info-only. The button to spend a pip does not exist in `BUTTONS`.

### 2.4 The six weapons

`AutoLockRange` is controller aim assist. The agent aims with the mouse. Sword hit 1 is an arc from -75 to 90 degrees (165 degrees) with `Range` 260. Its collision triangle is (-260, 0), (0, 100), (0, -100). The assist range is only 100. The facing tolerance of 45 degrees is tighter than that arc, so the heuristic walks to face a foe the swing could already hit. Reach in the table is the projectile range or that polygon, not the assist.

| Weapon | Attack | Special | Dash-attack | What a 0.1 s tap actually does |
| --- | --- | --- | --- | --- |
| Sword `SwordWeapon` | 20, then 25, then 30. Reach 260 on hit 1. | Nova, 50, radius 380 scaled to about 446 by 213. No backstab. Charge 0.3 s, must be full, cooldown 0.5 s. | 30, window 0.45 s. | Hit 1 only. Hit 2 and the thrust do not finish charging. |
| Spear `SpearWeapon` | 25, range 430, then 30, then 30. Jab charge 7 frames. | Throw 25, range 880, speed 3000. Recall speed 6000, range 3000, same 25. Charge 0.16 s, reload 0.8 s. | 20, window 0.45 s. | Jab likely does not finish. Spin needs a held release (0.26 s to the first stage). |
| Shield `ShieldWeapon` | Bash 25, radius 160. Charge 0, reload 0.4 s, reflects 0.19 s. | Throw 15, range 9999, fuse 9 s, reload 0.55 s. Bounce count was not in the extracted fields. | Bash, radius 190, reflects 0.22 s. | The bash fires. Bull Rush and the block do not. |
| Bow `BowWeapon` | Base 10, charge multiplier 6, charge 0.6 s, minimum 0.2 s. Roots you. | 9 arrows, 10 each, range 1000. Charge 0.1 s, must be full, then 0.7 s of attack lock. | Base 10, multiplier 4, charge 0.4 s, minimum 0.3 s. | Nothing. The release comes before the minimum charge. |
| Fists `FistWeapon` | 15, five hits, no heavier finisher. Polygon reaches X = 200, Y = ±100. Opener charge 0.16 s, later hits 0.08 s. | Uppercut, two hits of 30, charge 0.18 s, must be full. | 25, range 260. Dash-upper is 40. Windows 0.3 s. | Nothing. The opener does not finish. |
| Rail `GunWeapon` | 10, range 710, speed 8000, clip 12, cooldown 0.1 s, fully automatic. | Grenade 60, radius 400, lob, range 600, reload 1.5 s. No backstab. | Same bullet, window 0.45 s. | One bullet per tap. |

Sword hit 1 slows Zagreus to 0.35 speed for about 0.2 s but does not lock movement. The rotate-and-attack lock is 11 frames (0.18 s), the first 5 of them uncancelable. Hit 2's control window is 0.425 s and it locks movement. Hit 3 lunges (`SelfVelocity` 600), locks movement for 12 frames uncancelable, attack for 25 frames (0.42 s) and rotation for up to 33 frames (0.55 s). Because the forced idle is only 0.1 s, re-selecting attack inside the control window asks for hit 2, which then fails to charge. That is a whiff, not a combo.

Spear spin (`FireOnRelease`, `MinChargeToFire` 1, `ChargeTime` 0.26) deals 30 in radius 210, then the follow-up projectiles are 50 in radius 350 and 100 in radius 500. The wiki's later stage times (0.33 s and 0.66 s) are not `ChargeTime` fields on those projectiles. Recovery locks movement and rotation for up to 80 frames (1.33 s). `UseVulnerability` and `UseArmor` are both false.

Shield bull rush: base damage 4, `ChargeDamageMultiplier` 10, `MinChargeToFire` 0.2, `ChargeTime` 0.8, `SelfVelocity` 600. While charging, invulnerability and projectile defence last 9999 and clear on fire. On release there is another 0.3 s of both, and movement is locked for 18 frames. The full-charge hit is 40 if the bow's charge formula below holds (inferred). The wiki prints partial charge as 20 to 39. The same formula gives 11.2 at the minimum that fires. Do not use 11.2 as a threshold until a live rush shows the number. The block is the reason to want the shield, and this action loop cannot hold it.

Bow charge formula (inferred, because it reproduces the wiki's 20 to 60 from base 10 and multiplier 6): `damage = base * (1 + (multiplier - 1) * chargeFraction)`, with fraction measured from 0 to 1 and the shot refused below `MinChargeToFire`. Standing bow: 20 at the minimum that fires, 60 at full charge. Dash bow: 19 at the minimum, 40 at full charge. The wiki prints the dash as 20 to 40. Power shot is a follow-up projectile, `BowWeapon2`, damage 50, charge 0.04 s, `MinChargeToFire` 1, control window 0.425 s. The wiki's standing power shot is 70, described as the full shot plus 10 for the flash. That +10 is not `DamageLow` on `BowWeapon2`. The wiki's dash power shot of 50 matches the projectile.

Rail reload time is not a `ReloadTime` on `GunWeapon`. The wiki prints 0.75 s. The empty clip is what locks the attack. Do not invent the duration. The bridge does not export `GunWeapon` ammo. It only queries `RangedWeapon`.

### 2.5 Aspects

Costs are Titan Blood per rank, then the total (`WeaponUpgradeData.lua`). Non-Zagreus aspects stay hidden until `AspectsUnlocked`. Hidden aspects also need a waking-phrase text line. Maxing every aspect of one weapon is 5 + 15 + 16 + 15 = 51, which matches the wiki. Rank 1 to 5 is Common through Legendary.

| Weapon | Zagreus (5) | Second (15) | Third (16) | Hidden (15) |
| --- | --- | --- | --- | --- |
| Sword | `SwordBaseUpgradeTrait` | Nemesis `SwordCriticalParryTrait` 1/2/3/4/5 | Poseidon `DislodgeAmmoTrait` 2/2/3/4/5 | Arthur `SwordConsecrationTrait`, `NyxRevealsArthurAspect01` |
| Spear | `SpearBaseUpgradeTrait` | Achilles `SpearTeleportTrait` | Hades `SpearWeaveTrait` | Guan Yu `SpearSpinTravel`, `AchillesRevealsGuanYuAspect01` |
| Bow | `BowBaseUpgradeTrait` | Chiron `BowMarkHomingTrait` | Hera `BowLoadAmmoTrait` | Rama `BowBondTrait`, `ArtemisRevealsRamaAspect01` |
| Shield | `ShieldBaseUpgradeTrait` | Chaos `ShieldRushBonusProjectileTrait` | Zeus `ShieldTwoShieldTrait` | Beowulf `ShieldLoadAmmoTrait`, `ChaosRevealsBeowulfAspect01` |
| Fists | `FistBaseUpgradeTrait` | Talos `FistVacuumTrait` | Demeter `FistWeaveTrait` | Gilgamesh `FistDetonateTrait`, `MinotaurRevealsGilgameshAspect01` |
| Rail | `GunBaseUpgradeTrait` | Eris `GunGrenadeSelfEmpowerTrait` | Hestia `GunManualReloadTrait` | Lucifer `GunLoadedGrenadeTrait`, `ZeusRevealsLuciferAspect01` |

Zagreus sword (`TraitData.lua:38263`): move speed base 1.03 and attack charge/recovery base 0.97, both `SourceIsMultiplier`, rarity multipliers 1, 2, 3, 4, 5. Per rank, +3% move and -3% charge and recovery. Rank 5 is +15% and -15%. Same buttons, no new timing. This is the aspect to buy.

Nemesis: after the special, crit chance base 0.15 for 3.0 s, rarity multipliers 1, 1.25, 1.5, 1.75, 2. Exact chances are 15%, 18.75%, 22.5%, 26.25%, 30%. The wiki prints +15/+19/+22/+26/+30. The special's 0.3 s full charge does not fit a tap, so Nemesis does nothing until specials are held.

Poseidon: cast damage base 1.10, `SourceIsMultiplier`, on the cast, and the special dislodges a lodged stone (`ForceMin` 300, `ForceMax` 420). It inherits the default enchantment multipliers 1 to 5, so +10% cast damage per rank, +50% at rank 5. The wiki's +10/+20/+30/+40/+50 matches. The cast still has to fire.

Zagreus spear (`TraitData.lua:38426`): special throw and recall damage, range and speed base 1.1, charge time base 0.9, rarity multipliers 1, 1.375, 1.75, 2.125, 2.5. Exact damage steps are +10%, +13.75%, +17.5%, +21.25%, +25%, and the charge time is the same steps downward. The wiki prints +10/+14/+18/+22/+25.

Zagreus bow: crit chance +3% per rank, so +3% to +15%. The wiki matches. The bow still will not fire on a tap.

Zagreus shield (`TraitData.lua:38504`): +3 attack damage per rank on the bash and the dash-bash, so 28 at rank 1 and 40 at rank 5 (base 25). The wiki's +3/+6/+9/+12/+15 matches. A block that would reduce damage taken by 5% per rank is commented out. It is not live.

Zagreus fists: dodge chance +5% times rarity multipliers 1, 1.5, 2, 2.5, 3, so 5%, 7.5%, 10%, 12.5%, 15%. The wiki prints +5/+8/+10/+13/+15. A charge-time cut is commented out.

Zagreus rail: clip size +4 times rarity multipliers 1, 1.5, 2, 2.5, 3, as integers, so +4/+6/+8/+10/+12. Base clip 12 becomes 16 to 24. The wiki matches.

Other aspect percents were not read. Do not build a Heat 0 clear around Arthur, Guan Yu, Rama, Beowulf, Gilgamesh or Lucifer. They replace the moveset.

Unlocks, Chthonic Keys (`WeaponData.lua`): sword inherits `UnlockCost` 1 and `StartingWeapon` true, and does not override the cost. Bow 1, shield 3, spear 4, fists 8 (`FistUnlocked`), rail 8 (`GunUnlocked`). The wiki treats the sword as free and the other five as 24 keys. Whether `StartingWeapon` skips the inherited 1 was not traced. Do not spend a key on the sword. The wiki's order (fists after the first four, rail after the rest) was not re-derived from the flag-setting code. The costs and the two flags are the script.

### 2.6 Sword hammers, for this agent

Hammer loot is `WeaponUpgrade` (`LootData.lua:20014`). The boon menu shows the trait. Incompatibilities are `RequiredFalseTraits`. Priority is for a tap that backstabs rarely and fights armoured elites. A hammer that only buffs a move the tap cannot fire is deferred, not bad.

| Order | Hammer | What the script does | Why |
| --- | --- | --- | --- |
| 1 | Piercing Wave `SwordThrustWaveTrait` | Fires `SwordThrustWave` for 30 on hit 1, hit 2, hit 3 and the dash-strike (`TraitData.lua:21225`). | Extra damage on the poke that already lands. No new timing. |
| 2 | Breaching Slash `SwordHealthBufferDamageTrait` | `HealthBufferDamageMultiplier` 4 on physical weapons, dash-strike included via links (`TraitData.lua:20247`). | Overflow is lost, so armour damage is how elites break. +300%. |
| 3 | Flurry Slash `SwordTwoComboTrait` | Both standing hits become 25, charge time times 0.8, loops and never reaches the thrust (`TraitData.lua:21470`). Recovery on hit 1 becomes uncancelable. | A tap still gets one hit, but it is 25 rather than 20. Hold-to-spam pays only once holds exist. Blocks World Splitter, Cruel Thrust, Massive Thrust and Arthur. |
| 4 | Concentrated Strike `SwordConsecutiveFirstStrikeTrait` | Hit 1 only: `DamagePerConsecutiveHit` 10, window 2.5 s (`TraitData.lua:21439`). | Buffs the hit the agent lands. Whether the forced idle breaks the chain is an engine question. |
| 5 | Double Edge `SwordDoubleDashAttackTrait` | Dash-strike fires twice, 0.1 s apart, and gains +20% (`TraitData.lua:21158`). A +15% crit block is commented out. | Only if dash-strikes happen. The heuristic does not dash-strike on purpose. |
| 6 | Shadow Slash `SwordBackstabTrait` | +200% backstab, additive, combo only, not the dash-strike. | Shadow Presence is already +50% in that bucket. Worth it only once the agent gets behind. |
| 7 | Hoarding Slash `SwordGoldDamageTrait` | `GoldMultiplier` 0.05, flat, after the round (`TraitData.lua:33861`). | Early gold is a few points. Low priority for a first clear. |
| Later | Super Nova, Double Nova | Special +20% and radius times 1.2. Double Nova hits twice and sets impact velocity to 0. A radius cut of 0.85 is commented out. The help text "no longer knocks foes away" matches the live lines. | Special is unused. |
| Later | Dash Nova `SwordBlinkTrait` | Special lunges and recalls. `RecallTime` 0.95, `NoTargetRange` 400. A damage of 70 is commented out. Sturdy duration is a tooltip field and was not read as a number. | Needs the special button. |
| Never, for now | World Splitter `SwordHeavySecondStrikeTrait` | Permanently replaces the attack with the chop: 90 damage, charge times 1.56, cooldown 0.32 (`TraitData.lua:21714`). | The chop is already 0.167 s. There is no fast hit left. |
| Never, for now | Cruel Thrust `SwordCriticalTrait` | Thrust only: damage times 3, crit chance 0.40 (`TraitData.lua:20212`). | The thrust is a 0.3 s charge and a long root. |
| Never, for now | Massive Thrust `SwordThirdStrikeChargeTrait` | Thrust charge set to 0.485 s, `MinChargeToFire` 1, charge multiplier 3. Help text says +200% and slower. | Same problem, slower. |
| Never | Cursed Slash `SwordCursedLifeStealTrait` | Max health times 0.4. Lifesteal is clamped to 2 per hit, combo only, not the wave (`TraitData.lua:22005`). | Too much health lost for 2 per poke. |

Greater Consecration is Arthur-only. Do not take it on a Zagreus clear.

### 2.7 Status curses Zagreus inflicts

These are the inactive effect templates on the base player projectile (`PlayerProjectiles.sjson`). A boon sets `Active` and fills in the damage. Durations below are the template. Rarity scaling of the damage was not read from each boon, so it is not quoted. Each of these has `IsVulnerabilityEffect` true except where noted, so two of them satisfy Privileged Status.

| Curse | Template | Timing in the script | Counts |
| --- | --- | --- | --- |
| Weak (Aphrodite) | `ReduceDamageOutput` | 4 s, damage dealt times 0.7. | Yes. |
| Hangover (Dionysus) | `DamageOverTime` | 4 s, tick every 0.5 s, max 5. Amount is 0 until the boon. | Yes. |
| Doom (Ares) | `DelayedDamage` | Burst after 1.1 s, does not stack, damages on expire. | Yes. |
| Rupture (Poseidon) | `DamageOverDistance` | 3 s, tick every 0.2 s while moving. No max stack on the template. | Yes. |
| Exposed (Athena) | `AthenaBackstabVulnerability` | 5 s. Modifier is 1 until the boon sets the bonus. | Yes. |
| Jolted (Zeus) | `ZeusAttackPenalty` | 10 s. | Yes. |
| Chill (Demeter) | `DemeterSlow` | 8 s, max 10, `ElapsedTimeMultiplier` 0.96, which is 4% per stack. | Yes. |
| Marked (Artemis) | `MarkTarget` | Template duration 3.0 s. Chiron sets `Active` true and does not change the duration (`TraitData.lua:39941`). | The template is `DAMAGE_TAKEN`, not flagged as a vulnerability effect in the lines read. |

The wiki's Marked duration of 6 s disagrees with the 3.0 s template. Boon damage numbers (Hangover's damage per tick, Doom's burst, Exposed's bonus) live on the traits and were not copied here.

## 3. For the agent

### 3.1 Perception

Already exported, and already legal, because a player sees them: hero position and facing, `hero.weapon`, cast ammo and max, call pips and the partial pip when the gauge is drawn, trait names while the HUD is up (hidden traits excluded), enemy position, facing, `hpFrac` or `armorFrac`, hit shields, elite icons, `firedAgo`. The encoded vector (`observations.py`) keeps hp fraction, cast ammo, Death Defiance, call pips, and per enemy the offset, distance, `hpFrac`, `armorFrac`, shields, boss and elite. It drops weapon id, enemy facing, `firedAgo` and trait names. The heuristic reads the raw observation and uses none of those dropped fields except hero facing.

Visible, not exported, legal to add:

- Status-curse icons on the enemy. Export the icon names, not a remaining-time call. The game does not draw a timer on them.
- A lodged bloodstone on an enemy (`StoredAmmo`). The player sees the stone.
- Rail magazine, when `ScreenAnchors.GunUI` is shown. Query `GunWeapon` ammo only then.
- The armour-break flash and the "Backstab" and crit flashes. The numeric `triggerArgs` behind them are reward signals, not policy inputs.

Hidden, do not export: dash charges left (the afterimage is visible, the integer is not), attack and special cooldown numbers, charge fraction, exact armour health, trait numbers while the tooltip is closed. A boolean for a drawn perfect-shot flash is an open question. The numeric charge fraction is hidden.

### 3.2 Decisions

Sword, this save, Heat 0. Ranges are world units. The list replaces the heuristic order above. Dash-through and the swing come before the cast, and the cast is refused inside the blade.

1. Fight at 200 to 250 and tap. Raise `attack_range` from 200 toward 240. The preferred band of 90 to 180 stands inside reach for no gain: hit 1 already reaches 260 and does not lock movement. Widen facing tolerance toward the 165 degree arc, or keep 45 degrees only as a deliberate safety margin.
2. Do not chain hit 2 or hit 3. Idle for longer than the 0.425 s control window after a hit, or accept the combo only when the target is inside 150, armoured, and nothing else has just fired. Today the forced idle is 0.1 s, so the combo is attempted and then cancelled.
3. Cast only if `castAmmo` is above 0 and the target is outside sword reach, about 280 to 1100, and a lodged stone can be walked back to. The current `cast_min` of 160 fires the cast inside the swing. The cast also likely does not finish charging (inferred), roots you for about 0.6 s if it does, and cannot backstab. A backstab sword hit is 20 * 1.5 = 30 before other bonuses.
4. Dash when `firedAgo` is recent and distance is under about 200, not only when distance is under 95 and hp just dropped. Dash length is 300 to 400, invulnerability 0.24 s, recharge 0.74 s. One dash should go through the foe, not away, and the next step should attack. That is a dash-strike (30, window 0.45 s) and, if it lands behind, a backstab. Shadow Presence 5 makes the rear hit +50%.
5. Do not press special until a hold of at least 0.3 s exists. Then use Nova on a cluster (radius about 400). It cannot backstab and it roots you. Nemesis only starts paying once that hold exists.
6. If Call is added as a button, press it when `callPips` is at least 1 and a crowd or a boss is on screen. Prefer a full bar on a boss. The Greater Call is the full-bar function.
7. While `armorFrac` is set, keep hitting that foe. The breaking hit does no health damage. Armoured elites do not stagger, so they are the dangerous ones.
8. In the House, equip the sword and put Titan Blood into Zagreus only, up to 5. Do not spend keys on another weapon until a hold exists and a second policy is measured. Key the heuristic's ranges by `hero.weapon` now, so a future spear or bow does not inherit 200.

### 3.3 Learning

The reward already counts armour damage. That is right, because armour damage is real and overflow is lost. Add a bonus for a hit within about 0.5 s after a dash that lands behind the target. Use the hidden vulnerability flag, or the drawn "Backstab" text, as a reward or a metric only. Penalise health lost during a self-root (thrust, special, cast) more than health lost while moving. Turn `whiff_penalty` on in its own cycle. It exists, the window is 5 steps (0.5 s), and the default is 0 (`combat.py:45`).

The policy needs, all of it visible: distance and angle (already), `armorFrac` (already), `firedAgo` and enemy facing (exported, not in the vector, not used by the heuristic), cast ammo, call pips, its own recent action, and the equipped weapon id. A backstab is "you are on the far side of the enemy's facing". The exact cone is an engine check and is not a Lua number, so do not invent one. Dash charges are not a visible integer. The policy can learn the 0.74 s recharge from a dash that does not happen. Do not train one network on sword timings and then equip the bow.

## 4. Top 10

Ranked by expected effect on reaching and beating Hades at Heat 0 with the sword agent that exists now. Effort is S, M or L.

1. S. Fight at 200 to 250 and tap hit 1. Raise `attack_range` toward 240. Stop walking into 90 to 180.
2. S. Stop casting inside 260. Cast only past sword reach, and only once a hold can finish the 0.22 s charge.
3. M. Dash on a recent `firedAgo` inside about 200, then attack within 0.45 s from the far side. Shadow Presence 5 is +50% on that hit.
4. S. Break the combo before hit 2. Hit 2 needs 0.167 s and hit 3 roots you for most of a second. The 0.1 s idle does not break the window.
5. S. Hammer order in the macro: Piercing Wave, Breaching Slash, then Flurry, Concentrated Strike and Double Edge. Reject Cursed Slash. Defer World Splitter, Cruel Thrust, Massive Thrust and the special hammers.
6. S. Spend the first 5 Titan Blood on sword Zagreus (+15% move, -15% charge and recovery, same buttons). M if the House aspect menu is not automated yet.
7. S. Key ranges by `hero.weapon` now. Do not unlock another weapon for the first clear.
8. L. Add a real hold (at least 0.3 s for Nova, 0.6 s for a later bow) before anyone presses special. The button index exists. The policy never holds it.
9. S. Turn the whiff penalty on, in its own training cycle.
10. M. Put `firedAgo`, enemy facing and weapon id into the encoded vector, and export curse-icon names and lodged-cast icons. Reward the backstab. Do not export charge fraction or exact armour health.

## 5. Open questions

- Confirm the 60 Hz reading on a live sword swing. Then confirm that the spear's 7-frame jab, sword hit 2's 10 frames, the fist opener's 0.16 s, and the cast's 13 frames do not fire on one tap.
- Dash distance: `WeaponRange` 300 against `BlinkMaxRange` 400. Measure hero displacement.
- Bow: wiki standing power shot 70 against `BowWeapon2` damage 50. Wiki dash minimum 20 against the inferred 19. Shield partial rush: wiki 20 to 39 against the inferred 11.2.
- Spear spin `UseArmor` false against a real armoured foe.
- Sword hit 2 and hit 3 hitboxes. Both projectiles have range 0. Hit 2's `BarrelLength` is 170 and hit 3 lunges at 600. The polygons were not read.
- Whether a kill returns a lodged bloodstone before the 16 s wait. Lua has one drop path.
- Rail reload duration. The wiki says 0.75 s. No single `ReloadTime` was on `GunWeapon`.
- Dash Nova's Sturdy duration, and Arthur's aura damage reduction. The rarity multipliers go from 1 to 2. The base was not read.
- Non-Zagreus aspect percents other than Nemesis, Poseidon, and the six Zagreus aspects above.
- Whether `DamagePerConsecutiveHit` still stacks when the heuristic inserts a 0.1 s idle.
- Marked duration: template 3.0 s, wiki 6 s.
