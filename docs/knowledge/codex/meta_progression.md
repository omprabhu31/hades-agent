# Hades I meta progression

## 1. Scope and sources

Goal: defeat Hades at Heat 0 with God Mode off, using the Stygian Blade and normal player upgrades. Judge the milestone at game speed 1.0. Starting state supplied in the brief is 20+ attempts, Death Defiance 1, Chthonic Vitality 3, Shadow Presence 5 and Old Spiked Collar equipped. Other ranks, currencies, unlocks and Collar rank are unconfirmed. Use the visible menus to establish those values.

Local wiki pages: Mirror of Night, Keepsakes, Companions, Gift-related character pages, House Contractor, Fated List of Minor Prophecies, Wretched Broker, Well of Charon, Charon, Chamber Reward, Chambers and Encounters, Temple of Styx, and the resource and story-room pages. Only first-game material is used.

Script references use paths relative to the game content directory. The installed macOS Lua scripts settle values where the crawl differs. Recommendations, score weights, risk bands and rollout choices marked **(inferred)** are proposals. This is a static audit. No gameplay, game writes or save inspection were performed.

## 2. Facts with numbers

### Mirror of Night

Each row has two talents with separate investments. Swapping selects one side without refunding the other. The flag enabling swaps and the 1-key refund comes from Nyx's conversation after at least 300 lifetime Darkness and one previous Nyx interaction, outside the flashback. A refund applies to both sides. See `Scripts/NPCData.lua:10523`, `Scripts/MetaUpgrades.lua:241`, `Scripts/MetaUpgrades.lua:1683` and `Scripts/MetaUpgrades.lua:2036`.

The first four rows are initially available. Panels buy two rows at a time for 5, 10, 20 and 30 Chthonic Keys, or 5, 15, 35 and 65 cumulative. `Scripts/MetaUpgradeData.lua:876` and `Scripts/MetaUpgrades.lua:2075` define these panels. Other table entries, including `Skip` entries and `ExtraChanceWrathMetaUpgrade`, fall outside the player-facing row order. Standalone `RequiredAccumulatedMetaPoints` fields on talent data are absent from the purchase path. Nyx's lifetime threshold is in the conversation's requirement checks. `Scripts/MetaUpgrades.lua:27`, `Scripts/MetaUpgrades.lua:322`, `Scripts/MetaUpgrades.lua:1593`, `Scripts/RunManager.lua:5054`.

All prices below are Darkness and listed in rank order. The row index follows `Scripts/MetaUpgradeData.lua:882`.

| Row and panel | Red ID, benefit and prices | Green ID, benefit and prices |
|---|---|---|
| 1, base | **Shadow Presence** `BackstabMetaUpgrade`: +10% attack/special backstab damage per rank, +50% max. 10/15/20/25/30 = **100** (line 268). | **Fiery Presence** `FirstStrikeMetaUpgrade`: +15% attack/special damage against undamaged enemies per rank, +75% max. 10/15/20/25/30 = **100** (282). |
| 2, base | **Chthonic Vitality** `DoorHealMetaUpgrade`: +1 HP per room transition per rank, +3 max. 10/20/40 = **70** (60). | **Dark Regeneration** `DarknessHealMetaUpgrade`: heal 30% of Darkness gained per rank, 60% max. 30/60 = **90** (71). |
| 3, base | **Death Defiance** `ExtraChanceMetaUpgrade`: one run-wide 50%-max-HP revive per rank, three max. 30/500/1000 = **1530** (399, `Scripts/RunManager.lua:48`). | **Stubborn Defiance** `ExtraChanceReplenishMetaUpgrade`: one 30%-max-HP revive, replenished for the next room. **600** (430, `Scripts/RoomManager.lua:2037`). |
| 4, base | **Greater Reflex** `StaminaMetaUpgrade`: one extra consecutive dash, **50** (215). | **Ruthless Reflex** `PerfectDashMetaUpgrade`: a near-hit dash gives +50% damage and dodge for 2 s. **75** (239). |
| 5, 5 keys | **Boiling Blood** `StoredAmmoVulnerabilityMetaUpgrade`: +10% attack/special damage per rank on enemies with a lodged Bloodstone, max +50%. 10/30/50/70/90 = **250** (298). | **Abyssal Blood** `StoredAmmoSlowMetaUpgrade`: −6% speed and damage per rank while a Bloodstone is lodged, max −30%. 20/40/60/80/100 = **300** (314). |
| 6, 5 keys | **Infernal Soul** `AmmoMetaUpgrade`: +1 Bloodstone per rank, +2 max. 20/80 = **100** (160). | **Stygian Soul** `ReloadAmmoMetaUpgrade`: automatic regeneration instead of a dropped Bloodstone. 5 s base, minus 1 s per rank, 3 s fully ranked. 60/120 = **180** (191). |
| 7, 10 more | **Deep Pockets** `MoneyMetaUpgrade`: +10 starting Obols per rank, max +100. 30/35/40/45/50/55/60/65/70/75 = **525** (465). | **Golden Touch** `InterestMetaUpgrade`: +5% on the Obols held at region clear per rank, max +15%, rounded up. 70/90/110 = **270** (477, `Scripts/RoomManager.lua:3335`). |
| 8, 10 more | **Thick Skin** `HealthMetaUpgrade`: +5 max HP per rank, +50 max. 40/45/50/55/60/65/70/75/80/85 = **625** (11). | **High Confidence** `HighHealthDamageMetaUpgrade`: +5% damage per rank while HP is above 80%, max +25%. 50/100/150/200/250 = **750** (31, `Scripts/Combat.lua:518`). |
| 9, 20 more | **Privileged Status** `VulnerabilityEffectBonusMetaUpgrade`: +20% damage per rank against targets with at least two qualifying status curses, max +40%. 50/500 = **550** (362). | **Family Favorite** `GodEnhancementMetaUpgrade`: +2.5% damage per unique qualifying boon god per rank, +5% per god at max. 50/150 = **200** (380, `Scripts/Combat.lua:521`). |
| 10, 20 more | **Olympian Favor** `RareBoonDropMetaUpgrade`: +1 percentage point Rare chance per rank, max +40 points. 50 × 40 = **2000** (489). | **Dark Foresight** `RunProgressRewardMetaUpgrade`: lowers target MetaProgress share by 2 percentage points per rank, max −20 points. 150 × 10 = **1500** (535, `Scripts/RoomManager.lua:4834`). |
| 11, 30 more | **Gods' Pride** `EpicBoonDropMetaUpgrade`: +1 point Epic chance per rank, max +20 points. 100 × 20 = **2000** (501). | **Gods' Legacy** `DuoRarityBoonDropMetaUpgrade`: +1 point for eligible Legendary/Duo rolls per rank, max +10 points. 250 × 10 = **2500** (513). |
| 12, 30 more | **Fated Authority** `RerollMetaUpgrade`: +1 door reroll die per rank, max 8. 500/750/1000/1250/1500/1750/2000/2250 = **11000** (546). | **Fated Persuasion** `RerollPanelMetaUpgrade`: +1 panel reroll die per rank, max 4. 1000/2000/3000/4000 = **10000** (559). |

- Both sides together cost 35,365 Darkness. A first clear needs only a subset.
- Chthonic Vitality and DoorHeal traits heal at room exit unless the destination suppresses that heal. Dark Regeneration uses the awarded Darkness after applicable resource multipliers. At max rank, a base 50-Darkness Fury repeat can heal 30 HP, subject to missing HP and healing modifiers. `Scripts/RoomManager.lua:1850`, `Scripts/RoomManager.lua:3376`, `Scripts/RoomManager.lua:5026`.
- A single externally lodged stone is sufficient for Boiling Blood. Extra stones help uptime across multiple enemies or missed shots. Casts that do not lodge cannot activate it. `Scripts/MetaUpgradeData.lua:298`, `Scripts/Combat.lua:553`.
- Dark Foresight changes the target in a feedback rule. The fresh-run adjustment factor is 10. Targets before upgrades are 0.45/0.40/0.33 for Tartarus/Asphodel/Elysium. The denominator counts rooms with a non-nil reward type and the numerator counts those with the MetaProgress store. Special stores and room overrides can take precedence. `Scripts/RunManager.lua:286`, `Scripts/HeroData.lua:70`, `Scripts/RoomDataAsphodel.lua:14`, `Scripts/RoomDataElysium.lua:13`, `Scripts/RoomEvents.lua:1524`, `Scripts/RoomManager.lua:4830`.
- Authority re-rolls an eligible door within its room reward store. Persuasion can reroll boon, Well and Pool of Purging panels. Base panel cost is one die, with a repeat increment of one. Hammer panel rerolls are disabled. Wait for the drawn prompt and changed options. `Scripts/Interactables.lua:1362`, `Scripts/MetaUpgradeData.lua:915`, `Scripts/UpgradeChoice.lua:494`, `Scripts/StoreScripts.lua:729`.

### Keepsakes and gifts

Ordinary keepsakes come from the first Nectar gift, with Hades as the second-gift exception. A visible gift prompt and recipient govern availability. Most rows require a prior interaction. The normal rack is in the courtyard and the regional rack requires Contractor work. A regional swap commits once the rack closes and prevents re-equipping that removed keepsake that run. Encounter credit is cumulative across runs. Rank 2 requires 25 qualifying clears, rank 3 a further 50, or 75 total. `Scripts/GiftData.lua:119`, `Scripts/GiftData.lua:181`, `Scripts/TraitData.lua:149`, `Scripts/KeepsakeScripts.lua:1`, `Scripts/AwardMenuScripts.lua:669`. See the Keepsakes wiki for player-facing restrictions.

| Recipient | Keepsake and ID | Rank 1/2/3 effect and source |
|---|---|---|
| Cerberus | Old Spiked Collar, `MaxHealthKeepsakeTrait` | +25/38/50 max HP as displayed. Base 25 with 1/1.5/2 scaling. `Scripts/TraitData.lua:19056`. |
| Achilles | Myrmidon Bracer, `DirectionalArmorTrait` | 20/25/30% less frontal damage, 10% extra from behind. `Scripts/TraitData.lua:18409`. |
| Nyx | Black Shawl, `BackstabAlphaStrikeTrait` | +10/15/20% on back hits and on undamaged targets. `Scripts/TraitData.lua:18787`. |
| Thanatos | Pierced Butterfly, `PerfectClearDamageBonusTrait` | +1/1.5/2% damage per qualifying hitless encounter while worn. `Scripts/TraitData.lua:18583`. |
| Charon | Bone Hourglass, `ShopDurationTrait` | +4/6/8 encounters on applicable Well effects bought while equipped. `Scripts/TraitData.lua:17300`. |
| Hypnos | Chthonic Coin Purse, `BonusMoneyTrait` | +100/125/150 Obols once per run. Keep the money after swapping. `Scripts/TraitData.lua:19167`. |
| Megaera | Skull Earring, `LowHealthDamageTrait` | +20/30/40% damage at or below 35% HP. `Scripts/TraitData.lua:18474`. |
| Orpheus | Distant Memory, `DistanceDamageTrait` | +10/20/30% damage to targets at least 500 units away. `Scripts/TraitData.lua:18991`. |
| Dusa | Harpy Feather Duster, `LifeOnUrnTrait` | 3/4.5/6% raw chance of a 10-HP drop from eligible breakable urns. Wiki rounds rank 2 to 5%. `Scripts/TraitData.lua:148`, `Scripts/TraitData.lua:17269`, `Scripts/ConsumableData.lua:145`. |
| Skelly | Lucky Tooth, `ReincarnationTrait` | One revive, up to 50/75/100 HP, after normal defiance charges. `Scripts/TraitData.lua:17364`. See the Keepsakes wiki. |
| Sisyphus | Shattered Shackle, `VanillaTrait` | +50/75/100% to attack, special and cast, evaluated separately for each unbooned slot. `Scripts/TraitData.lua:18882`. |
| Eurydice | Evergreen Acorn, `ShieldBossTrait` | Negate first 3/4/5 eligible hits in each region's final encounter. `Scripts/TraitData.lua:18839`. |
| Patroclus | Broken Spearpoint, `ShieldAfterHitTrait` | 1/1.25/1.5 s damage immunity after a hit, 7 s refresh. `Scripts/TraitData.lua:18092`, `Game/Weapons/PlayerWeapons.sjson:5220`. |
| Hermes | Lambent Plume, `FastClearDodgeBonusTrait` | +1/1.1/1.2% dodge and movement per fast encounter, while worn. `Scripts/TraitData.lua:18520`. |
| Chaos | Cosmic Egg, `ChaosBoonTrait` | Waives gate HP cost, +20/30/40 points Rare chance, +15 Epic and +10 Legendary in applicable rolls. `Scripts/TraitData.lua:19540`. |
| Zeus | Thunder Signet, `ForceZeusBoonTrait` | One eligible forced god offer and +10/15/20 points Rare chance for that god while worn. `Scripts/TraitData.lua:19260`. |
| Poseidon | Conch Shell, `ForcePoseidonBoonTrait` | Same structure for Poseidon. `Scripts/TraitData.lua:19505`. |
| Athena | Owl Pendant, `ForceAthenaBoonTrait` | Same structure for Athena. `Scripts/TraitData.lua:19435`. |
| Ares | Blood-Filled Vial, `ForceAresBoonTrait` | Same structure for Ares. `Scripts/TraitData.lua:19400`. |
| Dionysus | Overflowing Cup, `ForceDionysusBoonTrait` | Same structure for Dionysus. `Scripts/TraitData.lua:19470`. |
| Aphrodite | Eternal Rose, `ForceAphroditeBoonTrait` | Same structure for Aphrodite. `Scripts/TraitData.lua:19365`. |
| Artemis | Adamant Arrowhead, `ForceArtemisBoonTrait` | Same structure for Artemis. `Scripts/TraitData.lua:19330`. |
| Demeter | Frostbitten Horn, `ForceDemeterBoonTrait` | Same structure for Demeter. `Scripts/TraitData.lua:19295`. |
| Persephone | Pom Blossom, `ChamberStackTrait` | +1 level to a random eligible boon each 6/5/4 encounters. Post-story acquisition. `Scripts/TraitData.lua:18323`. See the Keepsakes wiki. |
| Hades | Sigil of the Dead, `HadesShoutKeepsake` | Hades' Aid with +10/20/30% starting God Gauge and +50/75/100% damage in stealth. Second gift, post-story. `Scripts/GiftData.lua:181` and `Scripts/TraitData.lua:18144`. |

Forcing Athena controls the god on the next eligible offer, leaving the specific boon to the displayed choice. The regular god signets also carry +10 points Epic and eligible Legendary chance in their rarity data. The rack can change keepsakes between regions, and the effect of a cumulative keepsake such as the Plume is lost when removed. Coin Purse money and completed Pom Blossom upgrades persist. `Scripts/RunManager.lua:473`, `Scripts/TraitData.lua:19443`, `Scripts/AwardMenuScripts.lua:715`. See the Keepsakes wiki.

### Companions

All six are awarded by the first Ambrosia gift at gift index 7 after the six Nectar hearts and the associated favour. A separate slot at the rack holds one companion. The basic use limit is one summon per combat encounter and 1/2/3/4/5 uses per run by rank. The four upgrades cost 1/2/3/4 Ambrosia, total 10. A Night Spindle gives +1 use for the run. `Scripts/GiftData.lua:74`, `Scripts/GiftData.lua:128`, `Scripts/AwardMenuScripts.lua:777`, `Scripts/AssistScripts.lua:26`.

| Companion and source | Effect and relevant restriction |
|---|---|
| Battie, Megaera | 2500 line-area damage. Fury fight restriction and Hades permission requirement. `Scripts/TraitData.lua:17405`. |
| Mort, Thanatos | 3500 delayed area damage. Excludes Thanatos contests, Hades permission required. `Scripts/TraitData.lua:17640`. |
| Fidi, Dusa | 30 s firing 70-damage petrifying shots. Dusa's story absence and Hades permission restrict use. `Scripts/TraitData.lua:17957`. |
| Antos, Achilles | 1500 damage on each of two targets. Requires the Achilles/Patroclus favour and Hades permission for that fight. `Scripts/TraitData.lua:17516`. |
| Shady, Sisyphus | 1000 area damage, plus pickups for 10 Darkness, 30 Obols and 4 × 10 HP. Available against Hades before the permission dialogue. `Scripts/TraitData.lua:17749`, `Scripts/AssistScripts.lua:130`. |
| Rib, Skelly | 250-HP taunt distraction, vulnerable to friendly fire. Available against Hades before permission, excluded against Charon. `Scripts/TraitData.lua:17869`, `Scripts/AssistScripts.lua:173`. |

Track companion requirements from the Codex, favour quest and gift prompts. Rib requires the Skelly favour involving the rank-5 Zagreus Blade. Shady requires Sisyphus's release. Both have material prerequisites for a first-clear plan. The other summons require story permission to use against Hades. Companions wiki, Companion Rib wiki and `Scripts/QuestData.lua:1695`, `Scripts/QuestData.lua:1854`.

### Persistent resources and the House

| Currency and script key | Typical sources | First-clear uses |
|---|---|---|
| Darkness, `MetaPoints` | Ordinary chamber base 10. Elite/biome modifiers, Sisyphus 50–60 base, repeat boss rewards 50/100/150/250 before multipliers for Furies/Hydra/Champions/Hades. Troves, Charon, Well, Chaos and some prophecies add more. A weapon bearing Dark Thirst grants +20% to Darkness. | Mirror, particularly Death Defiance and Thick Skin. `Scripts/ConsumableData.lua:777`, `Scripts/NPCData.lua:37346`, `Scripts/RoomDataTartarus.lua:301`, `Scripts/RoomDataAsphodel.lua:431`, `Scripts/RoomDataElysium.lua:389`, `Scripts/RoomDataStyx.lua:757`, `Scripts/TraitData.lua:5518`. |
| Chthonic Keys, `LockKeys` | 1 from ordinary chamber, additional from enhanced elite reward, Broker, shops, prophecies and Asphodel fish. | Mirror's 5+10 key targets, weapons if planned, 1-key full refund. `Scripts/ConsumableData.lua:351`, `Scripts/LootData.lua:20684`. See the Chthonic Key wiki. |
| Gemstones, `Gems` | Chamber base 5, elite bonuses, troves, Poseidon effects, Well, shop, fish exchanges and prophecy payouts. Darker Thirst applies +20% Gems to the marked weapon. | Work orders, or 10 gems per key at the Broker. `Scripts/ConsumableData.lua:1220`, `Scripts/LootData.lua:20647`, `Scripts/TraitData.lua:5533`. See the Gemstones wiki. |
| Nectar, `GiftPoints` | 1 from chamber, 200 Obols at eligible shops, Broker, prophecy and some encounters/boons. | First gifts to Skelly, Athena and Eurydice, then on-demand alternatives. `Scripts/ConsumableData.lua:156`. See the Nectar wiki. |
| Diamond, `SuperGems` | 1 for the eligible Hydra bounty per weapon and Heat bracket. Also costs 1000 Obols if offered in Styx, or comes from the Broker and prophecies. | Rod or Contractor upgrades. Save for later while basic Gemstone work orders remain. `Scripts/RoomDataAsphodel.lua:424`, `Scripts/ConsumableData.lua:1369`. |
| Ambrosia, `SuperGiftPoints` | 1 on Champions bounty, major prophecies, Broker and rare fish exchange. | Companions and late bonds. A limited 1-for-500 Darkness trade can fund a key Mirror purchase if shown. `Scripts/RoomDataElysium.lua:385`, `Scripts/StoreData.lua:284`. See the Ambrosia wiki. |
| Titan Blood, `SuperLockKeys` | 1 on Furies or Hades bounty per eligible weapon/Heat bracket, 1200 Obols in Styx, Broker, prophecy and rare fish exchange. | Weapon aspects. Preserve while evaluating Blade upgrades. `Scripts/RoomDataTartarus.lua:297`, `Scripts/RoomDataStyx.lua:753`, `Scripts/ConsumableData.lua:1434`. See the Titan Blood wiki. |
| Obols, `run.Money` | Regular gold door base 100, kills and destructibles, Sisyphus, Coin Purse, Deep Pockets, boons and Wells. Lost after the attempt. | Run-only power, healing and defiance refills. `Scripts/ConsumableData.lua:732`, `Scripts/RunManager.lua:43`, `Scripts/NPCData.lua:37349`. |

| Contractor work order | Price and effect | Prerequisite evidence |
|---|---|---|
| Tartarus Fountain Chamber | 0 Gems, adds a possible reprieve. | `Scripts/ConditionalItemData.lua:174`. |
| Fated List | 20 Gems, adds quest ledger to bedroom. | Tartarus Reprieve. `Scripts/ConditionalItemData.lua:573`. |
| Keepsake Collection, Regional | 10 Gems, rack in post-boss rooms. | Tartarus Reprieve and having seen first post-boss room. `Scripts/ConditionalItemData.lua:434`. |
| Asphodel/Elysium Reprieves | 20/40 Gems. | Regional progression and displayed prerequisite work orders. `Scripts/ConditionalItemData.lua:296`, `Scripts/ConditionalItemData.lua:323`. |
| Fountain upgrades | 20 then 40 Gems, +10 percentage points of max HP per tier. | Tartarus Reprieve and Quest Log for first, first upgrade for second. `Scripts/ConditionalItemData.lua:271`, `Scripts/RunManager.lua:2539`. |
| Urns of Wealth and Infernal Troves | Urn tiers 30/60/120 Gems. Trove tiers 10/150/500 Gems. | Troves trade optional combat and a decaying reward against time and HP. `Scripts/ConditionalItemData.lua:355`, `Scripts/ConditionalItemData.lua:401`, `Scripts/RoomEvents.lua:1551`. |
| Court Musician | 1 Diamond. | Fated List, Tartarus Reprieve, Asphodel seen and the relevant Hades conversation. Unlocks an item prerequisite for the Deluxe Desk. `Scripts/ConditionalItemData.lua:719`. |
| Contractor's Desk, Deluxe | 2 Diamonds. | Prerequisite work orders at `Scripts/ConditionalItemData.lua:134`. |
| Pitch-Black Darkness / Fated Keys / Brilliant Gemstones / Vintage Nectar | 3 Diamonds each, respectively +5 max HP, +1 die, +20 Obols, +1 random eligible boon level on the chamber pickup. | Deluxe Desk. Four enhanced door strings retain their resource identity. `Scripts/ConditionalItemData.lua:446`, `Scripts/ConsumableData.lua:225`, `Scripts/ConsumableData.lua:460`, `Scripts/ConsumableData.lua:1199`, `Scripts/ConsumableData.lua:1355`. |
| Darker Thirst / Vanquisher's Keep | 2/4 Diamonds. +20% Gems on the marked weapon / boss gemstone drops. | Deluxe Desk. `Scripts/ConditionalItemData.lua:500`, `Scripts/ConditionalItemData.lua:530`, `Scripts/EncounterData.lua:3588`. |
| Rod of Fishing | 1 Diamond. Converts visibly caught fish to resources at the chef. | At least 4 attempts, reached Styx, Tartarus Reprieve and Fated List. `Scripts/ConditionalItemData.lua:620`. |

Troves advertise up to 100/125/150 Obols or HP, 50/100/150 Darkness, or 25/50/75 Gems by tier. Use the shown potential payout and live countdown. Gold urns of the relevant tiers drop 5/10/15 Obols. `Scripts/EncounterData.lua:663`, `Scripts/RoomManager.lua:5671`, `Scripts/EnemyData.lua:26818`.

Fated List cash-outs are menu actions (`Scripts/QuestLogScreen.lua:223`). Only claim rows visibly ready. Prioritise rewards already earned through normal runs.

| Proposition | Reward | Requirement or practical boundary |
|---|---:|---|
| `MeetOlympians` | 3 Nectar | Meet the gods specified in the list. `Scripts/QuestData.lua:947`. |
| `MeetChthonicGods` | 10 Keys | Meet House/Underworld figures, with some conversation gates. `Scripts/QuestData.lua:987`. |
| `WeaponUnlocks` | 60 Gems | Unlock all six weapons. `Scripts/QuestData.lua:1040`. |
| `CodexSmall` | 40 Gems | Unlock 70 Codex entries. `Scripts/QuestData.lua:1560`. |
| `SwordHammerUpgrades` and other weapon equivalents | 200 Gems each | Choose each tracked hammer upgrade for the relevant weapon across attempts. `Scripts/QuestData.lua:40`. |
| Nine god-upgrade lists / `LegendaryUpgrades` / `SynergyUpgrades` | 150 Gems each / 1000 Gems / 15 Ambrosia | Complete the displayed boon checklist. `Scripts/QuestData.lua:298`, `Scripts/QuestData.lua:700`, `Scripts/QuestData.lua:754`. |
| `ChaosBlessings` and `ChaosCurses` | 30 Keys each | Complete both independent sets across runs. `Scripts/QuestData.lua:858`, `Scripts/QuestData.lua:903`. |
| `MiniBossKills` | 3 Titan Blood | Includes Styx mini-bosses. `Scripts/QuestData.lua:1317`. |
| `FirstClear` / `WeaponClears` / `MirrorUpgrades` | 1000 Darkness / 10 Titan Blood / 8 Titan Blood | First clear / clear with all weapons / clear with the listed talent sides across attempts. No advance funding for the first win. `Scripts/QuestData.lua:11`, `Scripts/QuestData.lua:1078`, `Scripts/QuestData.lua:1637`. |
| `WellShopItems` / `KeepsakesQuest` | 150 Gems / 2 Ambrosia | Broad collection goals. Let useful purchases and gifts progress them naturally (inferred). `Scripts/QuestData.lua:1477`, `Scripts/QuestData.lua:1167`. |

The Broker displays up to six rows including at most one eligible limited deal per attempt. Repeatable rates are 10 Gems → 1 key, 5 keys → 1 Nectar, 10 Nectar → 1 Diamond after Hydra, 2 Diamonds → 1 Ambrosia and 1 Ambrosia → 1 Blood after Theseus. Limited exchanges include 10 Gems → 1 Nectar, 25 Darkness → 3 keys, 1 Nectar → 50 Darkness, 2 keys → 20 Gems, 15 keys → 1 Blood, 1 Blood → 200 Gems, 10 Nectar → 1 Ambrosia, 2 Blood → 1 Ambrosia, 1 Blood → 1 Diamond, 100 Gems → 1 Diamond, 1 Ambrosia → 500 Darkness and 300 Darkness → 50 Gems. Some deals require boss milestones, and the last requires a completed Heat threshold of at least 1. Use the displayed conversion and stock. `Scripts/StoreData.lua:165`, `Scripts/StoreData.lua:176`, `Scripts/StoreData.lua:216`, `Scripts/MarketScreen.lua:13`.

### Shops, Wells and rests

| Charon's shop | Base prices and effects |
|---|---|
| Normal chamber store | One boon group, one heal/resource group, one upgrade group, subject to eligible stock. Boon 150, wrapped boon 125, heal 50 for 40% max HP, Heart 125 for +25 max/current HP subject to modifiers, Pom 100 for +1 level, Hammer 200, Hermes 150, Darkness 25, key 50, Gems 75, Nectar 200. `Scripts/StoreData.lua:80`, `Scripts/ConsumableData.lua:602`, `Scripts/ConsumableData.lua:650`, `Scripts/ConsumableData.lua:900`, `Scripts/ConsumableData.lua:1588`. |
| Styx shop | Two basic offers, two premium offers, one bounty item and one premium Hermes/Anvil slot, subject to eligibility. Premium Pom 300 gives +2, premium boon 450, premium Hermes 500, Diamond 1000, Blood 1200. Anvil randomly removes one held hammer upgrade and adds up to two different eligible upgrades. Installed base Anvil price 275. See cost handling below. `Scripts/StoreData.lua:123`, `Scripts/StoreScripts.lua:418`, `Scripts/ConsumableData.lua:1050`, `Scripts/TraitScripts.lua:2207`. |
| Charon bonus fight | Taking the separate visible bag yields 300 Obols and initiates the fight. Winning gives the 20% Loyalty Card discount. Skip this detour for first-clear attempts (inferred). `Scripts/ConsumableData.lua:757`, `Scripts/TraitData.lua:18377`. |

The Styx Anvil has a 650 override in `Scripts/StoreData.lua:159`. `Scripts/StoreScripts.lua:442` rebuilds generic consumables from their base data without passing the override, unlike the Hermes branch. Static effective price is therefore 275 (inferred), agreeing with the wiki. The drawn cost settles the live value. Styx selection builds eligible groups and removes surplus entries. Fixed wiki odds assume all the named candidates are eligible. `Scripts/StoreScripts.lua:151`.

The Well has up to three offers, including a weighted healing group that can contain non-healing stock such as Price of Midas. The item tooltip and affordability are authoritative. `Scripts/StoreData.lua:3`, `Scripts/StoreScripts.lua:90`, `Scripts/StoreScripts.lua:497`.

| Well item | Base price and effect |
|---|---|
| Life Essence | `HealDropRange`, 21–39% raw max-HP fraction, price round(fraction × 100). The amount realised is capped by missing HP. `Scripts/ConsumableData.lua:33`, `Scripts/Interactables.lua:1221`. |
| Kiss of Styx | `LastStandDrop`, 200, replenishes one 50%-HP defiance when missing. Excludes Stubborn Defiance builds. `Scripts/ConsumableData.lua:119`. |
| Touch of Styx | 55, Stubborn Defiance restores another 10 percentage points for 15 encounters. `Scripts/TraitData.lua:19830`. |
| HydraLite | 45, 10% max HP per qualifying transition for 3 rooms. Heal runs on leaving the previous room. `Scripts/TraitData.lua:19886`, `Scripts/RoomManager.lua:5026`. |
| Eye of Lamia | 25, 15% chance of healing item from killed enemies for 3 encounters. `Scripts/TraitData.lua:19777`. |
| Centaur Soul | 100, +25 max HP without current HP gain. `Scripts/ConsumableData.lua:1022`. |
| Cyclops Jerky / Chimaera Jerky / Braid of Atlas | 40/35/20, +30% attack/+40% special/+50% cast damage for 6 encounters. `Scripts/TraitData.lua:19583`, `Scripts/TraitData.lua:19605`, `Scripts/TraitData.lua:19807`. |
| Eris Bangle / Nemesis Crest / Nail of Talos / Stygian Shard | 30/60/65/35, respectively +50% opening hit/backstab/armour damage and +500% trap damage to enemies, each 6 encounters. `Scripts/TraitData.lua:19628`, `Scripts/TraitData.lua:19670`, `Scripts/TraitData.lua:19691`, `Scripts/TraitData.lua:19712`. |
| Aether Net / Prometheus Stone / Ignited Ichor | 15/50/10, 15% starting God Gauge for 6 encounters with a Call / +1 cast ammo for 6 / +20% movement for 8. `Scripts/TraitData.lua:19733`, `Scripts/TraitData.lua:19921`, `Scripts/TraitData.lua:20060`. |
| Yarn of Ariadne | 70, boosts next boon rarity with Rare/Epic/Legendary bonuses. Consumed by eligible boon. `Scripts/TraitData.lua:20083`. |
| Night Spindle / Fateful Twist | 40 for +1 summon use / 45 for a random Well item. `Scripts/ConsumableData.lua:989`, `Scripts/ConsumableData.lua:1105`. |
| Tinge of Erebus / Gaea's Treasure | 20–30 base Darkness × 0.75 Obols per unit / 10–15 base Gems × 2.5 Obols per unit, rounded. Use shown price and multiplier-adjusted yield. `Scripts/ConsumableData.lua:77`, `Scripts/Interactables.lua:1224`. |
| Price of Midas | A displayed 10–50 HP for 1.1–1.8 Obols per HP before rounding. `Scripts/ConsumableData.lua:1076`. |
| Light of Ixion / Trove Tracker / Skeletal Lure / Flame Wheels Release | 55/50/60/75, forces an eligible Chaos Gate/Trove/fishing point or excludes exploding chariots for 10 encounters. `Scripts/TraitData.lua:19952`, `Scripts/TraitData.lua:19964`, `Scripts/TraitData.lua:19976`, `Scripts/TraitData.lua:20019`. |

- Fountains are interactable objects. Base heals by type are Tartarus 20%, Asphodel 20%, Elysium 40% and Styx 20%, plus Contractor/boon modifiers. A required fountain may still block exit at full HP. Styx poison antidote pools cure poison and are distinct from the Sack room's HP fountain. `Scripts/ObstacleData.lua:679`, `Scripts/Interactables.lua:861`, `Scripts/Interactables.lua:912`.
- Sisyphus offers 40% max-HP healing or 50–60 Darkness or 101–115 Obols, before multipliers. `Scripts/Interactables.lua:613`, `Scripts/ConsumableData.lua:602`, `Scripts/NPCData.lua:37346`.
- Eurydice offers +1 rarity to up to 2 existing eligible boons, +1 level to up to 4 eligible boons, or rarity boosts for the next 3. `Scripts/NPCData.lua:946`, `Scripts/Interactables.lua:649`, `Scripts/TraitData.lua:20098`.
- Patroclus offers all missing defiance charges back with 50%-HP revives, +30% max HP healing on each of the next 5 qualifying chamber transitions, or +60% attack for 10 encounters. With Stubborn Defiance active, he offers a +50-point heal-fraction boost for 15 encounters in place of refills. `Scripts/NPCData.lua:910`, `Scripts/TraitData.lua:19757`, `Scripts/TraitData.lua:19850`, `Scripts/TraitData.lua:19914`, `Scripts/Combat.lua:1458`.
- The ordinary Chaos gate HP fee is ceil(20 + 0.2 × run depth) before trait modifiers, or 0 under Cosmic Egg. At depth 20 the nominal price is 24 HP. Evaluate the shown fee. `Scripts/HeroData.lua:74`, `Scripts/Interactables.lua:1184`.
- Erebus is an optional no-hit challenge behind Infernal Gates. The threshold is Heat 5/10/15 in Tartarus/Asphodel/Elysium, beyond the first-clear settings. `Scripts/RoomDataTartarus.lua:24`, `Scripts/RoomDataAsphodel.lua:23`, `Scripts/RoomDataElysium.lua:22`. See the Chambers and Encounters wiki.
- Styx wings use the run-progress store. Skull/sparkle wings can have +50 HP/+200 Obols/+2 Pom levels or a boosted boon, paired with a mini-boss branch. The Sack lies in the reprieve and its wing retains a displayed reward. Find it through played wings and use it on Cerberus. No preview reveals the future Sack location. `Scripts/RoomDataStyx.lua:64`, `Scripts/RoomDataStyx.lua:592`, `Scripts/ObstacleData.lua:347`.

### Wiki and script differences

| Wiki statement in the local dump | Installed script evidence |
|---|---|
| High Confidence applies at 80% HP or greater. | Damage check is **strictly above 80%**. `Scripts/Combat.lua:518`. |
| Sisyphus gives 50–55 Darkness and 100 Obols. | Base ranges are **50–60 Darkness and 101–115 Obols**, then resource modifiers apply. `Scripts/NPCData.lua:37346`, `Scripts/Interactables.lua:618`. |
| Urns of Wealth, Lesser/Greater cost 40/80 Gems. | The two tiers cost **30/60 Gems**. `Scripts/ConditionalItemData.lua:401`, `Scripts/ConditionalItemData.lua:412`. |
| Well Life Essence is 22–38% HP and cost is 65–80% of the heal. | Raw fraction **21–39% of max HP**, price **round(percent × 1)**. Treat tooltip rounding and HP cap independently. `Scripts/ConsumableData.lua:33`, `Scripts/Interactables.lua:1221`. |
| Well Gaea's Treasure yields 11–14 Gems at 350% of the yield, rounded up. | **10–15 base Gems**, price **round(2.5 × base Gems)**. `Scripts/ConsumableData.lua:94`, `Scripts/Interactables.lua:1227`. |
| Well Tinge of Erebus grants 12–26 Darkness, price rounds down. | **20–30 base Darkness**, price **round(0.75 × base Darkness)**. `Scripts/ConsumableData.lua:77`, `Scripts/Interactables.lua:1224`. |
| Well Light of Ixion costs 40 Obols. | **55** base cost. `Scripts/TraitData.lua:19964`. |
| The Storage Room fountain heals more than any other fountain. | Styx type is **20%** base and Elysium type **40%**. Both use the common modifier path. Check the instantiated prompt for map-specific overrides (inferred). `Scripts/ObstacleData.lua:725`, `Scripts/ObstacleData.lua:748`, `Scripts/Interactables.lua:885`. |
| Chamber Reward's example divides by all chambers and predicts a forced MetaProgress reward in chamber two. | The denominator is **rooms with non-nil reward types**. Applied room overrides can break the example's sequence. The wiki also records a counterexample. `Scripts/RoomEvents.lua:1524`, `Scripts/RoomManager.lua:4866`. |
| Keepsakes lists rank 3 at 50 encounters without stating whether that is cumulative. | **25 to rank 2, then 50 more to rank 3**. The code sums thresholds. `Scripts/TraitData.lua:153`, `Scripts/KeepsakeScripts.lua:19`. |

## 3. For the agent

### A. Perception

| What the player can see | Current bridge | Extension from rendered objects |
|---|---|---|
| Lit doors, icon, god, trial double icon, wreath, skull/sparkles, reroll prompt | `mod/AgentBridge.lua:224` reports position, lit, reward, god and reroll. Trial god lookup uses `room.LootAName/BName`. The preview uses `room.Encounter.LootAName/BName`. | Follow `Scripts/RoomPresentation.lua:1570` through icon creation and object lifetime. A lit door and existing drawn icon are separate conditions. Respect either `HideRewardPreview` flag. Export rendered reward, exit, wreath and elite symbols. Emit the two drawn glyphs for a trial and suppress elite/reward/god details hidden by a Chaos curse. If an enhanced award shares its base glyph, apply the enhancement from a previously seen work order, or score the base reward. `Scripts/RoomPresentation.lua:1603`, `Scripts/RoomPresentation.lua:1660`. |
| Locked Erebus symbol/Heat requirement, open Chaos gate/HP prompt, Styx return and Cerberus prompt | Generic doors only. Special route eligibility and visible health fee are absent. | Capture the active use text via the existing prompt hook pattern, gate animation and shown HP/Heat cost. For Chaos the preview is hidden by design. A `TrialUpgrade` identifier is a source-table entry, so use the drawn gate identity. `Scripts/ObstacleData.lua:2366`, `Scripts/Interactables.lua:1184`, `Scripts/UIScripts.lua:2026`. |
| HUD HP, Obols, extra-life icons and boon tray | `mod/AgentBridge.lua:114` has HP/max, money, remaining pips, ammo and trait IDs while HUD is showing. It doesn't distinguish the pips, show tooltip levels or expose active dash charges. | Use rendered `Scripts/UIScripts.lua` health, last-stand and tray components and display values. Keep transient HUD absence unknown. Derive missing normal charges from observed run-start pips, equipped Tooth and observed revive/restore events. Gate any icon subtype by the actual rendered pip. |
| Offered boon, Pom, hammer or Chaos cards | `mod/AgentBridge.lua:285` has shown buttons and identity/rarity. | Add visible slot, current/next printed value, level, blocked state and Chaos curse text/duration from tooltips on the displayed buttons. Never add roll candidates without a card. `Scripts/UpgradeChoice.lua:88`, `Scripts/UpgradeChoice.lua:203`, `docs/game_state_reference.md:546`. |
| On-floor pickups and resource/price labels | `mod/AgentBridge.lua:250` names loot and reports generic consumables. | From spawned objects, add known icon or presented use label, affordability and amount only when shown. A Sack pickup, used fountain and exit progression can be retained in macro history. `Scripts/RoomEvents.lua:1385`, `Scripts/StoreScripts.lua:396`. |
| Fountain, antidote, Well and Pool models, usable or spent states | No dedicated fields. `docs/game_state_reference.md:502` documents candidate sources. | Activated obstacle and current animation, closest active prompt, rendered heal text and price. Export Well options only with Store screen open and rendered rows, Pool rows only on SellTraitMenu. `Scripts/Interactables.lua:436`, `Scripts/Interactables.lua:861`, `Scripts/StoreScripts.lua:497`, `Scripts/SellTraitScripts.lua:24`. |
| Mirror ranks, swap control, keys, open panel costs | `mod/AgentBridge.lua:386` exports active displayed rows, positions, rank/next cost/lock state, and Darkness. No unlock/swap/refund coordinates or visible key balance in mirror payload. | Read rendered subtitle key count, panel button, swap button and affordability only during the screen. On each click, await the new row/panel and resource update. `Scripts/MetaUpgrades.lua:230`, `Scripts/MetaUpgrades.lua:871`, `Scripts/MetaUpgrades.lua:2088`. |
| Gift prompts, keepsake rack, equip and rank | `mod/AgentBridge.lua:487` captures House NPC prompts/Nectar and House-only rack rows. Keepsake names and selection present, current rank/clear progress and Legendary slots absent. | Reuse the drawn prompt hook for field NPCs, include only an active `UsePrompts` row, and add rack support for regional rooms, visible rank and progress. Prompt availability is determined by the UI. `Scripts/GiftData.lua:48`, `Scripts/AwardMenuScripts.lua:375`, `Scripts/AwardMenuScripts.lua:583`. |
| NPC choice text, Contractor, Fated List and Broker rows | Screen flags are general. No actionable rows for these transactions. | Capture rendered button identities, amounts, trade directions, resource balances and ready/disabled state. Read actual visible pages and change page before querying others. `Scripts/NPCData.lua:882`, `Scripts/QuestLogScreen.lua:223`, `Scripts/MarketScreen.lua:118`. |

The learned policy and the macro may remember things they saw earlier in the attempt, such as a Mirror build read in the House and an observed keepsake swap. Use direct fields only while drawn, with deliberate wake of the HUD where possible. Do not query `Room.Encounter` for future enemies, a reward slot for the future Sack, an undisplayed resource balance or the game's eligibility predicates to infer unseen unlocks. Drawn reward class and icon are legitimate even when represented by an internal ID.

### B. Decisions

#### House budget and progression from the supplied save (inferred)

1. Survey the Mirror, currencies, Contractor and rack first. Keep Shadow Presence 5 and Chthonic Vitality 3. If Greater Reflex is unpurchased, make it the first 50-Darkness purchase. Preserve Death Defiance 1. Default to the red survivability talents.
2. Pay 5 keys for Boiling Blood and Infernal Soul. Buy Boiling Blood rank 1 for 10 and Infernal Soul rank 1 for 20 when the policy reliably lands and follows a lodged cast. Hold the next 10 keys for Thick Skin. Buy Thick Skin 1–3 for 40+45+50=135 Darkness as enabled, before most expensive damage upgrades.
3. Reserve 500 Darkness for Death Defiance 2 once Greater Reflex and early Thick Skin are in place, or sooner if they are locked and the balance reaches 500. Reserve 1000 for rank 3 once attempts routinely reach Elysium with one or fewer pips. Spend spare Darkness on Thick Skin and Boiling Blood. The first six Thick Skin ranks cost 315 and add 30 max HP. Base 50 HP + rank-1 Collar 25 + six ranks 30 = 105 before Hearts. Each red revive then yields about 52–53 HP at that max. The decision to split Darkness between a pip and HP must reflect observed consumption of the existing pips.
4. Take free Tartarus Reprieve, make the Fated List an early 20-Gem buy, claim visible completions, then buy the 10-Gem Regional Rack after the Fury. Buy Fountain upgrades as enabled and early urns once safe route traversal can collect them. Seek Ghost Admin Desk/3-Diamond upgrades only when Diamond resources are already available. Use the 20-key panel and Family Favorite/Dark Foresight if funded on the way. The last 30-key panel can wait.
5. In practice runs, prefer Darkness and key thresholds until the survival package is established. If acquiring Darkness consistently from Fury/Hydra repeats, compare Dark Regeneration against Chthonic Vitality using realised healing. Use Stubborn Defiance only as a labelled early-room experiment if repeated single-use losses occur in separate rooms and the first two red defiance charges routinely fail to reach the region boss. Switch back for multi-phase bosses.
6. Start first targeted clears with Collar or Owl Pendant if boon selection supports Divine Dash. Keep Collar for routine attrition. Evaluate swapping into Acorn after Champions when a slot change is available, with Tooth as a fallback finisher. Retain enough money on approach to Styx for displayed Heart/boon offers or a visible Well revive. On finding the Sack, heal at the fountain, buy upgrades if present and go to Hades unless a measured deficit justifies another tunnel.

`agent/macro/mirror.py:9` rates all ranks of a talent equally. It therefore places Thick Skin and Chthonic Vitality ahead of the cheap Greater Reflex, buys all Infernal Soul before the 10-Darkness first damage rank, has no key purchase logic, and spends leftover Darkness on any enabled unknown row. The affordability filter also skips the 500-Darkness target in favour of cheaper lower-priority rows on successive visits. Replace fallback spending with a named rank-aware allowlist, a saved target balance and explicit panel goals. Track purchases after confirmed rank increases as the current macro already does. Test choices at 49/50, 499/500 and 999/1000 Darkness (inferred).

For the Broker, take 3 keys for 25 Darkness when it finishes an immediately useful panel and leaves the next affordable Mirror purchase intact. Buy the 10-Gem repeatable key when the planned work orders remain funded and the key completes a panel. Avoid 5 keys for Nectar while either of the first two panels is unpaid. Trade 1 spare Nectar for 50 Darkness once the next planned gift is funded, and defer Blood and Diamond trades until an aspect or work order can be bought from the resulting balance (inferred).

#### Gifting and keepsake order (inferred)

- Retain Cerberus's existing Collar and gain its ranks through normal play. Do not spend more Nectar for another Collar rank. Extend the existing gift-confirmation path to Skelly for Tooth, then to Athena and Eurydice on the first visible gift affordance. These three gifts each cost one Nectar. Skelly is the simplest House expansion, Athena the deterministic god-access option, and Eurydice the preferred boss-shield option.
- Keep rank-1 Collar when several rooms or poison hits drive deaths, or when changing it would remove needed live HP. Trial rank-1 Acorn if at least three observed boss hits would otherwise consume more than the Collar's extra current HP plus its extra 12.5 HP per remaining 50% revive. Compare rank-matched items and count charges burned by weak attacks. Tooth is strongest if one extra revive would bridge the final phase and current max HP supports its restore amount.
- Gift Sisyphus for Shackle if boon selection routinely leaves attack or special empty. Gift Patroclus when an Elysium meeting exposes the prompt and Styx chained hits dominate losses. Gift Hypnos for the Coin Purse once regional swaps and shops are reliable. Early Purse can fund a displayed 125-Obol Heart or 150-Obol boon with a little earned gold.
- Defer companion relationship chains until the normal route reaches Hades with repeatable resources. If a companion is close through ordinary gifts, first evaluate Shady for extra healing or Rib for distraction against the final boss. Hold summons for an exposed phase and track actual hits/healing (inferred).

#### State-dependent door scores (inferred)

The table covers the keys from `Scripts/LootData.lua:20567`, `Scripts/RunManager.lua:1544` (nil/forced/fallback), `Scripts/RoomManager.lua:4866` (door store selection), `Scripts/RoomDataTartarus.lua:1570` and `Scripts/RoomDataTartarus.lua:2423` (forced shop/story), and the bridge's synthetic values. Boss bounty doors are progression encounters regardless of reward glyph. Chaos is a separate gate action. The nil Story branch and explicit Story both normalise to `Story`. Legacy entered-room strings `Health`, `Money`, `MetaPoints`, `Gift` and `LockKey` are migrated in `Scripts/RoomManager.lua:1374`.

In ordinary reward stores, Nectar starts at depth 3 after two completed attempts. A first natural hammer needs three completed attempts and zero current hammer upgrades. A second can appear from depth 26 subject to hammer/Anvil constraints. The normal Hermes door entry starts at depth 13 after three completed attempts, with at most one Hermes boon owned. Forced rooms/offers can bypass ordinary-store eligibility. `Scripts/LootData.lua:20719`, `Scripts/LootData.lua:20923`, `Scripts/RunManager.lua:1554`.

Use a **clear** or **progression** objective chosen at run start. In progression mode choose a single missing unlock threshold known from seen balances, such as 5 or 15 cumulative keys, the first 20 Gems, one gift, or 500/1000 Darkness. Let `low` be known HP at or below 45%, `critical` HP at or below 30%, and `depleted` zero observed revive pips. If the HUD hid, request a fresh observation or use the neutral base. Do not infer fresh balances from absent data.

| Door reward key | Base | Visible-state adjustments |
|---|---:|---|
| `RoomRewardMaxHealthDrop` | 74 | +24 low, +8 depleted, +8 if max HP <100. +15 for a displayed doubled Styx heart before the general skull risk adjustment. |
| `RoomRewardMoneyDrop` | 42 | +22 if the displayed nominal payout closes a foreseeable 125/150/200 shopping budget and coin balance is known. +12 for a doubled icon. +15 before the Styx shop if that money can be spent immediately. |
| `Boon` | 68 | +20 for useful god and empty primary/dash slot, +10 for a needed qualifying curse or visible prerequisite plan, −10 for a filled build with little synergy. Use icon-matched god. |
| `WeaponUpgrade` | 90 | +10 for first hammer, −12 for a second if low and an easier real survival offer exists. Blade build determines actual card choice. |
| `HermesUpgrade` | 73 | +12 if missing useful mobility/defensive support, with no promise of a specific card. |
| `StackUpgrade` | 49 | +19 if an eligible core damage boon has a valuable next level, −20 if only low-impact boons can be upgraded. Add +10 for visible doubled Pom when that next level matters. |
| `Devotion` | 64 | +14 if healthy with a free useful slot and both shown gods contribute, −30 if low, −14 if depleted. Trial-specific risk is already included here. |
| `RoomRewardMetaPointDrop` | 22 | +45 if making progress toward the selected Mirror target, +15 if visible Dark Regeneration and missing HP make the pickup a strong heal. |
| `RoomRewardMetaPointDropRunProgress` | 34 | Same Darkness modifiers. Higher base accounts for +5 max HP. |
| `GemDrop` | 14 | +48 when unlocking an immediate work order. |
| `GemDropRunProgress` | 24 | Same Gem modifiers, +8 if the extra 20 Obols closes a shop price threshold. |
| `LockKeyDrop` | 18 | +52 while the selected Mirror panel is within the key-farming budget, and retain urgency until payment. |
| `LockKeyDropRunProgress` | 24 | Same key modifier, +8 when a usable reroll matters. A die is useful only with an active reroll path. |
| `GiftDrop` | 20 | +48 for an available immediate first gift on the current plan. |
| `GiftDropRunProgress` | 31 | Same gift modifier, +8 with a core boon likely to receive the level. |
| `SuperLockKeyDrop` | 40 | Apply boss risk when drawn. +10 when earmarked for a measured Blade upgrade. |
| `SuperGemDrop` | 42 | Apply boss risk when drawn. +10 when close to a planned Contractor unlock. |
| `SuperGiftDrop` | 39 | Apply boss risk when drawn. +10 only for a concrete companion or confirmed immediate Broker trade. |
| `RoomRewardHealDrop` | 30 | Store exhaustion fallback. +75 low, +25 otherwise when missing at least 25% HP. |
| `Shop` | 38 | At ≥125, floor score at 78. At ≥200 and below 45% HP, floor at 96. At critical HP and ≥50, floor at 102. At unknown or <50 Obols, treat as a possible safe skip and score 35, or 50 when critical. The exit is labelled. The stock is unknown before entry. |
| `Story` | 86 | +14 in Tartarus when low. +10 in Asphodel when the core build needs a level or rarity upgrade. +20 in Elysium if low or a known charge is missing. Score by the visible story icon and biome. |
| `TrialUpgrade` | Separate | Internal Secrets-store type. Observe a usable Chaos gate and HP fee before assigning a decision. Take in trials of the Chaos route only if post-fee HP ≥70% and a revive remains. After entry, choose among the curses actually displayed. |
| `Hidden` | 35 | Choose by measured path distance when alternatives show the same mark. The real reward, elite overlay and god stay hidden. Compare with separately visible exits or gates. |
| `BiomeExit` | 100 | Prioritise exposed progression exits once resources in the safe room have been collected. Open final Styx boss exit is hard-priority after shopping and healing. |
| Missing/unrecognised icon | 0 | Preserve the only usable exit, including iconless transitions. Log the observed icon/prompt for mapping, without substituting an internal secret. |

For extra visible skulls outside `Devotion`, subtract 16 if low, another 12 if depleted, otherwise subtract 5 until elite encounters are validated. A boss door mandated by routing bypasses optional comparisons. Filter lit and usable, retain physically accessible alternatives, and use estimated walk time or distance to break ties. Treat locks/Erebus eligibility as preconditions. At Heat 0 leave optional Infernal Gates locked. Use the rendered reroll affordability indicator and roll only after all known candidates miss a meaningful need. Re-evaluate from the new frame. Inside Styx choose survivable tunnel endpoints by displayed reward and recognisable skull, then update after each wing. When the Sack is collected, a further wing needs a specific payoff and adequate HP/pips.

#### Store and safe-room spending (inferred)

- Use shown prices and item-specific affordability and process each interaction to confirmation. Evaluate candidates with effective healing `min(missing_hp, displayed_heal)`, +max HP, and expected refill value `0.5 × max_hp` for 50% defiance. A budget of 200 buys a Well refill if the offer and a missing normal pip are shown. Buy at 0–1 remaining normal pips when near a boss or when health is precarious. Keep a known safe fountain or Patroclus refill in the comparison before buying. Never assume a future refill exists.
- At low HP prioritise a 50-Obol heal if it delivers ≥20 actual HP, or a discounted comparable Life Essence. Prioritise a 125-Obol Heart over a normal boon if max HP <100 or the added current HP crosses a survival margin. At higher HP prioritise a usable Hammer, missing primary/dash boon at 150, then strong targeted Pom at 100, then other useful supports. Early attack/special jerky can be better next-fight value than an undirected boon if the boss is within duration.
- Preserve 125–200 Obols on entering Styx when plausible. Once shop items are visible and exits pending, spend even the final Obols on relevant power. Buy premium Pom at 300 or premium boon at 450 only from surplus and useful displayed identities. Skip the Anvil when the current hammer is central and skip Diamond/Blood on victory attempts. Avoid Price of Midas and the forbidden bag while targeting first clear. On progression attempts buy Darkness at 25 only if a visible spare budget leaves the run's survival purchase affordable, or a Darkness purchase also heals through active Dark Regeneration.
- Interact with blocking fountains even at full health. In Tartarus take Sisyphus healing when ≥25% max HP is missing, Darkness for a near Mirror target, otherwise Obols. At Eurydice take rarity with one or two excellent eligible boons, Pom Porridge when several key boons still scale, or Refreshing Nectar when the build slots are largely empty. At Patroclus refill if any normal defiance is missing and the route ahead is dangerous, otherwise take room healing with heavy expected attrition or attack buff when healthy and able to capitalise.
- Keep a targeted shopping list based on the current build and match offers by their actual rendered contents. Sell at the Pool only if the displayed sale funds a meaningful purchase and the boon has no active mechanical role or observed prerequisite dependency. Preserve the primary weapon boon, Deflect dash and active curse pair. Troves buy currency with additional combat, so skip during clear-focused attempts unless the observed survival value outweighs the risk.

### C. Learning and measurement (inferred)

- Combat observations currently encode HP fraction, ammo, revive count and call pips in `agent/env/observations.py:13`, with limited information about how the power came about. Prefer observed HP/max HP, armour bars, actual stored-Bloodstone HUD marks, visible trait slots, feet/facing and movement history. `agent/policy/heuristic.py:67` uses a defensive dash after damage at close range and casts from 160–550 units. Validate an approach-cast-attack sequence and use extra dash capacity through action/history features only when visible or inferable from the player's own actions.
- Reward room completion and boss survival, measure damage taken before clear, and log avoidable damage events, revives spent and remaining HP per biome. Record exact hidden health and reward internals only in reward/logging if needed. Never record them as policy features. Normalise damage by max health for learning alongside reporting raw HP, so Collar/Thick Skin can be compared without hiding absolute damage.
- Track net Darkness/keys/Obols per attempt and per minute, rank purchases confirmed, earned and overhealed HP by source, success of gifts, boon-slot filling, and spend/revive efficiency. Record visible door choice/alternative IDs, icon class, last observed resources and subsequent clear outcome. Avoid a raw reward for farming currencies, optional wells or troves on a clear run.
- Compare runs by observed loadout, objective, normal speed, seed/config when recorded and upgrade snapshot. Report success fraction, median region reached, boss-entry HP/charge distribution, and deaths by encounter and damage source. Replay clips around door selections, menu interactions and unexpected transitions. Use run-backed measurements to recalibrate thresholds.

## 4. Top 10 recommendations (inferred)

| Rank | Recommendation | Effort |
|---:|---|:---:|
| 1 | Survey the Mirror, buy Greater Reflex for 50 if absent and teach the macro to preserve a 500-Darkness budget for Death Defiance 2. | S |
| 2 | Unlock the first two panels for 15 cumulative keys, buy early Thick Skin, then use boss-entry pips to budget Death Defiance 3 versus further HP. | M |
| 3 | Observe and use fountains, then patch safe-room and Styx progress so the Sack, poison cure and final exit are distinct actions. | M |
| 4 | Export displayed Well/shop wares, prices and healed/revive value. Use a 200-Obol hold for existing missing pips when the route exposes a refill. | M |
| 5 | Prefer usable Heart/boon/shop/Story choices through the visible-state scorer and fix skull/hidden/trial rendering at its source. | M |
| 6 | Teach the Blade cast-follow-up and take the cost-effective first Boiling Blood/Infernal Soul ranks after survivability. | M |
| 7 | Add one-Nectar Skelly/Athena/Eurydice gifts and regional swaps so Collar progression can transition to a measured Tooth or Acorn finisher. | M |
| 8 | Buy free Tartarus Fountain Chamber, Fated List, regional rack and fountain upgrades. Cash out natural prophecies before farming Gems. | M |
| 9 | After the 20-key panel, prefer Family Favorite for broad, measured damage and Dark Foresight for win-focused runs once affordable. | S |
| 10 | Compare repeatable full attempts with current gear and one change at a time, using recorded boss HP, defiance consumption and clips. | L |

## 5. Open questions to verify live

- Which Mirror panels and side controls are already available, what is the Collar's shown rank, and which purchases are within the current displayed balances?
- Does the preview layer provide a stable actual icon, cost and use flag for locked Erebus, Chaos, gold/blue doors, trial gods, boss skulls and the iconless Styx transitions?
- On an enriched save, do the four enhanced reward strings preserve the same glyph/wreath, and is the added effect printed before entry or only at pickup?
- Does the Styx fountain prompt show its base 20% plus expected modifiers, and does the live Anvil tag show 275 Obols on this install?
- Does the rank-2 Collar's displayed +38 exactly match current HP change on equipping, and how much current HP remains when it is removed for a full boss keepsake?
- Which Pierced Butterfly/Plume/keepsake-rank room-end events count in Styx? Check displayed progress so bonus counters and rank credit stay distinct.
- Do Patroclus and Well refills restore the expected normal pips when Lucky Tooth has already been used, and is enough charge identity visible to select the correct option?
- Does the regional rack remain available through the proposed equip confirmation sequence? Validate no swap back and no stale gift menu on zone transitions.
- Do Blade runs with old Collar + Greater Reflex and DD2/3 reach Hades often enough to compare Acorn/Tooth and tune the money/HP risk thresholds at normal speed?

## 6. Disagreements with the first pass

| First-pass claim or rule | Second-pass finding and settling evidence |
|---|---|
| Each companion has five paid Titan Blood ranks, costing 15 Blood. | Starts at rank 1. The purchase guard caps rank at 5, and the actual spend is `SuperGiftPoints` (Ambrosia). Only four entries of the five-entry table are used, costing **1+2+3+4 = 10 Ambrosia**. `Scripts/AwardMenuScripts.lua:777`, `Scripts/AwardMenuScripts.lua:801`, `Scripts/GiftData.lua:74`. |
| The Styx Anvil costs 650 because its shop entry sets an override. | 650 is present in the offer table, but the generic consumable spawn branch discards that field and uses the Anvil base data, **275** (inferred from the installed path). Verify the price tag live. `Scripts/StoreData.lua:159`, `Scripts/StoreScripts.lua:439`, `Scripts/ConsumableData.lua:1050`. |
| The Acorn can go on in the pre-boss corridor. | The work order places racks in **post-boss** transition rooms. The last normal chance to equip Acorn for Hades is between Champions and Styx. `Scripts/RoomDataTartarus.lua:651`, `Scripts/RoomDataAsphodel.lua:556`, `Scripts/RoomDataElysium.lua:781`. |
| Gate Hidden rewards and Chaos gates with the same HP rule, and rank biome exits beneath ordinary rewards. | `Hidden` is a curse-suppressed reward on an ordinary exit. Chaos HP cost applies to the separately drawn gate and biome exits have their own glyph. Retain mandatory progression, including hidden-only doors and the open Hades route after the Sack. `Scripts/RoomPresentation.lua:1603`, `Scripts/ObstacleData.lua:347`, `Scripts/ObstacleData.lua:2366`, `Scripts/Interactables.lua:1184`. |
| Door table covers normal resource families and legacy aliases. | Cover four enhanced strings, three super-meta bounty strings and the heal fallback as well. Apply enhanced effects only through visible cues or remembered purchases. For Devotion use the two drawn encounter god fields. `Scripts/LootData.lua:20581`, `Scripts/LootData.lua:20730`, `Scripts/RunManager.lua:1610`, `Scripts/RoomPresentation.lua:1615`. |
| Ordinary hammers/Hermes require three clears and the effect of Nectar's biome check on chamber rooms is unknown. | These store entries require three **completed attempts**. The Nectar door entry has no biome check, and its generic reward spawn creates the consumable directly. The shop's eligibility path checks the consumable's `RequiredBiomes`. `Scripts/LootData.lua:20719`, `Scripts/LootData.lua:20929`, `Scripts/LootData.lua:20949`, `Scripts/RunManager.lua:1836`, `Scripts/RoomEvents.lua:1473`, `Scripts/StoreScripts.lua:284`, `Scripts/ConsumableData.lua:159`. |
| Boiling Blood stacking and the Spearpoint cooldown were open questions. | Boiling Blood checks for at least one external stored stone and applies one modifier. Spearpoint delegates to `ShieldBarrier`, whose weapon data sets **7 s**. `Scripts/Combat.lua:553`, `Scripts/TraitData.lua:18098`, `Game/Weapons/PlayerWeapons.sjson:5220`. |
| High Confidence starts at 80% inclusive. | The damage modifier uses a strict comparison, so exactly 80% falls outside. `Scripts/Combat.lua:518`. |
| Spend on Thick Skin through rank 5 and Infernal Soul 2 before Death Defiance 2. | **Policy judgement (inferred).** Stop at Thick Skin 3 when repeated attempts use all pips, then save for the 500-Darkness revive. With rank-1 Collar and no Hearts, a 50% revive at 90 max HP brings about 45 HP on use. Three more Thick Skin ranks add 15 max HP and about 7.5 HP per red revive. Frequent single-room deaths strengthen the case for the extra pip. `Scripts/MetaUpgradeData.lua:11`, `Scripts/MetaUpgradeData.lua:404`, `Scripts/RunManager.lua:48`. |
| Buy power first in shop and rank up a Shop door when Obols are under 100. | **Policy judgement (inferred).** An affordable heal can outrank offensive items when HP is low, while a poor shop can still skip combat. A heal costs 50 if stocked, Heart 125 and ordinary visible boon 150. Distinguish safe passage from purchasing power. `Scripts/StoreData.lua:80`, `Scripts/ConsumableData.lua:602`, `Scripts/ConsumableData.lua:650`, `Scripts/ConsumableData.lua:1588`. |
