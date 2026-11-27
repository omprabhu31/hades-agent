# Boons and God Upgrades (Hades)

## 1. Scope and sources

This digest covers **boons and god upgrades** in *Hades* (2020; all *Hades II* material in the local wiki dump is ignored), tailored to an agent training on a save with 20+ escape attempts (`GetCompletedRuns() >= 20`), 0 clears (`GetNumRunsCleared() == 0`), max depth 7, and the Stygian Blade (aspect assumed Zagreus unless the tray shows another). All numeric claims are ground-truthed against the macOS Steam build's Lua/SJSON files; inferences are labelled `(inferred)`.

- **Wiki sources (`runtime/wiki/hades.fandom.com/pages/`):** `Boons.wiki`, `Duo_Boons.wiki`, `Legendary_Boons.wiki`, `Pom_of_Power.wiki`, `Chaos_Boons_Hades.wiki`, `Hermes_Boons_Hades.wiki`, `Zeus_Boons_Hades.wiki`, `Poseidon_Boons_Hades.wiki`, `Athena_Boons_Hades.wiki`, `Aphrodite_Boons_Hades.wiki`, `Artemis_Boons_Hades.wiki`, `Ares_Boons_Hades.wiki`, `Dionysus_Boons_Hades.wiki`, `Demeter_Boons_Hades.wiki`, `Bouldy_Boons.wiki`, `Keepsakes.wiki`, `Mirror_of_Night.wiki`, `Eurydice.wiki`, `Trial_of_the_Gods.wiki`, `Well_of_Charon.wiki`.
- **Game scripts (ground truth):** `Scripts/LootData.lua`, `Scripts/TraitData.lua`, `Scripts/TraitScripts.lua`, `Scripts/UpgradeChoice.lua`, `Scripts/UpgradeManager.lua`, `Scripts/HeroData.lua`, `Scripts/RoomManager.lua`, `Scripts/RunManager.lua`, `Scripts/RunData.lua`, `Scripts/MetaUpgradeData.lua`, `Scripts/ConsumableData.lua`, `Scripts/SellTraitData.lua`, `Scripts/Combat.lua`, `Scripts/WeaponSets.lua`, `Scripts/RoomData*.lua`, `Game/Weapons/PlayerWeapons.sjson`, `Game/Projectiles/PlayerProjectiles.sjson`.
- **Codebase baseline:** `mod/AgentBridge.lua`, `docs/game_state_reference.md`, `agent/macro/rules.py`, `agent/macro/driver.py`, `agent/macro/house.py`, `agent/env/combat.py`, `agent/env/observations.py`, `agent/env/actions.py`, `agent/policy/heuristic.py`.

---

## 2. Facts with numbers

### 2.1 Pool eligibility and unlocks on the training save

`GetCompletedRuns()` (`Scripts/RunManager.lua:1836-1839`) returns `TableLength(GameState.RunHistory)` (every finished attempt, deaths included), whereas `GetNumRunsCleared()` (`Scripts/RunManager.lua:1864-1876`) counts only runs with `run.Cleared == true`. With 20+ attempts, every `RequiredMinCompletedRuns` gate up to 20 is satisfied, while `GetNumRunsCleared() == 0` and max depth 7 leave room-discovery gates unreached:

| Source / Pool | Internal ID | Unlock condition (scripts) | Active on save? | Pool cap / notes |
| --- | --- | --- | --- | --- |
| Ares, Artemis, Athena, Dionysus | `AresUpgrade`, `ArtemisUpgrade`, `AthenaUpgrade`, `DionysusUpgrade` | None (`Scripts/LootData.lua:1882,3899,7602,9430`) | **Yes** | Shared 4-Olympian run cap (`MaxGods = 4`, `Scripts/RunManager.lua:1710-1720`) |
| Zeus, Aphrodite, Poseidon | `ZeusUpgrade`, `AphroditeUpgrade`, `PoseidonUpgrade` | `RequiredMinCompletedRuns = 1` (`Scripts/LootData.lua:39,5899,11295`) | **Yes** | Counts attempts, not clears; all 3 already appear |
| Demeter | `DemeterUpgrade` | `RequiredSeenRooms = { "D_Boss01" }` (`Scripts/LootData.lua:13351`) | **No** | Unlocks on *entering* the final Hades boss room, not beating it |
| Call (`Shout`) boons | `*ShoutTrait` (all 8 gods) | `RequiredTextLines = { "PoseidonWrathIntro01" }` (`Scripts/TraitData.lua:1797,3099,4702,6722,9021,10466,13143,14507`) | **Once intro seen** | Intro itself needs `RequiredMinCompletedRuns = 4` (`RoomDataTartarus.lua:1850`) |
| Hermes | `HermesUpgrade` | All 7 base `*FirstPickUp` lines (`Scripts/LootData.lua:15384`); RunProgress reward also checks `RequiredMinCompletedRuns = 3`, `RequiredMinDepth = 13` (`Scripts/LootData.lua:20949-20950`) | **Once all 7 met** | `GodLoot = false`; max 2 per run (`RequiredMaxHermesUpgrades = 1` in `RunProgress`, `0` in shop drops `ConsumableData.lua:1689`) |
| Chaos | `TrialUpgrade` | `RequiredMinCompletedRuns = 1` + biome `SecretDoorRequirements` including `HermesFirstPickUp` (`Scripts/RoomDataTartarus.lua:17`) | **Once Hermes met** | `GodLoot = false`; gate spawn gap 10 rooms in Tartarus, 8 in Asphodel/Elysium/Styx (`RoomData*.lua`) |
| Trial of the Gods | `Devotion` | `RequiredMinCompletedRuns = 3`, depth 5-34, `RequiredInteractedGodsThisRun = 2`, 15-room gap, not Styx (`Scripts/LootData.lua:20961-20970`) | **Yes** (depth >= 5) | Two god pickups in sequence; `SynergyTrait` sets `RequiredFalseRewardType = "Devotion"` (`TraitData.lua:87`) |
| Hades' Aid | `HadesUpgrade` | `DebugOnly = true` (`Scripts/LootData.lua:20303`); post-story keepsake (`Sigil of the Dead`) | **No** | Incompatible with holding another `Shout` boon |

When `ReachedMaxGods()` hits 4 interacted `GodLoot` gods, organic room/shop selection filters to those 4 (`Scripts/RunManager.lua:1631-1632`), **but** an Olympian keepsake (`Uses > 0`) bypasses `ChooseLoot` inside `SetupRoomReward` (`Scripts/RunManager.lua:487-488`) and can add a 5th+ god. Note that on run 0 (`GetCompletedRuns() == 0`), `RoomDataTartarus.lua:105-106` forces `AthenaWeaponTrait`, `AthenaRushTrait`, or `AthenaRangedTrait` at Common rarity.

### 2.2 Slots, Sword weapons, and Exchange generation

Five exclusive slots exist (`UpgradeChoice.lua:125-135`): `Melee` (Attack), `Secondary` (Special), `Ranged` (Cast), `Rush` (Dash), and `Shout` (Call). Under `WeaponSets.HeroPhysicalWeapons`, `AddLinkedWeapons` (`Scripts/RunData.lua:159`, `UpgradeManager.lua:77`, `WeaponSets.lua:141`) propagates `Melee` boons from `SwordWeapon` (20 dmg) onto `SwordWeapon2` (25), `SwordWeapon3` (30), `SwordWeaponDash` (30), and `SwordWeaponWave` (`Game/Weapons/PlayerWeapons.sjson:1623-2130`, `PlayerProjectiles.sjson:2382-2850`), unless `ExcludeLinked = true`. `SwordParry` (Special: 50 dmg, 380-unit radius, `ChargeTime = 0.3` s) is `HeroSecondaryWeapons` and requires a `Secondary` boon.

`SetTraitsOnLoot` (`Scripts/TraitScripts.lua:1539-1771`) populates `CalcNumLootChoices()` = `3 - ReducedLootChoicesShrineUpgrade` cards:
1. **Exchange (`GetReplacementTraits`):** Enabled once `GetCompletedRuns() >= 2` (`Scripts/HeroData.lua:151`) at `ReplaceChance = 0.1` (`:157`). Offers an alternative god for an occupied slot at `GetUpgradedRarity(oldRarity)` (`Common -> Rare -> Epic -> Heroic`, `UpgradeChoice.lua:610-623`; Heroic/Legendary cannot be exchanged) and re-applies `numOldTrait - 1` Pom levels (`UpgradeChoice.lua:888-894`).
2. **Priority slots (`PriorityUpgrades`):** Favours unfilled `Melee`, `Secondary`, `Rush`, `Ranged` before passives (`Shout` is not in `PriorityUpgrades`).
3. **Priority Tier 2 (`PriorityChance = 0.5`):** Forces an eligible debuff enabler (`ZeusLightningDebuff`, `AthenaBackstabDebuffTrait`, `CritVulnerabilityTrait`, `SlipperyTrait`).
4. **Linked / Tier 2 & 3 (`LinkedUpgrades`):** Gated by `OneOf` or `OneFromEachSet`.
5. **Fallback fill:** Uses eligible Exchanges (`TraitScripts.lua:1708`), then upgrades that missed rarity rolls.

### 2.3 Rarity odds, tier scaling, Mirror modifiers, and keepsakes

`SetTraitsOnLoot` (`TraitScripts.lua:1650-1695`) tests rarity sequentially: `Legendary -> Heroic -> Epic -> Rare -> Common`. Defaults (`Scripts/HeroData.lua:153-165`, `Scripts/RoomManager.lua:2710-2772`):

| Source | Rare | Epic | Heroic | Leg / Duo | Notes & multipliers |
| --- | --- | --- | --- | --- | --- |
| Standard Olympian (`HeroData.BoonData`) | 10% | 5% | 0% | 12% | Needs `GetCompletedRuns() >= 2` (`HeroData.lua:151`) |
| Hermes (`HeroData.HermesData`) | 6% | 3% | 0% | 1% | Uses `HermesUpgrade` pool |
| Mini-boss / Trial (`RoomData*.lua`) | 90% (100% Tartarus) | 25% | 0% | 10% | `BoonRaritiesOverride` (`RoomDataTartarus.lua:826`); Styx 450-Obol uses `BoostedRandomLoot` |
| Mirror: `Olympian Favor` (40 ranks) / `Gods' Pride` (20) / `Gods' Legacy` (10) | +1%/rank (+40%) | +1%/rank (+20%) | - | +1%/rank (+10%) | `MetaUpgradeData.lua:489-522`, `RoomManager.lua:2739-2745` |
| Olympian keepsake (`TraitData.lua:19260-19538`) | +10 / +15 / +20% | +10% | - | +10% | `RareBonus` scales (`1/1.5/2`); `EpicBonus = 0.1` and `LegendaryBonus = 0.1` are flat |
| `Cosmic Egg` (`ChaosBoonTrait`, `TraitData.lua:19540`) | +20 / +30 / +40% | +15% | - | +10% | `RequiredGod = "TrialUpgrade"`; waives gate HP cost (`ceil(20 + 0.2*depth)`, `HeroData.lua:74`) |
| `Yarn of Ariadne` (70 Obol) / `Refreshing Nectar` (Eurydice) | +100% | +25% | - | +10% | 1 / 3 uses (`TraitData.lua:20083-20110`) |
| `Exclusive Access` (`RaritySuperBoost`, `TraitData.lua:34861`) | - | +100% | - | - | Forces min Epic on normal boons; maps Exchange `Common/Rare -> Epic`, `Epic -> Heroic` |

Default tier scale (`TraitData.lua:14-97,126`): `ShopTier1Trait` = Common `1.0x`, Rare `1.3-1.5x`, Epic `1.8-2.0x`, Heroic `2.3-2.5x`; `ShopTier2Trait` = `1.0x / 1.3-1.5x / 2.0-2.5x / 2.5-2.7x`; `ChaosBlessingTrait` = `1.0x / 1.5x / 2.0x` (no Heroic); `ShopTier3Trait` (Legendary) & `SynergyTrait` (Duo) = fixed `1.0x` under internal `Rarity = "Legendary"`. Note `SourceIsMultiplier` traits display `(Value - 1) * rarity_mult` (`TraitScripts.lua:379`), while `EpicHeroicBoonMetaUpgrade` exists in `MetaUpgradeData.lua:524` but is omitted from `MetaUpgradeOrder` (`:882`).

### 2.4 Eight Olympians: Common core slot boons on Stygian Blade

All values below are Common tier from `Scripts/TraitData.lua` (`Game/Projectiles/PlayerProjectiles.sjson` for curse defaults: Weak `-30%` enemy dmg for `4 s`; Doom `1.1 s` non-stacking hit; Hangover `0.5 s` ticks for `4 s`, max `5` stacks; Chill `8 s`, max `10` stacks, `ElapsedTimeMultiplier = 0.96`; Crits `3.0x`):

| God | Attack (`Melee`) | Special (`Secondary`) | Cast (`Ranged`) | Dash (`Rush`) | Call (`Shout`) |
| --- | --- | --- | --- | --- | --- |
| **Athena** | `AthenaWeaponTrait` (`:1901`): **+40%**, Deflect | `AthenaSecondaryTrait` (`:2449`): **+60%**, Deflect | `AthenaRangedTrait` (`:2736`): **85** dmg, Deflect | `AthenaRushTrait` (`:2850`): **10** dmg (`1/1.2/1.4/1.6`), Deflect | `AthenaShoutTrait` (`:3099`): **1.5 s** Impervious/Deflect (max 9 s) |
| **Aphrodite** | `AphroditeWeaponTrait` (`:7617`): **+50%**, Weak | `AphroditeSecondaryTrait` (`:8115`): **+80%**, Weak | `AphroditeRangedTrait` (`:8405`): **90** dmg, short cone, Weak | `AphroditeRushTrait` (`:8903`): **20** dmg, Weak | `AphroditeShoutTrait` (`:9018`): Charm; **2,500** max gauge dmg |
| **Ares** | `AresWeaponTrait` (`:9492`): **50** Doom (`1/1.5/2/2.5`) | `AresSecondaryTrait` (`:9988`): **60** Doom (`1/1.34/1.67/2`) | `AresRangedTrait` (`:10303`): **20**/hit Blade Rift | `AresRushTrait` (`:10383`): **10**/hit origin Rift | `AresShoutTrait` (`:10466`): **30**/hit Rift, Impervious |
| **Artemis** | `ArtemisWeaponTrait` (`:5612`): **+20%**, **15%** crit (`IgnoreRarity`) | `ArtemisSecondaryTrait` (`:6102`): **+40%**, **20%** crit | `ArtemisRangedTrait` (`:6409`): **70** dmg, **10%** crit, seeking | `ArtemisRushTrait` (`:6521`): **+50%** Dash-Strike (`1/1.2/1.4/1.6`) | `ArtemisShoutTrait` (`:6719`): **100**/arrow (more on full gauge) |
| **Dionysus** | `DionysusWeaponTrait` (`:11889`): **4**/tick Hangover (`1/1.25/1.5/1.75`) | `DionysusSecondaryTrait` (`:12395`): **5**/tick Hangover (`1/1.2/1.4/1.6`) | `DionysusRangedTrait` (`:12679`): **100** dmg, Festive Fog | `DionysusRushTrait` (`:12918`): **2**/tick Hangover (`1/1.5/2/2.5`) | `DionysusShoutTrait` (`:13143`): **15**/tick Hangover (`1/1.1/1.2/1.3`) |
| **Poseidon** | `PoseidonWeaponTrait` (`:3458`): **+30%**, knock-away | `PoseidonSecondaryTrait` (`:4052`): **+70%**, knock-away | `PoseidonRangedTrait` (`:4480`): **60** dmg, area knock | `PoseidonRushTrait` (`:4599`): **35** dmg (`1/1.2/1.4/1.6`), area knock | `PoseidonShoutTrait` (`:4699`): **250**/hit surge, Impervious |
| **Zeus** | `ZeusWeaponTrait` (`:763`): **10** chain lightning (`FirstHitOnly`, `1/1.25/1.5/2`) | `ZeusSecondaryTrait` (`:1246`): **30** bolt (`1/1.25/1.5/2`) | `ZeusRangedTrait` (`:1481`): **60** dmg chain (`1/1.17/1.35/1.5`) | `ZeusRushTrait` (`:1718`): **10** bolt (`1/1.5/2/2.5`) | `ZeusShoutTrait` (`:1793`): **50**/bolt nearby (`1/1.1/1.2/1.3`) |
| **Demeter** | `DemeterWeaponTrait` (`:13391`): **+40%**, Chill | `DemeterSecondaryTrait` (`:13920`): **+60%**, Chill | `DemeterRangedTrait` (`:14170`): **8**/0.2 s Crystal Beam | `DemeterRushTrait` (`:14416`): **15** dmg Chill gust (`1/1.5/2/2.5`) | `DemeterShoutTrait` (`:14507`): **10**/hit Chill vortex |

Mirror interaction: `Privileged Status` gives `+20%` per rank (2 ranks = `+40%` global damage, `MetaUpgradeData.lua:362-397`) when foes hold >=2 `IsVulnerabilityEffect` curses (`Weak`, `Doom`, `Hangover`, `Chill`, `Jolted`, `Ruptured`, `Exposed`, `Marked`). `Family Favorite` gives `+2.5%` per rank per distinct Olympian (`+5%`/god max).

### 2.5 Hermes, Chaos, Duos, and Legendaries for Sword

**Hermes (`Scripts/LootData.lua:15388-15403`, `Scripts/TraitData.lua:15291-17165`):**

| Card | Trait ID | Common / Rare / Epic / Heroic or gate | Sword note |
| --- | --- | --- | --- |
| **Greatest Reflex** | `BonusDashTrait` (`:15317`) | `+1 / +2 / +3 / +4` consecutive dashes | Huge defensive/mobility jump with rarity |
| **Greater Evasion** | `DodgeChanceTrait` (`:15560`) | `10 / 15 / 20 / 25%` dodge chance | Unconditional defensive scaling |
| **Swift Strike** | `HermesWeaponTrait` (`:16361`) | Multiplies `ChargeTime` & `SwordDisable*` by `0.896 / 0.798 / 0.700 / 0.602` | Faster tap cadence & recovery |
| **Hyper Sprint** | `RushSpeedBoostTrait` (`:15711`) | `0.5 / 0.6 / 0.7 / 0.9 s` of `+100%` move speed + Sturdy (`0.7x` incoming dmg) | Pairs with `Rush Delivery`; brief post-dash shield |
| **Quick Recovery** | `RushRallyTrait` (`:15882`) | Heal `30 / 40 / 50 / 60%` of recent damage on dash (`0.3 / 0.4 / 0.5 / 0.6`) | Rewards immediate defensive dashes after hits |
| **Greater Haste** | `MoveSpeedTrait` (`:15839`) | `+20 / +29.6 / +40.4 / +50%` speed (`1.2 * {1.00, 1.08, 1.17, 1.25}`) | Unlocks `Rush Delivery`; watch wall overshoot |
| **Side Hustle** | `ChamberGoldTrait` (`LootData.lua:15388`) | `+10 / 13 / 16 / 19` Obol per chamber | Economy only; low priority for combat clear |
| **Rush Delivery** | `SpeedDamageTrait` (`LootData.lua:15392`) | Tier 2 (`Common-Heroic`); needs `Greater Haste`/`Hyper Sprint`/`Lambent Plume` | Converts move speed bonus into global dmg |
| **Greater Recall** / **Bad News** | `MagnetismTrait` (`:15291`) / `UnstoredAmmoDamageTrait` (`:7037`) | Legendaries; `Greater Recall` (`Infernal Soul` + `Flurry`/`Quick Reload`/`Plume`), `Bad News` (`Stygian Soul` + `Auto Reload`/`Plume`) | `Bad News` adds `+50%` *all* dmg to un-lodged foes (`TraitData.lua:7043-7045`) |

**Chaos Blessings & Curses (`TrialUpgrade`, `Scripts/TraitData.lua:42460-43125`, `TraitScripts.lua:1503-1531`):**
Each card pairs a Blessing (`1.0 / 1.5 / 2.0x` Common/Rare/Epic) with a 3-4 encounter Curse (`Enshrouded`: 4-5 rooms; 70% new curse, 30% reuse):

| Blessing / Curse | Trait ID | Script numbers (`TraitData.lua`) | Impact on current Blade agent |
| --- | --- | --- | --- |
| **Strike / Shot / Flourish / Lunge** | `ChaosBlessingMelee/Ranged/Secondary/DashAttack` | Common `+30-40%` / `+30-40%` / `+30-60%` / `+40-60%` (`:42733,42753,43085,43105`) | `Strike` & `Shot` scale core heuristic attacks; `Lunge` helps dash-strikes (`ExcludeLinked`) |
| **Ambush / Assault / Soul / Grasp** | `ChaosBlessingBackstab/AlphaStrike/MaxHealth/Ammo` | `+60-80%` (`:42799`) / `+30-50%` (`:42780`) / `+30-40 HP` (`:42852`) / `+1 Ammo` (`:42812`) | `Soul` and `Grasp` carry zero downside after curse expires |
| **Favor / Affluence / Defiance** | `ChaosBlessingBoonRarity/Money/ExtraChance` | `+11-20%` Rare (+10% Epic/Leg) / `+30-50%` Obol / `+1` revive pip (`:42873,42919,43060`) | `Defiance` needs an existing Chaos blessing (`ChanceToPlay = 0.20`) |
| **Maimed / Flayed / Addled** | `ChaosCursePrimary/Secondary/CastAttackTrait` | `3-5` self-dmg per Attack / Special / Cast (`:42640-42708`) | **Fatal risk** (`Maimed` drains ~4 HP per Blade swing); `Flayed` safe while Special unused |
| **Atrophic / Excruciating / Abyssal** | `ChaosCurseHealth/Damage/TrapDamageTrait` | `-25 to -49` Max HP (needs `MaxHP >= 50`) / `+20-50%` dmg taken / `3.0-5.0x` trap (`+200-400%` `PercentDelta`) (`:42506-42577`) | Severe before bosses; Asphodel lava + `Abyssal` causes instant deaths |
| **Slothful / Halting / Caustic / Roiling / Enshrouded / Pauper's** | `ChaosCurseMoveSpeed/DashRange/DeathWeapon/Spawn/HiddenRoomReward/NoMoney` | `0.4-0.6x` speed / `-20-50%` dash (`0.5-0.8`) / death bombs / `+30-80%` spawns / hidden 4-5 rooms / 0 Obol (`:42460-42638`) | `Slothful`, `Halting`, `Roiling`, `Enshrouded` break dodging and door routing |

**High-value Sword Duos (`LinkedUpgrades` in `Scripts/LootData.lua`, `SynergyTrait`):**

| Duo | Trait ID | Exact `OneFromEachSet` gate | Sword payoff |
| --- | --- | --- | --- |
| **Merciful End** | `TriggerCurseTrait` | `{AresWeaponTrait, AresSecondaryTrait}` + `{AthenaWeaponTrait, AthenaSecondaryTrait}` (`LootData.lua:1930`) - **Divine Dash does NOT unlock it** | Deflect triggers Doom + adds 40 dmg (`TraitData.lua:34747`); Divine Dash still procs it once owned |
| **Heart Rend** | `HeartsickCritDamageTrait` | `{Aphrodite Attack/Special/Cast/Dash}` (no Aid) + `{Artemis Attack/Special/Cast}` (`LootData.lua:3994`) | `+150%` crit damage on Weak targets |
| **Deadly Reversal** | `ArtemisReflectBuffTrait` | `{Artemis Attack/Special/Cast/Aid}` + `{AthenaWeaponTrait, AthenaSecondaryTrait}` (`LootData.lua:3978`) | `+20%` crit chance for `2 s` after Deflect |
| **Low Tolerance** | `DionysusAphroditeStackIncreaseTrait` | `{Dionysus Attack/Special/Dash/Aid}` + `{Aphrodite Attack/Special/Cast/Dash}` (`LootData.lua:5979,7641`) | +3 max Hangover stacks on Weak targets (`8` total) |
| **Splitting Headache** | `PoisonCritVulnerabilityTrait` | `{Dionysus Attack/Special/Dash/Aid}` + `{Artemis Attack/Special/Cast/Aid}` (`LootData.lua:3954`) | `+1.5%` crit chance per Hangover stack |
| **Smoldering Air** | `RegenerateCooldownTrait` | `{Aphrodite core}` + `{Zeus core}` + slotted non-Hades Call (`LootData.lua:89`, `TraitData.lua:36168`) | Auto-fills gauge (`1`/0.2 s), caps gauge at `25%` (frequent partial Calls) |
| **Sea Storm** | `ImpactBoltTrait` | `{Poseidon core ex-Dash}` + `{Zeus Attack/Special/Cast/Aid}` (`LootData.lua:97,11372`) | Knock-away deals 40 lightning dmg |
| **Stubborn Roots** | `NoLastStandRegenerationTrait` | `{Athena core}` + `{Demeter core}` + >=1 Death Defiance cap (`LootData.lua:9496`) | Regen `1 HP / 0.8 s` when 0 pips left (post-Demeter unlock) |

**Key Legendaries:** `Divine Protection` (Athena: needs `Brilliant Riposte`; blocks 1 hit every 20 s), `Unhealthy Fixation` (Aphrodite: needs Weak core + 1 Weak Tier 2; 15% Charm), `Splitting Bolt` (Zeus: needs `Storm Lightning`/`High Voltage`/`Double Strike`; +40 spark), `Fully Loaded` (Artemis: any 2 of `Support Fire`/`Pressure Points`/`Exit Wounds`; +2 Cast ammo), `Bad News` / `Greater Recall` (Hermes), `Defiance` (Chaos), `Huge Catch` (Poseidon: fishing only - score near zero).

### 2.6 Pom of Power, Pool of Purging, and Fated Persuasion

- **Pom of Power (`StackUpgrade`):** Grants `+1` level (`+2` in Erebus, Styx wings, 300-Obol Styx shop, or with `Sweet Nectar`). Most traits scale by `IdenticalMultiplier`: first Pom adds `(1 + DuplicateMultiplier)` = `0.40x` (`-0.60` default), `0.60x` (`Strong = -0.40`), or `0.80x` (`VeryStrong = -0.20`) of Common base, decaying by `*0.7` per subsequent Pom down to `DefaultMinMultiplier = 0.1` (`TraitData.lua:2-10`, `TraitScripts.lua:394-447`). Flat low numbers round quickly: `DionysusWeaponTrait` (`BaseMin = 4, AsInt = true, MinMultiplier = 0.335`) adds `round(1.6) = +2` on Pom 1, then `+1` thereafter; `AresWeaponTrait` (`BaseMin = 50, -0.40, MinMultiplier = 0.025`) adds `+30` on Pom 1, `+21` on Pom 2, `+15` on Pom 3, only hitting `+1` past level 10.
- **Pom exclusions (two independent blocks for Duos/Legendaries):** `GetAllUpgradeableGodTraits()` (`TraitScripts.lua:1483`) omits non-`GodLoot` (Hermes, Chaos) and `RemainingUses` traits (`Deathless Stand`, `Last Stand`, `Strong Drink`, `After Party`, `Sure Footing`, `Blood Frenzy`, `Broken Resolve`, etc.), **plus** `GetEligibleUpgrades()` (`UpgradeChoice.lua:868`) runs `IsGameStateEligible` even on `StackOnly` (44 of 46 Duo/Legendary traits fail via self-referencing `RequiredFalseTrait`, e.g. `TraitData.lua:34857,34865`), **and** `GiveLoot` forces `ForceCommon = true` / empty `RarityChances` (`HeroData.lua:168`, `RoomManager.lua:2854`) so `RarityLevels.Legendary`-only traits never enter `rarityTable.Common` (`TraitScripts.lua:1617-1695`). `AddStackToTraits()` (`TraitScripts.lua:2179-2183`, random Pom Slice/Porridge) also checks `IsGameStateEligible`.
- **Pool of Purging (`SellTraitData.lua:1-14`):** Sells 1 of 3 random Olympian boons (Hermes/Chaos excluded) for Common `30-50`, Rare `70-90`, Epic `140-160`, Heroic `300-350`, Legendary/Duo `400-450` Obol (`+25` Obol per extra Pom level).
- **Fated Persuasion (`MetaUpgradeData.lua:559-570,915-922`):** Up to 4 charges (`1k/2k/3k/4k` Darkness). Rerolls Boons, Purging, and Wells (`Cost = 1`, `ReuseIncrement = 1`, so `1, 2, 3...` on the same menu; Hammer `-1` disables button). Excludes 1 randomly picked current option (`UpgradeChoice.lua:596`).
- **Eurydice (`Asphodel` story room):** Offers three upgrades: `Ambrosia Delight` (+1 rarity tier on up to 2 random equipped Olympian boons), `Pom Porridge` (+1 level on up to 4 random pommable boons), and `Refreshing Nectar` (next 3 boon offers gain `+100%` Rare / `+25%` Epic / `+10%` Legendary). Choose `Ambrosia Delight` when >=2 core boons are Common/Rare, `Pom Porridge` when >=3 pommable boons are held, and `Refreshing Nectar` early with <=2 boons (inferred).
- **Olympian Keepsakes (`TraitData.lua:19260-19538`) & Bouldy:** The 8 `Force*BoonTrait` keepsakes each carry `Uses = 1`. `SetupRoomReward` (`RunManager.lua:487`) forces that god on the next organic Boon chamber and decrements `Uses` in `GiveLoot` (`RoomManager.lua:2651`); shop purchases do not spend `Uses`, and the keepsake's Rare/Epic/Legendary bonus remains active for the whole run while equipped. Bouldy (`BouldyBlessing`, `TraitData.lua:43128`) trades 1 Nectar in Tartarus for a minor single-run passive bonus (`+1-10%` stat or Ambiguity).

### 2.7 Wiki vs Script disagreements

| Topic | Wiki claim | Ground truth in scripts | Reference |
| --- | --- | --- | --- |
| **Pom Hangover scaling** | `+1` per stack per level with no falloff (`Pom_of_Power.wiki:22`) | Common `Drunken Strike` Pom 1 adds `round(4 * 0.40) = +2`, then hits `0.335` floor (`+1`) | `Scripts/TraitData.lua:11925-11936` |
| **Abyssal Chaos curse** | `+300%-500%` trap damage (`Chaos_Boons_Hades.wiki`) | `TrapDamageTakenMultiplier = 3.0-5.0` formatted as `PercentDelta` (`+200%-400%` extra; `3-5x` total) | `Scripts/TraitData.lua:42539-42552` |
| **Chaos Lunge & Ambush** | Lunge `+30-60%`, Ambush `+40-60%` Common (`Chaos_Boons_Hades.wiki`) | Lunge `BaseMin=1.4, BaseMax=1.6` (`+40-60%`); Ambush `1.6-1.8` (`+60-80%`) | `Scripts/TraitData.lua:43113,42799` |
| **Blizzard Shot shards** | `40` dmg (`Duo_Boons.wiki:344`) | `IceSpark DamageLow BaseValue = 20` (overrides sjson base 60) | `Scripts/TraitData.lua:36443` |
| **Olympian keepsakes** | `+10/15/20%` Rare-or-better (`Keepsakes.wiki:160`) | `RareBonus` scales (`+10/15/20%`) **plus** fixed `+10%` Epic and `+10%` Legendary | `Scripts/TraitData.lua:19268-19274` |
| **Hermes Swift Strike** | `+10/20/30/40%` faster (`Hermes_Boons_Hades.wiki:14-17`) | `ChargeTime` / `SwordDisable*` multiplied by `0.896 / 0.798 / 0.700 / 0.602` | `Scripts/TraitData.lua:16361-16420` |
| **Pom Empty / Spare Wealth** | Fixed `115` Obol (`Pom_of_Power.wiki`) | Base `100 * (1 + 0.05 * depth)` (115 only at depth 3) | `Scripts/ConsumableData.lua:504` |
| **Breaking Wave** | `100/150/200/250` labelled stun duration (`Poseidon_Boons_Hades.wiki`) | Base wall-slam blast damage (`PoseidonCollisionBlast.DamageLow`) | `Scripts/TraitData.lua:4934-4979` |
| **Bad News (Hermes Leg.)** | Card text says Cast only; wiki flags bug (`Legendary_Boons.wiki:100`) | `ZeroRangedWeaponAmmoMultiplier = 1.5` has no `ValidWeapons` filter (`Combat.lua:439`) - boosts all damage | `Scripts/TraitData.lua:7043-7045` |

---

## 3. For the agent

### 3.a Perception (visible information only, `AGENTS.md` rule 5)

| What a human sees | Current bridge / docs (`AgentBridge.lua`, `game_state_reference.md`) | Safe visible-only field to export |
| --- | --- | --- |
| Open menu cards (`Subject`, `Name`, `God`, `Rarity`, `Locked`, `x`, `y`) | `obs.boonMenu` exports `subject`, `options[i].index/name/god/type/rarity/locked/x/y` (`mod/AgentBridge.lua:278-301`) | Add `slot = TraitData[name].Slot` and `isDuo = (b.Data.IsDuoBoon == true)` (Duo cards print `"Duo"` via `CustomRarityName`, whereas `b.Data.Rarity` is `"Legendary"`). Note `docs/game_state_reference.md:548` wrongly says `blockedIndexes` drops options; `UpgradeChoice.lua:290-302` renders them as locked buttons (`locked = true`). |
| Rendered numbers on the card | **Missing.** Two Rares of one boon roll different percentages | Export only the rendered `ExtractAs` / `Tooltip*` numbers produced when building `upgradeDescription` (`UpgradeChoice.lua:202-203`). Never re-run `GetProcessedTraitData` or expose rarity formulas. |
| Exchange sacrifice ("Replace ...") | **Missing.** Drops what is lost (`UpgradeChoice.lua:310-355`) | `replaces = b.Data.TraitToReplace`, `oldRarity = b.Data.OldRarity`, `oldLevel = tooltipData.Level` (all drawn on the card). |
| Chaos Blessing + Curse + duration | **Broken.** Exports Curse name as `name`; omits Blessing (`UpgradeChoice.lua:238-267`) | When `b.Type == "TransformingTrait"`: `curse = b.Data.Name`, `blessing = b.Data.OnExpire.TraitData.Name`, `curseUses = b.Data.RemainingUses`. |
| Fated Persuasion reroll button & dice | **Missing** (`UpgradeChoice.lua:487-532`) | If `comps.RerollPanel` exists: `reroll = { cost = comps.RerollPanel.Cost, dice = CurrentRun.NumRerolls or 0, canReroll = ... }`. |
| Active boon tray & Pom levels | `obs.hero.traits` exports `name`, `rarity`, `slot`, `god` while `ShowingCombatUI` (`AgentBridge.lua:133-139`), omitting stacks/uses | Export `level = GetTraitCount(hero, t)` (visible on HUD/tray icons) and `uses = t.RemainingUses` (visible on Chaos curse icon). |
| Call gauge pips | `obs.hero.callPips`, `callPipPartial` (`AgentBridge.lua:126-128`) | Already compliant; keep raw `SuperMeter` in `info` only. |
| Door god / Devotion icons | `obs.doors[i].reward`, `.god`, `.gods`, `.reroll` (`mod/AgentBridge.lua:224-246`) | Compliant; validate Chaos Gate prompt visibility (`HealthCost`) once displayed. |
| Enemy status visuals | **Missing** in `obs.enemies` | When validated as drawn, export visible stacks/icons only (`Hangover` `PoisonSmall`, `Chill` `ChillSmall`, `Weak`, `Doom`, `Rupture`) - never hidden timers. |

### 3.b Decisions: scoring rules for `agent/macro/rules.py` `choose_boon_option`

Current `agent/macro/rules.py:75-90` sorts by `(RARITY_RANK[rarity], hint, -index)` with `NAME_HINTS = (("Weapon", 3), ("Secondary", 2), ("Rush", 1))`. This fails on three counts:
1. **Rarity overrides slot utility:** Heroic/Epic Revenge or Cast beats Common `Divine Dash`.
2. **Substring bug:** `"Weapon"` falsely matches `RetaliateWeaponTrait` (Zeus Revenge, `Slot = nil`) and `HermesWeaponTrait` (`Slot = nil`), while `"Rush"` falsely matches `RushSpeedBoostTrait` and `RushRallyTrait`.
3. **Blind Exchanges:** Without `replaces`/`oldRarity`, an Epic filler overwrites S-tier `Divine Dash` or `Heartbreak Strike`.

Policy alignment (`agent/policy/heuristic.py:14-81`, `agent/env/combat.py`): 1 step = 2 frames (`0.10 s`); the heuristic forces a release between taps (no Spin Attacks), fights at 90-180 units (`attack_range = 200`), dashes mainly on recent damage (`dash_range = 95`), **fires Cast** when `ammo > 0` at 160-550 units aiming at `nearest.sector`, and has **no Special or Call branches yet**. All weights below are inferred for this Stygian Blade baseline using card-visible + tray fields only:

| Band / Condition | Card / Trait IDs | Score (Rarity mod) | Sword + Baseline Policy Rationale |
| --- | --- | --- | --- |
| **100** | `AthenaRushTrait` (Divine Dash), `Rush` empty | `100` (tie-break rarity only) | Deflect covers dash recovery; `Deflect` ignores rarity and Poms. Never lose to Heroic Cast. |
| **96** | `LastStandDurationDrop` / `LastStandHealDrop` if an empty revive pip is visible | `96` | Immediate extra Death Defiance pip + invulnerability/heal; drop to `40` at full pips. |
| **92** | `Divine Protection` (Athena Leg.), `Defiance` (Chaos Leg.) | `92` | Negates one hit every 20 s / permanent extra revive. |
| **86** | `Merciful End` (`TriggerCurseTrait`) if `Ares` + `Athena` Attack/Special already owned | `86` | Instant Doom +40 on every Deflect; triggers from `Divine Dash` once acquired. |
| **80** | `AphroditeWeaponTrait`, `DionysusWeaponTrait`, `ZeusWeaponTrait` (`Melee` empty) | `80 + rar` (`Rare +2, Epic +4, Heroic +6`) | Strongest per-tap DPS + `Weak`/`Hangover` `Privileged Status` curses on every swing. |
| **78** | `AresWeaponTrait` **only if** `AthenaWeaponTrait`/`Secondary` owned; else `42` | `78` / `42 + rar` | Without Merciful End, rapid Blade hits clip `1.1 s` Doom (`DelayedDamage`); still decent with hit-and-run. |
| **75** | `ArtemisWeaponTrait`, `AthenaWeaponTrait` (`Melee` empty) | `75 + rar` | `Deadly Strike` (`+20%` + `15%` 3x crit); `Divine Strike` (`+40%` + Deflect + Merciful End half). |
| **72** | Other active Sword Duos (`Heart Rend`, `Deadly Reversal`, `Low Tolerance`, `Splitting Headache`) & `Splitting Bolt` / `Bad News` / `Fully Loaded` | `72` | Direct multiplicative damage or +2 Cast ammo; `78` for `Heart Rend`/`Deadly Reversal` if active. |
| **65** | `BonusDashTrait` (`65 + 4*rar`), `DodgeChanceTrait`, `HermesWeaponTrait`, `Bronze Skin`, `Different League`, `Static Discharge` (if Zeus held), `After Party` (`+12` if HP < 50%) | `65 + rar` | Extra dashes (+1 to +4), evasion, faster Sword frames, flat mitigation, Jolted for Privileged Status. |
| **56** | `PoseidonRushTrait`, `PoseidonWeaponTrait` (`48`), Casts that lodge in `160-550` (`ArtemisRanged`, `AthenaRanged`, `ZeusRanged`, `PoseidonRanged`) | `56 + rar` | Heuristic already aims Casts; `Boiling Blood` (+50% dmg) favours lodging casts over `Slicing`/`Trippy`. |
| **42** | `Secondary` boons (`Aphrodite/Athena/Artemis`), `Strong Drink`, `Pressure Points`, `Support Fire`, `Hyper Sprint`, `Quick Recovery`, `AphroditeRangedTrait` (short range 200) | `42 + rar` | Raise `Secondary` to `65+` once Special is wired into policy; `Strong Drink` adds fountain heal + dmg. |
| **25** | Calls (`AthenaShout`, `ZeusShout`, `PoseidonShout`, `AresShout`), un-synergised `Slicing`/`Trippy Shot`, `Ares`/`Dionysus` Dash, Revenge boons, `Side Hustle` | `25 + rar` | Zero active value from Call until `Shout` input exists (promote `Athena`/`Poseidon`/`Zeus` Aid to `65` once wired); `Huge Catch` = `5`. |

**Modifier rules (inferred):**
- **Skip `locked == true`.** If `subject == "WeaponUpgrade"`, delegate to Daedalus Hammer rules (Topic B).
- **Exchanges (`replaces != nil`):** Compute `new_band - (old_band + old_rar_mod + 12)`. Never exchange `AthenaRushTrait` or a core slot enabling an active Duo.
- **Privileged Status:** Add `+12` to a curse-applying boon that supplies the missing second `IsVulnerabilityEffect` status on an actively used move (`Melee` or `Rush`).
- **Pom menu (`StackUpgrade`):** Ignore displayed rarity (`ForceCommon`). Pick `Melee` (`Aphrodite`/`Zeus`/`Dionysus` lv 1-3) -> `Secondary` -> high-impact Tier 2 (`Static Discharge`, `Pressure Points`) -> `Athena` Dash only for damage (`Deflect` never scales).
- **Chaos (`TrialUpgrade`):** Until blessing+curse exports land, reject `Maimed`, `Flayed`, `Atrophic` (if low HP), `Excruciating`, `Abyssal`, `Slothful`, `Halting`, `Roiling`, `Caustic`, `Enshrouded`. Enter gates only if `post_cost_hp / max_hp >= 0.65`, at least 1 Death Defiance (or `Cosmic Egg`), and `depth` is >=5 combat rooms before a boss (not right before 13/23/35).
- **Keepsakes, Doors & Persuasion:** Run `Old Spiked Collar` while Tartarus attrition dominates, then `Owl Pendant` (Athena) to force `Divine Dash` early, switching to `Eternal Rose`/`Blood-Filled Vial` between biomes. In `choose_door`, prioritise core Olympian doors until `Melee`, `Rush`, and a second `Privileged Status` curse are filled, then shift toward `Pom of Power` (levels 1-3 on primary Attack) and `Centaur Heart` (`MaxHP`) rooms ahead of redundant low-synergy gods; buy `Yarn of Ariadne` (`70` Obol) in Well of Charon when `Owl Pendant` or a key Duo god door is plausible. Spend 1 reroll die if max card score < 45 and `dice >= cost`, never on `Hammer` or to reroll away `Divine Dash`.
- **Support & survival specifics (inferred):**
  - **Athena `Last Stand` / `Deathless Stand`:** Refill 1 missing Death Defiance pip if an empty slot is drawn on the HUD (`96`); if pips are already full (`40`), score only for bonus invulnerability/heal vs stronger combat options.
  - **Defensive passives:** Prioritise `Bronze Skin` (non-trap dmg reduction) and `Different League` (nearby enemy dmg reduction) at `65`, `Strong Drink` at `60` early (full fountain heals + permanent dmg per fountain, falling to `25` in Styx), and `After Party` at `62` (+`15` if current HP < `50%`).
  - **Cast & Dash nuance:** Prefer seeking/AoE casts that lodge cleanly (`True Shot`, `Phalanx Shot`, `Electric Shot`, `Flood Shot`) at `56`; score `Crush Shot` (`42`) lower until Cast range narrows below `190` units; avoid `Slicing Shot`/`Trippy Shot` (`25`) unless Duo prerequisites are met, as they forfeit `Boiling Blood`.
- **Worked menu check (`Melee` & `Rush` empty):** Against `[Heroic ZeusRangedTrait, Legendary un-enabled Duo, Common AthenaRushTrait, Rare AphroditeWeaponTrait]`, today's `choose_boon_option` picks the `Legendary` (or `Heroic` Cast) over `Divine Dash`; the scoring table picks `Common AthenaRushTrait` (`100 > 82 > 72 > 62`) and reserves `Heartbreak Strike` (`82`) for once Dash is filled.

### 3.c Learning: rewards, metrics, and observations

- **Reward & metrics (hidden values allowed in `info` only, `AGENTS.md` rule 5):**
  1. Log `SourceWeapon` damage breakdown in `info` (`ChainLightning`, `DelayedDamage`, `DamageOverTime`, reflected hits) vs base `SwordWeapon` damage, plus Chaos self-damage (`Maimed`/`Flayed`) separately from enemy hits so PPO does not misattribute self-hurt to enemy proximity.
  2. Log `SuperMeter` capped-waste ticks and `Boiling Blood` uptime (`Cast` lodged vs missed).
  3. Log chosen boon band vs legacy rarity-first choice, rooms survived post-pick, damage taken next 5 rooms, and boss reach at game speed `1.0` for evals.
- **Policy observations (`agent/env/observations.py`, currently 195 floats):**
  1. Add ~8 visible build flags from `obs.hero.traits` + HUD: has `AthenaRushTrait`, extra dash count (`BonusDashTrait` rarity tier), has active `Shout` + `callPips`/`callPipPartial`, has `Merciful End`, and active Chaos `Maimed`/`Flayed` `uses > 0`.
  2. Add visible per-target curse indicators (`Weak`, `Hangover` stacks, `Doom`, `Chill`) once enemy status visuals are exported cleanly (no unprinted timers).

---

## 4. Top 10 recommendations (ranked by impact on Heat 0 Sword clear)

| Rank | Recommendation | Effort | Why it helps beat Hades at Heat 0 |
| --- | --- | --- | --- |
| 1 | Replace `choose_boon_option` rarity-first sort with the visible-card scoring table and fix `NAME_HINTS` | **S** | Stops Heroic Cast/Revenge beating Common `Divine Dash` or Attack boons and stops substring misfires on `RetaliateWeaponTrait`/`Hermes`. |
| 2 | Export `slot`, `isDuo`, `replaces`/`oldRarity`, Chaos `blessing`+`curseUses`, `reroll`, and tray `level` in `mod/AgentBridge.lua` | **S** | Prevents blind Exchanges, broken Chaos scoring (`b.Data` curse-only bug), and missed Duo vs Legendary distinction using only drawn fields. |
| 3 | Enforce `Athena` (`Owl Pendant`) keepsake targeting once Tartarus deaths stabilise | **M** | Reliably puts `Divine Dash` on the build early, cutting Tartarus/Asphodel damage while opening `Merciful End`. |
| 4 | Add `Call` (`Shout`) action to `agent/env/actions.py` + heuristic/RL trigger | **S** | Unlocks `Athena's Aid` invulnerability and boss burst once `PoseidonWrathIntro01` completes. |
| 5 | Add Chaos gate & card curse filter (`Maimed`/`Flayed`/`Atrophic`/`Abyssal`/boss-distance guard) | **S** | Eliminates catastrophic `-3 to -5 HP` per Attack/Special swings and fatal low-HP gate entries. |
| 6 | Export `AthenaRushTrait`, `BonusDashTrait`, `callPips`, and active Chaos curse into `observations.py` | **M** | Lets PPO learn projectile dash-deflect timing, multi-dash spacing, and Call activation. |
| 7 | Score `Privileged Status` dual-curse pairing in `choose_boon_option` | **S** | Consistently unlocks `+40%` global damage via e.g. `Weak` + `Jolted`/`Hangover`/`Doom`. |
| 8 | Add `StackUpgrade` (Pom) and `Eurydice` priority rules | **S** | Concentrates Poms on high-yield early levels (`Melee`, `Static Discharge`) instead of non-scaling `Deflect`. |
| 9 | Add `Fated Persuasion` 1-die reroll logic on low-band (<45) Olympian panels | **M** | Turns dead early menus into core Attack/Dash hits once `RerollPanel` is exported. |
| 10 | Wire `SwordParry` (`Special`) and `Pool of Purging` tier-C selling | **L** | Opens AoE crowd control, `Divine Flourish` (`Merciful End`), and safe Obol conversion in Styx/post-biome wells. |

---

## 5. Open questions to verify live

1. Have all 7 base Olympian `*FirstPickUp` lines and `PoseidonWrathIntro01` already fired on the training save (confirming Hermes, Chaos Gates, and `*ShoutTrait` are unlocked)?
2. Does `mod/AgentBridge.lua` confirm `ShowingCombatUI` stays true while `BoonMenu` is open, so `obs.hero.traits` is populated during `choose_boon_option`?
3. When reading `PurchaseButtonN.Data` on a live Chaos menu, does `b.Data.OnExpire.TraitData.Name` resolve reliably for all `TransformingTrait` cards?
4. Does `ZeusWeaponTrait` (`FirstHitOnly = true`) spark once per swing across `SwordWeapon`, `SwordWeapon2`, and `SwordWeapon3`, or only on the first swing?
5. Which Olympian keepsakes are already unlocked via Nectar on save slot 2 (especially `Owl Pendant`), and does `Call` already have a mapped key in `agent/input`?
6. When Demeter unlocks (`D_Boss01` entered), does `Chill` (`ElapsedTimeMultiplier = 0.96`, `PlayerProjectiles.sjson`) stack multiplicatively or additively per stack, and does `Frost Strike` immediately merit an `80`-band Attack tier alongside `Weak` and `Hangover`?
7. On live Pom (`StackUpgrade`) menus, confirm that `tooltipData.OldLevel`/`NewLevel` and the displayed effect delta render on the card so the macro can prefer exact marginal damage gains over blind level increments.

---

## 6. Disagreements with the other passes

Comparison against the first pass (`docs/knowledge/boons.md`) and second pass (`docs/knowledge/codex/boons.md`), each settled by exact game/repo lines:

1. **Zeus, Poseidon, and Aphrodite unlock condition (`docs/knowledge/boons.md:21` vs ground truth & Codex `docs/knowledge/codex/boons.md:306`):** First pass states those three gods require one *cleared* run. **Settled false:** `Scripts/LootData.lua:39,5899,11295` specify `RequiredMinCompletedRuns = 1`, which calls `GetCompletedRuns()` (`Scripts/RunManager.lua:1836-1839`, returning `TableLength(GameState.RunHistory)`, counting failed attempts); actual clears use `GetNumRunsCleared()` (`Scripts/RunManager.lua:1864-1876`). All three gods are already active on the 20+ attempt save.
2. **4-god run cap permanence (`docs/knowledge/boons.md:19` vs ground truth & Codex `docs/knowledge/codex/boons.md:307`):** First pass states "The first four Olympians taken are the build for the rest of the run." **Settled imprecise:** `ReachedMaxGods()` (`Scripts/RunManager.lua:1710-1720`) caps organic `GetEligibleLootNames()` at 4 (`Scripts/RunManager.lua:1631-1632`), **but** keepsake forcing (`trait.Uses > 0`) bypasses `ChooseLoot` inside `SetupRoomReward` (`Scripts/RunManager.lua:487-488`), permitting 5+ Olympians.
3. **Pom eligibility of Duos and Legendaries (`docs/knowledge/boons.md:113` vs `docs/knowledge/codex/boons.md:308` & ground truth):** First pass states "the script does not filter them. Whether the Pom menu actually lists one is an open live check." Codex (`:308`) catches the rarity-table filter (`HeroData.lua:166-168` sets `StackData.ForceCommon = true`, `RoomManager.lua:2854-2856` empties `RarityChances`, and `TraitScripts.lua:1617-1695` skips traits lacking `RarityLevels.Common`, which excludes `ShopTier3Trait`/`SynergyTrait` at `TraitData.lua:70,83`). **Additional script gate omitted by Codex:** `GetEligibleUpgrades()` (`Scripts/UpgradeChoice.lua:866-870`) skips `HeroHasTrait` under `StackOnly` **but still runs `IsGameStateEligible(CurrentRun, data)`**, and 44 of 46 Duo/Legendary traits carry self-excluding `RequiredFalseTrait`/`RequiredFalseTraits` (e.g. `Scripts/TraitData.lua:34857,34865`); random Poms (`AddStackToTraits`, `Scripts/TraitScripts.lua:2179-2183`) also call `IsGameStateEligible`. Both mechanisms settle that owned Duos/Legendaries are blocked from Poms without needing a live check.
4. **Call (`Shout`) unlock gate omitted by both passes (`docs/knowledge/boons.md:21`, `docs/knowledge/codex/boons.md:16-25,49`):** Neither pass notes that every Olympian `*ShoutTrait` (`Scripts/TraitData.lua:1797,3099,4702,6722,9021,10466,13143,14507`) requires `RequiredTextLines = { "PoseidonWrathIntro01" }`, itself gated by `RequiredMinCompletedRuns = 4` (`Scripts/RoomDataTartarus.lua:1850`).
5. **Doom Pom collapse after level 2 (`docs/knowledge/boons.md:115` vs Codex `docs/knowledge/codex/boons.md:309` & ground truth):** First pass states that after `AresWeaponTrait` Pom 1 (`+60%`), "`MinMultiplier` 0.025 collapses further Poms to about +1." **Settled false (agreeing with Codex):** `AresWeaponTrait` (`Scripts/TraitData.lua:9529-9536`) decays via `DefaultDiminishingReturnsMultiplier = 0.7` (`TraitData.lua:4`, `TraitScripts.lua:440-458`), giving `+30` on Pom 1, `+21` on Pom 2, and `+15` on Pom 3 before approaching the `0.025` floor past level 10.
6. **Hermes `Rush Delivery` mislabelled Legendary (`docs/knowledge/boons.md:107` vs Codex `docs/knowledge/codex/boons.md:310`):** First pass lists `SpeedDamageTrait` (`Rush Delivery`) under "Linked legendaries", whereas `Scripts/LootData.lua:15392-15403` places Tier 2 (`SpeedDamageTrait`, Common-Heroic) and Tier 3 Legendaries (`MagnetismTrait`, `UnstoredAmmoDamageTrait`) in `LinkedUpgrades`.
7. **Cast vs Special in `heuristic.py` (`docs/knowledge/boons.md:192` vs Codex `docs/knowledge/codex/boons.md:312` & ground truth):** First pass scores Cast (`Ranged`) at 25 assuming "The heuristic does not aim casts." **Settled false (agreeing with Codex):** `agent/policy/heuristic.py:67-81` already fires and aims Cast (`nearest.sector`) when `ammo > 0` at `160-550` units, whereas `Special` (`SwordParry`) has no heuristic trigger; Cast therefore outranks Special under the current policy.
8. **`NAME_HINTS` substring bug omitted by first pass (`docs/knowledge/boons.md:3` vs Codex `docs/knowledge/codex/boons.md:107`):** Codex and this pass note that `agent/macro/rules.py:75` (`NAME_HINTS`) falsely boosts `RetaliateWeaponTrait`, `HermesWeaponTrait`, `RushSpeedBoostTrait`, and `RushRallyTrait`.
9. **`Curse of Agony` Attack rank divergence (Codex `84` vs First pass `40` vs this pass `42`/`78` conditional):** Codex (`docs/knowledge/codex/boons.md:219`) scores un-paired `AresWeaponTrait` at `84` (above `Drunken Strike` `80` and `Lightning Strike` `73`), whereas the first pass scores it `40` (`docs/knowledge/boons.md:183`) and this pass scores it `42` standalone / `78` with `AthenaWeaponTrait`/`Secondary`. **Settling mechanics:** `PlayerWeapons.sjson:1623-2130` swings `SwordWeapon`/`2`/`3`/`Dash` continuously while `DelayedDamage` (`Game/Projectiles/PlayerProjectiles.sjson` / `TraitData.lua:9521-9530`) cannot stack or refresh during its `1.1 s` fuse, wasting re-applications on rapid mashing unless `Merciful End` detonates Doom immediately (`TraitData.lua:34747`) or the policy adopts hit-and-run spacing (`agent/policy/heuristic.py:72-81` holds `90-180` units and keeps swinging every `0.2 s` while in range).
