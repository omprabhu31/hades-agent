# Boons and god upgrades

## 1. Scope and sources

- First Hades, Steam macOS build. Target is a Stygian Blade escape at Heat 0 without God Mode. Values apply to this installed build unless labelled as wiki figures or inferences.
- Wiki inputs are the local `Boons`, `Duo_Boons`, `Legendary_Boons`, `Pom_of_Power`, `Chaos_Gate`, `Keepsakes`, `Mirror_of_Night`, `Stygian_Blade` and first-game `*_Boons_Hades` pages. The core-boon table uses the wiki's Common card values, checked against the named Lua records for the main decisions. Alternative weapon casts are out of scope for scoring.
- Ground truth is `Scripts/LootData.lua` for the offer pools, `Scripts/TraitData.lua` for effect and rarity definitions, `Scripts/TraitScripts.lua` and `Scripts/UpgradeChoice.lua` for eligibility and card handling, and `Scripts/RunManager.lua` and `Scripts/RoomManager.lua` for reward generation. `Game/Projectiles/PlayerProjectiles.sjson` gives engine effect and projectile definitions. `Game/Text/en/HelpText.en.sjson` links internal identifiers to displayed text.
- Project sources are `AGENTS.md`, `README.md`, `docs/plan.md`, `docs/game_state_reference.md`, `mod/AgentBridge.lua`, and the macro and combat code. Menu observations come from existing local logs. All recommendations and score weights below are inferred. No live play was used.

## 2. Facts

### 2.1 Pool eligibility and encounter rules

| Source | Entry into the pool | Evidence for the training save |
| --- | --- | --- |
| Athena, Ares, Artemis, Dionysus | No general completed-run gate in their loot records. Opening rooms can force tutorial rewards. | All four have appeared in recorded boon menus. `Scripts/LootData.lua:1882,3899,7602,9430`. |
| Zeus, Aphrodite, Poseidon | At least 1 completed run, including a failed attempt. | All three have appeared. `Scripts/LootData.lua:39,5899,11295`. |
| Demeter | Requires having seen room `D_Boss01`. The gate is reaching the final boss room. | Unavailable at the documented pre-Megaera checkpoint (inferred). The logs checked have no Demeter card. `Scripts/LootData.lua:13351`. |
| Hermes | The forced introduction requires the seven other first-pickup lines, excluding Demeter. Ordinary Run Progress Hermes rewards have their own gate of 3 completed runs and depth 13. | `live015` recorded a Hermes menu at depth 1, consistent with the forced introduction (inferred). `Scripts/LootData.lua:15366,15384,20944`, `Scripts/RoomDataTartarus.lua:1815`. |
| Chaos | Secret-room reward `TrialUpgrade`. Natural gates have biome-specific prerequisites, including Hermes' introduction in Tartarus. | `live015` recorded a Chaos menu at depth 2. `Scripts/LootData.lua:18109,20574`, `Scripts/RoomDataTartarus.lua:14`. |

- Existing `eval1` menus establish Athena, Aphrodite, Ares, Artemis, Poseidon and Zeus. Existing `live015` menus add Dionysus and Hermes. These are observations across runs. Each run's pool develops as the player chooses gods.
- Normal core-god sampling checks the union of already interacted gods and gods excluded for sibling door offers. At 4, it samples from the run's interacted gods. Hermes and Chaos have `GodLoot = false` and use separate sources. A keepsake or scripted reward can explicitly supply another god. `Scripts/RunManager.lua:473,1493,1629,1685,1710`.
- The normal Hermes room-reward requirement passes `RequiredMaxHermesUpgrades = 1`. The eligibility code also counts the pending Hermes room against that limit. Shop and scripted sources have their own conditions. Treat Hermes as a separate reward channel. `Scripts/LootData.lua:20944`, `Scripts/RunManager.lua:5201`.
- Two-god trials use `Devotion`, require at least two interacted gods in the run and are gated from depth 5 and 3 completed runs. The rejected god adds danger to the fight. Duo traits explicitly reject `Devotion` as the reward type. Chaos's internal name `TrialUpgrade` refers to its curse/blessing screen. `Scripts/LootData.lua:20954`, `Scripts/RunManager.lua:497`, `Scripts/TraitData.lua:83`.

### 2.2 Core slots, rarity and magnitude

- One exclusive boon each for Attack (`Melee`), Special (`Secondary`), Cast (`Ranged`), Dash (`Rush`) and Call (`Shout`). New cards favour unoccupied priority slots. A Call can appear outside that priority list. Up to 3 choices at Heat 0, with fewer if generation runs out of eligible candidates. `Scripts/UpgradeChoice.lua:119,629,696`, `Scripts/TraitScripts.lua:1538,1557`.
- Exchanges preserve the existing level and ordinarily take Common → Rare → Epic → Heroic. The old boon and its active effects are removed. The run's default replacement-roll parameter is 10% once it meets the 2-completed-run rarity gate, with eligible replacements also used to fill empty menu places. Exclusive Access changes the exchange table. The card displays the sacrifice. `Scripts/HeroData.lua:148`, `Scripts/UpgradeChoice.lua:175,310,610,667,888`, `Scripts/TraitScripts.lua:1559,1708`, `Scripts/TraitData.lua:34861`.
- Common, Rare, Epic and Heroic are ordinary tiers. The usual `ShopTier1Trait` magnitude factors are 1, 1.3–1.5, 1.8–2.0 and 2.3–2.5. Tier 2 has Epic 2.0–2.5 and Heroic 2.5–2.7. Numerous properties override these factors. For percentage damage traits using `SourceIsMultiplier`, scale the bonus above 1.0, e.g. Rare Heartbreak Strike typically adds 65–75% damage (inferred calculation). `Scripts/TraitData.lua:14,42,7617`, `Scripts/TraitScripts.lua:355,379`.
- Legendary and Duo share internal `Legendary` rarity, with distinct presentation and eligibility. The base normal-boon rarity roll parameters after the gate are Rare 10%, Epic 5%, Legendary 12%. The Hermes table is 6%, 3%, 1%. They are conditional generation parameters, so they cannot be interpreted as independent card frequencies or added into menu odds. Room overrides, eligibility and rerolls change outcomes. `Scripts/HeroData.lua:148`, `Scripts/RoomManager.lua:2710`, `Scripts/TraitScripts.lua:1647,1678`, `Scripts/UpgradeChoice.lua:192`.
- Miniboss, Erebus and premium Styx offers can use rarity overrides. A Tartarus elite example sets Rare 1.0, Epic 0.25 and Legendary 0.10. Read the displayed tier when scoring. `Scripts/RoomDataTartarus.lua:826`, `Scripts/RoomManager.lua:2727`. Erebus access requires Heat and is outside the target.
- Mirror choices affecting rarity are Olympian Favor (+1 point to the Rare roll per rank, max 40), Gods' Pride (+1 point Epic per rank, max 20) and its alternate Gods' Legacy (+1 point Legendary/Duo per rank, max 10). Eurydice's Ambrosia Delight upgrades existing rarities. Refreshing Nectar and Yarn of Ariadne boost future offers. Rare Crop temporarily resets chosen boons, then improves rarity over fights. `Scripts/MetaUpgradeData.lua:489–522`, `Scripts/RoomManager.lua:2739`, `Scripts/TraitData.lua:14766,20083,20098`, `Scripts/TraitScripts.lua:2253`.

| God | Attack at Common | Special at Common | Cast at Common | Dash at Common | Call at Common | Lua trait starts in slot order |
| --- | --- | --- | --- | --- | --- | --- |
| Athena | Divine Strike +40%, Deflect | Divine Flourish +60%, Deflect | Phalanx Shot 85, Deflect | Divine Dash 10, Deflect | Athena's Aid 1.5 s Impervious/Deflect per stock | `TraitData.lua:1901,2449,2736,2850,3099` |
| Aphrodite | Heartbreak Strike +50%, Weak | Heartbreak Flourish +80%, Weak | Crush Shot 90, short range, Weak | Passion Dash 20, Weak at destination | Aphrodite's Aid seeks and charms, with 2,500 damage on full gauge | `TraitData.lua:7617,8115,8405,8903,9018` |
| Ares | Curse of Agony 50 Doom | Curse of Pain 60 Doom | Slicing Shot 20 per Rift hit | Blade Dash 10 per Rift hit at dash origin | Ares' Aid 30 per Rift hit, Impervious | `TraitData.lua:9492,9988,10303,10383,10466` |
| Artemis | Deadly Strike +20%, 15% crit | Deadly Flourish +40%, 20% crit | True Shot 70, 10% crit, seeking | Hunter Dash +50% dash-strike damage | Artemis' Aid 100 per arrow with extra arrows on a full gauge | `TraitData.lua:5612,6102,6409,6521,6719` |
| Dionysus | Drunken Strike 4 per Hangover stack/tick | Drunken Flourish 5 per stack/tick | Trippy Shot 100, leaves Festive Fog | Drunken Dash 2 per stack/tick | Dionysus' Aid 15 per stack/tick | `TraitData.lua:11889,12395,12679,12918,13143` |
| Poseidon | Tempest Strike +30%, knock-away | Tempest Flourish +70%, knock-away | Flood Shot 60, area knock-away | Tidal Dash 35, area knock-away | Poseidon's Aid 250 on impact, Impervious movement | `TraitData.lua:3458,4052,4480,4599,4699` |
| Zeus | Lightning Strike 10 chain damage | Thunder Flourish 30 bolt damage | Electric Shot 60, chaining | Thunder Dash 10 bolt damage | Zeus' Aid 50 per bolt on nearby foes | `TraitData.lua:763,1246,1481,1718,1793` |
| Demeter | Frost Strike +40%, Chill | Frost Flourish +60%, Chill | Crystal Beam 8 per 0.2 s, placed beam | Mistral Dash 15, Chill gust | Demeter's Aid 10 per hit, Chill storm | `TraitData.lua:13391,13920,14170,14416,14507` |

- The Blade's physical slot includes the normal combo and dash strike through its linked weapons. The Special and Dash are separate. Common Deadly Strike has +20% weapon damage and 15% chance of a 3× crit, or about +56% expected damage before other modifiers (inferred calculation). Only the weapon bonus scales with ordinary rarity. `Scripts/WeaponSets.lua:141`, `Scripts/UpgradeManager.lua:77`, `Scripts/TraitData.lua:5612`, `Game/Projectiles/PlayerProjectiles.sjson:9`.

A scripted introductory reward can force an Epic Poseidon's Aid even if the build has no regular Call. Its rarity is an offer property. The current combat action space has no Call action. `Scripts/RoomDataTartarus.lua:1825`, `agent/env/actions.py:11`.

### 2.3 Curses and support worth recognising

| Mechanic | Baseline and practical effect | Source |
| --- | --- | --- |
| Weak | Affected foe deals 30% less damage for 4 s. Broken Resolve adds reduction, Empty Inside extends duration, and Sweet Surrender adds damage dealt to Weak foes. | `Game/Projectiles/PlayerProjectiles.sjson:66`, `Scripts/TraitData.lua:9107`, `Scripts/LootData.lua:5908` |
| Deflect | Athena moves can reflect eligible projectiles during their active intervals. Divine Dash's +10/12/14/16 damage scales separately from the defensive ability. Bronze Skin reduces non-trap damage 5/7.5/10/12.5%. Sure Footing reduces trap damage 60/75/90/about 95%. | `Scripts/TraitData.lua:1901,2850,3167,3215` |
| Athena recovery | Deathless Stand and Last Stand each try to refill an existing pip. At capacity they still add their respective future invulnerability/heal effect. Both need an eligible Athena core boon and at least one maximum pip. | `Scripts/ConsumableData.lua:1749,1770`, `Scripts/Combat.lua:1391`, `Scripts/TraitData.lua:3262,3300` |
| Doom | Default hit after 1.1 s. Subsequent plain hits do not add more independent Doom instances. Dire Misfortune adds damage from repeated applications, and Impending Doom raises damage with a longer delay. | `Game/Projectiles/PlayerProjectiles.sjson:139`, `Scripts/LootData.lua:1904` |
| Hangover | 5 stacks, ticks every 0.5 s, base duration 4 s. Stacking two providers can overwrite stronger stacks (wiki). Prioritise one repeatable applier and test the weaker-source interaction live. Low Tolerance raises the cap by 3 on Weak foes. | `Game/Projectiles/PlayerProjectiles.sjson:157`, `Scripts/TraitData.lua:35084` |
| Chill | 8 s, up to 10 stacks. The engine effect sets `ElapsedTimeMultiplier = 0.96`. The resulting slow curve across stacks needs a live check. Arctic Blast rewards hitting the stack cap. Glacial Glare enables Chill on Crystal Beam and extends the beam. | `Game/Projectiles/PlayerProjectiles.sjson:45`, `Scripts/LootData.lua:13359` |
| Mark and crits | Artemis's core cards carry their own crit chance. Pressure Points adds generic crit chance (2% Common), and Hunter's Mark transfers an elevated crit target after a crit. Clean Kill adds critical damage. | `Scripts/TraitData.lua:5612,6102,7161,7258` |
| Jolted | Static Discharge adds an on-attack penalty to lightning targets (60 damage at Common). Splitting Bolt needs Storm Lightning, High Voltage or Double Strike. | `Zeus_Boons_Hades.wiki`, `Scripts/LootData.lua:45–128` |
| Ruptured | Razor Shoals adds movement-based damage to Poseidon knock-away. Walls make Typhoon's Fury/Breaking Wave valuable. Wave Pounding explicitly raises damage against bosses. | `Scripts/LootData.lua:11304–11355`, `Scripts/TraitData.lua:4934` |
| Damage floor | After Party raises HP to a floor after clearing an encounter, about 30/40/50/60% by rarity. Positive Outlook gives 10/15/20/25% resistance below 40% HP. Strong Drink makes later fountains full heals and adds 3/4/5/6% damage per fountain taken with it (wiki values). | `Scripts/TraitData.lua:13332,18675,11789`, `Scripts/RoomManager.lua:3603` |
| Passive health | Life Affirmation improves later max-HP chamber rewards (+30% Common). Different League gives proximity protection (10% Common, threshold 400 world units). Premium Vintage gives Nectar and max HP, including 20 max HP per Nectar at Common. | `Scripts/TraitData.lua:5392,9382`, `Scripts/ConsumableData.lua:1693`, `Dionysus_Boons_Hades.wiki` |

- Privileged Status gives +20% per rank when the target has at least two qualifying curses, up to +40% at rank two. Family Favorite is the alternate and gives +2.5% per qualifying distinct god per rank, up to +5% per god. Two equipped sources are only useful for Privileged Status when both are applied to the same target (inferred). `Scripts/MetaUpgradeData.lua:362–397`, `Scripts/UpgradeManager.lua:436`, `Scripts/Combat.lua:546`.

### 2.4 Hermes and Chaos

| Hermes card | Common / Rare / Epic / Heroic or effect | Why it matters |
| --- | --- | --- |
| Greater Evasion (`DodgeChanceTrait`) | 10/15/20/25% dodge | Passive, retains value with the current action policy. `Scripts/TraitData.lua:15560`. |
| Greatest Reflex (`BonusDashTrait`) | +1/2/3/4 consecutive dashes | Requires using the extra dashes well. `Scripts/TraitData.lua:15317`. |
| Hyper Sprint (`RushSpeedBoostTrait`) | 0.5/0.6/0.7/0.9 s of doubled move speed and Sturdy, with incoming damage ×0.7 at Common | Post-dash exit and Rush Delivery synergy. `Scripts/TraitData.lua:15711,15782`. |
| Quick Recovery (`RushRallyTrait`) | Recovers 30/40/50/60% of recent HP loss on a timely dash | A good fit for post-hit response if the current distance gate is widened. `Scripts/TraitData.lua:15882`. |
| Greater Haste (`MoveSpeedTrait`) | +20/+29.6/+40.4/+50% unrounded (inferred from 1.2 × rarity factor) | Check displayed rounding and wall overshoot on clips. `Scripts/TraitData.lua:15839`. |
| Swift Strike / Swift Flourish / Flurry Cast | Typical card boosts +10/20/30/40% Attack or Special and +20/40/60/80% Cast (wiki values). Swift Strike has weapon-specific property changes. | Input cadence and weapon animation can limit realised gain. `Scripts/TraitData.lua:16357,16699,15600`. |
| Quick Favor / Second Wind | Passive Call gauge generation / movement and dodge after Call | Upgrade only with Call activation. `Scripts/TraitData.lua:17077,15216`. |
| Quick Reload / Auto Reload | Earlier dislodge with Infernal Soul / faster ammunition regeneration with Stygian Soul | Value depends on Cast use and visible ammo availability. `Scripts/TraitData.lua:7107,7058`. |
| Side Hustle / Rush Delivery | +10/13/16/19 Obol per chamber (wiki) / bonus movement speed contributes to damage | Side Hustle needs remaining rooms and shop use. Rush Delivery needs a speed source. `Scripts/LootData.lua:15388,15392`. |
| Greater Recall / Bad News | Automatic crystal retrieval / +50% damage to foes with no stored ammo under this script | Separate Legendary choices and Mirror gates. See §2.5. |

- Chaos doors take `ceil(20 + 0.2 × depth)` HP by default. The game blocks entry at HP ≤ cost. Cosmic Egg sets the multiplier to zero and boosts Chaos rarity. Natural gate base rates are 15%, 7.5%, 5% and 0% by region, with 10 rooms since last gate in Tartarus and 8 in other listed biomes. Light of Ixion and scripted rooms can override regular eligibility. `Scripts/HeroData.lua:74`, `Scripts/Interactables.lua:1184`, `Scripts/RoomManager.lua:1827,5775`, `Scripts/TraitData.lua:19540`, `Scripts/RoomDataTartarus.lua:14`, `Scripts/RoomDataAsphodel.lua:15`, `Scripts/RoomDataElysium.lua:14`, `Scripts/RoomDataStyx.lua:14`.
- Chaos generates paired cards. Usually a curse lasts 3–4 encounters, and Enshrouded counts 4–5 chambers. Blessings normally have Common/Rare/Epic magnitude factors of 1/1.5/2. Grasp stays at +1 ammo. The Legendary Defiance raises pip capacity and adds a 50%-HP pip after its curse expires. `Scripts/TraitData.lua:110,42492,42812,43060`, `Scripts/TraitScripts.lua:1503`.

| Blessing | Common value or scope | Priority for this Blade |
| --- | --- | --- |
| Strike / Shot / Flourish / Lunge | +30–40% Attack / +30–40% Cast / +30–60% Special / +40–60% dash-strike | Strike and Shot fit current inputs. The others depend on action support. `Scripts/TraitData.lua:42733,42753,43085,43105`, wiki. |
| Soul / Grasp / Defiance | +30–40 max HP / +1 Cast ammo / +1 Death Defiance capacity and charge | High even when behind on core damage. `Scripts/TraitData.lua:42812,42852,43060`. |
| Ambush / Assault | +60–80% backstab with Shadow Presence / +30–50% against undamaged foes with Fiery Presence | Conditional on the displayed Mirror choice and execution. `Scripts/TraitData.lua:42772,42791`. |
| Favor / Affluence / Eclipse | +11–20 points Rare roll / +30–50% Obol / +75–100% Darkness and Gemstones (wiki) | Early follow-up offers / shop-funded power / permanent progression. `Scripts/TraitData.lua:42873,42919,42962`. |

| Curse | Risk to this agent |
| --- | --- |
| Maimed / Flayed / Addled | 3–5 HP per Attack / Special / Cast respectively (wiki). Maimed is particularly costly. Flayed is cheap for the existing heuristic (inferred). `Scripts/TraitData.lua:42640,42663,42687`. |
| Atrophic / Excruciating / Abyssal | Lose 25–49 max HP / take 20–50% more damage / amplify trap damage. Prefer the script's visible multiplier for Abyssal (3–5× total, §2.8). `Scripts/TraitData.lua:42506,42533,42557`. |
| Slothful / Halting / Slippery | Reduced move speed / dash range / blocks dropped-crystal recovery for 10–15 s. Cost depends on the actions that keep the hero alive. `Scripts/TraitData.lua:42479,42578,42599`. |
| Caustic / Roiling | Death bombs / more spawns. More hazard exposure hurts the current melee agent. `Scripts/TraitData.lua:42460,42619`. |
| Pauper's / Enshrouded | Obol gain blocked / future door rewards hidden. The macro must rank only available icons. `Scripts/TraitData.lua:42472,42492`. |

### 2.5 Legendary prerequisites

| Card | Direct gate besides availability | Useful effect |
| --- | --- | --- |
| Unhealthy Fixation | One Weak core plus Empty Inside, Sweet Surrender or Broken Resolve. `Scripts/LootData.lua:5923`. | 15% Charm chance on Weak applications. |
| Vicious Cycle | Black Metal or Engulfing Vortex. `Scripts/LootData.lua:1971`. | Rift damage rises by 2 per consecutive hit. |
| Fully Loaded | Any two of Support Fire, Pressure Points and Exit Wounds. `Scripts/LootData.lua:4010`. | +2 Cast ammo. |
| Divine Protection | Brilliant Riposte, whose direct gate is a qualifying Deflect source. `Scripts/LootData.lua:9460,9520`. | Cancels one hit. Barrier returns after 20 s. |
| Winter Harvest | Two of Killing Freeze, Ravenous Will and Arctic Blast. `Scripts/LootData.lua:13374` and `Scripts/TraitData.lua:15139`. | Executes Chill-affected targets at the 10% health threshold and damages nearby targets. |
| Black Out | Trippy Shot or Flare plus one Hangover applier. `Scripts/LootData.lua:7673`. | +60% damage against Hungover foes in Fog. |
| Splitting Bolt | Storm Lightning, High Voltage or Double Strike. `Scripts/LootData.lua:121`. | Extra lightning burst, 40 damage. |
| Second Wave | A qualifying knock-away core plus Breaking Wave or Typhoon's Fury. `Scripts/LootData.lua:11348`. | Repeat boon knock-away, especially useful at walls. |
| Huge Catch | Two of Ocean's Bounty, the Sunken Treasure pickup trait and Conch Shell. There is also a forced introduction. `Scripts/LootData.lua:11339`, `Scripts/RoomDataTartarus.lua:1864–1893`. | Fishing only, so score near zero for a clear. |
| Greater Recall | Infernal Soul plus Flurry Cast, Quick Reload or equipped Lambent Plume. `Scripts/LootData.lua:15396`, `Scripts/TraitData.lua:15291`. | Automatically returns dropped ammunition. |
| Bad News | Stygian Soul plus Auto Reload or equipped Lambent Plume. `Scripts/LootData.lua:15400`, `Scripts/TraitData.lua:7037`. | Damage modifier 1.5 against targets with no stored ammunition, including non-Cast damage in the script. `Scripts/Combat.lua:564`. |
| Defiance | One matured qualifying Chaos blessing. `Scripts/TraitData.lua:43060`. | One extra revive after the attached curse ends. |

### 2.6 Duo prerequisites and applications

The 28 first-game pairs are below. Gate cells highlight the decisive requirement and exceptions for Sword. Where a cell says “core”, use the exact allowed set on the cited line. Dash and Cast are often omitted. Both sides need a qualifying boon unless the link itself says otherwise. Check trait-level restrictions as well as the linked sets. `Scripts/UpgradeChoice.lua:768,857`.

| Pair | Duo | Gate or condition | Effect on a Blade run (inferred) |
| --- | --- | --- | --- |
| Aphrodite + Ares | Curse of Longing | Weak core + Doom Attack/Special. `LootData.lua:5931` | Extra Doom ticks at half the previous hit, useful for hit-and-retreat. |
| Aphrodite + Artemis | Heart Rend | Weak core + Deadly Strike/Flourish or True Shot. `LootData.lua:3994` | +150 percentage points crit damage on Weak foes, best when both effects hit the same target. |
| Aphrodite + Athena | Parting Shot | Qualifying cores from both. `LootData.lua:9472` | Cast receives backstab bonuses, including +35% backstab from the Duo. |
| Aphrodite + Demeter | Cold Embrace | Crystal Beam + Aphrodite core set. Excludes Crystal Clarity. `LootData.lua:5947` | Beams aim at Zagreus. Repositioning becomes part of aiming. |
| Aphrodite + Dionysus | Low Tolerance | Weak core + Hangover core. `LootData.lua:7641` | 8 stacks on Weak targets, good for repeated Attack. |
| Aphrodite + Poseidon | Sweet Nectar | Qualifying core from each. `LootData.lua:5971` | +1 level per Pom, which benefits a focused build with several Poms ahead. |
| Aphrodite + Zeus | Smoldering Air | Qualifying core from each plus a Call slot. `LootData.lua:89`, `TraitData.lua:36168` | 1 gauge point/0.2 s, 25% cap, useful with regular partial Calls. |
| Ares + Artemis | Hunting Blades | Slicing Shot + Artemis Strike, Flourish, Dash or Aid. `LootData.lua:3962` | Seeking rifts let the agent cast and disengage. |
| Ares + Athena | Merciful End | Doom Attack/Special + Divine Strike/Flourish. `LootData.lua:1930` | Deflecting hit triggers Doom with +40. Divine Dash can trigger it after acquisition. `TraitData.lua:34747`. |
| Ares + Demeter | Freezing Vortex | Slicing Shot + qualifying Chill core. Excludes Hunting Blades. `LootData.lua:1955` | Smaller, slower Chill rifts favour stationary targets. |
| Ares + Dionysus | Curse of Nausea | Hangover source + Doom Strike, Flourish or revenge. `LootData.lua:1963` | Tick interval 0.50 → 0.35 s. |
| Ares + Poseidon | Curse of Drowning | Flood Shot + qualifying Ares core. Conflicts with Blizzard Shot and Mirage Shot. `LootData.lua:1975` | Three close pulses. Short Cast range needs a different policy. |
| Ares + Zeus | Vengeful Mood | Qualifying cores from both. `LootData.lua:1946` | Revenge effects also trigger periodically. Value rises with an active revenge effect. |
| Artemis + Athena | Deadly Reversal | Divine Strike/Flourish + qualifying Artemis core. `LootData.lua:3978` | Brief crit window after a deflection, so value depends on actual deflections. |
| Artemis + Demeter | Crystal Clarity | Crystal Beam + Artemis Strike, Flourish, Dash or Aid. `LootData.lua:4002` | Faster tracking and stronger Beam. |
| Artemis + Dionysus | Splitting Headache | Hangover source + Artemis Strike, Flourish, Shot or Aid. `LootData.lua:3954` | Adds crit chance per Hangover stack. |
| Artemis + Poseidon | Mirage Shot | Artemis Strike, Flourish, Shot or Aid + qualifying Poseidon core. `LootData.lua:3986` | Second projectile at 30% strength on standard Blade, rewarding frequent Cast use. |
| Artemis + Zeus | Lightning Rod | Qualifying cores from both and Infernal Soul. `LootData.lua:3970`, `TraitData.lua:13098` | Dropped crystals can deal 70 lightning damage at 1 s intervals within the configured 900-unit range. Leave them only while the damage beats using their Cast again. |
| Athena + Demeter | Stubborn Roots | Qualifying cores and at least one maximum pip. `LootData.lua:9496`, `TraitData.lua:36053` | Heals 1 HP/0.8 s when no lives remain. |
| Athena + Dionysus | Calculated Risk | Both core sets exclude Cast. `LootData.lua:9488` | Slows enemy projectiles and increases response time. |
| Athena + Poseidon | Unshakable Mettle | Qualifying cores from both with both Dash boons excluded. `LootData.lua:9504` | Stun immunity and 10% boss damage reduction. |
| Athena + Zeus | Lightning Phalanx | Phalanx Shot + Zeus Attack, Special, Dash or Aid. `LootData.lua:9512` | Cast bounces, helping against crowds. |
| Demeter + Dionysus | Ice Wine | Trippy Shot + qualifying Demeter core. `LootData.lua:13423` | Converts Fog cast into a faster Chill blast. |
| Demeter + Poseidon | Blizzard Shot | Flood Shot + qualifying Demeter core. `LootData.lua:13415` | Slow piercing ice projectile. Recalculate Cast geometry. |
| Demeter + Zeus | Cold Fusion | Static Discharge + qualifying Demeter core. `LootData.lua:13431` | Jolted persists through enemy attacks for its extended window. |
| Dionysus + Poseidon | Exclusive Access | Qualifying cores from both. `LootData.lua:7657` | Epic roll raised by 100 percentage points, meaningful mainly with future ordinary god offers. |
| Dionysus + Zeus | Scintillating Feast | Trippy Shot + Zeus Strike, Flourish, Dash or Aid. `LootData.lua:7665` | Lightning in Fog continues dealing damage while backing away. |
| Poseidon + Zeus | Sea Storm | Qualifying cores, with Tidal Dash excluded as an entry prerequisite. `LootData.lua:97,11372` | Lightning on qualifying knock-away hits. Check Dash proc separately. |

### 2.7 Poms, Fated Persuasion and keepsakes

| Mechanic | Script behaviour |
| --- | --- |
| Pom | Normally +1 level on a selected eligible boon, up to three cards. An enhanced Pom grants +2. A regular shop Pom is 100 Obol, boosted Styx Pom 300. Pom Slice is 50 and picks randomly. Sweet Nectar adds a level, including random-stack shop effects. `Scripts/RoomManager.lua:2666`, `Scripts/RoomData.lua:327`, `Scripts/RoomDataStyx.lua:77`, `Scripts/ConsumableData.lua:968,1627,1641`, `Scripts/TraitScripts.lua:2244`. |
| Eligible Pom cards | The candidate list uses permanent god traits. The normal StackUpgrade menu is forced Common and filters by legal rarities. Duo and Legendary lack a Common tier. Hermes and Chaos are outside the core god trait filter. Some support effects lack a meaningful level increment. Use visible cards and deltas. `Scripts/TraitScripts.lua:1441,1483,1613,1680,1724`, `Scripts/HeroData.lua:166`, `Scripts/TraitData.lua:70,83`. |
| Spare Wealth | Empty offers become a visible cash card. Its script base is 100 Obol with a 0.05 depth factor, giving 115 at depth 3 (inferred calculation). `Scripts/UpgradeChoice.lua:107`, `Scripts/ConsumableData.lua:504`, `Scripts/TraitScripts.lua:360`, `Scripts/Interactables.lua:1196`. |
| Level scaling | A duplicate property's incremental scale uses its own coefficient, diminishing factor (default 0.7) and floor (default 0.1). E.g. first Heartbreak Strike Pom typically adds 20 percentage points at Common, and first Divine Dash Pom adds 6 damage (inferred arithmetic). A later rarity change can affect the bonus. Read the card's preview instead of assuming all levels or rarities are comparable. `Scripts/TraitData.lua:1,2916,7617`, `Scripts/TraitScripts.lua:389,440`. |
| Fated Persuasion | Mirror ranks grant 1 charge each, at 1,000/2,000/3,000/4,000 Darkness. Normal first boon-panel reroll costs 1, then 2, 3, etc. on that same loot object. The ordinary generator excludes one randomly chosen prior item. Other cards may recur. Chaos uses a separate generator without the exclusion argument. Hammer rerolls are disabled. Fated Authority is the alternative and rerolls room rewards. `Scripts/MetaUpgradeData.lua:546,559,915`, `Scripts/UpgradeChoice.lua:487,589`, `Scripts/TraitScripts.lua:1551`, `Scripts/Interactables.lua:1301`. |
| Olympian keepsakes | Zeus Thunder Signet, Poseidon Conch Shell, Athena Owl Pendant, Aphrodite Eternal Rose, Artemis Adamant Arrowhead, Ares Blood-Filled Vial, Dionysus Overflowing Cup, Demeter Frostbitten Horn. The selected keepsake can force its god on an eligible room Boon offer. Its one use is consumed on matching non-shop loot creation. The matching god's rarity boosts are separate. Rare gains 10/15/20 percentage points by keepsake rank. Epic and Legendary each gain a flat 10 points while it is equipped. `Scripts/TraitData.lua:19260–19538`, `Scripts/RunManager.lua:473`, `Scripts/RoomManager.lua:2651,2748`. |
| Keepsakes outside the core pool | Cosmic Egg waives Chaos HP cost and boosts rarity. Lambent Plume grants speed/dodge for quick clears and participates in Hermes Legendary eligibility. Neither forces its patron. First gifts and keepsake names are documented by their wiki pages and rack UI. `Scripts/TraitData.lua:19540`, `Scripts/LootData.lua:15396`. |

- The Egg's Rare roll bonus is +20/30/40 points by keepsake rank and its Epic roll bonus is +15 points. The Chaos generator separately admits Defiance by its single legal rarity and prerequisite. It does not use the standard Legendary roll. `Scripts/TraitData.lua:148,19540,43060`, `Scripts/TraitScripts.lua:1523–1531`.

### 2.8 Wiki differences and interpretation

1. `Pom_of_Power` says an empty menu grants a fixed 115 Obol. Installed data applies 5% of base per depth to a base of 100. Use the card if the value is drawn. `Scripts/ConsumableData.lua:504–514`, `Scripts/TraitScripts.lua:360–375`.
2. `Chaos_Gate` gives a six-attempt onset and an eight-chamber gap. The natural Tartarus check is Hermes introduction plus a minimum gap of ten, with dialogue exclusions and force paths. The Asphodel and Elysium gap is eight. `Scripts/RoomDataTartarus.lua:14–22`, `Scripts/RoomDataAsphodel.lua:15–21`, `Scripts/RoomManager.lua:5775–5791`.
3. `Chaos_Boons_Hades` describes Abyssal as +300–500% damage. The script sets an incoming trap multiplier of 3.0–5.0 and extracts a percentage delta, which is +200–400% (inferred arithmetic). Verify the actual numbers on a card. `Scripts/TraitData.lua:42533–42551`.
4. `Poseidon_Boons_Hades` labels Breaking Wave's 100/150/200/250 as stun duration. The values are base wall-slam blast damage, through `PoseidonCollisionBlast.DamageLow`. `Scripts/TraitData.lua:4934–4979`.
5. The `Legendary_Boons` overview describes a two-boon prerequisite broadly. Hermes can qualify via an equipped Lambent Plume plus the corresponding Mirror choice, and Huge Catch has a separate forced first offer. `Scripts/LootData.lua:15396–15403`, `Scripts/TraitData.lua:7037,15291`, `Scripts/RoomDataTartarus.lua:1864–1893`.
6. The `Duo_Boons` Smoldering Air row lists two god sets. The installed trait also checks that a Call is slotted and excludes Hades' Call. `Scripts/LootData.lua:89–95`, `Scripts/TraitData.lua:36168–36182`.
7. `Boons` describes one tier per exchange generally. Exclusive Access sends Common or Rare directly to Epic and Epic to Heroic. The wiki's guarantee for the next god boon also simplifies the forcing path. Source, preassigned reward and shop status matter. `Scripts/TraitData.lua:34861`, `Scripts/UpgradeChoice.lua:610`, `Scripts/RunManager.lua:473–496`, `Scripts/RoomManager.lua:2651–2662`.
8. The `Chaos_Boons_Hades` Common listings for Ambush, Assault and Lunge give +40–60%, +30–40% and +30–60% respectively. Script bases give +60–80%, +30–50% and +40–60%. `Scripts/TraitData.lua:42772–42805,43105–43121`.
9. `Pom_of_Power` describes Hangover as +1 damage per level across the board. Common Drunken Strike's first extra stack of the trait adds 4 × 0.40, rounded to +2 per tick per Hangover stack. Later Common increments round to +1 (inferred calculation). The source for each Hangover move needs its own formula. `Scripts/TraitData.lua:1–9,11925–11942`, `Scripts/TraitScripts.lua:440–458,491–502`.

## 3. For the agent

### 3a. Perception

| What a human sees | Current bridge | Narrow candidate for export |
| --- | --- | --- |
| Open reward screen, god emblem and cards | `obs.boonMenu.subject` gives the source. Options expose identifier, kind, rarity, locked flag, index and coordinates. `mod/AgentBridge.lua:278`. | Use existing `PurchaseButtonN` components and `KeepOpen` as readiness. Attach slot only if the label or effect text identifies it. Map an internal ID to a visible name. `Scripts/UpgradeChoice.lua:23,37,77,365,375`. |
| Full description and numbers | Current IDs identify the effect, but exact rolled values often differ at the same rarity. | Whitelist the displayed description variables passed into the actual title/description text boxes. Reuse the processed tooltip source from the UI. Avoid calling `GetProcessedTraitData` again because processing may sample random values. `Scripts/UpgradeChoice.lua:160–203,427–456`, `Scripts/TraitScripts.lua:259,370`. |
| Locked state and card class | `locked` is exported. Internal Legendary conflates Duo and Legendary. | Use the shown frame/label or a static mapping from a visible card identity. Confirm purchase buttons are still drawn when reading their data. `Scripts/UpgradeChoice.lua:290,357–395`. |
| Exchange sacrifice and retained level | The offered name and rarity are exported. The sacrifice and levels are missing. | Copy only the old displayed identity, rarity and visible level preview. Sources are the exchange icon and `TraitToReplace`, `OldRarity`, `tooltipData.Level`. `Scripts/UpgradeChoice.lua:175–184,310–351`. |
| Pom target and level change | Menu subject and trait name are exported. The rarity can be Common due to offer generation even when the owned boon has a different rarity. | Use `tooltipData.OldLevel/NewLevel` and just the formatted effect preview. Treat current boon rarity as its own input only if a rendered label or icon establishes it. `Scripts/UpgradeChoice.lua:185–190`. |
| Chaos's two-part title, restriction, duration and benefit | The bridge emits the processed curse name for a `TransformingTrait`. It omitted blessing identity and rarity in the recorded `live015` Chaos cards. | From each drawn button, map `UpgradeOptions[i].ItemName` and `.SecondaryItemName` to the title halves. Read `.Rarity` and the advertised downside, duration and blessing number only if rendered. Prefer reading the final displayed tooltip payload. `Scripts/UpgradeChoice.lua:238–267,279–287,427–456`. |
| Current boon tray | The mod already exports `hero.traits` when `obs.hud` is true. It filters `Hidden`, which alone does not establish that each record has a drawn icon. `mod/AgentBridge.lua:133–145`. | Gate compact entries by a live drawn `trait.AnchorId` and visible tray. Use the expanded tray's drawn icon/button rows only while that screen is open. Export `UI_TraitLevel` only when its text exists. Effect numbers require a rendered tooltip. `Scripts/UIScripts.lua:1265–1373,1462–1498,1570–1597`, `Scripts/TraitTrayScripts.lua:46,80,130`. |
| Filled/empty revive pips, ammo and Call gauge | Filled pip count, ammo and full/partial Call pips are exported when the HUD is on. The observation encoder includes the counts and pip fill. `mod/AgentBridge.lua:113–145`, `agent/env/observations.py:101–111`. | Read empty pip presence and types from drawn life-pip anchors and encode full gauge capacity from drawn meter anchors. Keep raw SuperMeter, hidden Call validity gates and future charge estimates off the policy. `docs/game_state_reference.md:102,129–142`. |
| Reroll affordance, price and charges | Lit doors export a reroll prompt flag. The choice panel does not export its reroll control. | Use the drawn `RerollPanel` control and `.Cost` when its price is shown, its affordability colour and, when visible, the HUD reroll count. `Scripts/UpgradeChoice.lua:487–530`, `Scripts/UIScripts.lua:684–732`. |
| Lit reward icons and Chaos portal | `doors` exports lit room rewards and visible god identifiers, with a hidden-reward branch. The bridge enumerates ordinary offered exits, so a separate Chaos portal needs validation. `mod/AgentBridge.lua:224–246`. | Use the gate's revealed object and drawn HP cost/prompt only. The spawning code holds `HealthCost` even before interaction. Check where the value is actually displayed before making it a policy input. `Scripts/RoomManager.lua:5598–5610`. |
| Enemy curse visuals | No explicit boon curse channels in the combat vector. | For Hangover use the displayed count attached to the `poisonstatus` anchor. Rupture has `rupturestatus`. Chill has a presentation hook with a stack argument (`Scripts/EventPresentation.lua:1039`). For Weak and Doom use their rendered effects or validate an equivalent render callback. Export icons/stacks as drawn, without unprinted timers. `Scripts/CombatPresentation.lua:251–300`, `Game/Projectiles/PlayerProjectiles.sjson:45,66,139,157`. |
| Gift and keepsake | House exports equipped keepsake if drawn, and rack options under the rack overlay. `mod/AgentBridge.lua:532–548`. Current macro automation targets Collar. | For acquiring a god keepsake use the current on-screen Nectar gift prompt and resource display. Confirm the rack card before trying to equip. Apply switching only on the actual regional rack UI after unlock. |
| Prerequisite list, if unlocked and opened | Core offer cards already determine what the agent may choose. The bridge has no boon Codex details. | A static mapping is enough for planning from recognised visible inventory. For an explicitly opened Codex list, use drawn buttons and prerequisite text. `Scripts/BoonInfoScreenScripts.lua:56,608–615`, `Scripts/CodexScripts.lua:740`. |

Audit note. `docs/game_state_reference.md:548` calls for button-gated offers, but describes blocked candidates as dropped. The installed game creates those buttons and draws them locked. The current bridge marks them unusable. Keep this behaviour and log an empty menu separately from a genuine set of only locked choices. `Scripts/UpgradeChoice.lua:290–301`.

### 3b. Decisions

#### First implementation using the displayed card identities

Use `choose_boon_option` after filtering locked choices. The current baseline presses Attack and Cast, and dashes only after recent damage and within 95 world units. It never selects Special even though that action exists, and the combat action space lacks Call. The main table assumes this baseline, with adjustments below for expanded action support. Use a static mapping from the internal ID reported for each drawn option to its card identity. The driver currently passes only the menu. Add visible tray and HUD context for the conditional refinements. `agent/policy/heuristic.py:14–22,53–81`, `agent/env/actions.py:11`, `agent/macro/rules.py:75–91`, `agent/macro/driver.py:101–107`.

All scoring rules are inferred.

1. Dispatch by subject. Ordinary god and Hermes screens use the table, Pom screens use the Pom rules, and Chaos screens use the curse/blessing rules. Keep the current hammer-specific fallback until the separate hammer ranking is available.
2. Start with the per-card score. These points order choices and have no damage or probability units. Add Rare +1, Epic +2, Heroic +3 only for cards whose scored benefit improves with that rarity. Legendary and Duo get no rarity bonus. Divine Dash gets a rarity bump as a final tie-break only. Rarity scales damage while its priority is for protection.
3. If two cards have the same adjusted score, prefer greater displayed improvement for the same effect and use lowest card index for the remaining tie. With unknown context, use the table base. For an unlisted passive use 20, an unknown Attack 62, known-use Cast 48, new Dash 30, Special 18 and Call 12. If a slot cannot be inferred from the rendered card, use 20.
4. For an exchange, compare new and old values at their displayed levels. Score net improvement, including the active status and prerequisite lost. Keep a protected build slot unless the new card improves the old base by at least 12 points. Preserving Defence, the sole reliable Weak/Hangover source or a working Duo takes precedence over a modest DPS upgrade. If an old card cannot be identified, rank an exchange below an available card that improves a different used slot. A forced single choice remains selectable.

| God | Attack | Special | Cast | Dash | Call |
| --- | --- | --- | --- | --- | --- |
| Athena | Divine Strike **78** | Divine Flourish **24** | Phalanx Shot **68** | Divine Dash **90** | Athena's Aid **16** |
| Aphrodite | Heartbreak Strike **87** | Heartbreak Flourish **22** | Crush Shot **49** | Passion Dash **42** | Aphrodite's Aid **12** |
| Ares | Curse of Agony **84** | Curse of Pain **22** | Slicing Shot **58** | Blade Dash **36** | Ares' Aid **16** |
| Artemis | Deadly Strike **77** | Deadly Flourish **19** | True Shot **62** | Hunter Dash **14** | Artemis' Aid **12** |
| Dionysus | Drunken Strike **80** | Drunken Flourish **20** | Trippy Shot **66** | Drunken Dash **32** | Dionysus' Aid **12** |
| Poseidon | Tempest Strike **69** | Tempest Flourish **21** | Flood Shot **60** | Tidal Dash **51** | Poseidon's Aid **16** |
| Zeus | Lightning Strike **73** | Thunder Flourish **21** | Electric Shot **61** | Thunder Dash **34** | Zeus' Aid **12** |
| Demeter | Frost Strike **82** | Frost Flourish **22** | Crystal Beam **60** | Mistral Dash **38** | Demeter's Aid **12** |

- Core table reasons (inferred). Weak and Deflect reduce attrition with existing inputs. Delayed Doom extends damage during retreat, and Hangover rewards repeated hits. A large-area or seeking Cast tolerates the current eight-sector aim. Crush Shot overlaps only the short end of the current 160–550 cast window. Its projectile has engine range 200. Tidal Dash rewards frequent proximity dashing and safe wall slams. Hunter Dash requires an actual dash strike. `Game/Projectiles/PlayerProjectiles.sjson:725`, `agent/policy/heuristic.py:77`.
- Check the card sort holds across subject-specific menus. Common Divine Dash 90 beats Epic Holy Shield, whose adjusted score is 49. `live015` has several concrete regression fixtures. On the Aphrodite offer with Epic Aphrodite's Aid, Common Heartbreak Flourish and Common Dying Lament, take Dying Lament under this baseline. On the Hermes offer with Rare Quick Reload, Common Greatest Reflex and Common Side Hustle, take Greatest Reflex, then check whether the second dash is ever used. Both comparisons are inferred from existing cards, without replaying a run.

| Support card or class | Base score and visible context adjustment (inferred) |
| --- | --- |
| Deathless Stand / Last Stand | **97** if a drawn pip is empty, **45** at capacity, **64** if capacity is unknown and pips are at zero. Use the visible description to prefer survival time or healing after reviving. |
| Bronze Skin / Different League / Sure Footing | **63 / 67 / 60**. Add 12 to Sure Footing if recent visible damage is trap-dominated, using evaluation logs to choose the default if the live cause is ambiguous. |
| After Party / Positive Outlook / Strong Drink / Premium Vintage | **64 / 54 / 65 / 68**. Add 15 to After Party and 8 to Positive Outlook for visible HP below 40% with low survival reserve. Strong Drink drops to 28 when no usable fountain remains. |
| Life Affirmation / Broken Resolve / Sweet Surrender / Empty Inside | **55 / 70 / 55 / 30**. Life Affirmation loses 20 late if room rewards are scarce. Weak supports stay at 26 if the source depends on an action the heuristic rarely uses. |
| Holy Shield / Dying Lament / Wave of Despair | **47 / 46 / 44**. Add 6 for a crowded melee threat profile. Keep revenge gains below prevention or a strong repeatable attack. |
| Urge to Kill / Battle Rage / Blood Frenzy | **62 / 48 / 28**. Promote Battle Rage in multi-wave rooms and leave it low for the single-target final fight. |
| Pressure Points / Support Fire / Clean Kill / Hunter's Mark / Exit Wounds | **59 / 69 / 46 / 42 / 44**. Clean Kill rises with frequent crits. Exit Wounds rises with a lodging Cast and regular retrieval. |
| Static Discharge / Double Strike / High Voltage / Storm Lightning | **73 / 54 / 37 / 42** when the active Attack, Cast or Dash triggers the relevant lightning effect. Reduce to 22 with a Special- or Call-only trigger under today's heuristic. |
| Impending Doom / Dire Misfortune | **70 / 63** with Curse of Agony or **28** with unused Special only. Raise the former further for established Merciful End, or favour Dire Misfortune if repeated hits before detonation are common and intentional. |
| Numbing Sensation / Peer Pressure / Bad Influence / High Tolerance | **57 / 49 / 39 / 43**. Value needs dependable Hangover spread or remaining in Fog as applicable. |
| Razor Shoals / Wave Pounding / Breaking Wave / Hydraulic Might | **57 / 65 / 52 / 48** with relevant triggers. Prefer Wave Pounding when the rest of the build leans on knock-away against the boss. Breaking Wave gains value in tight chambers. |
| Ravenous Will / Nourished Soul / Glacial Glare / Arctic Blast / Killing Freeze | **59 / 65 / 71 / 57 / 54** after Demeter unlock. Pay for Glacial Glare only with useful beam uptime. Pay for stack-dependent effects when attacks actually reach the stacks. |
| Greater Evasion / Quick Recovery / Greatest Reflex / Hyper Sprint | **82 / 67 / 69 / 66**. Move Greatest Reflex to **82** when consecutive input reliably works, or Hyper Sprint to **77** with Rush Delivery. |
| Greater Haste / Swift Strike / Quick Reload / Flurry Cast / Side Hustle | **62 / 65 / 49 / 47 / 45**. Side Hustle drops to 21 with few chambers or weak shop use. Give Swift Flourish **20** until Special is used. |
| Rush Delivery / Quick Favor / Second Wind / Auto Reload | **76 / 18 / 18 / 46** with the relevant visible speed source, Call support and available cast pattern. Promote Call support to 54–60 after successful use. |
| Ares Rift upgrades / Blown Kiss | Black Metal **48**, Engulfing Vortex **53**, Blown Kiss **53** with short-range Cast usage. Score these at 21 when their primary action is unlikely to connect. |
| Zeus revenge and gauge effects / Athena Call support | Heaven's Vengeance **48**, Lightning Reflexes **35**, Clouded Judgment and Billowing Strength **20** until Call integration. Proud Bearing **24** before integration, **63** if the initial gauge yields a meaningful partial Call. |
| Poseidon economy / Blinding Flash / Brilliant Riposte | Ocean's Bounty **43** early, Sunken Treasure **31**, Blinding Flash **42** or **62** with reliable backstabs, Brilliant Riposte **48** or **65** with frequent reflections and a viable Divine Protection path. |
| Conditional Legendary | Divine Protection **92**, Fully Loaded **78**, Defiance **96** after curse cost, Splitting Bolt **78** with productive lightning, Greater Recall **69** with crystal-based Cast, Bad News **80** with frequent hits on enemies without stored ammo. Use **5** for Huge Catch. Score the other Legendaries **55–75** with reliable triggers and **22** with unused inputs. |
| Conditional Duo | **83** for Hunting Blades or Crystal Clarity with the matching Cast. **88** for working Merciful End, **35** if its trigger will sit on an unused move. **76–84** for a working Low Tolerance, Curse of Nausea, Heart Rend, Ice Wine, Scintillating Feast, Mirage Shot or Sea Storm. **70** for Stubborn Roots, **85** if out of pips. **32** for Smoldering Air and **84** once partial Calls are reliable. A late Exclusive Access or Sweet Nectar falls to **30** if few appropriate rewards remain. |

#### Context adjustments and other menus

- Cast route (inferred). For Crush Shot, start testing release below 190 world units and measure actual hits by aim, then learn its useful range from clips. Use Cast when line of sight and geometry support it. Keep Trippy Shot and Slicing Shot aimed where the target will be at impact. Introduce a movement-only interval when a placed Cast is already dealing damage and no Attack is safe.
- Dash route (inferred). Add dash-on-threat using drawn projectiles or corroborated cues. Start raising Tidal Dash to 73 only after repeated safe dash contacts, and Hunter Dash to 70 only after a dash-strike action/sequence is reliable. Keep a non-attacking retreat dash for defensive windows. Separate the effects of dash timing from the scoring change when measuring.
- Special/Call route (inferred). Add 35 to core Special scores when selected by a tested close-range or crowd rule and to core Call scores when it is actually dispatched. With a filled Call pip, trigger an invulnerability Call when a visible hit is imminent, or a damage Call while a target is vulnerable. Test spending the full gauge before a phase transition against partial use. Promote Smoldering Air only with a useful partial Call plan, and use the visible pip count.
- Short Duo paths (inferred). Give up to +8 to a good card that completes one missing prerequisite in an already useful build, using visible tray history. For Merciful End prefer Agony Attack + Divine Flourish, then Divine Dash if available as an extra trigger. For Hunting Blades start from Slicing Shot and Artemis Attack or another listed core. For Heart Rend pair Heartbreak Strike with a compatible crit core that is actually used, or Deadly Strike with regular Passion Dash/Crush Shot. Keep a working single-god build over a weak enabler whose other god is absent from every observed run offer.
- Status pair (inferred). Under Privileged Status add up to 8 points for a second reliable curse applied by an already-used move, such as Weak Attack with Static Discharge on a lightning Cast. Under Family Favorite prefer dependable new core coverage and record what the drawn trait actually contributes.
- Poms (inferred). Score first two useful levels on the main Attack or sustained damage Cast around 70, a regularly applied Hangover or main Cast at level 3+ around 60 if the displayed gain stays material, and an established used support effect around 45–60. Discount a filled but unused slot to 10. A displayed gain of one at four damage per Hangover stack is a 25% increase before other changes. Common Drunken Strike's first level-up uses the larger script increment in §2.8. When the delta is drawn, prefer larger plausible effective damage or prevention across channels the heuristic uses. The fallback cash card stays selectable if alone.
- Chaos (inferred). At the gate, require post-payment HP ≥65% of current maximum, at least one full revive pip or ≥85% post-payment HP, and at least five likely combat opportunities before the next boss. Source the cost from a drawn prompt or an equipped visible Cosmic Egg, then skip voluntary gates when key values are unavailable. In the forced menu score Soul/Strike/Grasp **80/78/74**, Shot **68**, effects limited to unused moves **25**, Favor/Affluence **46/42** early, Eclipse **22** for the clear. Subtract **8** for Flayed with no Special, **12** for Pauper's, **18** for Enshrouded or Slippery, **25** for Caustic, Roiling or moderate Excruciating, **40** for Abyssal or mobility loss, **55** for Maimed or Atrophic at low life. Addled costs **30** with regular Cast. Re-rank by displayed encounter count and damage magnitude. With the current curse-only bridge, take the least harmful visible curse when a pick is required.
- Persuasion (inferred). When a drawn and affordable panel costs one charge, reroll once if the best adjusted score is below 45, or below 58 on a compatible god while the main used slot is empty. Retain a charge for a missing late survival tool if the current card is serviceable. Pay 2 only with at least 3 charges, all current picks below 30, and a plausible offer worth 70+ based on earlier visible choices. Require a newly drawn card snapshot after the click.
- Keepsakes and doors (inferred). Keep Collar until a known Owl Pendant test can be paired with stable survivability and weapon handling. Gift Athena when a visible Nectar prompt is available. Compare Owl Pendant to Collar on survival and reaching Megaera. Track Divine Dash appearance separately. Use Ares' Vial or Aphrodite's Rose in later trials of the Attack routes. Seek a lit targeted god early. When Attack, survival Dash and Cast are serviceable, move Poms and Centaur Hearts ahead of redundant boon doors. With zero pips and below 45% HP, prefer a visible healing opportunity to a speculative new god.

### 3c. Learning and measurement

- Add small categorical features derived from shown icons or last confirmed cards. Include Attack damage family, Cast geometry/lodging, Dash type, Special family and Call type. Pair them with visible gauge, displayed ammunition and observed distance to the target. Separate stale remembered values from facts read this frame. Change the observation schema explicitly before training new checkpoints (inferred).
- Build sparse enemy flags for visible Weak, Doom, Hangover and Chill when their anchors or visuals are validated. Cap stack encodings at the visible number. For a target whose effect never appeared on screen, leave that input missing. Avoid a binary bit that gives away an unseen status timer (inferred).
- Combat reward can use damage dealt, damage taken, room clear, Death Defiance consumed and death. Count damage-over-time from player boons as credited damage, and log pre/post health or absorbed mitigation separately. Use event sources and hidden damage amounts solely in reward/metrics. Clip overkill and do not make repeated damage-taking favourable through a revenge proc (inferred).
- For boon choice, record menu type, displayed options, policy score, known build context, action usage, damage taken/room, rooms cleared, boss reached and God Mode/Heat flags. Log trajectory summaries by run, including the game speed, revision and named run parameters. Report menu-granted damage and mitigation from hidden sources only in the evaluation log (inferred).
- Compare rarity-first against the proposed score under the same available upgrades, aspect, speed 1.0 and training-profile conditions. Allocate comparable full attempts, stratify by starting god where there are enough runs, and report uncertainty over runs. Track early (depth 2–7) attrition separately from reaching Megaera and eventually Hades. Test changes to action support separately from changes to boon choice (inferred).
- Record intermediate measures (inferred). Include Cast hit/attempt and hit range by card, percent of Dash damage/recovery actually obtained, Attack contacts per second, Hangover and Weak exposure, damage avoided following a visible cue, Call usage per available pip, curse-period deaths, and Hades-phase reach. Keep the project requirement of an episode clip and separate run output.

## 4. Top 10 recommendations

Expected effect and effort estimates below are inferred.

| Rank | Change | Effort | Expected contribution |
| --- | --- | --- | --- |
| 1 | Ship a card-identity scorer for Attack, Dash defence and reliable Cast. | S | Stops spending offers on unused high-rarity moves during the current Tartarus bottleneck. |
| 2 | Act on visible threats with timely retreat/Deflect and validate double-dash input. | M | Converts defensive boons into fewer deaths, including in boss attack windows. |
| 3 | Bring recovery and defence into card ranking using drawn HP and life pips. | M | Values Death Defiance refills, mitigation and encounter healing when they can preserve the run. |
| 4 | Condition Cast action ranges and timing on the equipped visible Cast. | M | Reduces lost ammo and raises value of seeking, area and delayed casts. |
| 5 | Add a safe Call action and train its timing on visible pips and vulnerability. | M | Makes invulnerability Calls and late boss burst available. |
| 6 | Export card deltas, exchange sacrifice and visible tray state. | M | Preserves strong slots and makes early Poms choose realised gains. |
| 7 | Route to useful god doors, and test Athena's keepsake against Collar. | M | Gives defence or offence a repeatable starting path while measuring the HP trade-off. |
| 8 | Train Special using measured reach, wind-up and encounter geometry. | M | Makes Divine Flourish, Merciful End and area damage usable while preserving safe movement. |
| 9 | Export and screen Chaos offers and the gate cost before autonomous routing. | M | Avoids sacrificing fragile runs and enables high-value HP or ammo blessings. |
| 10 | Add cheap prerequisite-aware rerolls and later Mirror investment when affordable. | M | Improves consistency once good core builds and action support are established. |

## 5. Open questions to verify live

- Does `KeepOpen` survive each reroll while the old buttons have already disappeared? Require a fresh and stable displayed card snapshot before another click.
- Does the initial printed rarity agree with `b.Data.Rarity` for Pom, Chaos, Duo and Rare Crop effects? Check which displayed numbers use integer or decimal rounding and whether the Pom card shows absolute current and upgraded values or just their difference.
- Does the keepsake's forcing icon or use counter distinguish spent from unused? Verify a matching shop boon, a standard door offer and a preassigned early-room reward separately.
- Is the first forced Hermes seen in the local logs the depth-1 tutorial case, and when is the first repeat Hermes offer after that? Use available menu evidence to confirm. Check Demeter after the training save has actually seen `D_Boss01`.
- Is Divine Dash consistently defensive during the controller's dash/release/press cycle? Count reflected shots and test whether Attack overlaps shorten useful protection.
- Which enemies and Hades phases are worthwhile for Weak, Hangover, Doom and Charm? Validate how status icons attach to boss bars and whether mixed-strength Hangover reapplies or replaces stacks.
- Does a visible status/boss cue let the agent collect spent Bloodstones safely, and does the dash module get any benefit from Greatest Reflex or Hyper Sprint as currently timed?
- Verify the printed Chaos door cost, gate usability and card effects, including Abyssal's percentage formatting and which chambers count towards expiration. Test high-risk doors only in a separate run after the core scorer is stable.
- Confirm empirically which RerollPanel variants are shown on Pom, Chaos, a two-god trial and ordinary choices. Verify option recurrence and cost increment without consulting RNG state.

## 6. Disagreements with the first pass

| First-pass claim or ranking | Finding |
| --- | --- |
| Zeus, Aphrodite and Poseidon require one cleared run. | One completed attempt suffices. The requirements use `GetCompletedRuns`, which counts the run history, and the code has a separate cleared-run check. `Scripts/LootData.lua:39,5899,11295`, `Scripts/RunManager.lua:1836,3497,4514`. |
| The first four Olympians taken are fixed for the run. | Four is a normal sampling limit, with sibling exclusion inputs. An explicit force name can bypass the normal pool. `Scripts/RunManager.lua:473–496,1493–1503,1629–1649,1710–1719`. |
| The ordinary Pom menu may list Duos or Legendaries because both are indexed. | The index feeds the candidate set. The next steps group cards by legal rarity and the regular Pom has an empty forced-Common roll table. The only legal tier of these cards is Legendary, so they cannot be selected through that path. A random-stack reward calls a separate eligibility path. `Scripts/RunData.lua:244–265`, `Scripts/RoomManager.lua:2854`, `Scripts/HeroData.lua:166`, `Scripts/TraitScripts.lua:1613–1629,1680–1694,1734–1748,2179–2189`, `Scripts/TraitData.lua:70–97`. |
| Doom's subsequent Pom increments collapse to about +1 after the first. | For Common Curse of Agony the first increment is 50 × 0.60 = 30. The next is 50 × 0.60 × 0.7 = 21. The 0.025 floor yields about +1 only after repeated additional levels (inferred arithmetic). The Common Drunken Strike first increment of +2 agrees across both passes. `Scripts/TraitData.lua:1–9,9529–9536,11925–11942`, `Scripts/TraitScripts.lua:440–458,491–502`. |
| Rush Delivery is listed with Hermes' Legendaries and a Duo row refers to an extra-dash Legendary. | Rush Delivery and Greatest Reflex both have ordinary Common–Heroic rarity tables. The two Hermes Legendaries are Greater Recall and Bad News. `Scripts/LootData.lua:15390–15403`, `Scripts/TraitData.lua:7037,15291,15317,17161`. |
| Heart Rend and Low Tolerance can use any Aphrodite slot boon. | Their Aphrodite sets omit Aphrodite's Aid. Eligible sources are a Weak Attack, Special, Cast or Dash, including the relevant alternative Cast where listed. `Scripts/LootData.lua:3994–3999,7641–7647`. |
| The current heuristic does not aim Cast, so its score stays below Special. | The Cast branch issues a Cast and the nearest-target aim sector whenever ammo is visible and the target is 160–550 units away. The decoder sends the aim with the action. The heuristic has no Special return. This supports scoring most Casts ahead of Special with the current policy (inferred). `agent/policy/heuristic.py:53–81`, `agent/env/actions.py:23–31`. |
| Curse of Agony without a Merciful End route is low priority, and Flayed should be rejected while Caustic is mild. | These are ranking hypotheses. Doom's delayed damage stays useful while retreating. Flayed taxes a move the current heuristic never uses, while Caustic adds a weapon on enemy death in reach of a melee fighter. Compare room clear times and HP loss before adopting either ranking (inferred). `Game/Projectiles/PlayerProjectiles.sjson:139–154`, `Scripts/TraitData.lua:42460,42663`, `agent/policy/heuristic.py:67–81`. |
