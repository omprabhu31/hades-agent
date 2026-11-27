# Hazards and survival in Hades

## 1. Scope and sources

- Hades (Supergiant, 2020), Heat 0, God Mode off, Stygian Blade baseline. Covers ambient hazards, enemy attacks with persistent hazards or debuffs, and healing on the route to Hades.
- Wiki sources are the first-game sections of Tartarus, Asphodel, Elysium, Temple of Styx, Status Effects, Satyr Cultist, Gigantic Vermin, Health, Well of Charon, Death Defiance, Patroclus and Keepsakes under `runtime/wiki/hades.fandom.com/pages/`.
- Primary sources are the installed game's Lua and SJSON files. In tables, **E** is `Scripts/EnemyData.lua`, **P** is `Game/Projectiles/EnemyProjectiles.sjson` and **U** is `Game/Units/Enemies.sjson`. Numbers after each refer to line numbers.
- Repository references are `mod/AgentBridge.lua`, `docs/game_state_reference.md`, the combat heuristic/unstick wrapper, macro driver/door rules, and observation/reward code.
- Damage is configured base hero damage in HP unless stated, distances are world units, and times are game seconds. Script numbers explain mechanics, while policy input must come from visible cues.

## 2. Facts and numbers

### 2.1 Tartarus and mines

| Hazard | Trigger and timing | Damage and shape | Ground truth |
| --- | --- | --- | --- |
| Spike plate, `SpikeTrap` | Nearby ground groups, trigger distance 100, reset 110; 0.2 s pre-fire and 2 s recovery wait. | 5 HP, owner-matched impact with projectile fuse 0.05 s. Player stagger 0.35 s. | E:26272; P:7726, 7779 |
| Dart plate, `DartTrap` | Nearby grounded foes or hero, reach/reset 100/110, 0.2 s wind-up, 2 s recovery. | The cannon or linked chain fires, so the trigger point and damage lane differ. | E:27123; `Scripts/EnemyAI.lua:565–629` |
| Dart cannon, `DartTrapEmitter` | Can turn towards a linked plate. Emitter defaults to three shots, 0.15 s apart; chains can sequence several emitters. | 3 per dart, speed 2,500, range 4,000. | E:27151; P:8252; `Scripts/EnemyAI.lua:578–629` |
| Spike wall/cube, `SpikeCube` | Distinct family. 0.01 s wind-up, 0.75 s recovery field, warning radius 210. | 6, radius 200 at x/y scales 1.2/0.78, with 0.3 s speed/disarm effects. Availability by Heat 0 map needs confirmation. | E:26435; P:7815 |
| Barrel, `BlastCubeFused` | General damage callback. Lit sprite, yellow flash and warning decal appear after a 0.05 s presentation wait; 1.5 s fuse wait follows. | 10; radius 400, y scale 0.5. On-death weapon; 50x non-player multiplier. | E:26576; U:3961; P:8358; `Scripts/Combat.lua:3676`; `Scripts/CombatPresentation.lua:3631` |
| Blood mine, `BloodMine` | 1.5 s wake-up, 225 hero proximity or damage primes it, 1 s fuse, 15 s timeout field. | 5 before falloff, radius 300, player stagger 0.2 s. Friendly damage multiplier 0. | E:26677; P:8506; `Scripts/EnemyAI.lua:2989` |
| Impulse mine, `ImpulseMine` | 1.5 s wake-up, 50 hero proximity or damage primes it, 1 s fuse, 10 s timeout field. | 15, radius 300. Separate continuous zero-damage pull radius 410, y scale 0.6, speed effect 0.31 s, speed factor 0.30 and blink-range factor 0.8. | E:26717; U:4202; P:8545, 8583, 8638 |
| Ordinary breakables and pillar rubble | Pillar attacks change cover and produce visible falling rubble. | Keep separate from barrels; ordinary rubble is described as enemy damage in the Elysium wiki. | `Scripts/ObstacleData.lua:67`, `:1358`; `Elysium.wiki:46` |

- `BaseTrap` uses 20x non-player damage by default; darts use 33.33x, barrels 50x and ballistas/saws 30x. These are modifier values whose application depends on target and damage path. [E:26229, 26596, 27175, 27219, 27506]
- `MineAI` waits on hero proximity. The timeout branch draws a deactivation, fades the mine, removes the death weapon and kills the unit. Mine tables also allow fusing when the spawner is absent. [`Scripts/EnemyAI.lua:2989`; E:26686, 26725]
- The wiki claims barrels can only be set off by Zagreus's attacks. The damage callback has no hero check, and the unit declares collision damage. The callback establishes broader eligibility; whether a particular enemy projectile can damage the barrel still depends on its collision/targeting. [`Tartarus.wiki:41`; `Asphodel.wiki:26`; U:3963; `Scripts/Combat.lua:989`, `:3676`]
- Treat impact geometry separately from trigger geometry. The barrel's blast extends beyond the baseline's 200-unit ordinary sword attack range on its long axis.

### 2.2 Asphodel

| Hazard | Timing/mechanic | Damage and cue | Ground truth |
| --- | --- | --- | --- |
| Terrain magma, `LavaTileWeapon` and triangle variants | Polygon contact, 0.19 s tick, 0.18 s immunity, 0.8 s ramp window, base 0 plus 0.5 per consecutive hit, rounded down. | Drawn lava edge; `LavaSlow` factor 0.5 for 0.5 s; burn FX and screen vignette. | P:8730–8772, 8800, 8820; `Scripts/Powers.lua:456` |
| Temporary lava, `LavaPuddleLarge` | Same 0.19 s interval, 0.18 s immunity, 0.8 s ramp window; base 0.5 plus 0.5 per consecutive hit, rounded down. | Visible puddle lasts 8 s, radius 150 and y scale 0.6; same effect name with speed factor 1.0. | P:1669–1708 |
| Lava splash and Hydra lava | `LavaSplash` lob speed 550 with variance 150; Hydra has its own lob variations. | Splash 2, radius 200 and y scale 0.75. Visible lob and landing reticle; can leave a puddle. | E:27514; P:1611, 3207–3262; `Game/Weapons/EnemyWeapons.sjson:877`, `:1675` |
| Smoke, `GasTrapPassive` | Wind-up 3 s, wake-up 5–15 s, cooldown field 15–20 s. `EliteSmoke` is a related variant. | 0 damage; cloud radius 550, y scale 0.58. Contact produces colour grading and bloom, with a 0.5 s refresh window and 0.3 s fade. | E:26368; P:8177, 8205; `Scripts/CombatPresentation.lua:2904`; `Scripts/WeaponData.lua:16187` |
| Gorgon/Megagorgon petrification | `FreezeShotWeapon` family. | Base 2 for that definition; nominal 6 s `FreezeStun` with visible petrified FX. Accepted escape input subtracts an authored 1.3 s for Zagreus. | P:2868–2905; `Scripts/HeroData.lua:41`; `Scripts/Combat.lua:3808`, `:3843` |
| Explosive barrel | Same `BlastCubeFused` family. | 10 and a visible warning. | E:26576; `Asphodel.wiki:26` |

- The wiki says magma starts at 1 HP per tick. Terrain starts at base 0 and puddles at base 0.5 in the projectile data. Both ramp and round down. First HP-changing tick and reset behaviour after a dash need clip validation. [`Asphodel.wiki:28`; P:1687–1691, 8739–8744]
- `Hero.OnLava` follows `LavaSlow` apply/clear. The vignette is a separate presentation gated on positive damage. Arthur's Consecration field blocks the slow for 0.25 s and resets consecutive hits, a separate mechanic from an ordinary dash. Use dry terrain to certify a landing. [`Scripts/Powers.lua:438–468`; `Scripts/Combat.lua:3600–3613`]
- In base Asphodel hazard data, splash batches are spaced 10 s apart, with 4–5 spawn attempts per batch and 0.1 s staggering. Use a painted reticle and visible projectile. [`Scripts/RoomDataAsphodel.lua:80–88`]
- Smoke is in the Asphodel and Elysium trap selection pool and can also come from an elite attribute. Use the actual visible vent activation for any timing decision. [`Scripts/EnemySets.lua:622`; `Scripts/RoomDataElysium.lua:58`; E:219]

### 2.3 Elysium

| Hazard | Trigger and timing | Damage and geometry | Ground truth |
| --- | --- | --- | --- |
| Phoenix egg, `BlastCubeFusedRegenerating` | Generic hit callback; 2 s fuse wait, 6 s dormant, then drawn revive. Bolts can prime eggs. | 15; radius 450, inherited y scale 0.5, 33.33x non-player modifier. Lit sprite and warning decal. | E:26642; P:8358, 8383; `Scripts/Combat.lua:3676`; `Elysium.wiki:40` |
| Ballista, `ArcherTrap` | Fixed orientation, drawn pre-attack, wind-up 2 s, post-attack 0.5 s and cooldown field 3 s. | 20; speed 500, range 9,999, 0.25 s hero stagger. | E:27183; P:7962–8015 |
| Hoplite spear, `PhalanxTrap` / `PhalanxTrapPassive` | Proximity: reach 100, y scale 0.7, wind-up 0.5 s, group trigger. Passive wind-up 0.6 s. Both specify 2 s recovery. | 12, direction-dependent spear, range 150, speed 2,500, stagger 0.35 s. | E:26463–26543; P:7882–7939 |
| Smoke and pillar rubble | The wiki describes regenerating phoenix pillars as well as eggs. | Smoke causes zero direct damage. Pillars and eggs need distinct visual classes. | `Scripts/RoomDataElysium.lua:58`; `Elysium.wiki:46`; P:8177 |

- Ballista bolts and saws have a default projectile-defence destruction ban and the explicit `DionysusField` exception. The wiki's absolute wording omits it. Confirm which player build can exercise the exception. [P:7974–7975, 8031–8032; `Elysium.wiki:42`; `Temple_of_Styx.wiki:36`]

### 2.4 Temple of Styx and the Surface

| Hazard | Trigger and timing | Damage and cue | Ground truth |
| --- | --- | --- | --- |
| Guillotine, `AxeTrap` and `AxeTrapTrigger` | Axe wind-up 0.3 s, post-attack 1 s, recovery 0.5 s. Plate wind-up 0.2 s, reach/reset 100/110, recovery 2 s. Remote and autonomous chains. | 30, owner-matched spike impact inheritance. Read the overhead warning and footprint separately from a pressure plate. | E:26303–26364; P:8070; `Scripts/RoomEvents.lua:2710`; `Scripts/EnemyAI.lua:604` |
| Saw launcher, `SawTrap` | 0.5 s wind-up, 0.5 s post-attack, 2.5 s recovery field, fixed facing. | 20, speed 700, range 9,999; penetrates multiple units, hero stagger 0.25 s. | E:27471; P:8019–8067 |
| Poison vent, `PoisonTrap` | Activated sprite, 1.5 s wind-up, 5–15 s wake-up field, 15 s recovery field. | No direct damage; cloud radius 425, y scale 0.58, poison initial delay 0.85 s. | E:26403; P:8210–8248 |
| Vermin puddle/splash | Track the drawn green pool. Small variant inherits `PoisonPuddle` and explicitly sets the poison effect. | Radius 75 (small) or 175 (large definition), y scale 0.6. The base large definition has zero direct damage and lacks the small definition's inline effect. Verify variants live. | P:9737, 9760–9827, 9831–9879; `Scripts/RoomEvents.lua:895` |
| Satyr dart, `SatyrRangedWeapon` | Direct dart; separate projectile variants include `SatyrMinigun`. | 1, speed 2,000, base range 1,000; 0.2 s stagger and poison initial delay 0.5 s. | P:9884–9956 |
| Mandragora pool, `PoisonCureFountainStyx` | Full vs empty animation and use prompt. Per-pool 3 s lockout. | Clears poison, blocks reapplication for 0.75 s. Separate from the sack room's healing fountain. | `Scripts/ObstacleData.lua:802`; `Scripts/Interactables.lua:912–928` |
| Hades cast/skull, `HadesCast` / `HadesAmmo` | Homing cast, lodged Bloodstone, and loose skull pulse are distinct states. | Cast base 25; Hades's own outgoing stored-ammo modifier is 2x. Look for the drawn Boiling Blood cue. | P:10242; `Scripts/WeaponData.lua:12720`; E:17585, 22397 |
| Hades urns and hands, `HadesTombstone` / `GraspingHands` | Breaking a green urn creates a hazardous pool. | Visible green urns, ground hands/hit presentation; avoid these while unblocking movement. | E:17620; `Scripts/WeaponData.lua:12087`, `:17160`; `Status_Effects.wiki:109` |

- Dart, vent and small puddle poison definitions have tick amount 1, cooldown 0.13 s, duration 8 s, maximum 10 stacks and no extension on reapplication. The vignette and front FX indicate presence; the files checked do not establish a rendered hero stack count. [P:8236, 9812, 9937; `Scripts/CombatPresentation.lua:2928`]
- Styx poison is rapid damage, skips ordinary damage invulnerability-frame triggering and does not feed rally. The required-kill handler clears poison and generic damage over time, expires named projectiles and kills lava splash units. Death Defiance clears poison and blocks reapplication for 0.75 s. [`Scripts/WeaponData.lua:16975`; `Scripts/RoomEvents.lua:882–908`; `Scripts/Combat.lua:1462`]
- Trap disable changes appearance and schedules AI disabling, or kills a unit flagged `DestroyOnTrapDisable`. The room-wide wrapper expires smoke, while the required-kill cleanup list omits saws and ignited barrels. Wait for the actual threat to clear before crossing. [`Scripts/RoomManager.lua:5931–5961`; `Scripts/RoomEvents.lua:895`]
- Some ordinary staggers have no dedicated front FX; flinch can still be visible. Petrification has a distinct front FX and escape hint. Generic speed loss is best inferred from visible movement when there is no validating overlay. [P:8371, 8761, 2902; `Scripts/EventPresentation.lua:1124`]

#### Surface threats that affect survival decisions

| Surface cue | Numeric check | Tactical implication (inferred) |
| --- | --- | --- |
| Loose cast skull | `HadesAmmo` has a 5 s attack setup and `DisplayAttackTimer`. The `HadesAmmoWeapon` pulse deals 20, long-axis radius 1,600, y scale 0.5, blast speed 875 and hollow band 40. | Watch the drawn countdown or expanding ring. Break a skull when safely accessible, otherwise time a clean perpendicular crossing of the visible ring. [E:17585–17617; P:10358–10388; `Scripts/EnemyAI.lua:2677`] |
| Green urn pool | `HadesGraspingHands` base 30, radius 380, y scale 0.55, fuse 0.3 s. The 1 s hero effect disables move, rotate and attack and draws `DionysusStunnedFx` plus the stun animation. | Keep a free escape lane away from urns. Treat the ground hands as dangerous even while Hades is outside sword reach. [P:10608–10657] |
| Lodged cast | Hades gets his own 2x outgoing modifier while stored ammo qualifies. | Keep moving and use cover if available. Evaluate any miss of the visible lodged marker separately from ordinary Hades hits. [E:22397–22402] |

- Impulse mines also occur in Styx, including the mine-layer mini-boss configuration and a separate encounter where a mine-layer accompanies the vermin. Count mine risk and poison risk separately when a path crosses both. [`Scripts/EncounterData.lua:373–426`]

### 2.5 Healing and effective health

| Source | Amount and conditions | Ground truth |
| --- | --- | --- |
| Healing fountain templates | Generic 20%, Asphodel 20%, Elysium 40%, Styx 20% max HP. One use, spent animation and can block exits. The three explicit post-boss room overrides reference the generic 20% template. | `Scripts/ObstacleData.lua:679–763`; `Scripts/RoomDataTartarus.lua:636`; `Scripts/RoomDataAsphodel.lua:541`; `Scripts/RoomDataElysium.lua:766` |
| Fountain upgrades | Contractor adds 10 percentage points each (20 then 40 Gems). Strong Drink can replace the fraction with 100%; healing multiplier is then applied. | `Scripts/ConditionalItemData.lua:271`; `Scripts/RunManager.lua:2536`; `Scripts/TraitData.lua:11789`, `:11826`; `Scripts/Interactables.lua:883` |
| Reprieve rooms | `A_Reprieve01`, `B_Reprieve01`, `C_Reprieve01` require regional Contractor unlocks and at least biome depth 3. Non-combat `HealthRestore` activates a fountain and spawns the normal room reward. | `Scripts/RoomDataTartarus.lua:1506`; `Scripts/RoomDataAsphodel.lua:990`; `Scripts/RoomDataElysium.lua:1160`; `Scripts/EncounterData.lua:4897` |
| Styx sack room | `D_Reprieve01` uses `HealthRestore`, minimum biome depth 7 and wing depth 3. Explicitly spawns `CerberusKey` alongside the wing reward. Use the render to verify the active fountain's effective value. | `Scripts/RoomDataStyx.lua:592–627`; `Scripts/EncounterData.lua:4897` |
| Large food | `RoomRewardHealDrop` heals 40% max HP. Ordinary Charon stock may sell it for 50 Obols below full health. Sisyphus gives the same item free on the healing choice; Nourished Soul also spawns it. Styx hub stock uses separate `D_WorldShop`. | `Scripts/ConsumableData.lua:602`, `:1790`; `Scripts/StoreData.lua:81–104`, `:123`; `Scripts/Interactables.lua:613`; `Scripts/RoomDataStyx.lua:1098` |
| Minor food | `HealDropMinor` heals 10. Eye of Lamia costs 25, has a 15% eligible kill roll, drop cap 2 and three encounter uses. The named Asphodel healing urn drops one at 100% chance. Harpy Feather Duster and Companion Shady are other pickup sources. | `Scripts/ConsumableData.lua:145`, `:1855`; E:26929; `Scripts/TraitData.lua:19777`; `Scripts/Combat.lua:3405`; `Health.wiki:28`, `:35` |
| Centaur Heart | Normal +25 max and current HP; elite Styx wing override +50. Ordinary shop heart costs 125. Well Centaur Soul costs 100, gives +25 max with its empty-health flag. | `Scripts/ConsumableData.lua:650–659`, `:1022`; `Scripts/RoomManager.lua:3493`; `Scripts/RoomDataStyx.lua:65–81` |
| Mirror health | Chthonic Vitality +1 per rank on eligible transitions, up to +3. Dark Regeneration heals 30% of Darkness per rank, up to 60%. Thick Skin +5 max HP per rank, up to +50. | `Scripts/MetaUpgradeData.lua:11`, `:60`, `:71`; `Scripts/RoomManager.lua:1843`, `:5026` |
| Death Defiance | Up to three Mirror charges (30/500/1,000 Darkness), each base 50% max HP. Stubborn Defiance is one replenishing charge per chamber, base 30%. Revive recovery is a rounded max HP fraction or a flat heal and bypasses the ordinary healing multiplier. | `Scripts/MetaUpgradeData.lua:399–440`; `Scripts/RunManager.lua:49–69`; `Scripts/RoomManager.lua:2037`; `Scripts/Combat.lua:1454`, `:1496` |
| Well instant heal/refill | Life Essence heal roll configured 21–39%; rounded fraction times 100 sets the script price. Kiss of Styx costs 200, requires an empty eligible slot and Stubborn inactive, refills one. | `Scripts/ConsumableData.lua:33–67`, `:119–139`; `Scripts/Interactables.lua:1221` |
| Well delayed heal | HydraLite gives 10% on entry for three chambers and costs 45. Touch of Styx costs 55 and adds 10 percentage points to Stubborn recovery for 15 encounters. | `Scripts/TraitData.lua:19830`, `:19886`; `Scripts/RoomManager.lua:1843` |
| Patroclus benefits | Kiss of Styx Premium refills eligible Death Defiance slots. Stubborn alternative adds 50 percentage points for 15 encounters (30% becomes 80%). HydraLite Gold heals 30% per chamber for five chambers. Cyclops Jerky Select gives +60% to the physical weapon set for ten encounters. | `Scripts/NPCData.lua:909–944`; `Scripts/Interactables.lua:638`; `Scripts/Combat.lua:1391`, `:1457`; `Scripts/TraitData.lua:19757`, `:19850`, `:19914` |
| Athena and keepsakes | Last Stand / Deathless Stand can refill a slot and alter recovery or invulnerability. Lucky Tooth gives a separate flat recovery charge (50/75/100). Old Spiked Collar raises max HP by 25/38/50. | `Scripts/ConsumableData.lua:1749`, `:1770`; `Scripts/TraitData.lua:3262`, `:3300`, `:17385`, `:19059`; `Death_Defiance.wiki`; `Keepsakes.wiki` |
| Other healing | After Party heals up to a threshold after an encounter; Quick Recovery uses a dash after damage; Nourished Soul increases healing potency. Cursed Slash on the Blade heals on hit and applies a max HP multiplier of 0.4. | `Health.wiki:29–42`; `Scripts/TraitData.lua:14628`, `:15913`, `:22005` |

- The wiki calls the sack fountain the strongest. The named Styx template is 20% and the named Elysium template is 40%. The post-boss overrides use the generic 20% template. Template art, processed prompts and live placement need comparison before a per-room percentage claim. [`Temple_of_Styx.wiki:48`; `Health.wiki:22`; `Scripts/ObstacleData.lua:679–763`; `Scripts/RunManager.lua:2536`]
- Well of Charon wiki describes Life Essence as 22–38% (rounded up) and a heal-dependent price rule. Lua starts from 21–39% and sets price from the processed fraction times 100. Read actual price and HP in the rendered widget. [`Well_of_Charon.wiki`; `Scripts/ConsumableData.lua:33`; `Scripts/Interactables.lua:1221`]
- Patroclus's story chamber requires a prior visit to `C_Boss01` and at least one completed run. In Elysium, react to the lit story mark and then the actual dialogue. [`Scripts/RoomDataElysium.lua:1205–1229`]

#### Recovery and damage mitigation interactions

- Healing fractions are rounded to HP and clipped at max health. Fractional and fixed food apply the healing multiplier; fixed food additionally applies the max-health multiplier. Record expected versus effective amounts when the user can see the preview. [`Scripts/Combat.lua:225–248`; `Scripts/Interactables.lua:1078–1097`; `Scripts/MetaUpgrades.lua:69`]
- Nourished Soul has a base healing multiplier of 1.3, with rarity scaling in the trait data. Its food is a pickup that can be missed if the agent leaves without collecting it. [`Scripts/TraitData.lua:14628–14669`; `Scripts/ConsumableData.lua:1804–1817`]
- Strong Drink also adds damage when a fountain is used, starting at an authored +3% per fountain before rarity. This raises the value of a visible usable fountain even at high HP. [`Scripts/TraitData.lua:11826–11829`; `Scripts/Interactables.lua:898–907`]
- Athena's Sure Footing starts at a 0.40 trap damage multiplier, equivalent to 60% reduction under that modifier. The damage code uses the neutral attacker classification, so a policy should not assume equivalent protection against enemy-tagged hazards or all DoT. [`Scripts/TraitData.lua:3215–3256`; E:26684; `Scripts/Combat.lua:438–465`]
- Cursed Slash gives 2 HP per eligible sword attack hit for 60% less max HP. A baseline with inconsistent melee hits can lose more single-hit survival than it recovers. Prefer measuring hit frequency and boss-entry effective health before making it the default. (inferred) [`Scripts/TraitData.lua:22005–22030`]
- `AddLastStand` caps replenishment at the allowed last stand count, drawing pips and an at-max presentation. Patroclus passes count 100 to this capped path. Athena variants supply their own icons, and charge consumption removes the last entry. [`Scripts/Combat.lua:1391–1431`, `:1454`; `Scripts/NPCData.lua:909–924`; `Scripts/ConsumableData.lua:1749–1787`]
- At Heat 0, route improvements can preserve HP without changing the build. At 100 max HP, 40% food at 45 HP yields 40 effective HP, a normal heart yields 25 and raises max HP, and one normal revive supplies 50 HP upon lethal damage. These are deterministic arithmetic comparisons, before build modifiers and route damage. (inferred)

### 2.6 Can food appear on a lit reward door?

1. **Yes, as the final fallback.** Normal reward stores have no `RoomRewardHealDrop` entry. `ChooseRoomReward` filters previous sibling rewards, room eligibility and game-state requirements, refills the selected bag twice if it finds no eligible entry, and then returns `RoomRewardHealDrop`. The return has no explicit biome, HP, exit-count or first-run test. [`Scripts/LootData.lua:20567`, `:20855`; `Scripts/RunManager.lua:1517–1616`]
2. `DoUnlockRoomExits` stores this result in `ChosenRewardType`, creates the preview and then sets `ReadyToUse`. The generic rule concatenates the reward name and `Preview`; `RoomRewardHealDropPreview` exists. The generic reward spawn passes cost 0 to the food consumable when granted. [`Scripts/RoomManager.lua:4899–4932`; `Scripts/RoomPresentation.lua:1630`; `Game/Animations/GUIAnimations.sjson:9593`; `Scripts/RoomEvents.lua:1472–1478`]
3. `Health.wiki:37` reports a first-run third blue-laurel exit in Asphodel or a Chaos gate. That pattern is plausible (inferred) because sibling duplicate names are normally rejected and several MetaProgress entries require completed runs. `B_Combat04` and `B_Combat21` declare three exits. `C_Combat03` also has three and `RoomChallenge01` has three with forced RunProgress. Those declarations alone do not establish natural fallback in other rooms. [`Scripts/RunManager.lua:1517`, `:1607`; `Scripts/LootData.lua:20625–20665`; `Scripts/RoomDataAsphodel.lua:163`, `:299`; `Scripts/RoomDataElysium.lua:104`; `Scripts/RoomData.lua:293–318`]
4. The food icon is distinct from a Centaur Heart, a Charon sack with possible paid food, a Sisyphus story door with optional free food, or a reprieve's ordinary reward icon. Chaos can mask the reward as usual. [`Scripts/RoomPresentation.lua:1602–1632`; `Scripts/EncounterData.lua:4897`; `mod/AgentBridge.lua:224–243`]

## 3. For the agent

### 3a. Perception

| Cue | Present bridge/reference | Proposed visible representation (inferred) |
| --- | --- | --- |
| Spike plates and dart triggers | `obs.traps` includes name, point, disabled flag and last fire age for `ToggleTrap`. Reference covers the visible tells. No pre-fire phase. | Track visible idle, pre-fire, pressed and disabled animations through their actual presentation. Calibrate footprints from the drawn plate/impact. [`mod/AgentBridge.lua:164–181`; `docs/game_state_reference.md:401`; `Scripts/EnemyAI.lua:590`, `:641`] |
| Dart emitter, ballista, saw and spear | No trap facing. The dart emitter lacks both toggle and explicit hidden health bar in its Lua definition, so it can leak into the generic enemy list (inferred). | Explicit visible family allowlist. Capture visible facing and actual on-screen projectiles; leave remote chain tables and queued shots internal. [E:27151, 27183, 27471; `mod/AgentBridge.lua:164–216`] |
| Axes and spear strips | Toggleable point and disabled state; bridge lacks the drawn attack strip and impact footprint. | Record visible axe and spear pre-attack and impact animations. Link plate to sources only where visible geometry reveals it. [E:26303–26364, 26491; P:8070, 7882] |
| Barrels, eggs and mines | Hidden health-bar branch currently returns id and point as an anonymous breakable. No warning or typed state. | Allowlist visible types, record lit state on actual sprite/decal start, centre and drawn ellipse, and clear at decal stop. Publish an egg again when its revival appears. Raw `FuseActivated` leads the presentation and survives into dormancy. [`mod/AgentBridge.lua:174–181`; `Scripts/Combat.lua:3676`; `Scripts/CombatPresentation.lua:3631–3650`] |
| Terrain magma, puddle and splash | Raw `hero.onLava` exists; encoder omits it and there is no visible ground coverage. | Use vignette/contact bit, segment drawn shoreline and dry endpoints, plus splash reticles and puddle masks. Exclude positions of invisible `LavaTileWeapon` controllers. [`mod/AgentBridge.lua:131`; `agent/env/observations.py:13`, `:110`; P:8730–8772] |
| Smoke and poison | Toggleable vent points may appear. No smoke blur, cloud footprint or poison state. | Use the smoke presentation or pixels for visible blur and cloud boundaries. The visible `ScreenAnchors.PoisonVignette` or validated front FX can expose poison presence. [`Scripts/CombatPresentation.lua:2904`, `:2928`; `docs/game_state_reference.md:169`, `:409`] |
| Cure, healing fountain and well | Reference identifies active obstacles/readiness. Pickup output lists orbs and consumables, and screens cover boon cards, so useable fountain and shop details are absent. | Export visible point, family, full/empty/ready art and use prompt. Expose actual heal/price when displayed and well cards once open. [`docs/game_state_reference.md:504–514`; `mod/AgentBridge.lua:254–301`; `Scripts/Interactables.lua:861–928`; `Scripts/RoomManager.lua:4955`] |
| Food, hearts and story benefits | Generic consumables have position and blocking status. HUD has HP, max HP, money and current `lastStands` when shown. | Read visible consumable identity, dialogue choice labels and HUD pip occupancy/type. Separate refillable slots from extra icons before scoring a refill. [`mod/AgentBridge.lua:114–147`, `:254–273`; `Scripts/UIScripts.lua:405`, `:499`; `Scripts/NPCData.lua:909`] |
| Lit doors | Raw bridge already emits the shown unmasked reward type, including the possible food result. No skull marker/use prompt per door. | Read actual skull display from preview presentation and the visible use prompt. Use a shown reward, with optional cue for a genuinely visible safe destination. [`mod/AgentBridge.lua:224–243`; `Scripts/RoomPresentation.lua:1602`, `:1660`] |
| Petrified, flinch, lodged cast and urn hands | No corresponding hero status channel. Reference warns that internal effects may be invisible. | Use visible petrified FX or hint, validated Bloodstone effect, and hand pool. Infer ambiguous stagger from visible displacement given attempted movement. [`docs/game_state_reference.md:160–181`; P:2902, 10242; `Scripts/EventPresentation.lua:1124`] |

- `OnWeaponFired` and `OnProjectileDeath` cannot give an authoritative live projectile list. `info.shots` is logging-only, approximates shooter pose, and is not an observed path. `firedAgo` follows the shot. Use visible projectile heads/masks or validated draw events for path features. [`docs/game_state_reference.md:379–399`; `mod/AgentBridge.lua:704–762`]
- Use an allowlisted passive presentation hook that preserves the original call or a lightweight visual mask. Treat occluded, off-screen or cutscene cues as unknown. Reset visible trackers by room and presentation lifetime. (inferred)
- Base numbers above are calibration evidence. Use an observed cue's own age, not an AI countdown, future spawn, invulnerability field or hidden poison stack. Keep exact parameters and effect origins in local logging only. (inferred)

#### Minimum evidence per observation (inferred)

1. Store a hazard family only when there is a rendered object or effect. Use a present bit and a separate confidence/unknown bit for lost visibility.
2. Record position and orientation on the sample where the cue is visible. A generic sprite heading can disagree with the projectile after a deflect, so remove the estimate or re-track the projectile on a visible reversal.
3. For a detached impact marker, keep its drawn centre and axes, plus an observed phase. An animation template constant is insufficient evidence that the marker is currently visible.
4. For a use prompt, `ScreenAnchors.UsePrompts[objectId]` is written by `ShowUseButton` at actual text creation and removed via the hide path. For a health or price value, use the processed text payload for that shown item. [`Scripts/UIScripts.lua:2182–2245`]
5. Only an exposed skull countdown is a timer cue. For an ordinary trap, distance, facing and warning age derived from consecutive frames are enough to begin. Treat a hide, missed sample or inactive animation as unknown if presentation history is incomplete.
6. Cure routes need a readiness cue and a target prompt even while combat is active. Empty pool appearance conveys the lockout. Use elapsed time since the agent saw the change as a retry estimate and confirm the pool is visibly full before committing.
7. Freezing accepts fresh Rush, Shout, Attack1/2/3 or AutoLock input in its escape loop. Prefer a valid input with safe behaviour on the unfreeze frame. [`Scripts/Combat.lua:3822–3847`]

### 3b. Decisions for the heuristic and macro walker (inferred)

The heuristic sees enemies and HUD and can react to an HP drop within 95 units of an enemy. The macro walker swings after a 0.4 s stall then sidesteps. The combat unstick wrapper can overwrite movement for eight decisions, so evaluate the final proposed motion against the same hazard check. [`agent/policy/heuristic.py:11–68`; `agent/macro/driver.py:32–74`; `agent/policy/unstick.py:38–62`]

1. Check the full segment and landing for each candidate movement direction over a starting 0.25–0.35 s horizon. Enlarge visible shapes by an initial 40–60 units and refresh each sample. Reserve clean dash for imminent impact or an urgent escape from a contact hazard.

2. Leave primed explosive warnings immediately. Start with ellipse semiaxes of approximately 460×260 for a barrel and 510×285 for an egg, if the visible art supports the calibration. Use the shortest clear way out. Do not swing at an unlit explosive in the projected escape lane.

3. Start with 150 units of clearance from a ready pressure plate. If it primes beneath the hero, leave laterally or dash to clear ground. Cross a dart lane perpendicular, using the last visible shot and actual projectile clearance as evidence.

4. Keep an initial 275 from an idle blood mine and 350 on the long axis from an armed mine. Start with 460 on the long axis for an impulse pull, then calibrate from the art. When pulled, choose an outward dash ending beyond the drawn blast after accounting for shortened travel.

5. Check that an Asphodel dash lands on visible dry ground with about 60 units margin. Stop chasing across unverified ground. If the magma cue appears, immediately head for the nearest visible shore or a recently observed dry point.

6. Treat bolts, saws, spears and axes as lanes and impact shapes. Start with a 60-unit perpendicular margin and a 0.35 s crossing horizon. Keep out of the spear's 150-unit forward reach plus margin. Use safe cover for Satyr darts, and check the axe footprint independently of its floor trigger.

7. Once poisoned, prioritise the best safe usable pool route across the visible choices, regardless of HP. Interact once at the prompt, confirm the vignette clears, then leave towards safe ground during the short reapplication block. If no route is visible, keep moving away from darts/pools and reassess. Clearing the room is an alternative only when the last kill is visibly imminent.

8. Give smoke a small avoidance cost and steer by previously seen free ground while obscured. Follow the shown freeze escape inputs on confirmed petrification and stop attempting attacks on a stall alone.

9. Swing once only at a positively identified ordinary breakable within an initial 150 units and on the path; confirm clearance, then choose an alternate way around if needed. Replace blind waiting near a hazard with short, interruptible checks. Stop on the relevant visible use prompt.

10. Resolve blocking fountains and useful food before more combat. In Styx, stop searching additional wings once the sack is secured and the visible survival budget supports the last fight.

| Visible condition | Initial escalation (inferred) |
| --- | --- |
| Critical HP, ≤35% or ≤25 HP, with no normal revive | Prefer a safe story door or affordable shop and visible recovery opportunities. Promote a food icon but account for the possible combat before collecting it. |
| Strained, ≤55% HP or fewer ready revive pips than planned | Promote lit food if missing ≥20% HP, then compare heart, shop and story by access and risk. Penalise skull/elite, double boon Trial and hidden exits when fragile. A +25 heart gives more immediate HP than 40% food at max HP below 62.5, or when missing HP limits the food below 25. |
| Stable, >55% HP with reserve pips | Preserve boon/hammer priority; rank reachable paths higher when rewards are comparable. Buy food according to actual clipping and posted price. |
| Patroclus choice presented | Prefer refill at two or more missing eligible pips, or one missing near a boss/Styx. Prefer Gold when immediate HP is low and few pips are refillable. Prefer Jerky when healthy with reserves. |
| Well or shop purchase presented | Prioritise affordable Kiss with an eligible empty pip. Prefer instant healing to entry healing at critical HP with immediate combat risk. At half HP or lower, shown 50-Obol large food is a strong purchase. |
| Styx wing choice | Prefer ordinary marks over elite skulls when fragile, with shown reward and path as tie-breaks. Rewards arrive at wing end. The policy gets no hidden sack assignment. |

#### First safe action order (inferred)

| Priority | Condition | Action and confirmation |
| --- | --- | --- |
| 1 | Recent warning overlaps current position or planned endpoint | Exit the footprint, release attack, and re-evaluate the new point. |
| 2 | Styx poison cue present and route is safe | Approach full pool, use on prompt and verify vignette clears. |
| 3 | Frozen presentation persists | Send accepted escape presses with releases, then reassess hazard occupancy. |
| 4 | Planned straight walk crosses visible active hazard | Take a perpendicular waypoint or wait for visible clearance and replan from the new frame. |
| 5 | Clear route and suitable target | Resume combat or approach the use prompt using the existing macro. |

- If input sampling or observations stall, hold a neutral action or finish the shortest checked escape. Avoid queueing an attack or two sustained sidesteps based on stale geometry.
- In a multi-hazard route, prefer an endpoint farther from the second hazard over the geometrically shortest escape from the first. On repeated stalls, retry only while the new observation shows a feasible alternate path.
- Mark suppressed actions in evaluation logs as hazard overrides with the visible condition that fired. This can distinguish true avoidance from losing movement time.

### 3c. Learning and damage metrics (inferred)

- Log one event per applied hero hit with room/phase, monotonic sequence, game time, pre-hit HP, loss before any revive, incoming adjusted damage and source weapon/projectile/effect/attacker. Join entry HP to `DamageHero` before `CheckLastStand`. Capturing the outer damage function's return alone can see a revived hero after it yields. Preserve original game calls and test nested hits. [`Scripts/Combat.lua:723–804`, `:1143`, `:1454–1502`]

- Bin spike, dart trap, barrel, egg, blood mine, impulse mine, ballista, spear, axe, saw, terrain lava, splash, puddle, poison DoT, Satyr dart direct, Hades arena hazard, other combat, self/cost and unknown. Record poison origin as vent/puddle/dart/mixed only with reliable primary evidence. A built-in trap damage category is insufficient because blood mines declare enemy damage. [E:26684; `Scripts/Combat.lua:438–465`]

- Report by chamber and run HP loss and contact count per source, hazard exposures, poison applications and time to cure, revive expenditure, and HP at entry/exit. Separate combat and after-clear walking. Compare per-run depth, boss-entry HP/pips and completion time. Use an unknown bin and reconcile to the health ledger and, where applicable, the game's attacker totals. [`Scripts/Combat.lua:1205–1211`]

- Record healing separately with source, effective heal, max-HP change and clipping. A death-save is an expenditure plus a heal. The current endpoint-based penalty can miss a hit that is followed by healing or revive within one decision interval. [`agent/env/combat.py:138–163`]

- Use the existing fractional damage penalty with per-event loss and a small extra cost for a persistent revive loss. Compare a capped hazard-specific weight against the unweighted variant under matched settings. Avoid cure bonuses that could reward becoming poisoned. Track clear rate and time with HP saved.

- Extend the current four nearest trap slots (offset, disabled, present, recent fire) with visible family/phase, edge or safe landing direction, projectile heading, poison/lava flags and visible usable pool direction. Keep valid/unknown masks and rank urgent visible threats ahead of closer idle objects. [`agent/env/observations.py:9–16`, `:122–147`]

- Recollect behavioural cloning examples with safe movement actions and newly available cues. Score turn, retreat, crossing and cure decisions separately from stationary frames. Keep damage attribution out of both online and training policy input.

#### Suggested review slices (inferred)

| Slice | Measurements |
| --- | --- |
| Hazard contacts during combat | Source HP lost per chamber, contacts, exposure opportunities and clear rate. |
| Macro traversal after required kills | Hazard HP lost, attempted swings, failed prompt arrivals and time to leave. |
| Poison episodes | Time from drawn cue to confirmed clear, source-attributed HP, heals and revive losses. |
| Health decisions | Immediate versus delayed heal, effective HP restored, eligible pips gained, and boss-entry HP/pips. |
| Ledger sanity | Previous HP minus applied loss plus effective healing and max-HP-linked changes equals next HP where no phase/reset marker intervenes. |

- Separate damage-lost-to-overkill from adjusted incoming HP on lethal events. The former is the physical health ledger; the latter measures the threat if the hero had started a hit with more HP.
- Record the event schema version and game clock convention alongside the run. Mark old samples with unavailable damage attribution as unknown rather than interpreting silent logs as zero hazards.

## 4. Ten priorities for a Heat 0 clear (inferred)

| Rank | Work | Effort | Acceptance signal |
| --- | --- | --- | --- |
| 1 | Remove blind macro swings; add spike and armed barrel movement overrides. | M | Fewer Tartarus trap hits while fighting and traversing, at comparable clear time. |
| 2 | Add per-hit source logging and a separate healing ledger. | M | Reconcile totals through heals, stacked ticks, and a revive. |
| 3 | Recognise and use visible fountains, healing pickups and low-HP door options. | M | Use available healing and reach exits reliably with more HP. |
| 4 | Segment visible lava and verify dry dash endpoints. | L | Less Asphodel lava damage without increasing stalls. |
| 5 | Add poison/pool cues and interruptible cure routing. | M | Shorter cue-to-cure time and less poison damage per episode. |
| 6 | Add drawn lane/impact checks for darts, ballista, saw and axes. | L | Fewer lane hits and reliable crossings. |
| 7 | Score refillable pips for Patroclus and Well, keep Mirror and Collar progression. | M | More reserve pips and HP at boss entry with matched progression. |
| 8 | Add Hades urn/hands and lodged cast recognition. | M | Fewer hands catches and follow-up hits while vulnerable. |
| 9 | Add per-family mine, egg and smoke markers after the basic safety work. | M | Fewer mine and egg hits without costly smoke detours. |
| 10 | Re-record behavioural cloning and compare PPO variants. | L | Better turn, dash or cure decisions and better Heat 0 clear/boss-entry results. |

## 5. Open questions for authorised live verification

1. Align spike animation, body and impact against clips, then adjust the initial 150-unit corridor margin.
2. Measure the barrel and egg warning ellipses. Check whether a lit exit can coexist with a primed explosive and when the revived egg becomes risky again.
3. Verify emitter categorisation, linked dart trajectories, lingering saws at clear, and the named projectile-defence exception under the appropriate configuration.
4. Measure lava first damage and tick reset after a dash. Calibrate the dry landing margin on multiple island and shoreline layouts.
5. Identify large and small rat puddles and repeat-stack poison origin. Confirm pool use range, path hazards and cure response.
6. Record rendered fountain amounts in all three post-boss passages, Elysium reprieve and the sack room, with and without Contractor upgrades. Compare Life Essence's visible price and HP.
7. Verify the rare food icon against archival clips if available. Test the fallback branch offline during implementation. Establishing other natural vanilla occurrences would require further spare-save evidence.
8. Verify Patroclus's choices with full, empty and Stubborn pips, including Athena or Lucky Tooth effects on visible slot order.
9. Check persistent visual cues for Hades's lodged cast, green urn hands, smoke blur and petrification.
10. Validate ledger sequence and sums during multiple hits per sample, lethal hits, invulnerability, slow motion and encounter transitions.


## 6. Disagreements with the first pass

| First-pass claim or proposal | Reconciliation |
| --- | --- |
| Export `fusing` directly from `FuseActivated` because that flag and decal start together. | The flag is set at `Scripts/Combat.lua:3681`. `Scripts/CombatPresentation.lua:3632–3644` waits 0.05 s before drawing the decal. The flag survives the decal stop and, for the egg, the dormant wait until `Scripts/Combat.lua:3690–3694`. Export the phase while its cue is drawn. |
| Promote dart/saw/bolt rows from `info.shots` to policy input and use the inferred line. | `mod/AgentBridge.lua:739–758` records the owner's pose for logging. `Scripts/Combat.lua:2259`, `:2285` do not provide an authoritative projectile path. Ballista and saw check obstacles and differ in unit penetration (P:7971–7973, 8028–8030). Require a validated visible trajectory and stop predictions at observed disappearance or collision. |
| Use the cure pool's cooldown as a direct readiness source. | `Scripts/Interactables.lua:912–927` swaps from empty to full appearance as it changes usability. Read the shown state and prompt. |
| Use nearest `LavaTile`/`LavaSplash` positions to escape. | The tile projectile has a null graphic and uses a polygon (P:8754, 8770–8772). Track drawn shores and reticles. `Scripts/Powers.lua:438–468` separates the positive-damage vignette from the slow-effect flag. |
| `IgnoreInvulnerabilityFrameTrigger` proves dash invulnerability cannot stop Styx poison or lava. | `Scripts/Combat.lua:1164–1169` uses that field to decide whether a hit *triggers* subsequent invulnerability. The damage path's separate rejection is at `:732–737`. Lava's `IgnoreDodge` is authored separately (P:1686, 8732–8734). Dash exit remains useful; mitigation and ramp reset need live checks. |
| Every mine is Neutral and covered by the same Sure Footing classifier. | `BloodMine` sets `DamageType = "Enemy"` at E:26684. `Scripts/Combat.lua:455–456` tests for Neutral. Classify the mine by source weapon for metrics. |
| Premium Vintage is the fountain boon, and every listed heal uses the ordinary healing multiplier. | `Game/Text/en/HelpText.en.sjson:1985–1997` identifies Premium Vintage as the max-HP-from-Nectar boon and Strong Drink as the fountain boon. `Scripts/Combat.lua:1496–1502` computes Last Stand healing directly from its flat or rounded max-HP amount. |
| Treat the Well's `HealDropRange` and Kiss as ordinary Charon stock, and Elysium fountains as a single percentage. | `Scripts/StoreData.lua:3–50` and `Scripts/StoreScripts.lua:791–799` give the Well pool. `Scripts/StoreData.lua:81–117` gives ordinary world stock with the distinct 40% food. Elysium's named 40% template is at `Scripts/ObstacleData.lua:725–732`. Its post-boss room override references generic 20% at `Scripts/RoomDataElysium.lua:762–768` and `Scripts/ObstacleData.lua:679–686`. |
| List `RoomRewardHealDrop` as a lit door without separating ordinary availability from fallback. | Both passes agree it can appear. `Scripts/RunManager.lua:1607–1616` identifies the two-refill fallback and `Scripts/RoomManager.lua:4907–4932` routes it to the lit preview. |
| Give a positive reward for drinking at a cure pool. | `Scripts/Interactables.lua:912–919` permits an unpoisoned use when ready. Per-use reward could pay for empty actions or encourage entering poison to set up a cure (inferred). Use loss and exposure metrics and compare shaping against actual survival. |

The first pass correctly distinguishes speed-neutral temporary lava puddles from slowing map tiles (P:1698–1705, 8761–8768). The facts above retain that distinction. Both passes agree on the core spike, dart, barrel, axe, saw and cure numbers.
