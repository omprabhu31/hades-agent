# Meta progression (Hades, Heat 0)

How the House spends darkness, keys, gems and nectar, and how a run should pick doors, shops and keepsakes. First game only. Heat stays at 0. God Mode stays off. The weapon is the Stygian Blade. Numbers below are the script values at Heat 0.

The save this plan starts from has 20 or more attempts, Death Defiance at rank 1, Chthonic Vitality at rank 3, Shadow Presence at rank 5, and the Old Spiked Collar equipped.

## 1. Scope and sources

Wiki (local dump, Hades II pages ignored): `Mirror_of_Night.wiki`, `Keepsakes.wiki`, `House_Contractor.wiki`, `Well_of_Charon.wiki`, `Wretched_Broker.wiki`, `Fated_List_of_Minor_Prophecies.wiki`, `Companions.wiki`, `Chamber_Reward.wiki`, plus the resource pages for darkness, keys, gems, nectar, diamond, titan blood and ambrosia.

Scripts, which win when the wiki is vague or wrong:

- Mirror rows, costs and the lock table: `Scripts/MetaUpgradeData.lua` (talents from line 11, `MetaUpgradeLockOrder` at 875, `MetaUpgradeOrder` at 882, `RerollCosts` at 915).
- Prices, the panel button, the refund, and the change-value formula: `Scripts/MetaUpgrades.lua` (`GetMetaUpgradePrice` at 27, `GetTotalMetaUpgradeChangeValue` at 46, refund at 241, `GetNumLockedMetaUpgrades` at 2076).
- Nyx's green-side conversation: `Scripts/NPCData.lua:10522` (`NyxGrantsRespec`). The flag is also set at `Scripts/RoomManager.lua:1522` if that line is already recorded.
- Door rewards and the meta-reward roll: `Scripts/LootData.lua` (reward store from about 20567, hammer and Hermes gates at 20923), `Scripts/RoomManager.lua` (`ChooseNextRewardStore` at 4829, door reroll at 4984, darkness heal at 3372, interest at 3348, trove value at 5671).
- Pickup amounts and shop prices: `Scripts/ConsumableData.lua`. Well items: `Scripts/TraitData.lua` from `TemporaryImprovedWeaponTrait` at 19583. Shops and the broker: `Scripts/StoreData.lua`.
- Keepsakes: `Scripts/GiftData.lua` (`GiftOrdering` at 1, `AssistUpgradeData` at 74), `Scripts/TraitData.lua` (`GiftTrait` at 148), `Scripts/KeepsakeScripts.lua:1`, `Scripts/AwardMenuScripts.lua:691`.
- Contractor: `Scripts/ConditionalItemData.lua`. Fountains: `Scripts/ObstacleData.lua:679`. Urn gold: `Scripts/EnemyData.lua:26818`. Troves: `Scripts/EncounterData.lua:663` and `Scripts/ObstacleData.lua:2163`. Boss repeats: `Scripts/RoomDataTartarus.lua:273`, `Scripts/RoomDataAsphodel.lua:422`, `Scripts/RoomDataElysium.lua:383`, `Scripts/RoomDataStyx.lua:751`.
- Hero bases: `Scripts/HeroData.lua` (50 max HP at line 6, Chaos cost at 74, meta-reward target 0.45 at 70). Weapon key costs: `Scripts/WeaponData.lua`.

Agent code checked, not changed: `agent/macro/mirror.py` (`_PRIORITY` at line 9), `agent/macro/rules.py` (`DOOR_PRIORITY` at 36), `agent/macro/house.py` (Cerberus only), `mod/AgentBridge.lua`, `docs/game_state_reference.md` sections 4 and 5.

## 2. Facts

### 2.1 Mirror structure

Twelve rows, in `MetaUpgradeOrder`. The first name in each pair is the red side and the default. The green side appears after Nyx's respec talk: one earlier conversation with her, and 300 lifetime darkness gained (`RequiredAccumulatedMetaPoints = 300`). That sets `SwapMetaupgradesEnabled`. Swapping does not move the darkness already spent. Each side keeps its own ranks. A full refund of every rank costs 1 key, and the button exists only after the swap is enabled (`MetaUpgrades.lua:241`).

`GetTotalMetaUpgradeChangeValue` is `1 + ranks * (ChangeValue - 1)` when the talent has no `ChangeValues` table. Percent rows use that. `GetMetaUpgradePrice` uses `CostTable[rank + 1]` when a table exists, so a stray `Cost = 10` on Infernal Soul and Stygian Soul is ignored.

Four rows are open on a new save (`BaseUnlocked = 4`). Further rows open in pairs. The button costs are 5, then 10, then 20, then 30 keys (`LockedSetCosts`). `GetNumLockedMetaUpgrades` returns `4 + stages * 2`. Revealing all twelve rows costs 65 keys. The talents are already `Starting = true`. The panel hides the row. It does not research the talent.

`RequiredAccumulatedMetaPoints` sitting directly on a talent (Thick Skin 200, Deep Pockets and Golden Touch 120, Olympian Favor 500, Gods' Pride 1000) is not read by `MetaUpgrades.lua`. The field is only checked when it is nested inside a requirements table (`RunManager.lua:5054`). Those numbers do not gate a purchase. Nyx's 300 is a real gate, because it is inside her conversation requirements.

Talents with `Skip = true`, or absent from `MetaUpgradeOrder`, are not on the mirror. That includes the old rally, dash-attack, move-speed and encounter-regen experiments, and `ExtraChanceWrathMetaUpgrade` (same 30/500/1000 table as Death Defiance, unused).

| Row | Red, default | Green | Keys for the row | For this save |
| --- | --- | --- | --- | --- |
| 1 | Shadow Presence. 10/15/20/25/30 (100). `ChangeValue` 1.1, so +10% backstab per rank, +50% at 5. | Fiery Presence. Same costs. +15% per rank to attack and special against undamaged foes. | 0 | Rank 5 already. Leave it. A swap would load Fiery Presence at 0. |
| 2 | Chthonic Vitality. 10/20/40 (70). +1 HP on chamber exit per rank, then times the healing multiplier (`RoomManager.lua:1850`). | Dark Regeneration. 30/60 (90). Heal equals 30% of darkness picked up per rank (`ChangeValue` 1.3), times the healing multiplier and the max-HP multiplier (`RoomManager.lua:3376`). | 0 | Rank 3 already (+3 HP per chamber). Stay. Dark Regeneration only wins a chamber when that chamber's darkness is large (inferred: about 10 HP from one 10-darkness drop needs rank 4 of the percent, which does not exist). |
| 3 | Death Defiance. 30/500/1000. Each rank is one charge that heals 50% of max HP (`RunManager.lua:49`). | Stubborn Defiance. One rank, 600. One charge, heals 30%, refilled on entering a chamber (`RoomManager.lua:2037`). | 0 | Rank 1 bought. Do not buy rank 2 yet. Do not swap. |
| 4 | Greater Reflex. 50. +1 dash. Base dashes are 1, so this makes 2. | Ruthless Reflex. 75. +50% damage for 2 seconds after a perfect dash (display `ChangeValue` 1.5, effect modifier +0.5). | 0 | Next darkness purchase. Keep the extra dash. |
| 5 | Boiling Blood. 10/30/50/70/90 (250). +10% attack and special per rank against a foe with cast ammo stuck in them. | Abyssal Blood. 20/40/60/80/100 (300). The effect adds -6% move speed and -6% damage output per rank. | 5, shared with row 6 | After the dash. Useless until a cast sticks. |
| 6 | Infernal Soul. 20/80. +1 cast ammo per rank, so two extra at rank 2. | Stygian Soul. 60/120. Reload time is `5 + ranks * -1` seconds (`GetBaseAmmoReloadTime`), so 4 then 3. | 5, shared with row 5 | Infernal Soul, so Boiling Blood has ammo to embed. |
| 7 | Deep Pockets. 30 then +5 up to 75, ten ranks, 525 total. +10 gold at run start per rank (`RunManager.lua:44`). | Golden Touch. 70/90/110 (270). On a region clear, `ceil(gold * 0.05 * ranks)` (`RoomManager.lua:3348`). | 10, shared with row 8 | A few ranks of Deep Pockets once the panel is open. Interest can wait. |
| 8 | Thick Skin. 40 then +5 up to 85, ten ranks, 625 total. +5 max HP per rank. | High Confidence. 50/100/150/200/250 (750). +5% damage per rank while HP is at least 80%. | 10, shared with row 7 | The right side. First five ranks are 250 darkness for +25 HP. Buy those before Death Defiance rank 2. |
| 9 | Privileged Status. 50/500. +20% per rank against a foe with at least two status curses. | Family Favorite. 50/150. +2.5% damage per rank per unique Olympian. | 20, shared with row 10 | Family Favorite for a policy that takes whatever boon is offered. Privileged Status only if the boon chooser commits to two curses. |
| 10 | Olympian Favor. 50 each, 40 ranks. +1% rare chance per rank. | Dark Foresight. 150 each, 10 ranks. Each rank subtracts 0.02 from the target share of blue-laurel (meta) rewards (`RoomManager.lua:4834`). | 20, shared with row 9 | Dark Foresight, once the panel is affordable. The wiki's "+2% gold laurel per rank" matches that subtraction. Tartarus starts at 0.45 meta (`HeroData.lua:70`), Asphodel 0.40, Elysium and Styx 0.33. The roll then adds `TargetMetaRewardsAdjustSpeed * (target - current)`, and the speed is overwritten to 10 at `RunManager.lua:286`. |
| 11 | Gods' Pride. 100 each, 20 ranks. +1% epic per rank. | Gods' Legacy. 250 each, 10 ranks. +1% Legendary or Duo per rank. | 30, shared with row 12 | Leave both at 0 until a clear is close. Legacy is the better side then. |
| 12 | Fated Authority. 500, 750, then +250 up to 2250. Eight ranks, 11000 total. One door reroll per rank. | Fated Persuasion. 1000/2000/3000/4000. Four ranks, 10000 total. Rerolls a boon card or a well item. | 30, shared with row 11 | One rank of Persuasion (1000) after survival is stable. Hammers cannot be rerolled (`RerollCosts.Hammer = -1`). |

A door can be rerolled when it has `AllowReroll`, the room is not `NoReroll`, the reward is not `Shop`, Fated Authority is the selected side, and `CheckSpecialDoorRequirement` returns nil (`RoomManager.lua:4984`). That function only rejects a dead door, an unaffordable health cost, a shrine gate, or an unaffordable gold cost. Boss rooms set `NoReroll` (Tartarus boss at `RoomDataTartarus.lua:298`). The wiki also names NPC rooms and biome exits. Those room flags were not re-read one by one.

Boss rooms and shops are the wrong place to spend a reroll. A bad three-card boon offer is the right place, which is Persuasion, not Authority.

Spent darkness on this save is at least 30 + 70 + 100 = 200, plus whatever is still in the purse. Whether lifetime darkness has already passed 300 is not in the repo (inferred: it is close, and it may already have happened).

### 2.2 What the mirror buyer does today

`choose_mirror_upgrade` picks the affordable, unlocked row with the lowest `_PRIORITY`. Death Defiance is 0 at every rank. Thick Skin is 1, Chthonic Vitality 2, Greater Reflex 3, Infernal Soul 4, Shadow Presence 5, Boiling Blood 6. Any other name sorts as 7, so it loses to all seven.

Two consequences. A 500-darkness windfall buys Death Defiance rank 2 before the 50-darkness dash, and before any Thick Skin. The unlock button (`UnlockNextPanelButton`, `MetaUpgrades.lua:329`) is not a row, so the buyer never spends keys. Thick Skin cannot be reached until something else opens the 10-key panel.

The walk radius of 160 is a comment in `mirror.py`, not a measured interact range.

### 2.3 Keepsakes

Rank comes from `GetKeepsakeLevel`. `GiftTrait.ChamberThresholds` is `{25, 50}`, and the function adds them. Rank 2 is 25 chambers with that keepsake equipped. Rank 3 is 75, not 50. The wiki line "Rank 3: 50 encounters" matches only the second threshold. Companions do not use this. They use `AssistUpgradeData` ranks.

Rarity multipliers scale a `BaseValue`. If `SourceIsMultiplier` is set, only the `(value - 1)` part scales (`TraitScripts.lua:379`). `AsInt` uses `round`, which is half up (`UtilityScripts.lua:973`).

A regional rack swap that is not a free swap puts the removed keepsake into `CurrentRun.BlockedKeepsakes` and closes that rack for the room (`AwardMenuScripts.lua:704`). It cannot be put back on for the rest of the run. The courtyard rack is a free swap. One change per post-boss rack.

| Keepsake | Giver, trait | What the script does | When to equip |
| --- | --- | --- | --- |
| Old Spiked Collar | Cerberus, `MaxHealthKeepsakeTrait` | +25 / +38 / +50 max HP (`BaseValue` 25, multipliers 1, 1.5, 2, `AsInt`). On a 50 HP start, common is +50%. | Keep it equipped. It is already the house default. |
| Lucky Tooth | Skelly, `ReincarnationTrait` | One extra life, healing 50 / 75 / 100, a flat amount (`BaseValue` 50). | Next nectar, then the backup once Death Defiance can be spent. |
| Myrmidon Bracer | Achilles, `DirectionalArmorTrait` | Front cone of 200 degrees. Damage from the front is 20 / 25 / 30% lower (`BaseValue` 0.9, `SourceIsMultiplier`, rarity multipliers 2, 2.5, 3). Damage from outside the cone is +10%, and that 1.1 does not scale. Obstacle damage is included. | Third gift. The policy takes frontal hits. |
| Skull Earring | Megaera, `LowHealthDamageTrait` | +20 / +30 / +40% damage at or below 35% HP. Uses the GiftTrait multipliers on `BaseValue` 1.2. | Only if logs show the hero is often under 35% HP. |
| Black Shawl | Nyx, `BackstabAlphaStrikeTrait` | First strike and backstab each +10 / +15 / +20%. | Skip while Shadow Presence is maxed. |
| Chthonic Coin Purse | Hypnos, `BonusMoneyTrait` | 100 / 125 / 150 gold once, at the start. | Once shops are being bought. |
| Bone Hourglass | Charon, `ShopDurationTrait` | Well items last 4 / 6 / 8 extra encounters (`BaseValue` 4). | Once wells are a habit. |
| Shattered Shackle | Sisyphus, `VanillaTrait` | Attack, special and cast each +50 / +75 / +100% while that slot has no boon (`BaseValue` 1.5). | Strong for the first biome, then take it off at the first rack. Slots fill, and it cannot come back that run. |
| Evergreen Acorn | Eurydice, `ShieldBossTrait` | The first 3 / 4 / 5 hits of each region's final boss deal 0. | Equip in the pre-boss corridor, and stay on it through the boss. |
| Broken Spearpoint | Patroclus, `ShieldAfterHitTrait` | A short invulnerability after a hit. Base duration 1.0, rarity multipliers 1, 1.25, 1.5, so 1 / 1.25 / 1.5 seconds. The gameplay cooldown was not found in Lua. | The defensive alternative to the acorn once Patroclus has been met. |
| Pierced Butterfly, Lambent Plume | Thanatos, Hermes | Stacks a percent per clean or fast chamber, and the stacks are lost if the keepsake is removed. | Deprioritise. An imperfect agent will not keep the stacks. |
| Harpy Feather Duster | Dusa, `LifeOnUrnTrait` | 3% chance a broken urn drops a 10 HP heal (`HealDropMinor.HealFixed = 10`). Rare is 4.5% and epic is 6%, because the 0.03 is multiplied by 1.5 and 2. The wiki says 3/5/6%. | Skip. |
| God signets | Each Olympian, `Force*BoonTrait` | `Uses = 1`. Forces that god's next boon. Rare chance is +10 / +15 / +20% (`BaseValue` 0.1). Epic and Legendary bonuses stay at +10% and do not scale. | One nectar to Athena first (inferred: a defensive sword wants her dash or attack; the boon document should confirm the god). Then back to collar or tooth before the run. |
| Cosmic Egg | Chaos, `ChaosBoonTrait` | `SecretDoorCostMultiplier` is 0, so `GetSecretDoorCost` is 0. Rare chance on Chaos +20 / +30 / +40%. | Only while the policy is taking gates. |
| Pom Blossom, Sigil of the Dead | Persephone, Hades | Post-story. The sigil's call gauge starts at 10 / 20 / 30 (`StartingSuperAmount` 10, multipliers 1, 2, 3). Its damage lives on `HadesShoutTrait`, not on a second scaling of the keepsake. | Not on the path to the first clear. |

The house already gifts Cerberus only, and equips collar, then tooth, then bracer (`house.py`). It will not gift Skelly or Achilles until that list grows.

### 2.4 Companions

Six assists, separate from the keepsake slot: Battie (Megaera), Mort (Thanatos), Shady (Sisyphus), Rib (Skelly), Fidi (Dusa), Antos (Achilles and Patroclus). Each has five titan-blood ranks costing 1, 2, 3, 4, 5 (15 total) in `AssistUpgradeData`. They sit behind a bond and a quest. Quest names were not mapped. They are a later spike, not a requirement for the first clear (inferred). The first Fury clear's titan blood is better saved than spent here.

### 2.5 House Contractor

Costs are `ResourceCost` on the cosmetic. Gems unless noted.

| Item | Cost | Requires | Why it is here |
| --- | --- | --- | --- |
| Fountain Chamber, Tartarus | 0 | Nothing | Almost every later job requires it. Buy first. |
| Keepsake Collection, Regional | 10 | Tartarus fountain, and `A_PostBoss01` seen | The mid-run rack. Second purchase. |
| Fated List of Minor Prophecies | 20 | Tartarus fountain | Gates the fountain heal upgrades. The big darkness payout is after a clear, see below. |
| Fountain, Asphodel | 20 | Tartarus fountain, the rack, `B_Intro` seen | 20% heal. |
| Fountain, Elysium | 40 | Tartarus fountain, the rack, `C_Intro` seen | 40% heal. |
| Fountain upgrade, Purified | 20 | Tartarus fountain, Fated List | +0.10 heal fraction, added to the fountain (`RunManager.lua:2536`). |
| Fountain upgrade, Holy | 40 | Purified | Another +0.10. |
| Infernal Trove, rank 1 | 10 | Nothing real | A timed payout. Skip the switch when HP is low. |
| Trove rank 2 / 3 | 150 / 500 | Rank 2 also wants every fountain and the rack. Rank 3 wants the desk. | Not on the first-clear path. |
| Urns of Wealth, Lesser / Greater / Superior | 30 / 60 / 120 | Chain, and Tartarus fountain for the first | 5% of urns drop 5 / 10 / 15 gold (`EnemyData.lua:26818`). The wiki prices Lesser and Greater at 40 and 80. Superior's 120 matches. The 5/10/15 gold matches. Rank 1 exists mainly because the desk requires it. |
| Court Musician (Orpheus) | 1 diamond | Fated List, Tartarus fountain, `B_Intro` seen, and the Hades line `HadesAboutOrpheusUnlockItem01` | Gates the desk. |
| Contractor's Desk Deluxe | 2 diamonds | Elysium fountain, rack, Fated List, trove rank 1, urn rank 1, Court Musician | Gates the diamond renovations. |
| Pitch-Black Darkness, Brilliant Gemstones, Vintage Nectar, Fated Keys | 3 diamonds each | The desk | Pitch-Black makes a darkness pickup also give +5 max HP (`ConsumableData.lua:1204`). First diamond job worth buying, after a clear is close. |
| Vanquisher's Keep | 4 diamonds | The desk | Extra boss gems. Later. |
| Extreme Measures for Hades | 100 gems | `LordHadesPostEnding01` | A Heat feature. Do not buy it for this project. |

Fountains heal 20% in Tartarus, Asphodel and Styx, and 40% in Elysium (`ObstacleData.lua:686`, 709, 732, 756). With both upgrades that is 40% and 60%. They set `BlockExitUntilUsed`. A spent fountain plays `HealthFountainEmpty` (and the region variant).

Trove reward shown is `round(RewardMultiplier * 100)` because `ValueDepthRamp` is 0 (`RoomManager.lua:5671`). It then ticks down by 1 per second after 9 seconds, to a floor of 10. Health rank 1 has no multiplier of its own, so the `or 1` makes it 100. The health reward is a heal of that number, then the healing multiplier.

| Trove | Rank 1 | Rank 2 | Rank 3 |
| --- | --- | --- | --- |
| Gold | 100 | 125 | 150 |
| Health (a heal) | 100 | 125 | 150 |
| Darkness | 50 | 100 | 150 |
| Gems | 25 | 50 | 75 |

The timer gets tighter as the rank rises (`IntervalMultiplier` falls, `DifficultyModifier` rises). Ranks are mutually exclusive cosmetics.

### 2.6 Resources, bosses, broker

Door and shop bases, before any trait that multiplies a price. `DepthMult` is 0 on these.

| Reward | Door amount | Shop price | Notes |
| --- | --- | --- | --- |
| Centaur heart | +25 max HP | 125 | |
| Gold | 100 (a minor drop is 30) | 100 for the 100-gold item | |
| Darkness | 10 | 25 for 10 on the door item. Charon's `StoreRewardMetaPointDrop` is 25 darkness and inherits the 25-gold price. | Elite skull: 25, or 30 if Pitch-Black is owned (`LootData.lua:20635`, 20767). |
| Key | 1 | 50 | Charon's key is depth 25 or less. |
| Gem | 5, and not in Tartarus (`RequiredFalseBiome`) | 50 for 5. Charon's gem offer is 20 gems for 75, from depth 10. | Elite: 10, or 15 with Brilliant Gemstones. |
| Nectar | 1 | 200 | The consumable sets `RequiredBiomes` to Elysium and Styx. Whether that blocks a Tartarus door, or only the world spawn, was not traced. |
| Pom | +1 level, needs an upgradeable boon. A second copy in the pool needs two. | 100. A two-level pom is 300. | |
| Hammer | First: at least 3 clears, no hammer yet. Second: depth at least 26, at most one hammer already (`LootData.lua:20923`). | 200, and the shop copy requires zero hammers already and 3 clears. | This save has 20 or more runs, so hammers are in the pool. |
| Hermes | From depth 13, after 3 clears, while the run has at most one Hermes boon already (`RequiredMaxHermesUpgrades = 1` fails only when the count is greater than 1, `RunManager.lua:5204`). | 150, and only if the run has none yet. | Two door Hermes boons can appear. The Styx shop overrides the price to 500. |
| Anvil of Fates | Not a door reward. | 275, needs one hammer already. Adds two hammer traits. Styx overrides the price to 650. | |
| God boon | A boon door. | 150. A blind box is 125, and it needs every Olympian's first pickup. A boosted boon is 450. | |

First clear of a boss uses `SuperMetaProgress` (`RunManager.lua:385`). Later clears use the darkness override. Tartarus: titan blood, then 50 darkness. Asphodel (Hydra): diamond, then 100. Elysium (Theseus): ambrosia, then 150. Styx (Hades): titan blood, then 250. Boss rooms cannot be rerolled.

Other weapon key costs, so they are not spent by accident: bow 1, shield 3, spear 4, rail 8, fists 8 (`WeaponData.lua`). The sword is free. Do not buy another weapon until the 5-key and 10-key mirror panels are open.

The broker (`BrokerData`) always offers its priority trades, in order, when their requirements pass, plus exactly one rotating offer (`MaxNonPriorityOffers = 1`). The screen holds up to 6.

Priority, always when legal:

1. 1 key for 10 gems.
2. 1 nectar for 5 keys.
3. 1 diamond for 10 nectar, after a Hydra kill.
4. 1 ambrosia for 2 diamonds, after Theseus.
5. 1 titan blood for 1 ambrosia, after Theseus.

Rotating, one per run: nectar for 10 gems; 3 keys for 25 darkness; 50 darkness for 1 nectar; 20 gems for 2 keys; titan blood for 15 keys (after the Fury); spend 1 titan blood to receive 200 gems (after the Fury); ambrosia for 10 nectar (after Theseus); ambrosia for 2 titan blood, or a diamond for 1 titan blood (after Hades); a diamond for 100 gems (after Hydra); 500 darkness for 1 ambrosia (after Theseus); 50 gems for 300 darkness, which requires a Heat clear and so does not appear at Heat 0.

The Fated List's default quest pays 10 gems. `FirstClear` pays 1000 darkness, and it completes only when `RequiredMinRunsCleared` is at least 1. That darkness arrives after the first escape. It does not fund the mirror for the clear itself. Other prophecy amounts exist in `QuestData.lua` and were not mapped to names. The sword-hammer prophecy pays 200 gems and needs every sword hammer, which is late.

### 2.7 Charon's well and the mid-shop

The well (`RoomShop`) shows 3 offers and forces one offer from its healing list (`StoreData.lua:3`). A healing vase restores 21% to 39% of max HP and costs 1 gold per 1% (`HealCostPerPercent = 1`, price set at `Interactables.lua:1222`). It cannot be bought at full HP. Darkness in the well is 20 to 30 at 0.75 gold each. Gems are 10 to 15 at 2.5 gold each. Kiss of Styx costs 200, restores one spent Death Defiance at the usual 50% heal, and does not appear while Stubborn Defiance is the selected side.

Well items worth knowing, duration in encounters unless noted:

| Item | Effect | Duration | Cost |
| --- | --- | --- | --- |
| Attack tonic | +30% on `HeroPhysicalWeapons` | 6 | 40 |
| Special tonic | +40% on `HeroSecondaryWeapons` | 6 | 35 |
| Cast tonic | +50% on cast weapons | 6 | 20 |
| Damage tonic | +50% damage output | 3 | 40 |
| Move-speed vial | +20% speed | 8 | 10 |
| Extra cast | +1 ammo | 6 | 50 |
| Call charge | +15 gauge, needs a Call already | 6 | 15 |
| Door heal | +10% max HP on exit, counted in rooms | 3 rooms | 45 |
| Yarn of Ariadne | Next boon rolls as rare-or-better (`RareBonus` 1, `EpicBonus` 0.25) | 1 use | 70 |
| Boss parchment | Removes 10% of the boss's HP, once, cannot stack | 1 use | 140 |
| Kiss of Styx | See above | | 200 |

Skip the trap tonic (35), the forced trove (50), the fishing lure (60), and the Asphodel or Elysium enemy-block parchments unless the room is about to be those enemies. `TemporaryTempHealthTrait` (cost 50, 3 encounters) has no effect fields on the trait. What it actually does was not found. `TemporaryLastStandHealTrait` requires Stubborn Defiance, so it will not appear on this build.

The mid-biome shop (`WorldShop`) is three groups, one offer each: a boon (blind box, or a normal boon at weight 5), a resource (darkness, key, gems, nectar, or a 40% heal for 50), and a power item (hammer, Hermes, pom, heart, a consolation at weight 0.1, or a random pom at weight 0.5). Styx (`D_WorldShop`) is larger and can offer a diamond or titan blood. Those do not help the attempt that is trying to win them.

Prices are then multiplied by any shop-price trait (`Interactables.lua:969`). The number drawn on the item is the one to trust.

Chaos gates are not door rewards. `GetSecretDoorCost` is `ceil(multiplier * (20 + 0.2 * depth))` (`HeroData.lua:74`, `Interactables.lua:1184`). The Cosmic Egg's multiplier of 0 makes that 0. A door whose reward string is `Hidden` is a different thing: the `HiddenRoomReward` trait hiding a normal preview.

### 2.8 What the bridge exports

When the combat HUD is up, `Sections.hero` exports HP, max HP, gold, Death Defiance pips (`lastStands`), cast ammo, and the boon tray. `Sections.room` exports biome and depth. `Sections.doors` exports a lit door's reward, and for a boon the god name. `HiddenRoomReward` forces the string `Hidden`. A story room (nil reward type) is `Story`. A stair is `BiomeExit`. The reward is omitted while the door is dark.

Not exported, though a player can see them:

- The elite skull (`RewardPreviewIcon` of `RoomElitePreview`, or `RoomElitePreview4` on the Tartarus boss).
- The mirror's key-panel button, its key price, and the key count in the mirror subtitle (`MetaUpgrades.lua:235`). Ranks and darkness are exported only while the mirror is open. Darkness on the House HUD only while that resource text is showing.
- Fountains (`HealthFountain` and the region variants), wells (`WellShop`), and Chaos gates (`SecretDoor`, with the drawn health cost).
- Store, broker, contractor and Fated List rows. `Sections.screens` lists the open screen name (`Store`, `GhostAdmin`, `Market` if that flag is used, `AwardMenu`). It does not list item names or prices. `docs/game_state_reference.md` section 5 already names the visible fields (`Store.StoreOptions`, the contractor list).
- Keepsake rank pips. The award menu exports the keepsake name, whether it is locked, and whether it is selected. No rank.

## 3. For the agent

### 3.1 Perception

The door chooser can already see, while the HUD is up: lit reward string, god, HP, max HP, HP fraction, gold, Death Defiance pips, biome, depth, and the equipped traits. It cannot see the skull, so it cannot yet avoid an elite darkness door at low HP.

The mirror buyer can see rows, ranks, the next darkness cost, and whether the plus button is enabled. It cannot see the unlock button. The mod can export that button the same way it exports a plus button: the component is `UnlockNextPanelButton`, it is on screen, and its `Cost` is the key price drawn on it (`MetaUpgrades.lua:332`). The key total is drawn in the same subtitle (`CurrentKeys`). Both are visible. Reading `GameState.Resources.LockKeys` while that text is up is exporting a drawn number. Reading it with the mirror closed is not.

A fountain is an obstacle of type `HealthFountain`, `HealthFountainAsphodel`, `HealthFountainElysium` or `HealthFountainStyx`, in `MapState.ActiveObstacles`. Export type, position, whether the use prompt is up, and whether the animation is the spent one (`HealingSpentAnimation`). The heal percent is in the use text. A well is `WellShop`, with `ReadyToUse` and the same use-prompt test (`game_state_reference.md` section 4). A Chaos gate is a `SecretDoor`. Export position and the health cost the prompt draws (`door.HealthCost` once the prompt is up). Do not export the boon waiting behind the gate.

While `ActiveScreens.Store` is open, each `Store.StoreOptions[i]` has a name, a type and a cost, and the button shows whether the price is affordable. That is the shop observation. The same pattern covers `GhostAdmin` and the broker. The Fated List screen should export the prophecy name and the reward printed on the row, nothing about quests the player has not opened.

Mirror ranks during a run are legal only as a memory of the last time the mirror was open. The player saw them. A live read of `GameState.MetaUpgrades` in a combat room is hidden.

### 3.2 Decisions

Mirror, in order, from this save. This replaces `_PRIORITY` treating every Death Defiance rank as the best buy.

1. If the next panel is the 5-key or the 10-key set, the drawn key count covers it, and darkness can buy the first rank behind it, press the unlock button before buying anything else.
2. Greater Reflex, if it is not owned. It costs 50.
3. Death Defiance only while its rank is 0. Rank 2 (500) waits until Greater Reflex is owned and Thick Skin is at least rank 5. Rank 3 waits until a clear is close.
4. Once the 5-key panel is open: Infernal Soul rank 1 (20), then Boiling Blood rank 1 (10) and rank 2 (30).
5. Once the 10-key panel is open: Thick Skin up to rank 5 (250 darkness, +25 HP), and Deep Pockets ranks 1 to 3 (30 + 35 + 40).
6. Infernal Soul rank 2 (80), then Death Defiance rank 2.
7. Thick Skin to 10 if runs are still dying. Boiling Blood the rest of the way.
8. After the 20-key panel, and only after Nyx has granted the swap: switch row 10 to Dark Foresight and buy it. Do not buy Olympian Favor. Family Favorite rank 1, unless the boon chooser is reliably applying two curses, in which case Privileged Status.
9. One rank of Fated Persuasion. Death Defiance rank 3 and Gods' Legacy last.

Do not swap off Shadow Presence, Chthonic Vitality, Death Defiance, Greater Reflex or Infernal Soul. Do not refund (it costs a key) until a green side is actually wanted. Do not spend keys on the bow or any other weapon until steps 1 to 5 are done. Talk to Nyx whenever she offers the respec, so the green rows exist, and then do not use them yet.

Doors. Score only lit doors. Unknown rewards, including `LockKeyDrop`, `GiftDrop` and `GemDrop` today, must not fall through to 0: that currently ranks them below the stair (`BiomeExit` is 1). Accept the short aliases too (`LockKey`, `Gift`, `Health`, `Money`, `MetaPoints`), in case an old room still has them (`RoomManager.lua:1374`).

Base score, then the adjustments. Higher is better. Distance remains the tie break, as `choose_door` does now.

| Reward | Base |
| --- | --- |
| Hammer | 12 |
| Boon | 10 |
| Hermes | 9 |
| Heart | 8 |
| Pom | 7 |
| Devotion | 6 |
| Shop | 6 |
| Story | 5 |
| Key | 4 |
| Darkness | 4 |
| Gold | 3 |
| Nectar, gem | 2 |
| Hidden | 2 |
| Stair | 1 |

Adjustments, using only HUD fields and the remembered mirror:

- Pom drops to 1 until `hero.traits` contains an upgradeable god boon. A hammer is not one.
- Hermes drops below a boon until an attack or dash boon is already owned, then it stays at 9.
- If HP fraction is under 0.40, or max HP is under 100 and the biome is still Tartarus or Asphodel, add 4 to a heart. If Death Defiance pips are 0 and HP fraction is under 0.50, a heart outranks a boon.
- If gold is under 100, add 2 to gold and to a shop. If gold is at least 200 and a hammer is still needed, a shop outranks a boon.
- Darkness outranks gold while Greater Reflex is unbought or Thick Skin is under rank 5 (remembered). After that, prefer the run.
- Keys stay at 4 until the remembered 5-key and 10-key panels are open, then drop to 2. Never take a key over a hammer.
- Nectar rises to 4 when the next planned gift is unaffordable. Never over a hammer.
- Gems stay under keys until the fountain, the rack and the Fated List are bought.
- Devotion stays under a normal boon. The room is harder and the god is not chosen.
- Story (Sisyphus, Eurydice, Patroclus) stays above gold. In Elysium, if any Death Defiance is missing, it rises above a pom. Patroclus can restore a charge.
- Hidden, and any Chaos gate: take it only when HP fraction is above 0.70, a Death Defiance remains, and the drawn health cost would not drop the hero under about 30% HP (inferred threshold). Otherwise leave it. A gate is not a door in `OfferedExitDoors`.
- The stair is mandatory once the other lit rewards are taken or rejected. Do not path to it first while a hammer, boon or heart is lit.
- When the skull is exported: if HP fraction is under 0.50, an elite meta reward (darkness, gems, keys, nectar) drops below gold.

Gifts. Keep giving one nectar to someone new before raising an old bond. Order: Cerberus (done), Skelly, Achilles, Athena, then Hypnos. Megaera only if the low-HP condition above is true. Stop there until the first clear. Equip the collar at the courtyard. After the rack exists: shackle may replace it for Tartarus only, taken off at the first rack and never put back that run. From Asphodel on, the collar or the bracer stays until the pre-boss corridor, where the acorn goes on and stays through the boss. The tooth replaces the collar once max HP from hearts and Thick Skin makes +25 redundant and Death Defiance rank 1 is already owned (inferred: around 150 max HP).

Shops, once the store buttons are visible. Buy in this order, and stop when the next item fails: a hammer if the run has fewer than two and the price is payable; a needed attack, special, dash or Hermes boon; the 50-gold 40% heal, or a well heal, when HP fraction is under 0.40; a heart when max HP is under 150 or HP fraction is under 0.50; a pom on the attack boon; the +20% move-speed vial (10 gold) and the short +50% damage tonic before a hard room. Buy Charon's darkness, keys or nectar only when that resource is the thing blocking the next panel or the next gift, and the power slots are empty. Do not empty a well and then arrive at Charon with no gold. Sell a boon at a Pool of Purging only when a slot is full and a better boon is on offer.

Broker. Do not buy nectar for keys while the 5-key or 10-key panel is unpaid. Do not buy the 1 key for 10 gems while those panels need keys. The 3 keys for 25 darkness is fine when keys already cover the next panel. The 50 darkness for 1 nectar is fine when that darkness is not about to buy a rank on the list above. Gems go to the contractor before the broker. Do not trade nectar for diamonds.

Contractor, in order: free Tartarus fountain, the 10-gem rack, the 20-gem Fated List, the Asphodel fountain when it appears, the Elysium fountain when it appears, Purified, Holy if gems are spare, trove rank 1 (and the macro skips the switch below half HP), urn rank 1 only because the desk will want it later. Diamond jobs wait until a diamond exists and the Orpheus conversation has happened. They are not required to beat Hades once (inferred).

Chaos gate cost at depth 20 is `ceil(20 + 4) = 24` HP. At depth 40 it is 28. That is the number to compare with current HP.

### 3.3 Learning

Rewards and metrics may use hidden values. The policy observation may not.

Reward ideas, logged, not fed back as inputs: darkness spent on the purchase list above; a penalty when Death Defiance rank 2 is bought before Thick Skin rank 5 or before Greater Reflex; chambers reached; whether each boss was reached; damage taken by source (the hazards document owns the source list); healing by source; gold unspent at death; door rewards offered against the door taken.

Metrics: runs until the 5-key panel opens, and until the 10-key panel opens; fraction of door choices that match the table; shop gold spent on hammers and boons against gold spent on resources; keepsake equipped per biome; HP fraction at each door choice.

The learned policy needs, all visible: the lit reward and the god, the skull once exported, HP, max HP, gold, Death Defiance pips, biome, depth, whether a fountain or well prompt is live, and, while a menu is open, the item names and the prices drawn on them. It does not need `GameState.MetaUpgrades` mid-run. Remembered ranks from the last mirror visit are enough for the macro. A network can treat "Greater Reflex owned" as a feature only after that screen has been seen.

## 4. Top 10 recommendations

Ranked by expected effect on reaching Hades at Heat 0. Effort is the implementation size. None of this is implemented here.

1. **S.** Stop Death Defiance rank 2 and rank 3 from outranking Greater Reflex, the first Boiling Blood ranks, and Thick Skin. Change the order in `mirror.py` only. This is the buy that currently wastes a 500-darkness pile.
2. **S.** Press the key-panel button for the 5-key set, then the 10-key set, before any weapon. Thick Skin is unreachable until the 10-key panel is open, and the buyer never looks at the button.
3. **M.** Replace the flat `DOOR_PRIORITY` with the state table in section 3.2. Also score keys, nectar and gems, which today sort as 0, below the stair.
4. **M.** A contractor routine: free Tartarus fountain, 10-gem rack, 20-gem Fated List, then the later fountains. `house.py` does not buy contractor items, and the screen is not exported, so this is not a small change. The 1000-darkness prophecy pays only after a clear.
5. **S.** Extend the gift list to Skelly, then Achilles. Keep the collar equipped until the tooth exists.
6. **M.** Use the regional rack once it is owned. Shackle or collar early, acorn in the pre-boss corridor, and never swap back onto a keepsake removed earlier that run. Needs a pre-boss trigger.
7. **M.** A shop and well buyer with the order in section 3.2, after the bridge exports the visible Store buttons (name, drawn cost, affordable).
8. **S.** Export fountains, wells, the elite skull and the Chaos gate's drawn health cost. Fountains block the exit until used. The walker has no fountain case today.
9. **M.** Dark Foresight instead of Olympian Favor, once the 20-key panel is affordable and Nyx's swap exists. More hammers and boons across the whole run, for 150 darkness a rank.
10. **M.** One rank of Fated Persuasion (1000 darkness) after the survival ranks are in. Use it on a bad three-card offer. Do not build a prophecy collector first. That screen is not exported, and its large payout is post-clear.

## 5. Open questions

- The mirror interact range. `mirror.py` assumes 160. A live purchase should confirm it.
- Whether this save's lifetime darkness is already at least 300. Spent darkness is at least 200. The purse and any earlier spends are unknown.
- Early Fated List payouts besides `FirstClear` (1000 darkness) and the default 10 gems. The file has many other amounts. They were not matched to prophecy names. The agent should read the row on screen.
- The Spearpoint's cooldown. The duration is 1 / 1.25 / 1.5 seconds. No gameplay cooldown constant was found in the Lua that was read.
- What `TemporaryTempHealthTrait` does. The trait sets a cost of 50 and 3 encounters and no effect.
- Whether extra embedded casts add further Boiling Blood. The wiki says they do not. The modifier is a single `StoredAmmoMultiplier` of 1.1 per rank. Stacking past the first cast was not verified.
- Whether `GiftDrop.RequiredBiomes` blocks a nectar door in Tartarus, or only the loose world drop.
- Chaos gate spawn chance (`SecretSpawnChance` or the room default) was not extracted.
- Companion damage and which boss rooms ban each assist. Only the upgrade costs were read.
- The broker screen's `ActiveScreens` flag name was not confirmed. The store is `Store` and the contractor is `GhostAdmin` (`game_state_reference.md` section 5). The broker should be checked live before the mod special-cases it.
