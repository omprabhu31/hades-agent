# Weapons and Combat Mechanics (Hades I)

## 1. Scope and sources

This digest covers the six Infernal Arms, all 24 weapon aspects and their unlock costs, Daedalus Hammers (with full Sword hammer priorities), core combat actions (Attack, Special, Cast, Dash, Call), backstab, enemy armour (`HealthBuffer` and `HitShields`), damage calculation, critical hits, and status effects inflicted by Zagreus. All Hades II material in the wiki dump is ignored.

- **Local wiki dump (`runtime/wiki/hades.fandom.com/pages/*.wiki`)**: `Infernal_Arms.wiki`, `Stygian_Blade.wiki`, `Eternal_Spear.wiki`, `Shield_of_Chaos.wiki`, `Heart-Seeking_Bow.wiki`, `Twin_Fists.wiki`, `Adamant_Rail.wiki`, `Daedalus_Hammer.wiki`, `Cast.wiki`, `Damage_Calculation.wiki`, `Status_effects.wiki`, `Armored_enemies.wiki`, `Gameplay_mechanics.wiki` (`Armor.wiki` is Hades II only and excluded).
- **Game scripts and SJSON data (ground truth)**: `Scripts/WeaponData.lua`, `Scripts/WeaponUpgradeData.lua`, `Scripts/WeaponUpgradeScripts.lua`, `Scripts/WeaponSets.lua`, `Scripts/TraitData.lua`, `Scripts/LootData.lua`, `Scripts/Combat.lua`, `Scripts/CombatPresentation.lua`, `Scripts/Powers.lua`, `Scripts/ShoutScripts.lua`, `Scripts/HeroData.lua`, `Scripts/MetaUpgradeData.lua`, `Scripts/RoomManager.lua`, `Scripts/UpgradeManager.lua`, `Scripts/RunManager.lua`, `Scripts/UIData.lua`, `Game/Weapons/PlayerWeapons.sjson`, `Game/Projectiles/PlayerProjectiles.sjson`, `Game/Projectiles/Projectiles.sjson`, `Game/Units/PlayerUnits.sjson`, `Game/Text/en/HelpText.en.sjson`.
- **Repository context**: `AGENTS.md`, `README.md`, `docs/plan.md`, `docs/game_state_reference.md`, `mod/AgentBridge.lua`, `agent/env/combat.py`, `agent/env/actions.py`, `agent/env/observations.py`, `agent/input/controller.py`, `agent/policy/heuristic.py`, `agent/macro/rules.py`, `agent/macro/mirror.py`, `agent/macro/house.py`.

## 2. Facts with numbers

### 2.1 Six Infernal Arms and unlock costs

Weapons unlock in the courtyard using Chthonic Keys (`LockKeys`; `Scripts/WeaponData.lua:9-10`, `104-105`, `382-383`, `656-657`, `1016-1017`, `2048-2049`). Sword is equipped/unlocked automatically on run start (`Scripts/UpgradeManager.lua:637`); the remaining five cost **24 Chthonic Keys** (`1 + 3 + 4 + 8 + 8`), gated by `FistUnlocked` (first 4 unlocked), `GunUnlocked` (first 5 unlocked), and `GameState.Flags.AspectsUnlocked` (all 6 unlocked plus `>= 1` lifetime Titan Blood; `Scripts/GameStateFlagData.lua:5-17`, `Scripts/RunManager.lua:1771-1777`).

| Weapon | Script ID | Keys | Gate (`RequiredTrueFlags`) | Base Attack (Proj / Dmg / Range) | Base Special (Proj / Dmg / Range) |
|---|---|---|---|---|---|
| Stygian Blade | `SwordWeapon` | 0 (default) | None | 3-hit combo: 20, 25, 30; Dash 30; arc/melee (`260` on Strike 1) | `SwordParry` radial AoE: 50, radius `380`, cooldown `0.5` s |
| Heart-Seeking Bow | `BowWeapon` | 1 | None | Charged arrow `10` base * up to `6.0` (`60`; Power Shot `70`); Dash up to `40` (`50` Power) | `BowSplitShot`: 9 arrows * `10` dmg, `12` deg spread, `Range 1000` |
| Shield of Chaos | `ShieldWeapon` | 3 | None | Bash `25` (`DamageRadius 160`); hold for Bull Rush (`4`-`40` via `ChargeDamageMultiplier 10`) | `ShieldThrow`: `15` dmg, `2` bounces (`NumJumps 2`), `Range 9999` |
| Eternal Spear | `SpearWeapon` | 4 | None | 3-hit stab: `25, 30, 30` (`Range 430`); Dash `20`; Spin `30 / 50 / 100` (`Radius 210/350/500`) | `SpearWeaponThrow`: `25` out (`Range 880`), `25` return; locks Attack until recalled |
| Twin Fists | `FistWeapon` | 8 (16 cum.) | `FistUnlocked` (first 4 unlocked) | 5-hit Pummel: `15` each (`AutoLockRange 360`); Dash `25` (`Range 260`) | `FistWeaponSpecial`: 2 * `30` (`Cooldown 0.5` s); Dash-Upper: 1 * `40` |
| Adamant Rail | `GunWeapon` | 8 (24 cum.) | `GunUnlocked` (first 5 unlocked) | 12-round mag: `10`/shot, `Range 710`, reload `0.75` s | `GunGrenadeToss`: `60` dmg, `DamageRadius 400`, `Range 600`, reload `1.5` s |

### 2.2 All 24 aspects and Titan Blood costs

Each weapon has four aspects (5 ranks each; `5 + 15 + 16 + 15 = 51` Titan Blood per weapon, 306 total; `Scripts/WeaponUpgradeData.lua:7-294`). Hidden aspect waking phrases require revealing Guan Yu first (5+ Titan Blood invested in non-Zagreus aspects and reaching the surface/final boss) plus 5+ Titan Blood invested in that weapon (`Infernal_Arms.wiki:85-150`, `Scripts/WeaponUpgradeData.lua:41-44, 90-93, 138-141, 186-189, 231-234, 282-285`).

| Weapon | Aspect (Trait ID) | Rank 1-5 Blood (Sum) | Effect at Ranks 1 / 2 / 3 / 4 / 5 |
|---|---|---|---|
| Blade | Zagreus (`SwordBaseUpgradeTrait`) | 1/1/1/1/1 (5) | Attack & move speed `+3% / +6% / +9% / +12% / +15%` (`TraitData.lua:38298-38358`) |
| Blade | Nemesis (`SwordCriticalParryTrait`) | 1/2/3/4/5 (15) | `+15% / +18.75% / +22.5% / +26.25% / +30%` Attack crit for `3.0` s after Special (`TraitData.lua:20274-20324`) |
| Blade | Poseidon (`DislodgeAmmoTrait`) | 2/2/3/4/5 (16) | Special dislodges cast Bloodstones; `+10% / +20% / +30% / +40% / +50%` Cast dmg (`TraitData.lua:38632-38655`) |
| Blade | Arthur (`SwordConsecrationTrait`) | 3/3/3/3/3 (15) | `+50` max HP; heavy combo `60 / 80 / 200`, Dash `50`; Special (`70`) drops 8 s `400`-rad aura (`80%` proj slow, trap disable, `20%/25%/30%/35%/40%` dmg reduction; `TraitData.lua:20424-21155`) |
| Spear | Zagreus (`SpearBaseUpgradeTrait`) | 1/1/1/1/1 (5) | Special dmg, range, speed, charge speed `+10% / +13.75% / +17.5% / +21.25% / +25%` (`TraitData.lua:38431-38501`) |
| Spear | Achilles (`SpearTeleportTrait`) | 1/2/3/4/5 (15) | Special rushes to spear (`SpearRushWeapon`, `25` dmg); next 4 Attacks/Casts deal `+50% / +75% / +100% / +125% / +150%` (`TraitData.lua:42030-42066`) |
| Spear | Hades (`SpearWeaveTrait`) | 2/2/3/4/5 (16) | Larger Spin applies 10 s mark: `+30% / +60% / +90% / +120% / +150%` Attack/Special dmg (`TraitData.lua:41748-41877`) |
| Spear | Guan Yu (`SpearSpinTravel`) | 3/3/3/3/3 (15) | Max HP & healing `-70% / -65% / -60% / -55% / -50%`; throwing Spin (`1` HP/hit heal); combo `40/60/100`, Special `45` (`TraitData.lua:27739-27774`) |
| Shield | Zagreus (`ShieldBaseUpgradeTrait`) | 1/1/1/1/1 (5) | Attack & Dash-Strike base dmg `+3 / +6 / +9 / +12 / +15` (`TraitData.lua:38504-38554`) |
| Shield | Chaos (`ShieldRushBonusProjectileTrait`) | 1/2/3/4/5 (15) | Bull Rush empowers next Special with `+1 / +2 / +3 / +4 / +5` extra shields (`TraitData.lua:23454-23505`) |
| Shield | Zeus (`ShieldTwoShieldTrait`) | 2/2/3/4/5 (16) | Special becomes Blitz Disc (`7.5` base * `1 / 1.75 / 2.5 / 3.25 / 4.0`, tick `0.3` s), Attack stays active (`TraitData.lua:25985-26250`) |
| Shield | Beowulf (`ShieldLoadAmmoTrait`) | 3/3/3/3/3 (15) | Take `+10%` dmg; Casts load into Dragon Rush (`40` Bash, `50` Rush, `+20%..+100%` Dragon Rush dmg & area) |
| Bow | Zagreus (`BowBaseUpgradeTrait`) | 1/1/1/1/1 (5) | Attack & Dash-Strike crit chance `+3% / +6% / +9% / +12% / +15%` (`TraitData.lua:38374-38424`) |
| Bow | Chiron (`BowMarkHomingTrait`) | 1/2/3/4/5 (15) | Special seeks last Attack target; max homing arrows `4 / 5 / 6 / 7 / 8` (wiki; script scales fire-interval/count via `RarityLevels`, `TraitData.lua:39856-39910`) |
| Bow | Hera (`BowLoadAmmoTrait`) | 2/2/3/4/5 (16) | Casts load into Attack; lodged drop time `10 / 8 / 6.67 / 6.15 / 5` s (wiki; `AmmoReclaimTimeDivisor` in `TraitData.lua:40155`) |
| Bow | Rama (`BowBondTrait`) | 3/3/3/3/3 (15) | Wide heavy arrows (`2.1x` charge time, `+100%` charge dmg); 3-arrow Special marks Shared Suffering (`30%/37.5%/45%/52.5%/60%` Attack dmg shared, `TraitData.lua:40498-40730`) |
| Fists | Zagreus (`FistBaseUpgradeTrait`) | 1/1/1/1/1 (5) | Passive Dodge chance `+5% / +7.5% / +10% / +12.5% / +15%` (`TraitData.lua:36694-36744`) |
| Fists | Talos (`FistVacuumTrait`) | 1/2/3/4/5 (15) | Magnetic Cutter Special pulls foes (`20` dmg); `+10% / +20% / +30% / +40% / +50%` Attack & Cast dmg for 6 s (`TraitData.lua:33483-33550`) |
| Fists | Demeter (`FistWeaveTrait`) | 2/2/3/4/5 (16) | Every 12 Attack hits empowers Special with `+1 / +2 / +3 / +4 / +5` hits (`TraitData.lua:36752-36795`) |
| Fists | Gilgamesh (`FistDetonateTrait`) | 3/3/3/3/3 (15) | `+2` dashes (`ChangeValue = 2`, `ChangeType = "Add"` on `ClipSize`, `TraitData.lua:37455-37458`); claws `60` dmg; Dash-Upper applies 4 s Maim (`+25%` dmg taken, `+50%` dmg dealt, `100 / 175 / 250 / 325 / 400` burst, `TraitData.lua:37025-37444`) |
| Rail | Zagreus (`GunBaseUpgradeTrait`) | 1/1/1/1/1 (5) | `+4 / +6 / +8 / +10 / +12` Max Ammo (`TraitData.lua:38575-38622`) |
| Rail | Eris (`GunGrenadeSelfEmpowerTrait`) | 1/2/3/4/5 (15) | Absorbing Special blast grants `+15% / +30% / +45% / +60% / +75%` global dmg for `4` s (`TraitData.lua:30945-31035`) |
| Rail | Hestia (`GunManualReloadTrait`) | 2/2/3/4/5 (16) | Manual reload empowers next shot to `50 / 75 / 100 / 125 / 150` base dmg and `1050` range (`TraitData.lua:38811-38900`) |
| Rail | Lucifer (`GunLoadedGrenadeTrait`) | 3/3/3/3/3 (15) | Continuous beam (`Cooldown 0.13` s); Hellfire orbs radiate and detonate for `50 / 62.5 / 75 / 87.5 / 100` (`TraitData.lua:38975-39250`) |

### 2.3 Daedalus Hammers (general rules and Stygian Blade pool)

Up to 2 Daedalus Hammers are offered per run (1 in Tartarus/Asphodel, 1 in Elysium or Styx if missed; Anvil of Fates in Styx swaps 1 for 2 random hammers; `Daedalus_Hammer.wiki:12`). Hammer choices cannot be rerolled (`WeaponUpgrade` in `Scripts/LootData.lua:11500+`). The active Sword pool in `Scripts/LootData.lua` (`WeaponUpgrade.Traits`) contains exactly 12 general upgrades and 1 Arthur-exclusive upgrade:

| Hammer | Script ID | Effect (ground truth) | Exclusions (`RequiredFalseTraits`) |
|---|---|---|---|
| Flurry Slash | `SwordTwoComboTrait` | Hold Attack for 2-hit `25`-dmg continuous loop (`ChargeTime * 0.8`, `FullyAutomatic = true`; `TraitData.lua:21470-21602`) | World Splitter, Cruel Thrust, Arthur |
| Double Edge | `SwordDoubleDashAttackTrait` | Dash-Strike hits twice (`NumProjectiles = 2`, `0.1` s interval) and deals `+20%` dmg (`TraitData.lua:21158-21223`) | None |
| Piercing Wave | `SwordThrustWaveTrait` | Attack & Dash-Strike fire a `30`-dmg piercing wave (`Range 1050`, `Speed 950`; `TraitData.lua:21225-21251`) | None |
| Cursed Slash | `SwordCursedLifeStealTrait` | Attack (`SwordWeapon/2/3`, not Dash-Strike) heals `2` HP/hit; Max HP `* 0.4` (`-60%`; `TraitData.lua:22005-22047`) | Requires MaxHP >= 10 |
| Cruel Thrust | `SwordCriticalTrait` | `SwordWeapon3` deals `+200%` dmg (`3.0x`) and `+40%` crit chance (`TraitData.lua:20212-20245`) | Flurry Slash, World Splitter, Arthur |
| World Splitter | `SwordHeavySecondStrikeTrait` | Replaces Attack with slow `90`-dmg chop (`SwordWeapon2`, `ChargeTime * 1.56`, `Cooldown 0.32` s; `TraitData.lua:21714-21901`) | Flurry Slash, Cruel Thrust, Arthur |
| Breaching Slash | `SwordHealthBufferDamageTrait` | Physical attacks deal `+300%` dmg (`HealthBufferDamageMultiplier = 4`) to Armour (`TraitData.lua:20247-20265`) | None |
| Shadow Slash | `SwordBackstabTrait` | `SwordWeapon/2/3` (not Dash-Strike) deal `+200%` backstab dmg (`HitVulnerabilityMultiplier = 3`; `TraitData.lua:22212-22231`) | None |
| Hoarding Slash | `SwordGoldDamageTrait` | Physical attacks add `0.05 * CurrentRun.Money` flat bonus dmg (`Combat.lua:384-386`, `TraitData.lua:33861-33879`) | None |
| Super Nova | `SwordSecondaryAreaDamageTrait` | Special `SwordParry` gains `+20%` dmg and `+20%` radius (`380 -> 456`; `TraitData.lua:21604-21631`) | None |
| Double Nova | `SwordSecondaryDoubleAttackTrait` | `SwordParry` hits twice (`0.2` s interval), removes knockback (`ImpactVelocity = 0`; `TraitData.lua:21633-21711`) | None |
| Dash Nova | `SwordBlinkTrait` | Special lunges forward (`SwordSpecialMiniDash` blink) and grants Sturdy (`30%` dmg reduction) for `1.0` s (`TraitData.lua:34239-34419`) | Incompatible with Hermes Special speed (`HermesSecondaryTrait` checks it) |
| Greater Consecration | `SwordConsecrationBoostTrait` | Arthur aura radius `+178` (`~+45%` of `400`) and `+10%` extra enemy slow (`TraitData.lua:22139-22186`) | Requires Arthur (`SwordConsecrationTrait`) |

### 2.4 Core combat moves, frame-clock conversion, and 0.1 s tap compatibility

Lead facts (`agent/env/combat.py`, `agent/input/controller.py`, `agent/policy/heuristic.py`): one env step is 2 bridge frames of `0.05` s (`0.1` s of game time). The controller holds repeated buttons across steps, **but `heuristic.py` forces `IDLE` after any repeated button**, so the heuristic only performs single-step (`~0.1` s) taps.

**Clock behind `*Frames` fields**: `PlayerWeapons.sjson` specifies `ChargeTimeFrames` and `DurationFrames` without printing a tick rate in Lua/SJSON. By cross-checking paired fields in the same weapon entries (`RushWeaponSelfSlow` `DurationFrames = 15` beside `RushWeaponInvulnerable` `Duration = 0.24` s and `BlinkDuration = 0.21` s; `SwordWeapon2` `ChargeTimeFrames = 10` beside `FistWeapon` `ChargeTime = 0.16` s), the underlying simulation clock is **60 Hz (`1 frame = 1/60 s = 16.67 ms`) (inferred, high confidence)**.

| Move (`PlayerWeapons.sjson`) | Charge / Wind-up | Release / Lock Behaviour | Post-Fire Disable (`DurationFrames` -> s, inferred) | Range / Radius (`PlayerProjectiles.sjson`) | Fires on 0.1 s Tap? |
|---|---|---|---|---|---|
| `RushWeapon` (Dash) | `0` s | Instant blink (`BlinkDuration 0.21` s), `0.24` s i-frames, `ClipSize 1` (+1 Mirror), `0.74` s regen | `12` f (`0.20` s) move lock, cancelable | `WeaponRange 300`, `BlinkMaxRange 400` | **Yes (1 step)** |
| `RangedWeapon` (Cast) | `13` f (`0.217` s) | `LockTriggerForCharge = true`, `FireOnRelease = false`; `Cooldown 0.2` s; `1` ammo (+2 Mirror) | `6` f (`0.10` s) hard, `24` f (`0.40` s) cancelable | `Range 1100`, `Speed 900`, `50` dmg, `AmmoDropDelay 16` s | **Yes (1 step)** via trigger lock, but commits ~`0.32` s (inferred) |
| `SwordWeapon` (Strike 1) | `4` f (`0.067` s) | `CancelChargeOnRelease = false`, `SwapOnFire = SwordWeapon2` | `5` f (`0.083` s) hard, `11` f (`0.183` s) cancelable | Arc `-75..90` deg, `Range 260`, `20` dmg | **Yes (1 step)** |
| `SwordWeaponDash` | `0` s | `ControlWindow 0.45` s after Dash, `Cooldown 0.02` s | `6/10` f (`0.10/0.17` s) hard, `22` f (`0.37` s) cancelable | `30` dmg, `AutoLockRange 250` | **Yes (1 step)** |
| `SwordWeapon2` (Chop) | `10` f (`0.167` s) | `CancelChargeOnRelease = true`, `ControlWindow 0.425` s | `3` f (`0.05` s) hard, `14` f (`0.233` s) cancelable | Melee (`BarrelLength 170`), `25` dmg | **No (needs 2 steps / 0.2 s hold)** |
| `SwordWeapon3` (Thrust) | `0.30` s | `CancelChargeOnRelease = true`, `SelfVelocity 600`, `ControlWindow 0.35` s | `12` f (`0.20` s) hard, `25/33` f (`0.42/0.55` s) cancelable | `30` dmg, heavy knockback (`3000`) | **No (needs 3 steps / 0.3 s hold)** |
| `SwordParry` (Sword Special) | `0.30` s (`0.50` s Arthur) | `LockTriggerForCharge = true`, `Cooldown 0.5` s; resets combo to `SwordWeapon` | `14` f (`0.233` s) hard, `25` f (`0.417` s) cancelable | `DamageRadius 380`, `50` dmg (`70` Arthur) | **Trigger-locks for 3 steps (`0.3` s)**; vulnerable during wind-up (`5` steps on Arthur) |
| `ShieldWeapon` / `ShieldThrow` | `0` s / `0` s | Instant tap; holding `ShieldWeapon` transitions to `ShieldWeaponRush` (`MinCharge 0.2` * `0.8` s = `0.16` s) | `10` f (`0.167` s) / `DisableOwner 0.3` s (`13` f) | Bash `160` rad (`25` dmg); Throw `9999` (`15` dmg) | **Yes (1 step)**; Bull Rush needs **2+ steps** |
| `SpearWeapon` / `Dash` / `Throw` | `7` f (`0.117` s) / `1` f / `0.16` s | `SpearWeapon` (`LockTrigger = true`); `SpearWeaponSpin` (`0.26` s Tier 1, then sequential `0.33 + 0.66 = 0.99` s waits, `Scripts/Combat.lua:2389-2427`) | `12` f (`0.20` s) / `12` f / `6` f (`0.10` s) | Stab `430`; Throw `880` (`Cooldown` until recall) | Dash **Yes**; Stab1 borderline (`0.117` s, trigger-locked); Spin **No (3-10 steps)** |
| `BowWeapon` / `BowSplitShot` | `0.60` s (`MinCharge 0.2` = `0.12` s) / `0.10` s | `BowWeapon` `FireOnRelease = true`, cancels below `0.12` s; `BowSplitShot` `MinCharge 1.0` at `0.10` s | `5` f (`0.083` s) / `20` f (`0.33` s) | Arrow `900` (`45` * `20` max); Volley `1000` | Attack **No (2-6 steps)**; Special borderline (`1-2` steps) |
| `FistWeapon` / `2..5` / `SpecialDash` | `0.16` s / `0.08` s / `0.11` s | `FullyAutomatic = true`, `CancelChargeOnRelease = false`; `Special` `0.18` s | `3` f (`0.05` s) / `8` f (`0.133` s) | `AutoLockRange 360`; Dash `260`; Special `325` | `Fist2..5`/Dash **Yes**; `Fist1` (`0.16` s) & `Special` (`0.18` s) trigger-lock ~2 steps |
| `GunWeapon` / `GunGrenadeToss` | `4` f (`0.067` s) / `0.10` s | `GunWeapon` `Cooldown 0.1` s, `MaxAmmo 12`, `ActiveReloadTime 0.75` s (`ReloadDelay 0.2` s, `Scripts/WeaponData.lua:129-130`); Grenade `MinCharge 0`, `FireOnRelease = true` | `4` f (`0.067` s) / `5` f (`0.083` s) | `Range 710` / `Range 600` (`DamageRadius 400`) | **Yes (1 step)** (until ammo empty) |
| Call (`Shout`) | `0` s (`OnControlPressed`) | `ShoutScripts.lua:44-62`: requires `SuperMeter >= SuperCost` (`25`, `20` Artemis, `50` Hades) & active combat; `SuperMeterLimit = 100` (`RunManager.lua:77`) | Brief freeze (`SuperPresentation`) | Varies by god (`1.2`-`1.5` s per pip; full bar `2x`-`6x` duration or burst) | **Yes (1 step)** |

### 2.5 Backstab, armour (`HealthBuffer` / `HitShields`), damage formula, crits, and status effects

- **Damage formula (`Scripts/Combat.lua:373-676, 750-753`)**:
  `Damage = round(BaseDamage * DamageMultipliers * DamageReductionMultipliers) + DamageAdditions`
  - **Base damage**: Projectile `DamageLow`/`DamageHigh` (plus charge scaling, consecutive hit bonuses, or replacement hammers).
  - **Additive multipliers (`>= 1.0`, `Combat.lua:402-409`)**: Most `%` damage bonuses sum into `damageMultipliers` (`1 + sum(mult - 1)`), including attack/special boons, Backstab (`Shadow Presence` `+10%`/rank = `+50%` max, `Shadow Slash` `+200%`), `Boiling Blood` (`+10%`/rank = `+50%`), `Privileged Status` (`+20%`/rank = `+40%` at `>= 2` status curses), `Fiery Presence`, `Breaching Slash` (`+300%` vs `HealthBuffer`), Chaos boons, and `Power Shot`.
  - **Multiplicative reductions (`< 1.0`, `Combat.lua:414-423`)**: Damage reductions (Weak, Bronze Skin, Arthur Aura `0.80..0.60`, Sturdy `0.70`) multiply together into `damageReductionMultipliers`.
  - **Flat additions (`CalculateDamageAdditions`, `Combat.lua:373-391`)**: Added *after* `round(Base * mult)` - notably `Hoarding Slash` (`0.05 * CurrentRun.Money`).
- **Backstab (`HitVulnerability`)**: Projectiles with `UseVulnerability = true` trigger backstab multipliers when striking from behind (`PlayerProjectiles.sjson`). Cast (`RangedWeapon`), Sword Special (`SwordParry`), Spear Spin (`SpearWeaponSpin*`), and Rail Special (`GunGrenadeToss`) all have `UseVulnerability = false` and **cannot backstab** (`PlayerProjectiles.sjson:395, 2260, 2833, 3742`). Athena's *Exposed* (`AthenaBackstabVulnerability`) adds incoming backstab vulnerability (`Combat.lua:3582-3590`).
- **Armour (`HealthBuffer`) and Hit Shields (`HitShields`) (`Combat.lua:1063-1123`)**:
  1. `HitShields` (Pact *Damage Control* or Savior elites) absorb 1 hit completely per shield (`enemy.HitShields = enemy.HitShields - 1`, `Combat.lua:1070-1073`), hiding underlying HP/armour (`CombatPresentation.lua:635-637`).
  2. `HealthBuffer` (yellow armour bar on Elites/Minibosses) makes enemies immune to stuns (`ImmuneToStun = true`, `Combat.lua:1106`) and blocks knockback until depleted. When a hit depletes `HealthBuffer`, **excess damage does not overflow** (`leftOverDamage = 0`, `Combat.lua:1087-1093`) and triggers a `1.0` s `ArmorBreakStun` (`PlayerWeapons.sjson:3439`, `Combat.lua:1122`).
  3. On critical hits, `CriticalHealthBufferMultiplier` (Artemis *Hide Breaker*) adds extra armour damage multiplicatively (`Combat.lua:1079-1081`).
- **Critical hits (`IsCrit`)**: Base critical hits deal **3.0x damage (`+200%` bonus)** (`Damage_Calculation.wiki:61`; `Combat.lua:750-753` receives pre-scaled `DamageAmount` with `triggerArgs.IsCrit` from the engine unless `ForceCrit` is set). Crit chances from `CriticalHitChance` / `CritAddition` stack additively (`SwordCriticalParryTrait` `+15%..30%`, `SwordCriticalTrait` `+40%`, `Pressure Points`, *Marked*). *Clean Kill* (`ArtemisCriticalTrait`) adds to `CritMultiplierAddition` (`+15%` Common; `TraitData.lua:6611`).
- **Status effects Zagreus inflicts (`PlayerProjectiles.sjson`, `Scripts/TraitData.lua`, `Scripts/Powers.lua`)**:

| Effect (`Script Name`) | Source | Duration & Stacks | Gameplay Effect | `IsVulnerabilityEffect` (Privileged Status)? |
|---|---|---|---|---|
| Weak (`ReduceDamageOutput`) | Aphrodite | `4.0` s, 1 stack | Victim deals `-30%` damage (`Modifier = 0.7`, `PP:780-788`) | Yes |
| Hangover (`DamageOverTime`) | Dionysus | `4.0` s, max `5` stacks | Damage tick every `0.5` s (`PP:7662-7674`) | Yes |
| Chill (`DemeterSlow`) | Demeter | `8.0` s, max `10` stacks | Victim slowed (`4%`/stack in wiki, `PP:951-967`) | Yes |
| Doom (`DelayedDamage`) | Ares | `1.1` s, 1 stack | Burst damage on expiry (`PP:1252-1268`) | Yes |
| Marked (`CritVulnerability`) | Artemis | `6.0` s, 1 stack | Increases incoming crit chance (`BaseValue 0.30` trait scaling, `PP:4988-4996`) | Yes |
| Jolted (`ZeusAttackPenalty`) | Zeus | `10.0` s or next attack | Next enemy attack triggers AoE lightning (`PP:7878-7883`, `TraitData.lua:36473`) | Yes |
| Exposed (`AthenaBackstabVulnerability`) | Athena | `5.0` s, 1 stack | Increases backstab damage taken (`PP:1032-1038`, `Combat.lua:3588`) | Yes |
| Ruptured (`DamageOverDistance`) | Poseidon (*Razor Shoals*) | `3.0` s, `0.2` s cooldown | Deals damage while victim moves (`PP:192-207`) | Yes |
| Charmed (`Charm`) | Aphrodite | `0` s base (overridden by boon) | Victim attacks enemies (`Combat.lua:3623`, `PP:8092-8099`) | **No** (`Damage_Calculation`/wiki + no flag on `Charm`) |
| Maim (`FistDetonationDamage` + `MarkRuptureTarget`) | Gilgamesh Dash-Upper | `4.0` s | Victim takes `+25%` dmg, deals `+50%` dmg, bursts `100-400` (`TraitData.lua:37380-37444`) | **No** (aspect effect, not Olympian) |
| Hallowed Ground (`ConsecrationSlow`) | Arthur Special | While in `400`-rad aura (`8` s) | Slows foes & enemy projectiles (`0.20` proj speed, `PP:5504`) | **No** (`Status_effects.wiki:39`) |

### 2.6 Wiki vs script disagreements

1. **Unused Sword Hammers in `TraitData.lua`**: `TraitData.lua:21281-21468, 21903-22004, 22187-22211` defines `SwordRandomExplosionTrait`, `SwordThirdStrikeChargeTrait`, `SwordConsecutiveFirstStrikeTrait`, `SwordSecondaryNovaWaveTrait`, `SwordSecondaryBlinkTrait`, and `SwordSecondaryReflectionTrait`, but `Scripts/LootData.lua` (`WeaponUpgrade.Traits`) excludes them, matching the wiki's 13 active Sword Hammers.
2. **Hoarding Slash (`SwordGoldDamageTrait`)**: `Stygian_Blade.wiki:202` states bonus damage equals `5%` of current Obols; `Scripts/Combat.lua:384-386, 753` proves this is a **flat post-multiplier addition** (`0.05 * Money`), not a percentage multiplier.
3. **Spear Throw range**: `Eternal_Spear.wiki:74` gives `850`; `Game/Weapons/PlayerWeapons.sjson:1511` uses `AutoLockRange = 850`, while `Game/Projectiles/PlayerProjectiles.sjson:2318` sets actual projectile `Range = 880`.
4. **Arthur Special ("Nova Smash" during aura)**: `Stygian_Blade.wiki:152` distinguishes a second Special inside Hallowed Ground as "Nova Smash"; in `Scripts/TraitData.lua:20429-20431, 21079-21088` it is the same `SwordParry` (`70` dmg, `ChargeTime = 0.5` s) spawning `ConsecrationField` (`TotalFuse = 8` s).
5. **Bow Dash-Strike minimum damage**: `Heart-Seeking_Bow.wiki:22` lists `20 to 40`; `PlayerProjectiles.sjson:1850, 1911` sets `DamageLow = 10` with `ChargeDamageMultiplier = 4.0` and `MinChargeToFire = 0.3` (`19` at min charge, rounded to `20` on wiki, inferred).
6. **Weak reduction & Chill/Rupture**: `Status_effects.wiki:52` says "at least 30%" (`Modifier = 0.7`, exact 30% base in `PlayerProjectiles.sjson:783`); `Armor.wiki` is entirely Hades II data.

## 3. For the agent

### a. Perception

Only on-screen, human-visible state may enter `obs` (`AGENTS.md` rule 5).

| Combat Feature | Drawn on Screen | Currently in `mod/AgentBridge.lua` & `docs/game_state_reference.md`? | Safe Script Field for Mod (`obs` only) |
|---|---|---|---|
| Equipped weapon & aspect | Weapon kit/model & aspect icon on tray | **Yes**: `obs.hero.weapon`, `obs.hero.traits` (`AgentBridge.lua:132-139`) | Already exported (`GetEquippedWeapon()`, non-hidden `Hero.Traits`) |
| Cast ammo & lodged stones | HUD counter `UI_AmmoText`, bloodstone icons on enemies/hero | **Partial**: `castAmmo`/`castAmmoMax` (`AgentBridge.lua:121-124`); lodged stones & reload timer **not** exported | `TableLength(e.StoredAmmo)` per enemy (`EnemyHealthDisplayAnchors[id.."storedAmmo"]`), `ScreenAnchors.StoredAmmo` on hero, `ScreenAnchors.AmmoIndicatorUIReloads` non-empty (`game_state_reference.md:121`) |
| Call gauge | Pips below HP bar, max flash | **Yes**: `callPips`, `callPipPartial` (`AgentBridge.lua:126-130`); raw points in `info.superMeter` | Already exported; also add `callActive = hero.SuperActive == true` (`ShoutScripts.lua:112`) and `callMaxed` |
| Enemy armour, shields, break stun | Yellow outline & yellow bar, shield pips, ArmorBreak flash | **Yes**: `armorFrac`, `shields`, `elite`, `eliteAttrs` (`AgentBridge.lua:194-207`) | Already exported; note `EnemyArmorIcon` / `ArmorBreakPresentation` (`CombatPresentation.lua:509, 781`) |
| Status curses on enemies | Hangover/Chill icons + stack count, Rupture/Maim icon, Privileged Status icon (`HealthbarVulnerability`), body FX | **No**: none exported in `obs.enemies` | Read `EnemyHealthDisplayAnchors[id.."poisonstatus"]`, `"freezestatus"`, `"rupturestatus"`, `"vulnerabilityIndicator"` presence and `e.ActiveEffects.DamageOverTime` / `DemeterSlow` stacks only when those anchors exist (`CombatPresentation.lua:214-449`) |
| Rail ammo (`GunWeapon`) | Mag counter next to HP bar | **No** (`ScreenAnchors.GunUI` not exported) | When `obs.hud and ScreenAnchors.GunUI ~= nil`: `GetWeaponProperty({ Id = hero.ObjectId, WeaponName = "GunWeapon", Property = "Ammo" })` (`game_state_reference.md:123`) |
| Arthur aura / Sturdy / Nemesis buff | Ground circle (`ConsecrationField`), light shield (`HyperArmorLoop`), crit sparkles (`ArtemisCritSparkles`) | **No** | Track own `ConsecrationField` spawn position + 8 s duration via `OnWeaponFired` (`SwordParry` under `SwordConsecrationTrait`), or `hero.ActiveEffects.SwordPostParryCritical` presence while `FrontFx` sparkles draw (`PlayerWeapons.sjson:2193`) |
| Backstab facing | Enemy body orientation `angle` | **Yes**: `u.angle` exported (`AgentBridge.lua:182`) | Already exported; compare hero->enemy angle with `u.angle` |
| Dash cooldown / i-frames | Afterimage only (no meter) | **No** (only `RushWeaponDisable` lock is readable) | Keep cooldown **hidden** (`game_state_reference.md:144-153`); policy infers from action history |

### b. Decisions

1. **Easiest weapon/aspect for an imperfect agent**:
   - **Immediate (0 Keys, 0 Blood)**: `SwordWeapon` (Zagreus) works with 0.1 s taps (`ChargeTimeFrames = 4`) and wide `-75..90` deg arc, **but** short range (`260`) and `0.3` s Special/Combo3 commitment expose the agent to counter-hits.
   - **Best early unlock (3 Keys, 0 Blood)**: **Shield of Chaos (`ShieldWeapon`, Zagreus)** is the strongest fit for an imperfect agent. Both `ShieldWeapon` (`ChargeTime = 0`, `160` rad knockback + `90` deg frontal projectile block for `0.19` s) and `ShieldThrow` (`ChargeTime = 0`, auto-bouncing ranged AoE) fire cleanly on a 0.1 s tap. Once multi-step holds are enabled, `ShieldWeaponRush` (`AngleCoverage = 125` frontal invulnerability while holding Attack) trivialises projectiles and bosses.
   - **Best late-Key option (16 Keys total, 0-5 Blood)**: **Twin Fists (`FistWeapon`, Zagreus)** gives passive `+5%-15%` Dodge, `360`-unit auto-lock, and continuous holding (`FullyAutomatic = true`), though short range requires good dash-disengage. **Avoid Bow** (`FireOnRelease = true`, `0.12` s minimum hold cancels 0.1 s taps) until multi-step holds work.
2. **Stygian Blade Daedalus Hammer priority ranking (for tap/basic agent -> Heat 0)**:
   1. **Flurry Slash (`SwordTwoComboTrait`)**: Eliminates the slow `0.167` s Strike 2 and `0.30` s Strike 3 commitments; `25` dmg continuous loop (`ChargeTime * 0.8`) fixes the heuristic's combo drop.
   2. **Piercing Wave (`SwordThrustWaveTrait`)**: Adds `30` dmg at `Range 1050` to every swing (`SwordWeapon` + `SwordWeaponDash`), giving the melee agent safe ranged poke.
   3. **Double Edge (`SwordDoubleDashAttackTrait`)**: Doubles Dash-Strike (`2 * 30 * 1.2 = 72` base dmg), turning defensive dashes into primary burst.
   4. **Breaching Slash (`SwordHealthBufferDamageTrait`)**: `+300%` (`4x`) dmg vs `HealthBuffer` shreds Elite/Miniboss armour before enemies can act unhindered.
   5. **Hoarding Slash (`SwordGoldDamageTrait`)**: Flat `+5%` of current Obols per hit (strong if saving gold, weak if spending everything at Charon).
   6. **Double Nova (`SwordSecondaryDoubleAttackTrait`) / Super Nova (`SwordSecondaryAreaDamageTrait`)**: Only useful once multi-step holds allow reliable `SwordParry` (`0.3` s).
   7. **Shadow Slash (`SwordBackstabTrait`)**: `+200%` backstab; high ceiling if policy flanks behind `u.angle`, low value for front-facing heuristic.
   8. **Dash Nova (`SwordBlinkTrait`) / Cruel Thrust (`SwordCriticalTrait`)**: Require `SwordParry` (`0.3` s) or full 3-hit combo (`0.3` s Thrust), so low priority until holds exist.
   9. **World Splitter (`SwordHeavySecondStrikeTrait`)**: High commitment (`ChargeTime * 1.56`, `Cooldown 0.32` s); dangerous for reactive dodging.
   10. **Cursed Slash (`SwordCursedLifeStealTrait`)**: `-60%` Max HP makes boss hits (`15-40` dmg) lethal; avoid unless paired with Flurry Slash + high Mirror Thick Skin.
3. **Move-usage rules vs current `agent/policy/heuristic.py`**:
   - Current heuristic (`agent/policy/heuristic.py:15-21, 77-80`): `preferred_min = 90`, `preferred_max = 180`, `attack_range = 200`, `cast_min = 160`, `cast_max = 550`, `dash_range = 95`, checks Cast before Attack, and forces `IDLE` on repeated buttons.
   - **Rule adjustments for `SwordWeapon`**:
     - Keep `attack_range <= 210` (Strike 1 `Range 260`, Dash-Strike `AutoLockRange 250`, minus `40-50` unit margin); stand at `120-200` units rather than `90-180` to reduce contact damage while still landing Strike 1 (`Range 260`).
     - **Do not use `SwordParry` (Special) with single-step taps**; only use Special when the agent can hold `3` steps (`0.3` s) or against `>= 2` enemies inside `350` units (radius `380`) while safe from telegraphs.
     - **Cast (`RangedWeapon`)**: `Range = 1100`, `ChargeTimeFrames = 13` (`~0.217` s root). Restrict Cast to `220 <= distance <= 800` (not `160`, where casting roots Zagreus inside enemy melee range!) and only when `firedAgo` is recent/safe, targeting the highest-HP or armoured enemy so `Boiling Blood` (`+50%` at rank 5) applies.
     - **Dash (`RushWeapon`)**: Use proactively on enemy attack wind-ups (`firedAgo` / pre-attack cues) rather than only *after* taking damage (`self._damage_steps` in `heuristic.py:67`), chaining `DASH -> ATTACK` (`SwordWeaponDash`, `ChargeTime = 0`, `30` dmg) to close gaps instead of walking.
     - **Call (`Shout`)**: Fire immediately (`CALL` button added to `actions.py`) whenever `callPips >= 1` and either `hp_fraction < 0.35` (defensive calls like Athena/Poseidon) or facing a boss/armoured wave (`callPips == max` for burst calls like Artemis/Aphrodite).
4. **Weapon-switch heuristic parameters (`hero.weapon` dispatch, inferred)**: Keep the policy/heuristic ranges keyed by `hero.weapon` (`agent/env/observations.py` omits it today) so unlocking Shield or Spear never reuses Sword's `200` attack reach:

   | Weapon (`hero.weapon`) | Engage Band | Attack <= | Cast Band | Required Hold (steps of `0.1` s) | Key Policy Guardrail (inferred) |
   |---|---|---|---|---|---|
   | `SwordWeapon` (current) | `120-200` | `210` | `220-800` | Attack1 `1`, Combo2/3 `2-3`, Special `3` | Do not idle only `0.1` s after Hit 1 unless holding Hit 2 (`0.167` s) |
   | `ShieldWeapon` (priority unlock) | `100-155` | `150` | `220-800` | Bash `1`, Bull Rush `2-8`, Throw `1` | Hold Attack into frontal telegraphs (`125` deg guard); recall Throw visually |
   | `SpearWeapon` | `240-360` | `400` | `420-800` | Stab1 `2` (or `1` latch test), Throw `2`, Spin `3-10` | Never start Throw (`0.8` s reload) mid-pressure without a recall window |
   | `FistWeapon` | `90-150` | `180` | `220-800` | Opener `2` (latched), Chain `1+`, Dash-Upper `2` | Dash out immediately if target has `HealthBuffer` (`ImmuneToStun`) |
   | `BowWeapon` | `320-600` | `750` | `350-850` | Shot `2-6`, Special `1-2` (`0.7` s post-lock) | Blocked by tap-only loop; enable `2+` step holds before equipping |
   | `GunWeapon` | `400-650` | `680` | `250-800` | Bullet `1+` (`0.1` s cd), Bomb `1` (`1.5` s reload) | Reload manually (`0.75` s active) during safe clears rather than empty stall |

### c. Learning

- **Action space gap**: `agent/env/actions.py:12` defines `BUTTONS = (None, "attack", "special", "cast", "dash")` - **missing `"call"`** (even though `DEFAULT_BINDINGS` in `controller.py:26` binds `"call": 0x03`). Add `"call"` (and optionally `"reload"` once Rail is used) or trigger Call via a rule/wrapper.
- **Multi-step hold & combo awareness**: Because `controller.py` already sustains held buttons across steps (`action.buttons` in `held`), a learned PPO policy can hold Attack/Special/Charge moves **only if** the observation includes weapon/combo readiness or recent button hold duration (`_actions` in `HistoryEncoder` gives 2 steps = `0.2` s, which is too short for `0.3` s Thrust/Special or `0.6` s Bow!). Increase action history or add a `held_steps` counter for the active button.
- **Reward shaping (hidden values permitted per `AGENTS.md` rule 5)**:
  - Keep `whiff_penalty` small (`0.01-0.03`) with `whiff_window_steps = 5` (`0.5` s, `agent/env/combat.py:45-46`) to stop idle-swinging outside `260` range.
  - Add a **Backstab / Boiling Blood / Status-curse bonus** (`+0.02` when `triggerArgs.HitVulnerability` or `StoredAmmo` hit occurs) and an **Armour-break bonus** (`+0.15` when `HealthBuffer` hits `0`, rewarding focus fire on elites rather than splitting damage).
  - Add a **Dash-dodge shaping term**: small reward (`+0.03`) for dashing while an enemy is in attack/near range without taking damage (`heroHealth` unchanged over next 2 steps).
- **Observation additions needed for combat**:
  1. Hero's equipped `weapon` ID and active `aspect`/key hammer flags (e.g. `Flurry Slash`, `Piercing Wave`, `Double Edge`, `World Splitter` binary flags from `obs.hero.traits`, which are visible on the tray).
  2. Per-enemy `storedAmmo` count, visible status flags (`poison`, `chill`, `vulnerable`, `exposed`), and **enemy facing `angle`** (`u.angle` is exported by `AgentBridge.lua:182` but **dropped by `encode_observation` in `agent/env/observations.py:14`**!). Exporting `cos(angle), sin(angle)` or `dot(hero_to_enemy, enemy_facing)` lets PPO learn backstabbing (`+50%` to `+250%` dmg).
  3. `callPips` is already in `HERO_FIELDS` (`observations.py:13`); add `callActive` (`hero.SuperActive`) and `onLava` (`hero.onLava`), plus extend `PREVIOUS_ACTIONS` above `2` (`observations.py:30`, `0.2` s) or track `held_steps` so PPO can distinguish a `0.1` s tap from a `0.2`-`0.6` s weapon charge.
  4. Separate `whiff_penalty` attribution by move accepted/fired state so a `Boiling Blood` tick or slow `SwordParry` (`0.3` s) does not erase an unrelated Attack whiff, and log HP damage vs `HealthBuffer` damage separately (`AGENTS.md` rule 5 permits hidden exact values for rewards and metrics).

## 4. Top 10 recommendations (ranked by effect on beating Hades at Heat 0)

| Rank | Recommendation | Why it moves the needle toward Hades Heat 0 | Effort |
|---|---|---|---|
| 1 | **Unlock Shield of Chaos (`3` Keys) and evaluate Shield vs Blade** | `ShieldWeapon` (`ChargeTime = 0`, knockback, frontal block) + `ShieldThrow` fit tap/hold play and dramatically cut damage taken vs melee Sword. | S |
| 2 | **Encode enemy facing angle (`u.angle`) & `storedAmmo` in `observations.py`** | `AgentBridge.lua:182` already exports `u.angle`, yet `observations.py` drops it; PPO cannot learn backstabbing (`+50%` Shadow Presence) or Boiling Blood targeting without them. | S |
| 3 | **Fix `heuristic.py` ranges & stop casting at `160` units** | Casting at `160` (`0.217` s root) eats melee hits; raise `cast_min` to `220`, attack-dash into `120-200`, and teach `Dash -> Attack` (`30` dmg) instead of walking. | S |
| 4 | **Add Sword Hammer priority scoring to `agent/macro/rules.py`** | `choose_boon_option` uses rarity + `NAME_HINTS`; hammers have no rarity (`ForceCommon = true`) so it falls back to card index! Prioritise *Flurry Slash* > *Piercing Wave* > *Double Edge* > *Breaching Slash*. | S |
| 5 | **Add `"call"` to `agent/env/actions.py` (or auto-Call rule)** | Call boons provide invulnerability (Athena/Poseidon/Ares) or boss burst (Artemis/Aphrodite) currently unreachable in `HadesCombatEnv`. | S |
| 6 | **Export visible enemy status icons & hero `callActive` in `AgentBridge.lua`** | Lets policy track `Privileged Status` (`+40%` dmg) and avoid wasting defensive actions while invulnerable during Calls. | M |
| 7 | **Support multi-step holds in heuristic / increase `PREVIOUS_ACTIONS` history** | Unlocks `SwordWeapon2/3`, `SwordParry`, Shield `Bull Rush` (blocking Hades lasers/waves), and Bow charges; today `heuristic.py` drops combos after Strike 1. | M |
| 8 | **Enable `whiff_penalty` and add Armour-break + Backstab reward shaping** | Stops empty-air swinging (`README.md` item 2) and teaches focus-firing armoured elites (`HealthBuffer`) and flanking behind `u.angle`. | S |
| 9 | **Unlock Mirror talents: `Greater Reflex` (50) -> `Infernal Soul` (100) -> `Boiling Blood` (250) -> `Thick Skin`** | Double dash + 3 casts + `+50%` Boiling Blood + `+50` HP multiplies survivability and DPS far more than policy tweaks alone (`docs/plan.md`). | S (macro) |
| 10 | **Unlock Twin Fists (`16` Keys) / Aspect of Arthur (`15` Blood) as Stage A alternatives** | Once Keys/Blood accumulate, test Zagreus Fists (`+15%` Dodge, `AutoLock 360`) or Arthur (`+50` HP, `40%` aura DR, `80%` proj slow) in 30-chamber evals. | L |

## 5. Open questions to verify live

1. **Exact clock of `*Frames` fields**: Confirm with a bridge timestamp test in-game whether `ChargeTimeFrames = 4` (`SwordWeapon`) and `13` (`RangedWeapon`) equal `4/60 = 0.067` s and `13/60 = 0.217` s on the live macOS Rosetta build (particularly when training at `speed = 3.0`).
2. **Trigger-lock release behaviour**: Verify live whether releasing Attack/Cast immediately after `1` step (`0.1` s) still completes `RangedWeapon` (`ChargeTimeFrames = 13`, `LockTriggerForCharge = true`) and `SwordParry` (`ChargeTime = 0.3` s) when `CancelChargeOnRelease` is false/unset.
3. **Sword hitboxes in world units**: `SwordWeapon2` and `SwordWeapon3` list `Speed = 0, Range = 0` in `PlayerProjectiles.sjson` (melee hitboxes come from `BarrelLength` / animation bounds / `AutoLockRange` `100` / `400`). Measure effective hit reach in-game against Skelly or Tartarus enemies to calibrate `attack_range` (`200` vs `240`).
4. **Input latency at `speed = 3.0`**: Measure whether `frames_per_step = 2` (`0.1` s game time = `~0.043` s wall time at `~2.3x` effective speed) causes `heuristic.py` taps to miss `SwordWeaponDash` (`Cooldown 0.02` s, `ControlWindow 0.45` s) or `SwordWeapon2` (`ControlWindow 0.425` s).
5. **Chiron Special arrow count at Rank 1-5**: Confirm `BowMarkHomingTrait` live arrow count in `PlayerWeapons`/`TraitData` (wiki lists `4..8`; `TraitData.lua` scales via `RarityLevels` `1` down to `1/5` on a timing/interval property).

## 6. Disagreements with the other passes

Comparison against Pass 1 (`docs/knowledge/weapons_combat.md`) and Pass 2 (`docs/knowledge/codex/weapons_combat.md`), settled by the game scripts and repository code.

### 6.1 Factual settlements

| Topic & Earlier Pass Claim | Settled Fact & Exact Script / Repo Line |
|---|---|
| **Unused Sword Hammers in Pass 1**: Pass 1 (159, 167) ranks Concentrated Strike (`SwordConsecutiveFirstStrikeTrait`) #4 and lists Massive Thrust (`SwordThirdStrikeChargeTrait`). | Neither trait is in the active Hammer pool `WeaponUpgrade.Traits` (`Scripts/LootData.lua:20043, 20050`), so neither can be offered in game. Pass 2 and Pass 3 both exclude them. |
| **Bow `MinChargeToFire` and `BowWeapon2` in Pass 1**: Pass 1 (52, 103, 113) treats Bow minimum holds as `0.20` s standing / `0.30` s dash and labels `BowWeapon2` (`50` dmg) the normal Power Shot. | `MinChargeToFire` (`0.2` of `0.60` s; `0.3` of `0.40` s) is a charge fraction (`~0.12` s for both, `Game/Weapons/PlayerWeapons.sjson:551-552, 684-685`). Normal Power Shot uses `PerfectChargeDamageMultiplier` (`1.167` / `1.25` -> `70` / `50` dmg, `PlayerWeapons.sjson:560-561, 691-692`); `BowWeapon2` belongs to Flurry Shot (`BowTransitionTapFireTrait`, `Scripts/TraitData.lua:34421-34464`). |
| **Fist opener on a `0.1` s tap in Pass 1**: Pass 1 (53, 104) says `FistWeapon` (`0.16` s) cannot fire on a `0.1` s tap. | `FistWeapon` sets `LockTrigger = true`, `CancelChargeOnRelease = false`, `FireOnRelease = false` (`Game/Weapons/PlayerWeapons.sjson:2250-2256`), so a `0.1` s tap still completes the opener (~2 steps), as Pass 2 and Pass 3 report. |
| **Rail reload duration in Pass 1**: Pass 1 (115, 246) states no reload duration exists on `GunWeapon`. | `GunWeapon` explicitly sets `ReloadDelay = 0.2` and `ActiveReloadTime = 0.75` (`Scripts/WeaponData.lua:129-130`), matching Pass 2 and Pass 3. |
| **Lodged Bloodstones on kill in Pass 1**: Pass 1 (90, 245) claims only the dislodge boon drops stones before the `16` s delay. | `Kill()` iterates `victim.StoredAmmo` and calls `CheckAmmoDrop` immediately on death (`Scripts/Combat.lua:3178-3190`). |
| **Marked duration & Privileged Status in Pass 1**: Pass 1 (185, 187, 250) maps Marked to `MarkTarget` (`3.0` s, no `IsVulnerabilityEffect`). | `MarkTarget` (`3.0` s, `Game/Projectiles/PlayerProjectiles.sjson:87-96`) is Aspect of Chiron (`Scripts/TraitData.lua:39940-39944`). Artemis' Marked is `CritVulnerability` (`Duration = 6.0`, `IsVulnerabilityEffect = true`, `PlayerProjectiles.sjson:4987-4996`, `TraitData.lua:7258-7285`). |
| **Dash Nova Sturdy value in Pass 1**: Pass 1 (164, 247) leaves Sturdy duration unread outside tooltips. | `SwordBlinkTraitDefense` is set active with `Modifier = 0.7` (`30%` reduction) and `Duration = 1.0` s (`Scripts/TraitData.lua:34385-34417`). |
| **Weapon & aspect gates in Pass 1**: Pass 1 (148) leaves Sword's free equip and Fists/Rail ordering unverified. | `GatherAndEquipWeapons` sets `GameState.WeaponsUnlocked[defaultWeaponName] = true` (`Scripts/UpgradeManager.lua:637`); `GameStateFlagData.RunStartFlags` defines `FistUnlocked` (first 4), `GunUnlocked` (first 5), and `AspectsUnlocked` (all 6 plus `SuperLockKeys >= 1`, `Scripts/GameStateFlagData.lua:5-17`, checked in `Scripts/RunManager.lua:1771-1777`). |
| **Whether `observations.py` drops `firedAgo` in Pass 1**: Pass 1 (193) lists `firedAgo` as dropped from the encoded vector. | `encode_observation` omits `firedAgo`, but `HistoryEncoder.encode` concatenates `encode_attacks(obs)`, encoding `_recency(enemy.get("firedAgo"))` (`agent/env/observations.py:140-148, 228`). |
| **Sword Strike 1 geometry in Pass 2**: Pass 2 (80-81) reports only arc/range for Strike 1 and only the polygon for Strike 2. | `SwordWeapon` defines both `ArcStart = -75`, `ArcEnd = 90`, `Range = 260` and the `(-260, 0), (0, 100), (0, -100)` triangle (`Game/Projectiles/PlayerProjectiles.sjson:2385-2432`), matching Pass 1 (96). |
| **Spear Spin Tier 2/3 & Gilgamesh `ClipSize` in Pass 1/Pass 2**: Pass 1 (109) leaves Spear Spin Tier 2/3 timings unresolved; Pass 2 (51) queries Gilgamesh total dashes (`3 total?`). | `DoSpearCharge` runs sequential waits `0.33` s then `0.66` s (`~0.99` s from spin start, `Scripts/Combat.lua:2389-2427`), confirming Pass 2 (88, 252). Gilgamesh sets `ChangeValue = 2`, `ChangeType = "Add"` on `ClipSize` (`Scripts/TraitData.lua:37455-37458`), adding 2 dashes onto `RushWeapon` base `ClipSize = 1` (`Game/Weapons/PlayerWeapons.sjson:22`). |

### 6.2 Strategic and policy disagreements (inferred)

1. **First unlock vs staying on Sword**: Pass 1 advises staying on `SwordWeapon` (Zagreus) until multi-step holds work. Pass 2 recommends testing 3-Key `ShieldWeapon` (Zagreus) and 4-Key `SpearWeapon` (Zagreus) right after press-to-fire calibration. Pass 3 ranks unlocking `ShieldWeapon` #1 immediately because `ShieldWeapon` (`DamageRadius 160` knockback, `ChargeTime = 0`, `Game/Weapons/PlayerWeapons.sjson:865`, `Game/Projectiles/PlayerProjectiles.sjson:2000-2008`) and `ShieldThrow` (`ChargeTime = 0.0`, `PlayerWeapons.sjson:3372`) already fire on `0.1` s taps, and `Bull Rush` adds `125` deg frontal guard once holds work.
2. **Sword engagement range and Hammer #1**: Pass 1 moves `attack_range` out to `240` (`200-250` band) for Strike 1 and puts *Piercing Wave* #1 (*Breaching Slash* #2, *Flurry Slash* #3). Pass 2 keeps Strike 1 inside `90-165` (`AutoLockRange = 100`, aim <= 30 deg) and puts *Breaching Slash* #1 for armoured Tartarus elites (*Piercing Wave* #2, *Flurry Slash* #3). Pass 3 targets `120-200` (`attack_range <= 210`) and ranks *Flurry Slash* #1 (`FullyAutomatic = true` prevents combo-drop on `SwordWeapon2`/`3`, `Scripts/TraitData.lua:21470-21602`), ahead of *Piercing Wave* (#2), *Double Edge* (#3), and *Breaching Slash* (#4).
