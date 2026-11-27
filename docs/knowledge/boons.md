# Boons and god upgrades

Heat 0, no God Mode, first game only. The weapon in scope is the Stygian Blade (Zagreus aspect assumed until the tray shows another). The chooser today is rarity-first (`agent/macro/rules.py` `choose_boon_option`). A Heroic cast or a Legendary therefore beats a Common Divine Dash. That is the wrong order for a clear.

Percentages below are the common card value unless a rarity is named. `SourceIsMultiplier` traits display `(BaseValue - 1) × rarity multiplier` (`Scripts/TraitScripts.lua:379`). The card prints the rolled number. Two Rares of the same boon can differ.

## 1. Scope and sources

Included: the eight Olympians, Hermes, Chaos, Duo and Legendary offers, rarity, Pom of Power, slots, prerequisites, Fated Persuasion, and the keepsakes that force a god. The scoring table is for the boon menu on the sword. Hammers are the same screen with a different subject; their priorities are topic B. Hades II pages (Apollo, Hera, Hephaestus, Hestia, Melinoe) are ignored.

Wiki pages used as a check, not as instructions: `Boons.wiki`, `Pom_of_Power.wiki`, `Keepsakes.wiki`, `Mirror_of_Night.wiki`. Duo and Legendary pages were not re-read line by line; prerequisite sets below are from `LootData.lua`.

Scripts and data: `Scripts/TraitData.lua` (rarity tiers, core boons, pom constants, keepsakes, Chaos), `Scripts/LootData.lua` (god pools, unlocks, `LinkedUpgrades`), `Scripts/TraitScripts.lua` (`GetProcessedValue`, `SetTraitsOnLoot`, `SetTransformingTraitsOnLoot`, `GetAllUpgradeableGodTraits`), `Scripts/RoomManager.lua` (`GetRarityChances`, `GiveLoot`), `Scripts/UpgradeChoice.lua` (the menu, exchange, reroll button), `Scripts/UpgradeManager.lua` (`ApplyMetaUpgrades`, linked weapons), `Scripts/RunManager.lua` (`ReachedMaxGods`, `SetupRoomReward`, `NumRerolls`), `Scripts/RunData.lua` (`TraitIndex`), `Scripts/HeroData.lua` (`BoonData`), `Scripts/MetaUpgradeData.lua`, `Scripts/Combat.lua` (`CalculateDamageMultipliers`), `Scripts/WeaponSets.lua`, `Game/Projectiles/PlayerProjectiles.sjson`, `Game/Text/en/HelpText.en.sjson`. Bridge: `mod/AgentBridge.lua` `Sections.hero` and `Sections.screens`, `docs/game_state_reference.md` section 5, `agent/macro/driver.py` `pick_boon`.

## 2. Facts

### Who can appear

Eight Olympians have `GodLoot` and count toward a cap of 4 (`Scripts/RunManager.lua:1710`, `GetInteractedGodsThisRun` keeps only `GodLoot` at line 1689). Hermes (`LootData.lua:15371`), Chaos (`TrialUpgrade`, line 18112), the Pom (`StackUpgrade`, line 19959) and the hammer (`WeaponUpgrade`, line 20017) do not count. The first four Olympians taken are the build for the rest of the run.

Zeus, Poseidon and Aphrodite require one cleared run (`LootData.lua:39`, `:11295`, `:5899`). Athena, Artemis, Ares and Dionysus have no run gate on the loot header. Demeter requires the final boss room to have been seen (`RequiredSeenRooms = { "D_Boss01" }`, `LootData.lua:13351`). Hermes requires the FirstPickUp line of Athena, Zeus, Poseidon, Aphrodite, Artemis, Ares and Dionysus (`LootData.lua:15384`). Demeter is not in that list. A `RequiredMinCompletedRuns = 20` hit inside Hermes is a voice line (`LootData.lua:16140`), not the unlock.

The current save dies around depth 6-7 (`docs/plan.md`). Demeter is therefore not in the pool yet (inferred from that status, not from a save read).

A normal god offer is 3 cards (`CalcNumLootChoices`, `Scripts/TraitScripts.lua:1538`; Underworld Customs, `ReducedLootChoicesShrineUpgrade`, subtracts). Core slot boons are `PriorityUpgrades` and are filled first. One boon per slot: `Melee` attack, `Secondary` special, `Ranged` cast, `Rush` dash, `Shout` call.

### Rarity

The roll is sequential, not independent (`SetTraitsOnLoot`, `Scripts/TraitScripts.lua:1650`). Legendary is tested first, then Heroic, Epic, Rare, else Common. Defaults (`Scripts/HeroData.lua:147`): Rare 0.10, Epic 0.05, Legendary 0.12, ReplaceChance 0.10. Hermes is 0.06 / 0.03 / 0.01 (`HermesData`). There is no `HeroicChance` on `BoonData`, so a fresh offer rolls Heroic only if something adds that chance. Pom and hammer data set `ForceCommon`.

Mirror adds, all using `ChangeValue - 1` = 0.01 (`Scripts/RoomManager.lua:2739`):

| Mirror row | Script id | Effect | Ranks |
| --- | --- | --- | --- |
| Olympian Favor | `RareBoonDropMetaUpgrade` | +1% Rare per rank | 40, alternate of Dark Foresight |
| Gods' Pride | `EpicBoonDropMetaUpgrade` | +1% Epic per rank | 20, alternate of Gods' Legacy |
| Gods' Legacy | `DuoRarityBoonDropMetaUpgrade` | +1% to the Legendary roll per rank | 10 |
| Fated Authority | `RerollMetaUpgrade` | door-reward dice | 8, costs 500 to 2250 |
| Fated Persuasion | `RerollPanelMetaUpgrade` | boon, shop, well and sell dice | 4, costs 1000, 2000, 3000, 4000 |

Gods' Legacy lands on `LegendaryChance`. Duo traits (`SynergyTrait`) and Legendary traits (`ShopTier3Trait`) both have only a Legendary rarity level (`Scripts/TraitData.lua:70`, `:83`), so that one roll is what the wiki calls "Legendary or Duo". Duos set `RequiredFalseRewardType = "Devotion"`, so a Trial of the Gods does not offer them. The wiki agrees (`Boons.wiki`).

`EpicHeroicBoonMetaUpgrade` exists in data (`MetaUpgradeData.lua:524`) and is read by the rarity formula, but it is not in `MetaUpgradeOrder` (`:882`). A normal Mirror cannot buy it. Heroic cards still appear: an exchange offers `GetUpgradedRarity` of the old boon (`Scripts/UpgradeChoice.lua:610`, Common to Rare, Rare to Epic, Epic to Heroic), and Exclusive Access (`RaritySuperBoost`, `TraitData.lua:34861`) sets `EpicBonus = 1` and maps Common and Rare exchanges to Epic, Epic to Heroic. The chooser must accept a Heroic card. It must not treat Heroic as a reason to take a bad boon.

Shop-tier percent boons (`ShopTier1Trait`, `TraitData.lua:14`) use rarity multipliers Common 1.0, Rare 1.3-1.5, Epic 1.8-2.0, Heroic 2.3-2.5. Zeus, Ares and Dionysus override that table on the traits below. Chaos blessings use Common 1, Rare 1.5, Epic 2 (`ChaosBlessingTrait`, `TraitData.lua:126`) and never roll Heroic (`SetTransformingTraitsOnLoot`, `TraitScripts.lua:1523`).

### Slots on the sword

`HeroPhysicalWeapons` lists `SwordWeapon`. At load, `AddLinkedWeapons` (`Scripts/RunData.lua:159`, `UpgradeManager.lua:77`) also applies the boon to `SwordWeapon2`, `SwordWeapon3`, `SwordWeaponDash` and `SwordWeaponWave` (`Scripts/WeaponSets.lua:141`), unless the trait sets `ExcludeLinked`. `SwordParry` is not in that link list. It is `HeroSecondaryWeapons`. An attack boon covers the three-hit combo and the dash-strike. It does not cover the special. A dash-slot boon is a separate `Rush` boon.

Crits multiply by 3 (`Game/Projectiles/PlayerProjectiles.sjson:9`).

### Core attack and special, common

Attack (`Slot = "Melee"`). Percent figures are `BaseValue - 1` before the rarity roll.

| Id | Card (HelpText) | Common effect | Rarity if not the shop 1.3-2.5 table |
| --- | --- | --- | --- |
| `AphroditeWeaponTrait` | Heartbreak Strike | +50% and Weak | shop table |
| `AthenaWeaponTrait` | Divine Strike | +40% and Deflect | shop table |
| `ArtemisWeaponTrait` | Deadly Strike | +20%, and +15% crit chance | crit `IgnoreRarity`, pom multiplier -1 |
| `DemeterWeaponTrait` | Frost Strike | +40% and Chill | shop table |
| `ZeusWeaponTrait` | Lightning Strike | chain lightning 10, `FirstHitOnly` | 1 / 1.25 / 1.5 / 2.0 |
| `DionysusWeaponTrait` | Drunken Strike | Hangover 4 per stack | 1 / 1.25 / 1.5 / 1.75 |
| `PoseidonWeaponTrait` | Tempest Strike | +30% and knockback | shop table |
| `AresWeaponTrait` | Curse of Agony | Doom 50 | 1 / 1.5 / 2.0 / 2.5, pom multiplier -0.4 |

Special (`Slot = "Secondary"`, `SwordParry`): Heartbreak Flourish +80% and Weak (`AphroditeSecondaryTrait`, base 1.8). Divine Flourish +60% and Deflect (`AthenaSecondaryTrait`, base 1.6). Deadly Flourish +40% and +20% crit (`ArtemisSecondaryTrait`; the crit does not scale). Frost Flourish +60% and Chill (`DemeterSecondaryTrait`, base 1.6). Tempest Flourish +70% (`PoseidonSecondaryTrait`, base 1.7). Lightning Flourish is a 30-damage bolt, not `FirstHitOnly` (`ZeusSecondaryTrait:1278`). Drunken Flourish is Hangover 5 (rarity 1 / 1.2 / 1.4 / 1.6). Curse of Pain is Doom 60 (rarity 1 / 1.34 / 1.67 / 2.0, pom multiplier -0.34).

Artemis expected damage at common, calculated from the numbers above: the +15% crit at 3× is a 1.30 factor, times the +20% weapon bonus, about +56%. The crit chance itself does not grow with rarity or Poms. Only the +20% does.

Status effects that count for Privileged Status set `IsVulnerabilityEffect` (`PlayerProjectiles.sjson`):

| Effect | Script name | Drawn behaviour |
| --- | --- | --- |
| Weak | `ReduceDamageOutput` | enemies deal ×0.7 damage for 4 s |
| Doom | `DelayedDamage` | 1.1 s, does not stack, does not refresh, damages on expire |
| Hangover | `DamageOverTime` | 4 damage ticks at common on the attack, every 0.5 s, up to 5 stacks, lasts 4 s |
| Chill | `DemeterSlow` | 8 s, up to 10 stacks, `ElapsedTimeMultiplier` 0.96 per application |

Whether Chill stacks multiply or add was not confirmed. Do not treat "10 stacks = 40% slow" as a fact. Jolted, Exposed, Marked and Rupture also exist; their sword value is lower than the four above for this agent, because the attack slot is the one the heuristic actually uses.

Doom on a fast sword wastes hits: a new application does nothing until the 1.1 s expires. Hangover and a percent bonus land on every connected swing. Zeus attack lightning fires once per weapon fire (`FirstHitOnly`). The combo is three weapon names, so each swing can bolt once (inferred from `FirstHitOnly` plus the link list; not confirmed live).

Divine Dash is `AthenaRushTrait` (`HelpText` "Divine Dash"). Dash damage 10, rarity multipliers 1 / 1.2 / 1.4 / 1.6, first Pom uses `DuplicateStrongMultiplier` (-0.40, so +60% of that damage). The Deflect is `EffectProperty = "Active"` and does not scale. Poms on Divine Dash buy damage, not a better deflect.

### Duos that change the sword build

A duo is offered only when each set in `OneFromEachSet` is already satisfied. These sets were read. Other duos stay in `LootData.<God>Upgrade.LinkedUpgrades`; do not guess a set.

| Id | Card | Needs |
| --- | --- | --- |
| `TriggerCurseTrait` | Merciful End | one of `AresWeaponTrait`, `AresSecondaryTrait`, and one of `AthenaWeaponTrait`, `AthenaSecondaryTrait` (`LootData.lua:1930`) |
| `ArtemisReflectBuffTrait` | Deadly Reversal | an Artemis attack, special, cast or call, and Athena attack or special (`:3978`). Not Divine Dash |
| `HeartsickCritDamageTrait` | Heart Rend | Artemis attack, special or cast, and an Aphrodite slot boon (`:3994`) |
| `PoisonCritVulnerabilityTrait` | Splitting Headache | Dionysus attack, dash, special or call, and Artemis attack, special, cast or call (`:3954`) |
| `DionysusAphroditeStackIncreaseTrait` | Low Tolerance | Dionysus attack, special, dash or call, and an Aphrodite slot boon (`:5979`) |
| `ImprovedPomTrait` | Sweet Nectar | a Poseidon slot boon and an Aphrodite slot boon (`:5971`) |
| `AresHomingTrait` | Hunting Blades | `AresRangedTrait` and an Artemis attack, special, dash or call (`:1938`) |

Divine Dash does not satisfy Merciful End or Deadly Reversal. Ares attack is a low pick until Athena attack or special is already on the tray.

### Hermes

`GodLoot = false`, so he does not spend a god slot. Traits on the loot (`LootData.lua:15388`) include `BonusDashTrait` (Greatest Reflex, +1 dash charge, rarity multipliers 1 / 2 / 3 / 4, so Common +1 through Heroic +4), `MoveSpeedTrait` (Greater Haste), `RushSpeedBoostTrait` (Hyper Sprint), `DodgeChanceTrait` (Greater Evasion), `HermesWeaponTrait` (Swift Strike), `HermesSecondaryTrait` (Swift Flourish), `ChamberGoldTrait` (Side Hustle). Swift Strike's rarity multipliers scale a duration down (higher rarity is a shorter recovery). Do not read them as a damage multiplier. There is no keepsake that forces Hermes.

Linked legendaries: `SpeedDamageTrait` (Rush Delivery) needs Greater Haste, Hyper Sprint, or the fast-clear boon; `MagnetismTrait` and `UnstoredAmmoDamageTrait` need a cast-speed or ammo boon (`LootData.lua:15390`). For this agent, Greatest Reflex outranks the gold boon.

### Pom of Power

Constants (`TraitData.lua:1`): `DuplicateMultiplier = -0.60`, strong -0.40, very strong -0.20. Each further level multiplies the added slice by 0.7, floored at 0.1 (`TraitMultiplierData`). For a `SourceIsMultiplier` boon the slice is a fraction of the percentage-point gap, not of the whole multiplier. Poseidon special, common base 1.7: the first five Poms add about +28, +20, +14, +10, +7 percentage points. `Pom_of_Power.wiki` gives that same sequence. Agreement.

The Pom menu is `StackUpgrade` with `ForceCommon`. Rarity on that screen is useless. Eligible traits are hero traits with no `RemainingUses` whose name is in a `GodLoot` `TraitIndex` (`GetAllUpgradeableGodTraits`, `TraitScripts.lua:1483`, `IsGodTrait` at 1444). `TraitIndex` includes `LinkedUpgrades` (`RunData.lua:244`), so Duos and Legendaries are indexed. Hermes is `GodLoot = false` and is excluded (he is included only for a shop query via `TreatAsGodLootByShops`). Chaos is excluded the same way. The wiki says Duo and Legendary cannot be levelled, and groups them with Chaos and Bouldy (`Boons.wiki:750`, `Pom_of_Power.wiki:11` and `:19`). Hermes and Chaos match the script. Duo and Legendary do not: the script does not filter them. Whether the Pom menu actually lists one is an open live check. A duo with no `IdenticalMultiplier` can gain a full extra copy on a second stack (`GetProcessedValue` around line 432). Do not Pom a duo until that is confirmed.

Hangover does not match the wiki. `Pom_of_Power.wiki:22` says +1 per stack per level with no falloff. `DionysusWeaponTrait` uses `DuplicateMultiplier` (-0.60), `MinMultiplier = 0.335`, `AsInt`, base 4. The first Pom adds 1.6, which rounds to +2. Later Poms hit the floor (0.335 × 4 = 1.34) and round to +1. Doom's first Pom is the large one (`IdenticalMultiplier` -0.4 on a base of 50, so +60%), then the floor (`MinMultiplier` 0.025) collapses further Poms to about +1.

An exchange keeps the old Pom stacks: it removes the old trait and re-adds `count - 1` copies (`UpgradeChoice.lua:888`).

### Chaos

Subject `TrialUpgrade`. Each card is a `TransformingTrait`: `ItemName` is the blessing, `SecondaryItemName` is the curse (`TraitScripts.lua:1521`). The button's `Data` is a copy of the curse, with the blessing on `Data.OnExpire.TraitData` (`UpgradeChoice.lua:238`). The title string contains both names. Rarity is Epic, else Rare, else Common. With probability 0.7 the curse is a fresh one (`TraitScripts.lua:1515`). The curse lasts 3-4 encounters (`ChaosCurseRemainingEncounters`), except Enshrouded, which lasts 4-5 rooms.

Blessings worth taking, common, before the 1.5 / 2 rarity multiplier:

| Id | Common |
| --- | --- |
| `ChaosBlessingMeleeTrait` | attack +30% to +40% (`SourceIsMultiplier`) |
| `ChaosBlessingSecondaryTrait` | special +30% to +60% |
| `ChaosBlessingDashAttackTrait` | dash-strike +40% to +60%, `ExcludeLinked`, so not the whole combo |
| `ChaosBlessingMaxHealthTrait` | +30 to +40 max HP; rarity multiplies the flat number |
| `ChaosBlessingAmmoTrait` | +1 cast ammo at every rarity |
| `ChaosBlessingExtraChanceTrait` | extra Death Defiance; requires another blessing already (`TraitData.lua:43063`) |

Curses to refuse when the names are known: Maimed (`ChaosCursePrimaryAttackTrait`, 3-5 self-damage on the attack), Flayed (same on the special), Atrophic (`ChaosCurseHealthTrait`, -49 to -25 max HP, only if max HP is at least 50), Abyssal (trap damage ×3 to ×5), Slothful (move speed ×0.40 to ×0.60), Halting (dash range ×0.5 to ×0.8), Excruciating (+20% to +50% damage taken), Roiling (+30% to +80% spawns), Enshrouded (hides the next 4-5 room rewards). Pauper (`BlockMoney`) and the cast-ammo delay (only if Infernal Soul is selected, 10-15 s) are acceptable when the agent is not using that resource. Caustic adds an on-death weapon and has no damage number; treat it as the mild curse (inferred).

### Mirror rows that change boon value

Privileged Status (`VulnerabilityEffectBonusMetaUpgrade`) is +20% damage when the victim has at least 2 vulnerability effects (`Combat.lua:546`). `ApplyMetaUpgrades` inserts one modifier per rank (`UpgradeManager.lua:436`), and `addDamageMultiplier` adds `(multiplier - 1)` (`Combat.lua:402`). Rank 1 is +20%. Rank 2 (costs 50 then 500) is +40%. The wiki says the same (`Mirror_of_Night.wiki:100`). Family Favorite, the alternate, is +2.5% per distinct Olympian per rank, two ranks, so at most +5% per god (`MetaUpgradeData.lua:380`). With Privileged Status selected, two different status curses on the attack and the special beat two plain percent gods.

Fated Persuasion and Fated Authority share `CurrentRun.NumRerolls` (`RunManager.lua:283`) and are alternates, so only one is owned. Costs (`MetaUpgradeData.lua:915`): Boon 1, Shop 1, SellTrait 1, Hammer -1 (the button is not offered). `ReuseIncrement = 1`, so the same offer costs 1, then 2, then 3. The button is created only when Fated Persuasion is selected and the cost is positive (`UpgradeChoice.lua:487`).

### Keepsakes that force a god

`ForceAthenaBoonTrait` (owl pendant) and the matching traits for the other Olympians set `ForceBoonName` and `Uses = 1` (`TraitData.lua:19435`). `SetupRoomReward` forces the next Boon reward to that god while `Uses > 0` (`RunManager.lua:487`). If that god was already met this run, the same trait forces them onto one side of a Devotion (`:507`). `GiveLoot` decrements `Uses` when that god's loot is created, and does not decrement a shop purchase (`RoomManager.lua:2651`). The rarity bonus remains for the run. `RareBonus` base 0.10 scales with `GiftTrait` rarity 1 / 1.5 / 2, so +10% / +15% / +20% Rare. `EpicBonus` 0.10 and `LegendaryBonus` 0.10 are flat and do not scale.

Cosmic Egg (`ChaosBoonTrait`, `TraitData.lua:19540`) sets `SecretDoorCostMultiplier` to 0, so a Chaos gate costs no HP while it is worn. `RareBonus` base 0.20 scales to +20% / +30% / +40%. `EpicBonus` 0.15 and `LegendaryBonus` 0.10 are flat. `Keepsakes.wiki:113` collapses this to "+20/30/40% chance to be Rare or better". The free gate and the scaled Rare chance agree. The Epic and Legendary adds are separate, and Chaos does not use the normal Legendary roll at all (its only Legendary-rarity blessing is Defiance, which is gated by `RequiredOneOfTraits`, not by `LegendaryChance`).

## 3. For the agent

### Perception

The menu is `ActiveScreens.BoonMenu`. It opens with `PersistCombatUI = true` and `DisableTray = false` (`UpgradeChoice.lua:9`), so the boon tray is drawn under the cards. Each card shows the icon, the god colour, the rarity word and frame, the description with its numbers, and, on an exchange, a "will replace" line plus the old icon (`UpgradeChoice.lua:310`). A Chaos card's title contains both the curse name and the blessing name. A reroll button, when Fated Persuasion is owned, shows its die cost.

`Sections.screens` (`mod/AgentBridge.lua:285`) exports, for `PurchaseButton1` through `PurchaseButton6`: `index`, `name` (`Data.Name`), `god` (`UpgradeName`), `type`, `rarity`, `locked` (`UpgradeOptions[i].Blocked`), `x`, `y`. The subject is `screen.SubjectName` (`ZeusUpgrade`, `HermesUpgrade`, `TrialUpgrade`, `StackUpgrade`, `WeaponUpgrade`). `Sections.hero` exports each visible trait as `name`, `rarity`, `slot`, `god`, and only while `ShowingCombatUI` is true (`AgentBridge.lua:133`). It does not export the stack count.

Not exported, though drawn:

| Drawn | Read it from | Do not export |
| --- | --- | --- |
| The number in the description | processed fields on `button.Data` (`TooltipDamage` and the other `ExtractAs` keys). `GetTraitTooltip` builds the line at `UpgradeChoice.lua:203` | the rarity-roll formula, or options that never became a button |
| Exchange | `button.Data.TraitToReplace` and `itemData.OldRarity` | the hidden replacement-chance roll |
| Chaos blessing | `button.Data.OnExpire.TraitData.Name`. `Data.Name` is the curse | `UpgradeOptions` entries that were not placed on a button |
| Pom level of a tray boon | the stack count the tray draws for that trait | `GetProcessedValue` internals |
| Reroll | `screen.Components.RerollPanel`, its `.Cost`, and whether the control is usable. Compare with `CurrentRun.NumRerolls` only as the die count the player can see | the future cost after this press |

`docs/game_state_reference.md` already marks the description numbers as visible and tells the mod to read the buttons, not a longer `UpgradeOptions` list. The bridge follows the button loop and still drops the number, the replace target, the Chaos blessing and the reroll control. `pick_boon` (`agent/macro/driver.py:101`) passes the menu only, not `hero.traits`.

A Devotion is two loot pickups in a row, not a special card type. Each side is an ordinary god menu.

### Decisions

Score the internal `name`. Bands are far enough apart that rarity cannot cross them. Inside a band, add Common +0, Rare +1, Epic +2, Heroic +3, Legendary +4. A Common band-100 boon stays above a Heroic band-40 boon. If the printed number is later exported, break ties inside one `name` by that number. Skip `locked` options. If `subject` is `WeaponUpgrade`, do not use this table.

Empty slot means the tray has no trait with that `slot`. An exchange (`TraitToReplace` set, or the only offer for a slot the tray already fills) uses the band of the new boon minus 15, unless the new boon is a higher band than the one it replaces. Replacing a Doom attack with Heartbreak Strike is a gain. Replacing Heartbreak Strike with a cast is not.

| Condition | Band | Why |
| --- | --- | --- |
| `AthenaRushTrait` and Rush is empty | 100 | Deflect on the button the agent already presses. A Common one beats a Heroic cast |
| `AphroditeWeaponTrait`, `DionysusWeaponTrait`, or `ZeusWeaponTrait`, Melee empty or replacing a worse attack | 80 | +50% and Weak, Hangover on every hit, or a bolt per swing. Weak and Hangover are also Privileged Status curses |
| `ArtemisWeaponTrait` or `DemeterWeaponTrait`, Melee empty | 74 | About +56% expected from Deadly Strike (calculated). Chill is the second curse if Weak or Hangover is already owned. Demeter is unavailable until `D_Boss01` has been seen |
| `AthenaWeaponTrait`, Melee empty | 70 | +40% and Deflect, and it is the Athena half of Merciful End |
| `AresWeaponTrait` while `AthenaWeaponTrait` or `AthenaSecondaryTrait` is on the tray | 88 | Merciful End prerequisite. Divine Dash does not count |
| `AresWeaponTrait` otherwise | 40 | Doom does not stack or refresh. A mashing sword wastes it |
| `PoseidonWeaponTrait` | 36 | +30% plus knockback. Knockback fights a walker that has to stay in sword range (inferred) |
| `AphroditeSecondaryTrait` or `AthenaSecondaryTrait`, Secondary empty | 62 | +80% and Weak, or +60%, Deflect, and the Merciful End / Deadly Reversal enabler |
| `ArtemisSecondaryTrait` or `DemeterSecondaryTrait`, Secondary empty | 58 | +40% and a non-scaling crit, or +60% and Chill |
| `ZeusSecondaryTrait`, `DionysusSecondaryTrait`, `AresSecondaryTrait`, `PoseidonSecondaryTrait` | 45 | The special is one hit, not the combo. Poseidon's +70% is real and still knocks foes away |
| `BonusDashTrait` | 55 + rarity | +1 dash at Common, +4 at Heroic. The only Hermes boon where rarity is a large jump |
| `MoveSpeedTrait`, `RushSpeedBoostTrait`, `DodgeChanceTrait`, `HermesWeaponTrait` | 48 | Speed, the post-dash window, dodge, a faster attack |
| `ChamberGoldTrait` and other Hermes | 20 | Gold does not win the fight |
| A call (`Shout`) | 30 | Panic button. Athena, Aphrodite or Ares are the defensive ones. Lose to an empty attack or dash |
| A cast (`Ranged`) | 25 | The heuristic does not aim casts (inferred from `attack_range` 200 and no cast logic in the boon chooser). Raise this only after a live check shows casts are used |
| A duo whose prerequisites are both already on the tray | 72 | Merciful End, Heart Rend, Low Tolerance, Splitting Headache, an extra-dash Hermes legendary |
| Any other duo or legendary | 50 | Below an empty attack or an empty dash. Above a duplicate-slot filler |
| Chaos blessing Strike, Flourish, Lunge, Soul or Defiance, curse not on the refuse list | 64 | Flat power that does not spend a god slot |
| Chaos with Maimed, Flayed, Atrophic, Abyssal, Slothful, Halting, Excruciating, Roiling or Enshrouded | 0 | Skip the card |

Until the blessing name is exported, a Chaos card's `name` is the curse. Score from the curse only: refuse the list above, and do not pretend the unseen blessing is Strike. That will skip some good pairs. It will not take Maimed for an unknown blessing.

Pom menu (`subject == "StackUpgrade"`): ignore rarity. Pom the attack percent, Hangover or lightning first (the first Hangover Pom is +2, later +1). Do not Pom Divine Dash for the Deflect. Do not Pom a gold Hermes boon; it is not eligible. Do not Pom Doom past the first level.

Reroll when the best shown card is below 40 and a reroll button is present and its cost is within the dice the button says you have. Never reroll away `AthenaRushTrait` or an empty-slot attack from the band-80 row. Never expect a hammer reroll; the cost is -1 and the button is not created.

The force keepsakes, each `Uses = 1` and the same rarity block as the owl (`TraitData.lua:19260`): `ForceZeusBoonTrait`, `ForceDemeterBoonTrait`, `ForceArtemisBoonTrait`, `ForceAphroditeBoonTrait`, `ForceAresBoonTrait`, `ForceAthenaBoonTrait`, `ForceDionysusBoonTrait`, `ForcePoseidonBoonTrait`.

Keepsake order for this save, which still uses the Old Spiked Collar: keep the collar while Tartarus deaths dominate, then `ForceAthenaBoonTrait` until Divine Dash is owned, then `ForceAphroditeBoonTrait` or `ForceDionysusBoonTrait` so the attack boon is forced. The force spends the one Use. The rarity bonus stays. Do not open the four-god pool with Poseidon unless a build that wants his duos is already on the tray. Demeter's keepsake does nothing useful until `D_Boss01` has been seen.

Worked menu, attack and dash both empty. Today's chooser sorts by `RARITY_RANK` then a name hint (`rules.py:75`).

| Card | Today | Band |
| --- | --- | --- |
| Heroic `ZeusRangedTrait` | rarity 3, wins if nothing is Legendary | 25 |
| Legendary duo whose other god is not on the tray | rarity 4, wins | 50 |
| Common `AthenaRushTrait` | rarity 0, loses | 100 |
| Rare `AphroditeWeaponTrait` | rarity 1, loses to both of the above | 81 |

The band table takes Divine Dash. The Rare Heartbreak Strike is the pick only when Rush is already filled. A second menu that offers Epic `AresWeaponTrait` and Common `DionysusWeaponTrait`, with no Athena attack or special owned, takes the Common Hangover (band 80) over the Epic Doom (band 42). Rarity is the tie-break inside a band, not the sort key.

### Learning

Hidden values may shape the reward and the logs only: the rarity-roll odds, the script multipliers, and a computed DPS. The policy observation may contain what the card and the tray show: trait id, slot, god, rarity, the printed number, whether the row is an exchange and what it replaces, both Chaos names, and whether a reroll button is affordable. It must not contain `RarityChances` or a script-only damage estimate.

`choose_boon_option` should receive the menu and the visible trait list. The slot can be joined from the trait id once, from a table in the macro, because the card does not print the word "Melee". That table is game knowledge, like the door-priority table. It is not a hidden observation. Behaviour cloning on the current rarity-first picks will copy the bug. Log the band of the chosen card next to the card that rarity-first would have taken, so a later policy can be checked against this table rather than against the old macro.

Reward the run, not the rarity. Useful logged metrics: rooms cleared after the pick, damage taken in the next five rooms, whether a boss was reached, and which band was chosen. A small shaping bonus for filling an empty attack or dash slot is optional and should be much smaller than the death penalty. Do not add a bonus for picking Legendary.

## 4. Top 10 recommendations

Ranked by expected effect on a Heat 0 clear with the current sword agent. Effort is S, M or L. None of these edit the game.

1. Replace `choose_boon_option` with the band table, and pass the visible tray into it. Effort M. This is the change that stops a Heroic cast beating Divine Dash.
2. Export the printed number, `TraitToReplace`, the Chaos blessing name (`Data.OnExpire.TraitData.Name`), and the reroll button's cost and usability. Effort M. The reference already calls the numbers visible.
3. Prioritise Divine Dash, then Heartbreak Strike, Drunken Strike or Lightning Strike. Effort S, once the table is in the chooser.
4. Athena keepsake until the dash is owned, then Aphrodite or Dionysus. Collar only while Tartarus is the thing that ends runs. Effort S. The keepsake macro already exists.
5. Pom the attack. Do not Pom the dash for its Deflect, and do not Pom gold. Effort S.
6. If Privileged Status is the selected row, put two different curses on the foes (Weak, Hangover, Chill, or Doom on the special). Do not fill both attack and special with gods that apply no curse. The Mirror purchase itself is topic E. Effort S.
7. Treat Ares attack as a low card unless Athena attack or special is already on the tray. Divine Dash does not unlock Merciful End. Effort S.
8. On a Hermes menu, take Greatest Reflex first. A Common extra dash beats Side Hustle. Effort S.
9. On Chaos, take Strike, Flourish, Lunge, Soul or Defiance, and refuse the movement, HP, trap, spawn, hidden-reward and self-damage curses. Blocked until the blessing name is exported; until then refuse from the curse name alone. Effort S.
10. Spend a Fated Persuasion die when the best card is below band 40. Never on a hammer, and never to gamble away Divine Dash. Effort M, because the button is not in the observation yet.

## 5. Open questions

- Confirm live that `ShowingCombatUI` stays true during the boon menu, so `hero.traits` is still in the observation. The open call asks for that. It has not been watched.
- Whether the heuristic dashes through danger or stands and mashes. Doom and dash-strike value depend on it. The policy file was not re-read for dash frequency.
- Which aspect is equipped. The early save is likely Zagreus. The aspect is a visible trait; read it rather than assume.
- Whether Zeus `FirstHitOnly` lightning procs on each of `SwordWeapon`, `SwordWeapon2` and `SwordWeapon3` in a real combo.
- Whether Chill's 0.96 multiplier stacks by multiplication or by addition.
- Whether a Pom menu ever lists a Duo or a Legendary. The index includes them. The wiki says they cannot be levelled.
- Whether this save has seen `D_Boss01`. If it has, Demeter is in the pool and Frost Strike joins the attack band.
- Whether the sword special's knockback helps or strands the walker. Poseidon attack is ranked low on that inference.
- Swift Strike's common duration was not re-read. The card shows the time. Rank the boon by name, not by a guessed percent.
- Sea Storm and the other duos whose `OneFromEachSet` was not read. Use the table in section 2, or read `LootData.lua` before adding one.
