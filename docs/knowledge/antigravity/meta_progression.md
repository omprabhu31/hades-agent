# Meta-Progression, Resources, Shops and Chamber Rewards

## 1. Scope and sources

This document covers between-run and within-run progression for *Hades* (Supergiant, 2020; all *Hades II* content excluded): Mirror of Night, Keepsakes, Chthonic Companions, House Contractor, currencies and bounties, Fated List of Minor Prophecies, Wretched Broker, Charon's Well and Shops, rest/NPC chambers, and chamber reward / door selection.

- **Local wiki dump** (`runtime/wiki/hades.fandom.com/pages/`): `Mirror_of_Night.wiki`, `Keepsakes.wiki`, `Companions.wiki`, `House_Contractor.wiki`, `Fated_List_of_Minor_Prophecies.wiki`, `Wretched_Broker.wiki`, `Well_of_Charon.wiki`, `Charon.wiki`, `Chamber_Reward.wiki`, `Chambers_and_Encounters.wiki`, `Darkness.wiki`, `Chthonic_Key.wiki`, `Nectar.wiki`, `Ambrosia.wiki`, `Gemstones.wiki`, `Diamond.wiki`, `Titan_Blood.wiki`, `Charon_s_Obol.wiki`, `Sisyphus.wiki`, `Eurydice.wiki`, `Patroclus.wiki`, `Pool_of_Purging.wiki`, `Infernal_Trove.wiki`, `Infernal_Gate.wiki`, `Fishing.wiki`, `Bouldy.wiki`.
- **Game scripts (ground truth)**: `Scripts/MetaUpgradeData.lua`, `Scripts/MetaUpgrades.lua`, `Scripts/GiftData.lua`, `Scripts/GiftScripts.lua`, `Scripts/AwardMenuScripts.lua`, `Scripts/KeepsakeScripts.lua`, `Scripts/TraitData.lua`, `Scripts/ConditionalItemData.lua`, `Scripts/GhostAdminScreen.lua`, `Scripts/QuestData.lua`, `Scripts/StoreData.lua`, `Scripts/StoreScripts.lua`, `Scripts/MarketScreen.lua`, `Scripts/SellTraitData.lua`, `Scripts/LootData.lua`, `Scripts/ConsumableData.lua`, `Scripts/Interactables.lua`, `Scripts/ObstacleData.lua`, `Scripts/NPCData.lua`, `Scripts/WeaponData.lua`, `Scripts/HeroData.lua`, `Scripts/RunManager.lua`, `Scripts/RoomManager.lua`, `Scripts/RoomEvents.lua`, `Scripts/RoomPresentation.lua`, `Scripts/RoomData.lua`, `Scripts/RoomDataTartarus.lua`, `Scripts/RoomDataAsphodel.lua`, `Scripts/RoomDataElysium.lua`, `Scripts/RoomDataStyx.lua`, `Scripts/FishingData.lua`, `Scripts/EnemyData.lua`.
- **Repository code**: `mod/AgentBridge.lua`, `docs/game_state_reference.md`, `agent/macro/mirror.py`, `agent/macro/house.py`, `agent/macro/house_route.py`, `agent/macro/rules.py`.

## 2. Facts with numbers

### 2.1 Mirror of Night (`Scripts/MetaUpgradeData.lua`, `Scripts/MetaUpgrades.lua`)

The Mirror holds 12 rows (`MetaUpgradeOrder`, `Scripts/MetaUpgradeData.lua:882-896`), each with a red talent (index 1) and a green alternate (index 2). Alternate swapping (`GameState.Flags.SwapMetaupgradesEnabled`) unlocks via `NyxGrantsRespec` after at least 1 Nyx interaction and 300 accumulated Darkness (`Scripts/NPCData.lua:10522-10543`, `Scripts/RoomEvents.lua:2004-2015`). Four rows start unlocked (`BaseUnlocked = 4`); four sealed two-row panels (`LockedSetsCount = 2`) unlock via `UnlockNextPanelButton` (`Scripts/MetaUpgrades.lua:329`) for `5, 10, 20, 30` Chthonic Keys (`LockedSetCosts`, `Scripts/MetaUpgradeData.lua:875-880`; 65 keys total). Refunding all Darkness costs 1 key (`Scripts/MetaUpgrades.lua:240-254`).

| Row | Key unlock | Red talent (script id) | Ranks & Darkness costs (total) | Green alternate (script id) | Ranks & Darkness costs (total) |
|---|---|---|---|---|---|
| 1 | Start | Shadow Presence (`BackstabMetaUpgrade`): +10%/rank backstab Attack/Special | 5: 10,15,20,25,30 (100) | Fiery Presence (`FirstStrikeMetaUpgrade`): +15%/rank vs full-HP foes | 5: 10,15,20,25,30 (100) |
| 2 | Start | Chthonic Vitality (`DoorHealMetaUpgrade`): +1 HP/rank on chamber exit | 3: 10,20,40 (70) | Dark Regeneration (`DarknessHealMetaUpgrade`): heal 30%/rank of Darkness gained | 2: 30,60 (90) |
| 3 | Start | Death Defiance (`ExtraChanceMetaUpgrade`): +1 revive at 50% HP | 3: 30,500,1000 (1,530) | Stubborn Defiance (`ExtraChanceReplenishMetaUpgrade`): 1/chamber revive at 30% HP | 1: 600 |
| 4 | Start | Greater Reflex (`StaminaMetaUpgrade`): +1 chained dash | 1: 50 | Ruthless Reflex (`PerfectDashMetaUpgrade`): near-miss dash +50% dmg/dodge 2s | 1: 75 |
| 5 | 5 Keys | Boiling Blood (`StoredAmmoVulnerabilityMetaUpgrade`): +10%/rank Attack/Special vs cast-lodged | 5: 10,30,50,70,90 (250) | Abyssal Blood (`StoredAmmoSlowMetaUpgrade`): -6%/rank foe speed & dmg while lodged | 5: 20,40,60,80,100 (300) |
| 6 | 5 Keys | Infernal Soul (`AmmoMetaUpgrade`): +1 Cast ammo | 2: 20,80 (100) | Stygian Soul (`ReloadAmmoMetaUpgrade`): regenerating Cast, -1s/rank from 5s | 2: 60,120 (180) |
| 7 | 10 Keys | Deep Pockets (`MoneyMetaUpgrade`): +10 Obol/rank at run start | 10: 30..75 by +5 (525) | Golden Touch (`InterestMetaUpgrade`): +5%/rank Obols after biome boss | 3: 70,90,110 (270) |
| 8 | 10 Keys | Thick Skin (`HealthMetaUpgrade`): +5 max HP/rank | 10: 40..85 by +5 (625) | High Confidence (`HighHealthDamageMetaUpgrade`): +5%/rank dmg at >80% HP | 5: 50..250 by +50 (750) |
| 9 | 20 Keys | Privileged Status (`VulnerabilityEffectBonusMetaUpgrade`): +20%/rank dmg with >=2 status curses | 2: 50,500 (550) | Family Favorite (`GodEnhancementMetaUpgrade`): +2.5%/rank dmg per unique Olympian | 2: 50,150 (200) |
| 10 | 20 Keys | Olympian Favor (`RareBoonDropMetaUpgrade`): +1%/rank Rare boon chance | 40: 50 each (2,000) | Dark Foresight (`RunProgressRewardMetaUpgrade`): +2%/rank Gold Laurel chance | 10: 150 each (1,500) |
| 11 | 20 Keys | Gods' Pride (`EpicBoonDropMetaUpgrade`): +1%/rank Epic boon chance | 20: 100 each (2,000) | Gods' Legacy (`DuoRarityBoonDropMetaUpgrade`): +1%/rank Duo/Legendary chance | 10: 250 each (2,500) |
| 12 | 30 Keys | Fated Authority (`RerollMetaUpgrade`): +1 door reroll die | 8: 500..2250 by +250 (11,000) | Fated Persuasion (`RerollPanelMetaUpgrade`): +1 boon/Well reroll die | 4: 1000,2000,3000,4000 (10,000) |

Full Mirror totals (`Scripts/MetaUpgradeData.lua:11-571`): 18,750 Darkness for all red talents, 16,615 for all green talents, 35,365 combined (matches `Mirror_of_Night.wiki:144`). Reroll costs (`Scripts/MetaUpgradeData.lua:915-922`): 1 die for Boon, Shop/Well, or Pool of Purging, increasing by +1 per reuse (`ReuseIncrement = 1`); Hammer cannot be rerolled (`-1`). Note: `HighHealthDamageMetaUpgrade` uses `0.8` threshold and `1.05` multiplier per rank (`+5%`/rank, max `+25%`), and `DarknessHealMetaUpgrade` restores `30%`/`60%` of Darkness collected.

### 2.2 Keepsakes and Chthonic Companions (`Scripts/GiftData.lua`, `Scripts/TraitData.lua`)

Giving 1 Nectar (`GiftPoints`) to a character for the first time grants their Keepsake (`[1] = { Gift = ... }`), except Hades (`[2] = { Gift = "HadesShoutKeepsake" }`, gated post-ending by `HadesPostEnding02`, `Scripts/GiftData.lua:179-182`). Normal keepsakes scale across 3 ranks via `ChamberThresholds = { 25, 50 }` (`Scripts/TraitData.lua:153`). **Wiki-vs-script discrepancy**: `Keepsakes.wiki:15-17` prints "Rank 2: 25 encounters / Rank 3: 50 encounters", which reads as 50 total; `GetKeepsakeLevel` (`Scripts/KeepsakeScripts.lua:17-24`) sums `ChamberThresholds` cumulatively, so Rank 2 unlocks at **25** encounters and Rank 3 at **25 + 50 = 75** encounters.

| Keepsake (trait id) | Giver | Effect by Rank 1 / 2 / 3 | Script ref |
|---|---|---|---|
| Old Spiked Collar (`MaxHealthKeepsakeTrait`) | Cerberus | +25 / +38 / +50 max HP (`round(25 * 1.0/1.5/2.0)`) | `TraitData.lua:19056` |
| Myrmidon Bracer (`DirectionalArmorTrait`) | Achilles | -20% / -25% / -30% front dmg (200 deg arc), +10% back dmg | `TraitData.lua:18409` |
| Black Shawl (`BackstabAlphaStrikeTrait`) | Nyx | +10% / +15% / +20% backstab and undamaged-foe dmg | `TraitData.lua:18787` |
| Pierced Butterfly (`PerfectClearDamageBonusTrait`) | Thanatos | +1% / +1.5% / +2% dmg per hitless encounter (kept only while equipped) | `TraitData.lua:18583` |
| Bone Hourglass (`ShopDurationTrait`) | Charon | +4 / +6 / +8 Well item duration (persists after swap) | `TraitData.lua:17300` |
| Chthonic Coin Purse (`BonusMoneyTrait`) | Hypnos | +100 / +125 / +150 Obols once on equip (kept after swap) | `TraitData.lua:19167` |
| Skull Earring (`LowHealthDamageTrait`) | Megaera | +20% / +30% / +40% dmg at <=35% HP | `TraitData.lua:18474` |
| Distant Memory (`DistanceDamageTrait`) | Orpheus | +10% / +20% / +30% dmg at >=500 units | `TraitData.lua:18991` |
| Harpy Feather Duster (`LifeOnUrnTrait`) | Dusa | 3% / 4.5% / 6% chance for urns to drop minor heal (10 HP) (wiki says 3/5/6%) | `TraitData.lua:163,17275` |
| Lucky Tooth (`ReincarnationTrait`) | Skelly | +1 extra revive with 50 / 75 / 100 HP once/run (triggers last) | `TraitData.lua:17364` |
| Olympian Keepsakes (8 gods) (`Force*BoonTrait`) | Zeus, Poseidon, Athena, Aphrodite, Ares, Artemis, Dionysus, Demeter | Force next god boon (1 use/run); +10% / +15% / +20% Rare+ (+10% Epic, +10% Duo/Leg in `RarityBonus`) | `TraitData.lua:19260-19539` |
| Lambent Plume (`FastClearDodgeBonusTrait`) | Hermes | +1% / +1.1% / +1.2% Dodge and Move Speed per fast clear (`FastClearThreshold = 30`s) | `TraitData.lua:18520` |
| Cosmic Egg (`ChaosBoonTrait`) | Chaos | Free Chaos Gate entry (0 HP); +20% / +30% / +40% Rare (`+15%` Epic, `+10%` Duo/Leg) | `TraitData.lua:19540` |
| Shattered Shackle (`VanillaTrait`) | Sisyphus | +50% / +75% / +100% Attack, Special, Cast dmg if slot has no boon | `TraitData.lua:18882` |
| Evergreen Acorn (`ShieldBossTrait`) | Eurydice | Negate first 3 / 4 / 5 hits in each biome boss encounter | `TraitData.lua:18839` |
| Broken Spearpoint (`ShieldAfterHitTrait`) | Patroclus | 1.0 / 1.25 / 1.5s invulnerability after taking hit (7s cooldown) | `TraitData.lua:18092` |
| Pom Blossom (`ChamberStackTrait`) | Persephone | +1 Lv to random boon every 6 / 5 / 4 encounters (post-ending) | `TraitData.lua:18323` |
| Sigil of the Dead (`HadesShoutKeepsake`) | Hades | Hades' Aid Call; gauge starts 10% / 20% / 30%, +50%/+75%/+100% stealth dmg (post-ending) | `TraitData.lua:18144` |

Companions (`Slot = "Assist"`, `Scripts/GiftData.lua:74-100`, `Scripts/TraitData.lua:17405-18045`) unlock by gifting 1 Ambrosia after 6 Nectars and a favour quest; they start with 1 use/run and upgrade to 5 uses for `1 + 2 + 3 + 4 = 10` Ambrosia (`AssistUpgradeData`). Companions cannot be swapped mid-run. Against Hades, only Skelly (`SkellyAssistTrait`: 250 HP decoy) and Sisyphus (`SisyphusAssistTrait`: 1,000 dmg + 4x10 HP heal, 10 Darkness, 30 Obols) work initially; Meg (`2,500` dmg), Thanatos (`3,500` dmg), Dusa (30s summon), and Achilles (`2 x 1,500` dmg) require Hades' permission (`BlockHadesAssistTraits`).

### 2.3 House Contractor, Resources and Fated List

Gameplay-relevant House Contractor work orders (`Scripts/ConditionalItemData.lua:134-725`):

| Work order (script id) | Cost | Prerequisites | Gameplay effect |
|---|---|---|---|
| `TartarusReprieve` | Free (0) | Initial | Unlocks Tartarus fountain room (`A_Reprieve01`) |
| `PostBossGiftRack` | 10 Gems | `TartarusReprieve`, seen `A_PostBoss01` | Keepsake cabinet in `*_PostBoss01` stairways |
| `ChallengeSwitches1/2/3` | 10 / 150 / 500 Gems | Tier 1 free; Tier 2 needs all 3 Reprieves + GiftRack; Tier 3 needs Desk | Unlocks/scales Infernal Troves (`ObstacleData.lua:2163-2327`) |
| `QuestLog` | 20 Gems | `TartarusReprieve` | Unlocks Fated List of Minor Prophecies |
| `HealthFountainHeal1/2` | 20 / 40 Gems | `TartarusReprieve`, `QuestLog` | +10% / +20% total healing on all fountains |
| `AsphodelReprieve` / `ElysiumReprieve` | 20 / 40 Gems | `TartarusReprieve`, `PostBossGiftRack`, seen `B_Intro`/`C_Intro` | Adds fountain chambers in Asphodel and Elysium |
| `BreakableValue1/2/3` | 30 / 60 / 120 Gems | `TartarusReprieve` | 5% chance for Golden Urns (5 / 10 / 15 Obols, `EnemyData.lua:26818-26860`) |
| `CodexBoonList` | 50 Gems | `QuestLog` | Shows boon prerequisites inside Codex |
| `FishingUnlockItem` | 1 Diamond | `TartarusReprieve`, `QuestLog` | Enables fishing points (Rod of Fishing) |
| `GhostAdminDesk` | 2 Diamonds | `ElysiumReprieve`, `PostBossGiftRack`, `QuestLog`, `ChallengeSwitches1`, `BreakableValue1`, `OrpheusUnlockItem` | Unlocks `RunProgress` and `AddGems` upgrades |
| `UnusedWeaponBonusAddGems` | 2 Diamonds | `GhostAdminDesk` | Dark Thirst weapons also give +20% Gemstones (`TraitData.lua:5533`) |
| `*RunProgress` (4 upgrades) | 3 Diamonds each | `GhostAdminDesk` | Adds run bonuses: Darkness (+5 max HP), Keys (+1 reroll die), Gems (+20 Obols), Nectar (+1 boon Lv) |
| `BossAddGems` | 4 Diamonds | `GhostAdminDesk` | Bosses drop extra Gemstones |
| `ShrinePointGates` | 5 Diamonds | `GhostAdminDesk` | Infernal Gates (5/10/15 Heat) |

Weapon unlocks (`Scripts/WeaponData.lua`): Stygian Blade (free), Heart-Seeking Bow (1 Key), Shield of Chaos (3 Keys), Eternal Spear (4 Keys), Twin Fists (8 Keys), Adamant Rail (8 Keys); 24 Keys total. Dark Thirst (`UnusedWeaponBonusTrait`, `TraitData.lua:5518`) grants `+20%` Darkness on one unequipped weapon each run.

Currencies and first-clear bounties (`RoomData*.lua`, `RoomManager.lua:4875`):
- **Bounties** (`SuperMetaProgress`): First clear of each biome boss per weapon and Heat level drops **1 Titan Blood** (Tartarus Furies), **1 Diamond** (Asphodel Hydra), **1 Ambrosia** (Elysium Heroes), **1 Titan Blood** (Styx Hades, `D_Boss01`). Repeat clears at the same Heat drop **50 / 100 / 150 / 250 Darkness** (`RoomDataTartarus.lua:304`, `RoomDataAsphodel.lua:434`, `RoomDataElysium.lua:392`, `RoomDataStyx.lua:760`).
- **Base room drops** (`ConsumableData.lua`): Darkness `10` (+25 if elite skull, `LootData.lua:20635`), Gemstones `5` (+10/+15 if elite skull), Chthonic Key `1` (+2 if elite skull), Nectar `1`, Obols `100`, Centaur Heart `+25` max HP.
- **Fishing** (`FishingData.lua:352-910`): Tartarus (5/20/30 Gems), Asphodel (1/3/5 Keys), Elysium (1/2/3 Nectar), Styx (20/40/150 Gems), Chaos (100/250/500 Darkness), Surface (1 Diamond / 1 Ambrosia / 1 Titan Blood).

High-impact early Fated List payouts (`Scripts/QuestData.lua`): `MeetOlympians` (meet 8 Olympians -> **3 Nectar**, L947), `MeetChthonicGods` (-> **10 Keys**, L987), `WeaponUnlocks` (-> **60 Gems**, L1040), `WellShopItems` (-> **150 Gems**, L1477), `CodexSmall` (-> **40 Gems**, L1560), `AthenaUpgrades`..`DemeterUpgrades` (**150 Gems** per god, L298-656), `SwordHammerUpgrades`..`GunHammerUpgrades` (**200 Gems** per weapon, L40-255), `FirstClear` (**1,000 Darkness**, L11), `MirrorUpgrades` (**8 Titan Blood**, L1637), `KeepsakesQuest` (**2 Ambrosia**, L1167).

### 2.4 Wretched Broker (`Scripts/StoreData.lua:167-296`, `Scripts/MarketScreen.lua`)

Always offers 5 repeatable conversions (`Priority = true`, `MaxOptions = 6`, `MaxNonPriorityOffers = 1` random limited-time offer refreshed each run):
- **Repeatable**: 10 Gems -> 1 Key; 5 Keys -> 1 Nectar; 10 Nectar -> 1 Diamond (requires Hydra kill); 2 Diamonds -> 1 Ambrosia (requires Theseus kill); 1 Ambrosia -> 1 Titan Blood (requires Theseus kill).
- **Notable limited offers**: 10 Gems -> 1 Nectar (80% discount); 25 Darkness -> 3 Keys; 15 Keys -> 1 Titan Blood (after Fury kill); 100 Gems -> 1 Diamond (after Hydra); 10 Nectar -> 1 Ambrosia (after Theseus); 1 Nectar -> 50 Darkness.

### 2.5 Charon's Shops, Wells of Charon and Pool of Purging (`Scripts/StoreData.lua`, `Scripts/ConsumableData.lua`, `Scripts/TraitData.lua`)

- **Biome Shops (`WorldShop`, `StoreData.lua:81-122`)**: 3 items, one from each group. Group 1: `BlindBoxLoot` (random unchosen god boon, `125` Obols) or `RandomLoot` (named god boon, `150` Obols). Group 2: `RoomRewardHealDrop` (Food, **40% HP** for `50` Obols; **wiki-vs-script discrepancy**: `Charon.wiki:194` states `+30%`, whereas `ConsumableData.lua:612` sets `HealFraction = 0.4`), `StoreRewardMetaPointDrop` (`25` Darkness for `25` Obols), `StoreRewardGemDrop` (`20` Gems for `75` Obols, Elysium/Styx `MinDepth = 10`), `StoreRewardLockKeyDrop` (`1` Key for `50` Obols, `MaxDepth = 25`), or `GiftDrop` (`1` Nectar for `200` Obols, Elysium+ only). Group 3: `WeaponUpgradeDrop` (`200`), `HermesUpgradeDrop` (`150`), `StackUpgradeDrop` (`100`), `RoomRewardMaxHealthDrop` (`125`), `StoreRewardRandomStack` (Pom Slice, `50`, Asphodel+), or `StoreRewardConsolationDrop` (Onion, `10`).
- **Styx Shop (`D_WorldShop`, `StoreData.lua:123-164`)**: 6 slots: 2 from `{Centaur Heart 125, Pom 100, Boon 150}`; 1 from `{Diamond 1000, Titan Blood 1200}`; 2 from `{Super Pom +2 Lv 300, Boosted Boon 450}`; 1 from `{Boosted Hermes 500, Anvil of Fates}`. **Wiki-vs-script discrepancy**: `StoreData.lua:159` writes `Cost = 650` on `ChaosWeaponUpgrade`, but `SpawnStoreItemInWorld` (`Scripts/StoreScripts.lua:439-442`) ignores `itemData.Cost` on consumables and reads `ConsumableData.lua:1063`, so Anvil of Fates actually costs **275 Obols** (matching `Charon.wiki:250`).
- **Well of Charon (`RoomShop`, `StoreData.lua:3-80`)**: 3 items (1 Healing/Defence offer + 2 from Traits/Consumables); requires `>=1` completed run (`RoomDataTartarus.lua:43`), spawns from Tartarus depth 4 (`>=3` rooms apart; `>=2` in Asphodel/Elysium; `>=6` in Styx; guaranteed in every `*_PostBoss01`). **Wiki-vs-script disagreements** in `ConsumableData.lua` + `Interactables.lua:1221-1229`:
  - Life Essence (`HealDropRange`): script `HealFraction = 0.21-0.39` at `HealCostPerPercent = 1` = **21-39 Obols** (`Well_of_Charon.wiki:101-102` claims 22-38% at 65-80% Obols).
  - Tinge of Erebus (`MetaDropRange`): script `20-30` Darkness at `0.75` Obol/Darkness = **15-23 Obols** (`Well_of_Charon.wiki:155` claims 12-26).
  - Gaea's Treasure (`GemDropRange`): script `10-15` Gems at `2.5` Obol/Gem = **25-38 Obols** (`Well_of_Charon.wiki:77-78` claims 11-14 at 350%).
  - Other key Well items (`ConsumableData.lua`, `TraitData.lua:19583-20096`): Kiss of Styx (`LastStandDrop`, `200` Obols, +1 Death Defiance), Centaur Soul (`100` Obols, +25 empty max HP), HydraLite (`45` Obols, 10% heal/room for 3 rooms), Eye of Lamia (`25` Obols, 15% heal drop on kill for 3 encounters), Cyclops Jerky (`40` Obols, +30% Attack 6 enc), Chimaera Jerky (`35` Obols, +40% Special 6 enc), Nail of Talos (`65` Obols, +50% Armour dmg 6 enc), Nemesis Crest (`60` Obols, +50% backstab 6 enc), Eris Bangle (`30` Obols, +50% undamaged-foe dmg 6 enc), Ignited Ichor (`10` Obols, +20% speed 8 enc), Yarn of Ariadne (`70` Obols, next boon Rare+ with +25% Epic/+10% Duo), Flame Wheels Release (`75` Obols, blocks Flame Wheels in Elysium for 10 enc).
- **Pool of Purging (`SellTraitData.lua`)**: Sells 1 of 3 random boons for `BaseValue(20) + Rarity(30-50 / 70-90 / 140-160 / 300-350 / 400-450) + 25*(Lv-1)`, rounded to 5. Guaranteed in PostBoss stairways; never spawns in Tartarus (`RoomDataTartarus.lua:46`).

### 2.6 Rest rooms, PostBoss stairways and Chamber Rewards (`Scripts/LootData.lua`, `Scripts/RoomManager.lua`, `Scripts/ObstacleData.lua`)

- **Fountain / Reprieve rooms (`A_Reprieve01`, `B_Reprieve01`, `C_Reprieve01`, `D_Reprieve01`)**: Combat-free room holding a fountain (`20%` base HP in Tartarus/Asphodel/Styx; **`40%` in Elysium**, `ObstacleData.lua:732`; plus +10%/tier from Contractor) and the room reward.
- **PostBoss stairways (`*_PostBoss01`)**: Always contain a Health Fountain, guaranteed Well of Charon, Pool of Purging, and (if `PostBossGiftRack` bought) Keepsake Cabinet.
- **Story rooms** (`RoomData*.lua`, `Interactables.lua:613-661`, `NPCData.lua:37346-37350`):
  - **Sisyphus (`A_Story01`, Tartarus depth >=4)**: Choice of `+40%` HP (`RoomRewardHealDrop`), `50-60` Darkness (before multipliers; **wiki says 50-55**, `Sisyphus.wiki:18`), or `101-115` Obols (**wiki says 100**).
  - **Eurydice (`B_Story01`, Asphodel)**: Choice of +1 Rarity to 2 current boons, +1 Lv to 4 random boons, or upgraded rarity on next 3 boons.
  - **Patroclus (`C_Story01`, Elysium)**: Choice of refilling **all** Death Defiance charges (`Kiss of Styx Premium`), +60% Attack for 10 encounters, or +30% heal/room for 5 rooms (`HydraLite Gold`).
- **Chamber reward generation**: `RewardStoreData` lives at `Scripts/LootData.lua:20567-20973`. `ChooseNextRewardStore` (`Scripts/RoomManager.lua:4829-4850`) picks `MetaProgress` vs `RunProgress` via `metaProgressChance = target + 10.0 * (target - currentMetaRatio)` (`RunManager.lua:286`, overriding `HeroData.lua:71` default `2.0`), where `target` is `0.45` (Tartarus), `0.40` (Asphodel), `0.33` (Elysium/Styx; Styx wings force `RunProgress`, `RoomDataStyx.lua:64`), minus `0.02 * DarkForesightRank`.
- **Door reward icons** (`CreateDoorRewardPreview`, `Scripts/RoomPresentation.lua:1570-1691`): `ExitPreview` (biome exit), `ChaosPreview` (if `HiddenRoomReward` Chaos curse active), `StoryPreview` (`ChosenRewardType == nil` or `"Story"`), god `DoorIcon` (if `"Boon"`), dual `DoorIcon` (if `"Devotion"`), else `<ChosenRewardType>Preview`; `RoomElitePreview` skull is added for elite meta rooms, mini-bosses, and Devotion. Note: `ChosenRewardType` in `MetaProgress` uses the exact Contractor-upgraded name (`RoomRewardMetaPointDropRunProgress`, `GemDropRunProgress`, `LockKeyDropRunProgress`, `GiftDropRunProgress`, `LootData.lua:20730-20852`) once unlocked.

## 3. For the agent

### 3a. Perception (`mod/AgentBridge.lua` and `docs/game_state_reference.md`)

Only information actually drawn on screen may enter `obs` (`AGENTS.md` hard rule 5).

| Mechanic / UI element | Drawn on screen | Currently in `AgentBridge.lua` / ref? | Script field / function for drawn state only |
|---|---|---|---|
| Mirror rows, ranks, costs, close button | `LevelUpScreen` (`ActiveScreens.MetaUpgrade`) | Yes (`Sections.mirror`, `AgentBridge.lua:358-441`) | `comps["Backing"..i]`, `RightArrowButton..i`, `LockIcon..i` |
| Mirror key-panel unlock button | `ButtonMetaUpgradeUnlockPanel` + `"X Keys"` text | **No** (not exported!) | `comps.UnlockNextPanelButton` (`MetaUpgrades.lua:329`): `.Cost`, `.Id` loc; only when `not HasResource` check shows red/white cost, readable as `cost` + `canUnlock = HasResource("LockKeys", cost)` (both visible via key HUD + button) |
| Mirror Swap toggle (Red/Green) & Chthonic Keys | `Backing..i..Swap` button + Keys HUD counter | Partial (`row.selected` set, no swap button `(x,y)` or `house.keys`) | `comps["Backing"..i.."Swap"]` (`MetaUpgrades.lua:878`) coords `(x,y)`; `GameState.Resources.LockKeys` only while `ResourceShowing.LockKeys` or inside `MetaUpgrade` |
| House NPCs, gift prompt, Keepsake Rack | World prompts + `AwardMenu` icons/selected frame | Yes (`Sections.houseGifts`, `AgentBridge.lua:487-571`) | `house.characters[]`, `house.keepsakeRack`, `obs.awardMenu` |
| House Contractor, Wretched Broker, Fated List | `GhostAdmin`, `Market`, `QuestLog` screens + world prompts | Screen flags in `obs.screens`; **item lists not exported** | `ActiveScreens.GhostAdmin` / `Market` / `QuestLog` components (`GhostAdminScreen.lua`, `MarketScreen.lua:127-220`) |
| Door rewards & god icons | `door.DoorIconId` after `door.ReadyToUse` | Yes (`Sections.doors`, `AgentBridge.lua:224-247`) | `door.Room.ChosenRewardType`, `ForceLootName`, `NextRoomSet`; **leak check**: `door.reroll` (`CanBeRerolled`) is set in `RoomManager.lua:4984` whenever `RerollMetaUpgrade` is selected, matching `UIScripts.lua:2039` prompt only if `NumRerolls > 0` (already gated in `AgentBridge.lua:241`; verify live why STATUS.md saw `reroll` true early) |
| Door elite skull badge | `RoomElitePreview` / `RoomElitePreview2` icon on door | **No** (`elite` flag missing on `obs.doors`) | Read `room.RewardOverrides.RewardPreviewIcon` or `room.Encounter.RewardPreviewIcon` or `room.RewardPreviewIcon` ONLY after `door.ReadyToUse` and `not HasHeroTraitValue("HiddenRoomReward")` (`RoomPresentation.lua:1648-1686`) |
| Well of Charon & Pool of Purging | `WellShop` / `SellTraitShop` world prompts; `"Store"` / `"SellTraitMenu"` overlays | `WellShop` missing from `obs.pickups`; `"Store"` / `"SellTraitMenu"` buttons **not exported** | `CurrentRun.CurrentRoom.WellShop` (`ReadyToUse`, loc); when `ActiveScreens.Store`, export `PurchaseButton1..3` (`Data.Name`, `Type`, `Cost`, `HealthCost`, affordable, `(x,y)`, `CloseButton`) (`StoreScripts.lua:587-722`) |
| Charon Shop world wares | `SpawnedStoreItems` with price tags on `LootPoint` | Partial: items appear in `obs.pickups` (`LootObjects`/`ConsumableItems`) **without `cost` or `name` on consumables** | Read `item.Cost` (and `item.Name` for consumables, which is printed in `CreateTextBox` / use text, `Interactables.lua:959,979`) for `CurrentRun.CurrentRoom.Store.SpawnedStoreItems` |
| Health Fountains, Chaos Gates, Troves, Story NPCs | Obstacles in `MapState.ActiveObstacles` + use text | **Not exported** (only `house` exports NPCs/exits) | Add `obs.interactables`: `HealthFountain*` (unused if `UseableOn`, or check `HealingSpentAnimation`), `SecretDoor` (`ReadyToUse`), `ChallengeSwitch*` (`ReadyToUse`, `RewardType`, `StartingValue`), `NPC_Sisyphus_01` / `NPC_Eurydice_01` / `NPC_Patroclus_01` (`StoreScripts` / `NPCData`) |
| Resources (`MetaPoints`, `Gems`, `LockKeys`, `GiftPoints`) | Drawn when `ResourceShowing[k]` is true (`UIScripts.lua:585`) | Only `MetaPoints` and `GiftPoints` in House (`AgentBridge.lua:380,534`) | Export `Gems`, `LockKeys`, `SuperGems`, `SuperLockKeys`, `SuperGiftPoints` when `obs.hud and ScreenAnchors.ResourceShowing[k]` |
| Styx Cerberus Sack & Satyr Wing completion | `CerberusKey` consumable + `D_Hub` doors closed | `CerberusKey` in `ConsumableItems` without `name` | Export `name = c.Name` on `obs.pickups` consumables so `"CerberusKey"` and `"HealDropMinor"` are distinguishable |

### 3b. Decisions

#### 1) Progression plan from current save to beating Hades at Heat 0

Current save state: `GetCompletedRuns() >= 20` (`Scripts/RunManager.lua:1836`, so every `RequiredMinCompletedRuns` gate up to ~20 is already passed, including Daedalus Hammers, Hermes, Devotion, Wells, Chaos Gates, Gemstones, and Nectar doors), `GetNumRunsCleared() == 0` (`Scripts/RunManager.lua:1864`), Death Defiance 1, Chthonic Vitality 3, Shadow Presence 5, Old Spiked Collar equipped (`docs/plan.md` session 015).

1. **Immediate House actions (Keys & Darkness)**:
   - Unlock Mirror Panel 1 (**5 Chthonic Keys**) to expose **Boiling Blood** (`+50%` Attack/Special vs cast-lodged foes for 250 Darkness) and **Infernal Soul** (`+1` Cast ammo for 20 Darkness, making Cast lodging reliable).
   - Buy **Greater Reflex** (**50 Darkness**) immediately (+1 chained dash doubles escape mobility and i-frames; it is already unlocked on Panel 1!).
   - Buy **Death Defiance rank 2** (**500 Darkness**) before rank 3 (`1,000`), and **Unlock Panel 2 (10 Keys)** for **Thick Skin** (`625` Darkness -> `+50` max HP, huge survivability gain per Darkness compared with Death Defiance rank 3 at `1,000` Darkness) and **Deep Pockets** (`+100` Obols for `525` Darkness).
   - Once **NyxGrantsRespec** triggers (`>=300` Darkness collected + 1 Nyx talk), switch **Row 1** from Shadow Presence to **Fiery Presence** (`+75%` vs full-HP foes) unless the combat policy learns active backstabbing (inferred: heuristic/BC attacks head-on, so Fiery Presence is strictly higher DPS on opening hits). Keep **Death Defiance** over Stubborn Defiance once 2-3 ranks are owned, because the Hades boss fight needs multiple revives in a single chamber.
2. **Gifting & Keepsake plan**:
   - **Priority 1 (done)**: Cerberus -> Old Spiked Collar (`+25/38/50` max HP; keep in Tartarus/Asphodel until ranked up and Thick Skin is high).
   - **Priority 2**: Gift **1 Nectar to Skelly** in the courtyard -> **Lucky Tooth** (`+50/75/100` extra revive). Once `PostBossGiftRack` (10 Gems) is bought, swap to **Old Spiked Collar** (or **Bone Hourglass** / God keepsake) early and **Lucky Tooth** for Elysium/Styx (or **Evergreen Acorn** from Eurydice once unlocked: negates 3-5 boss hits = often 60-150+ HP saved vs Hades).
   - **Priority 3**: Gift **1 Nectar** to **Athena** (Owl Pendant -> forces Divine Dash/Deflect safety), **Artemis** or **Aphrodite** (core Stygian Blade Attack/Special boons), **Achilles** (Myrmidon Bracer: `-30%` front damage), **Charon** (Bone Hourglass), **Hypnos** (Coin Purse: free `+100-150` Obols in Tartarus before swapping in `A_PostBoss01`), and **Eurydice** / **Patroclus** when met in Asphodel/Elysium.
   - **Never** spend Nectar past heart 1 on any NPC until all Stage-A keepsakes above are unlocked.
3. **House Contractor & Weapons**:
   - Unlock **Bow (1 Key)**, **Shield (3 Keys)**, **Spear (4 Keys)** after Mirror Panels 1-2 (15 Keys total) are unlocked, because Shield (`ShieldWeapon`) and Bow allow safer kiting if Blade plateaus, and unlocking weapons completes `WeaponUnlocks` (`+60` Gems) and unlocks Dark Thirst (`+20%` Darkness).
   - Buy Contractor **PostBossGiftRack (10 Gems)** -> **AsphodelReprieve (20 Gems)** -> **HealthFountainHeal1 (20 Gems)** -> **QuestLog (20 Gems)** -> **ElysiumReprieve (40 Gems)** -> **HealthFountainHeal2 (40 Gems)** -> **ChallengeSwitches1 (10 Gems)**. Ignore pure cosmetics.

#### 2) Evaluation of `agent/macro/mirror.py` (`_PRIORITY`)

In `agent/macro/mirror.py:9-17`, `_PRIORITY` puts `ExtraChanceMetaUpgrade` (0) before `HealthMetaUpgrade` (1), `DoorHealMetaUpgrade` (2), `StaminaMetaUpgrade` (3), `AmmoMetaUpgrade` (4), `BackstabMetaUpgrade` (5), `StoredAmmoVulnerabilityMetaUpgrade` (6). Three bugs/suboptimalities exist:
1. **No key-panel unlock**: `spend_darkness` never clicks `UnlockNextPanelButton` (`Scripts/MetaUpgrades.lua:329`), so `HealthMetaUpgrade` (Panel 2) and `StoredAmmoVulnerabilityMetaUpgrade` / `AmmoMetaUpgrade` (Panel 1) are permanently unreachable!
2. **Death Defiance rank 3 (`1,000` Darkness) blocks cheap massive upgrades**: `choose_mirror_upgrade` treats all ranks of rank-0 (`ExtraChanceMetaUpgrade`) as higher priority than rank 1 of `StaminaMetaUpgrade` (50 Darkness, +1 dash!) and `HealthMetaUpgrade` (40-85 Darkness/rank for +50 HP total). In fact, on the current save, `Death Defiance 1` is already bought, so `spend_darkness` is hoarding up to **500 Darkness** before buying `Greater Reflex` (50 Darkness) because it never skips an unaffordable higher-priority row? Wait: `choose_mirror_upgrade` (`mirror.py:33-38`) *does* filter `nextCost <= menu["darkness"]`, so if Darkness is 80, it buys `Greater Reflex` (50); **however**, if Darkness happens to be >=500 (e.g. after a clear or Fated List payout), it blows 500 or 1,000 on one DD rank before Thick Skin / Deep Pockets / Boiling Blood.
3. **Missing high-value rows**: `MoneyMetaUpgrade` (Deep Pockets, +100 Obols), `VulnerabilityEffectBonusMetaUpgrade` (Privileged Status, +40% dmg), `GodEnhancementMetaUpgrade` (Family Favorite, +5%/god), and `RunProgressRewardMetaUpgrade` (Dark Foresight) are absent, falling back to `len(_PRIORITY)`.

**Proposed Mirror upgrade order (rank-aware cost-efficiency, inferred)**:
1. Unlock Panels 1 (5 Keys) and 2 (10 Keys) as soon as affordable (before Panel 3/4).
2. Tier 1 (`<=80` Darkness): `DoorHealMetaUpgrade` 1-3 (70), `StaminaMetaUpgrade` 1 (50), `AmmoMetaUpgrade` 1 (20), `ExtraChanceMetaUpgrade` 1 (30), `StoredAmmoVulnerabilityMetaUpgrade` 1 (10), `BackstabMetaUpgrade` / `FirstStrikeMetaUpgrade` 1-5 (100).
3. Tier 2 (core mid-cost survivability + economy): `HealthMetaUpgrade` 1-6 (40-65 each, +30 HP for 315), `ExtraChanceMetaUpgrade` 2 (500), `StoredAmmoVulnerabilityMetaUpgrade` 2-4 (150), `AmmoMetaUpgrade` 2 (80), `MoneyMetaUpgrade` 1-6 (30-55 each, +60 Obols).
4. Tier 3 (closing Heat 0): `HealthMetaUpgrade` 7-10 (70-85), `ExtraChanceMetaUpgrade` 3 (1,000), `GodEnhancementMetaUpgrade` 1-2 (200) or `VulnerabilityEffectBonusMetaUpgrade` 1-2 (550), `MoneyMetaUpgrade` 7-10, `RunProgressRewardMetaUpgrade` 1-5, `RareBoonDropMetaUpgrade`, `RerollPanelMetaUpgrade`.

#### 3) Improved state-dependent `DOOR_PRIORITY` (`agent/macro/rules.py`)

Currently `agent/macro/rules.py:36-40` uses a static dict and omits `GemDrop`, `GiftDrop`, `LockKeyDrop`, `*RunProgress`, `Super*`, `TrialUpgrade`, and `RoomRewardHealDrop`. Every possible `ChosenRewardType` / synthetic bridge string from `RewardStoreData` (`Scripts/LootData.lua:20567-20973`), `RoomManager.lua:1544-1626`, and `AgentBridge.lua:231-238` is covered below.

Let `hp_frac = hp / max_hp`, `obols = hero["money"]`, `depth = room["depth"]`, `biome = room["biome"]`, `traits = hero["traits"]`:

| Door reward string (`d["reward"]`) | Base score | State adjustments (on-screen state only) | Reason |
|---|---|---|---|
| `BiomeExit` | 100 | Always take when offered | Required biome progression |
| `WeaponUpgrade` | 18 | `18` if <2 hammers; `0` if 2 | Hammers give the largest single power spike (max 2/run) |
| `Story` | 16 | `17` if `hp_frac < 0.6` or `last_stands < 2` (Patroclus/Sisyphus) | Zero combat risk, huge heal/revive/boon upgrade |
| `Boon` | 14 | `+2` if slot (`Melee`/`Secondary`/`Rush`) is empty; `+1` if `god` matches current build gods | Core build scaling; fill Attack/Special/Dash early |
| `HermesUpgrade` | 13 | `+1` if no Hermes boon yet (extra dashes/speed) | High combat safety & DPS |
| `RoomRewardMaxHealthDrop` | 12 | `17` if `hp_frac < 0.55` or `max_hp < 125`; `9` if `max_hp >= 225` | +25 max HP heals +25 HP immediately |
| `Shop` | 11 | `15` if `hp_frac < 0.45` and `obols >= 50`; `14` if `obols >= 250`; `5` if `obols < 100` and `hp_frac > 0.7` | Avoid wasting a room on Shop when broke and healthy |
| `StackUpgrade` | 11 | `12` if >=2 upgradable god boons; `4` if 0 | Pom +1 Lv only helps existing core boons |
| `RoomRewardMoneyDrop` | 8 | `10` if `obols < 150`; `6` if `obols >= 350` | Enables Charon Boon (`150`) / Hammer (`200`) / DD (`200`) |
| `RoomRewardHealDrop` | 8 | `16` if `hp_frac < 0.50`; `2` if `hp_frac > 0.85` | Rare fallback (`RunManager.lua:1610`), 40% heal |
| `Devotion` | 7 | `3` if `hp_frac < 0.45` or `last_stands == 0`; `12` if `hp_frac > 0.75` and `depth >= 10` | Two boons, but Trial waves deal heavy damage to weak agents |
| `Hidden` | 6 | Prefer known `RunProgress` doors first unless only `MetaProgress` remains | Chaos `HiddenRoomReward` curse hides the real icon |
| `TrialUpgrade` | 6 | Only if `Secrets` reward type surfaces | Chaos Gate itself sets `HideRewardPreview = true` |
| `GiftDrop`, `GiftDropRunProgress` | 5 | `7` if `GiftDropRunProgress` (+1 Lv) or needed early Nectar (`< 4` Nectar) | Early Nectar unlocks keepsakes; otherwise low run value |
| `LockKeyDrop`, `LockKeyDropRunProgress` | 4 | `7` if Panel 1/2 still locked (`< 15` keys); `3` after | Needed early for Mirror Panels 1-2 and weapons |
| `RoomRewardMetaPointDrop`, `RoomRewardMetaPointDropRunProgress` | 3 | `6` if `RoomRewardMetaPointDropRunProgress` (+5 max HP) or early Darkness farm | Mirror Darkness is strong early, zero combat value after DD/Thick Skin |
| `GemDrop`, `GemDropRunProgress` | 2 | `5` if `GemDropRunProgress` (+20 Obols) or Contractor <50 Gems | Lowest priority once PostBossGiftRack/Reprieves are bought |
| `SuperLockKeyDrop`, `SuperGemDrop`, `SuperGiftDrop` | 20 | Boss bounty drops (never on normal doors) | Always collect |

(Note: if `elite` skull is exported on a door, add `+2` to `MetaProgress` doors for double resources, and `-3` to combat rooms when `hp_frac < 0.40` (inferred).)

#### 4) Shop, Well of Charon and Rest Room Rules

- **Charon Shop (`WorldShop` / `D_WorldShop`)**: Buy in priority order when affordable and needed: (1) `RoomRewardHealDrop` (50 Obols, 40% HP) if `hp_frac < 0.65`; (2) `WeaponUpgradeDrop` (200 Obols); (3) `RandomLoot` (150) / `BlindBoxLoot` (125) / `HermesUpgradeDrop` (150) if core slots empty; (4) `RoomRewardMaxHealthDrop` (125); (5) `StackUpgradeDrop` (100); (6) in Styx `D_WorldShop`, buy `BoostedRandomLoot` (450) or `HermesUpgradeDrop` (500) before `SuperLockKeyDrop`/`SuperGemDrop` unless a Heat-0 clear is already hopeless (`last_stands == 0 and hp_frac < 0.25`) - never buy `ChaosWeaponUpgrade` (Anvil) unless current hammers are poor, as losing a strong hammer hurts consistency.
- **Well of Charon (`Store` screen)**:
  - **Healing (`hp_frac < 0.70`)**: Buy `HealDropRange` (21-39 Obols for 21-39% HP), `TemporaryDoorHealTrait` (45 Obols, 30% over 3 rooms), or `TemporaryWeaponLifeOnKillTrait` (25 Obols).
  - **Missing Death Defiance (`last_stands < max_last_stands` and `obols >= 200`)**: Buy `LastStandDrop` (Kiss of Styx, 200 Obols) immediately.
  - **Boss prep (especially before Meg/Hydra/Theseus/Hades)**: Buy `Ignited Ichor` (10 Obols, +20% speed), `Cyclops Jerky` (40 Obols, +30% Attack), `Chimaera Jerky` (35 Obols, +40% Special), `Nail of Talos` (65 Obols, before Elysium/Asphodel), `Flame Wheels Release` (75 Obols, in Elysium depths 1-7), `Yarn of Ariadne` (70 Obols, if next door is a Boon), or `Centaur Soul` (100 Obols, if `hp_frac > 0.75`). Skip `DamageSelfDrop` (Price of Midas) and resource drops (`MetaDropRange`/`GemDropRange`) when trying to clear Heat 0.
- **Story NPCs**:
  - **Sisyphus**: Pick Healing (`+40%` HP) if `hp_frac < 0.70`, Obols (`101-115`) if pushing for a clear and `hp_frac >= 0.70`, Darkness (`50-60`) only during Mirror-farming runs.
  - **Eurydice**: Pick `Pom Porridge` (`+1 Lv` to 4 boons) if `>=3` core boons exist; `Ambrosia Delight` (`+1` rarity to 2 boons) if `>=2` Common/Rare core boons; else `Refreshing Nectar` early.
  - **Patroclus**: Pick `Kiss of Styx Premium` whenever `>=1` Death Defiance is spent; else `HydraLite Gold` (`+30%` HP x5 chambers) if `hp_frac < 0.75`; else `Cyclops Jerky Select` (`+60%` Attack x10 encounters).
- **Pool of Purging**: Skip at Heat 0 unless holding an active anti-synergy/useless boon and needing Obols (`>=70` for Rare+) to buy a Shop item before a boss.
- **Wretched Broker**: Convert excess Gemstones -> Chthonic Keys (10:1) until Panels 1-2 and desired weapons are unlocked; take Limited Time Offers `10 Gems -> 1 Nectar` and `25 Darkness -> 3 Keys` early. Never trade Darkness away for Gems (`300:50`).

### 3c. Learning

- **Metrics & reward shaping (hidden values allowed here)**:
  - Track **meta-adjusted episode metrics**: separate evaluations by Mirror state / Keepsake (`Mirror rank vector + keepsake`), because `collab/STATUS.md:40` already showed +24% clear rate from Mirror + Collar alone.
  - Log **resource & HP economy per biome**: Obols earned vs spent, Healing gained (fountains + Wells + Chthonic Vitality), Death Defiances lost per biome, and room-reward mix (`RunProgress` vs `MetaProgress`).
  - **Shaping ideas**: small bonus when picking up dropped heals/Obols/Darkness on room clear (prevents macro pickup misses); penalty for losing a Death Defiance (`-1.0`, larger than raw HP loss) so PPO learns to preserve revives for Hades.
- **Policy observation needs (visible only)**:
  - Add `hp_frac` and `last_stands` / `max_last_stands` cleanly to combat/macro state so both Door/Well macros and combat PPO condition aggression on remaining revives (more cautious when `last_stands == 0`).
  - Export `door.elite` (from visible skull badge) and `obs.interactables` (`HealthFountain*`, `WellShop`, `SecretDoor`, `ChallengeSwitch`) so the macro walker stops ignoring fountains/wells/NPCs and avoids accidental `Infernal Trove` activation when low HP.

## 4. Top 10 recommendations (ranked for beating Hades at Heat 0)

| Rank | Recommendation | Expected effect | Effort |
|---|---|---|---|
| 1 | Automate `UnlockNextPanelButton` in `agent/macro/mirror.py` (`Scripts/MetaUpgrades.lua:329`) and fix `_PRIORITY` to buy `Greater Reflex` (50), Panel 1 (5 Keys -> `Boiling Blood` + `Infernal Soul`), Panel 2 (10 Keys -> `Thick Skin` +50 HP, `Deep Pockets`), and `Fiery Presence` swap | Huge: +50 max HP, +1 dash, +50-75% dmg | S |
| 2 | Update `agent/macro/rules.py` `DOOR_PRIORITY` to cover all `RewardStoreData` strings (`GemDrop`, `GiftDrop`, `LockKeyDrop`, `*RunProgress`, `RoomRewardHealDrop`, `Super*`) and make Shop/Heart/Devotion/Story state-dependent on `hp_frac`, `obols`, `last_stands` | High: better builds, fewer Shop/Trial deaths | S |
| 3 | Export `ActiveScreens.Store` (Well of Charon) + `WorldShop` item costs/names + `WellShop` obstacle in `mod/AgentBridge.lua`, and add a Well/Shop macro (`HealDropRange`, `LastStandDrop`, `Cyclops Jerky`, `WeaponUpgradeDrop`, `RandomLoot`) | High: converts Obols into 40% heals, DD refills, and +30% dmg | M |
| 4 | Expand `agent/macro/house.py` gifting & keepsake plan: unlock **Skelly's Lucky Tooth** (1 Nectar -> +1 revive) and Olympian keepsakes (Athena, Artemis, Aphrodite); buy Contractor **PostBossGiftRack** (10 Gems) and swap keepsakes in `*_PostBoss01` | High: +1 revive + forced core defensive/offensive boons | M |
| 5 | Export `obs.interactables` (`HealthFountain*`, `Story` NPCs, `ChallengeSwitch`) in `mod/AgentBridge.lua` and automate Fountain drinking + Sisyphus/Eurydice/Patroclus dialogue choices | High: unlocks 20-40% HP fountains and Patroclus full DD refills | M |
| 6 | Export `door.elite` skull icon (visible on `door.DoorIconId` after `ReadyToUse`) in `mod/AgentBridge.lua` so `choose_door` avoids elite/Devotion rooms at low HP | Medium: prevents lethal mini-boss/Trial spikes when low HP | S |
| 7 | Buy key House Contractor upgrades (`AsphodelReprieve` 20, `ElysiumReprieve` 40, `HealthFountainHeal1/2` 20/40, `QuestLog` 20 Gems) via a simple `GhostAdmin` macro | Medium: adds guaranteed mid-biome heals and Fated List payouts | M |
| 8 | Export `name` on `ConsumableItems` in `obs.pickups` (`AgentBridge.lua:263-272`) so Styx wings recognise `CerberusKey` (Satyr Sack) and `HealDropMinor` | Medium: needed to exit Temple of Styx reliably | S |
| 9 | Check and fix `door.reroll` leak (`collab/STATUS.md:20`, `AgentBridge.lua:241`) and gate `CanBeRerolled` properly on `NumRerolls > 0` and `RerollMetaUpgrade` | Low-Medium: preserves strict visible-info compliance before PPO | S |
| 10 | Automate Wretched Broker priority/limited trades (`10 Gems -> 1 Nectar`, `25 Darkness -> 3 Keys`, `10 Gems -> 1 Key`) and `QuestLog` reward collection | Low-Medium: accelerates Panel 1-2 keys and keepsake Nectar | M |

## 5. Open questions / things to verify live

1. Why `door.reroll` (`CanBeRerolled`) reported `true` on a fresh save (`collab/STATUS.md:20`) when `RoomManager.lua:4984` checks `IsMetaUpgradeSelected("RerollMetaUpgrade")` and `AgentBridge.lua:241` checks `(run.NumRerolls or 0) > 0`.
2. Exact UI component names and `(x, y)` coordinates in `Store` (`WellShop`), `Market` (`Wretched Broker`), `GhostAdmin` (`House Contractor`), and `QuestLog` (`Fated List`) screens when opened live, plus `D_WorldShop` Anvil of Fates live price (`275` vs `650`).
3. Whether `Sisyphus` / `Eurydice` / `Patroclus` choices appear as `line.Choices` under `ActiveScreens.Dialog` (`Narrative.lua:612-670`) with the exact same `ChoiceText` fields already documented in `docs/game_state_reference.md:541`.
4. Whether `HealthFountain` obstacles in `A_Reprieve01` / `A_PostBoss01` clear `IsUseable({ Id = id })` once drunk (so the macro knows when a fountain is already spent).
5. Live measurement of `GetNumMetaUpgrades` / `GameState.Resources` (`Gems`, `LockKeys`) HUD visibility (`ScreenAnchors.ResourceShowing`) in `DeathArea` vs `DeathAreaBedroom` vs `RoomPreRun`.

## 6. Disagreements with the other passes

Compared against the first pass (`docs/knowledge/meta_progression.md`) and second pass (`docs/knowledge/codex/meta_progression.md`) after completing Sections 1 to 5:

| Topic | Other pass claim | Settling script evidence & resolution |
|---|---|---|
| Companion upgrade currency & total cost | First pass (2.4) claims 5 Titan Blood ranks costing `1+2+3+4+5 = 15` Titan Blood. | Starts at rank 1, capped at `< 5` (4 paid upgrades: `Costs = { 1, 2, 3, 4 }`), and spends `SuperGiftPoints` (**10 Ambrosia** total): `Scripts/AwardMenuScripts.lua:777-801`, `Scripts/GiftData.lua:74-100`. |
| Styx Anvil (`ChaosWeaponUpgrade`) price | First pass (2.6) states Styx overrides the price to `650`. | `Scripts/StoreData.lua:159` sets `Cost = 650`, but `SpawnStoreItemInWorld` (`Scripts/StoreScripts.lua:439-442`) rebuilds consumables via `GetRampedConsumableData(ConsumableData[itemData.Name])` without passing `itemData.Cost`, leaving the effective base price at **275 Obols** (`Scripts/ConsumableData.lua:1063`) (inferred; verify live). |
| Regional Keepsake Rack location (`Evergreen Acorn` swap) | First pass (2.3, 3.2) places the swap in the "pre-boss corridor". | `GiftRack` is placed in **`*_PostBoss01`** stairways after each boss (`Scripts/RoomDataTartarus.lua:644-653`, `Scripts/RoomDataAsphodel.lua:556`, `Scripts/RoomDataElysium.lua:774-782`), not the pre-boss room. Thus Acorn for Hades must be equipped in `C_PostBoss01` before entering Styx. |
| Hammer / Hermes `RequiredMinCompletedRuns = 3` gate | First pass (2.6) translates this as "at least 3 clears". | `RequiredMinCompletedRuns` reads `GetCompletedRuns()` (`TableLength(GameState.RunHistory)`, `Scripts/RunManager.lua:1836`, all finished attempts including deaths), whereas clears use `GetNumRunsCleared()` (`Scripts/RunManager.lua:1864`). Thus `Scripts/LootData.lua:20929,20949` already pass on the current 20+ attempt save despite 0 clears. |
| `High Confidence` HP threshold | First pass (2.1) states "at least 80% HP". | Strictly greater than `0.8`: `attacker.Health / attacker.MaxHealth > 0.8` (`Scripts/Combat.lua:518`, `Scripts/MetaUpgradeData.lua:44`). |
| Door reward store completeness & `Hidden` vs Chaos Gate | First pass (3.2) omits `*RunProgress`, `Super*`, `TrialUpgrade`, and `RoomRewardHealDrop`, and pairs `Hidden` with Chaos Gates under one rule. | `Scripts/LootData.lua:20581-20852` defines the 4 `*RunProgress` and 3 `Super*` strings; `Scripts/RunManager.lua:1610` adds `RoomRewardHealDrop` fallback; `Hidden` is an ordinary door masked by `HiddenRoomReward` (`Scripts/RoomPresentation.lua:1604`), separate from `SecretDoor` (`Scripts/ObstacleData.lua:2366`). |
| `Door` / `Mirror` / `Keepsake` policy order `(inferred)` | First & second passes keep `Shadow Presence 5` untouched; second pass stops `Thick Skin` at rank 3 before `DD2`; first pass stops `DD2` until `Thick Skin 5`; first pass ranks `Shop` up when `obols < 100`. | Policy judgements `(inferred)`: on `Row 1`, `Fiery Presence` (`+75%` vs full HP) beats `Shadow Presence` (`+50%` backstab) for a front-attacking policy once respec unlocks (`100` Darkness); `Greater Reflex` (`50`) always precedes `DD2` (`500`); `Shop` should be *down-ranked* when healthy and `obols < 100` (`50` Obol heal is the only cheap buy, `Scripts/ConsumableData.lua:608`). |

