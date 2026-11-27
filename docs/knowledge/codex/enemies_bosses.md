# Hades enemy and boss digest

## 1. Scope and sources

First Hades, Heat 0, without God Mode, with the default Stygian Blade as the initial weapon. This is a static read of the local macOS build and wiki dump. All proposed policy rules, priorities and timing margins are hypotheses (inferred). No game sessions were run.

- Local wiki: *Tartarus*, *Asphodel*, *Elysium*, *Temple of Styx*, *Furies*, *Bone Hydra*, *Asterius/Combat*, *Theseus/Combat*, *Hades/Combat*, *Charon/Combat*, *King Vermin*, and enemy pages linked by the regional articles. The wiki is useful for player-facing names, shapes and fight descriptions.
- Spawn scope: Scripts/EnemySets.lua:67, :151, :311, :374, :465 and Scripts/EncounterData.lua:349, :2787, :3520, :3731, :3799, :3909, :3942, :4015. Room eligibility also matters. A defined encounter or weapon can be unused or Pact-gated.
- Definitions: Scripts/EnemyData.lua (stats and encounter AI), Scripts/WeaponData.lua (weapon AI), Scripts/EnemyAI.lua (execution). Game/Weapons/EnemyWeapons.sjson maps weapon to projectile. Game/Projectiles/EnemyProjectiles.sjson contains damage and geometry. Game/Units/Enemies.sjson ties collision and landing moves to actual damage sources.
- In the tables, **E/W/P/G/U** are line references into EnemyData.lua, WeaponData.lua, EnemyProjectiles.sjson, EnemyWeapons.sjson and Enemies.sjson respectively, at the paths above. The first number identifies the relevant definition or block.

## 2. Facts with numbers

### Reading the tables

- **HP+A** is base maximum HP plus base armour. Normal/elite values share a row where possible. Base numbers describe the build, while room, elite and trait overrides can change effective values. Scripts/RoomManager.lua:4064-4096 applies health, pre-damage and armour modifiers. Elite badges and armour appear at Heat 0.
- Damage is the base value per projectile, hit or tick before modifiers. R is projectile range where present. A is the horizontal blast radius. An A plus a Y scale describes an ellipse. Unit sizes, launch offsets, knockback and timed/dynamic collision volumes affect actual contact.
- **AI** denotes an approach/attack trigger distance. **Ram** denotes a separate proximity trigger. Neither directly measures collision reach. Exact hit volumes for many arcs and moving attacks require frame-aligned tests.
- Seconds refer to scripted world time. **Wind** is nominal wind-up from the relevant pose/FX command to firing. Add `PreFireDuration` where noted, and consider travel or fuse separately. **Anim** means the code waits for animation/engine motion, so the onset-to-impact lead needs clip measurement. **?** means unresolved. `CalcEnemyWait` scales waits, applies rage and enforces minimums (Scripts/EnemyAI.lua:4475). Cue duration can differ from nominal wind-up.
- Avoidance and kill order in the tables are inferred. P1 is high intervention priority, P2 is opportunistic and P3 is usually low priority. An active threat intersecting the hero overrides the ranking. A near-dead enemy can move up if one confirmed hit removes it.

### Tartarus ordinary enemies

| Enemy and HP+A | Attacks, cue, nominal lead and range | Avoidance / priority (inferred) |
| --- | --- | --- |
| Numbskull `Swarmer` 30, `SwarmerElite` 30+50 (E762, E811) | `SwarmerMelee` 3, charge pose/flash 0.50, AI 350, forward dash plus 0.30 projectile fuse (G53/P72). | P2, interrupt ordinary skulls or side-step each rush. One cheap kill can thin a pack. |
| Skullomat `LightSpawner` 120 (E3517) | Summons `Swarmer`, nominal spawn interval 1.2 s (E3532); the spawn has no direct attack damage. | P1 if spawning and accessible, otherwise finish a lunging skull first. |
| Wretched Pest `ThiefMineLayer` 40, `ThiefMineLayerElite` 40+60 (E1229/E1301) | `MineToss` 0; `BloodMineBlast` 5, A300 × 0.58. Approach within 225 can trigger `BloodMineActivated` and `BlastWarningDecal`, fuse 1.0 (G4308, P8444/P8506, E26677). Thief's 0.10 wind describes toss. | P2, cut off retreat; avoid walking past the mine centre while chasing. |
| Wretched Lout `PunchingBagUnit` 210, `PunchingBagUnitElite` 210+310 (E1035/E1063) | `PunchingBagUnitWeapon` 8, lean/flash 0.66; AI 600, forward self-velocity 4000, projectile fuse 0.24 (W14165/P497). | P2, lateral escape on lean. Retreat along the attack axis leaves a long contact corridor. |
| Wretched Thug `HeavyMelee` 160, `HeavyMeleeElite` 160+480 (E332/E358) | Club arc `HeavyMelee` 10, raised club/flash 0.40 + 0.13 pre-fire, AI 200 (W14068/P410). Visible Double Tap badge can add an elite sequence, 0.20 wind plus three shockwaves of 13, R900 (E381/W14124/P7666). | P2, step across the attack axis; stagger ordinary thugs. Wait out the second wind for Double Tap. |
| Wringer `DisembodiedHand` 140, `DisembodiedHandElite` 140+230 (E560/E645) | `DisembodiedHandGrab` 5 plus disabling grab; curled pose/flash 0.30, AI 150, contact projectile fuse 0.30. Elite uses shorter recovery (W14536/W14581/P11064). | P1 while it approaches a crowded fight. Avoid the front, then punish on release. |
| Wretched Witch `LightRanged` 80, `LightRangedElite` 80+120 (E1646/E1684) | Orb 5, R1200, speed 570. Charge pose/flash 0.50 normal and 0.25 elite; elite uses three fire ticks (G1348/G1370/P2672). | P1, break the ranged crossfire and side-step visible shots. |
| Brimstone `HeavyRanged` 60, `HeavyRangedElite` 60+90 (E2163/E2231) | `HeavyRangedWeapon` 1 per contact tick, R840, AI 700; crystal aim/flash, animation-dependent lead, tracking beam (G3116/P6228). | P1, close from the side or use an intervening pillar until the beam drops. |

### Tartarus mini-bosses

| Encounter and HP+A | Attacks and tells | Avoidance / priority (inferred) |
| --- | --- | --- |
| Bloodless pair `BloodlessGrenadierElite` 500+700 each (E4543, Scripts/EncounterData.lua:4233) | 12 per lob or cluster impact; toss pose and marked landing zones. Move details in Asphodel table. | P1. Concentrate sword hits and recoveries on one bomber. Route around blast ellipses before pursuing. |
| Wretched Sneak `WretchAssassinMiniboss` 300+700 (E532, Scripts/EncounterData.lua:4052) | Teleport/visible blink and rear stab `WretchAssassinStab` 8, Wind 0.10, AI room-wide with teleport behind. `WretchAssassinRanged` three bolts of 4, Wind 0.20, R1200, speed 3000 (W13953/W14008/P294/P358). | P1 on reappearance. Move sideways through the vanish window; reacquire the rendered body and attack during recovery. |
| Doomstone `HeavyRangedSplitterMiniboss` 850+1325 (E2467, Scripts/EncounterData.lua:4160, :4207) | Eight beams, raw 1.5/tick, R3000, Anim wind, 3.75 s fire duration (G3172/P6280). Damage spawns up to 12 `HeavyRangedSplitterFragment` 20+20 (E2512/E2589); charge/flash 0.30 configured, linking beam 1 per hit tick (W16078/G3186/P6317). | P1 main crystal; its death wipes fragments. Kill a fragment first only if that opens the safe route. Use cast from a gap, then burst the main target alongside a safe beam angle. |

Scripts/RoomDataTartarus.lua:783-979 selects the pair, Sneak and Doomstone rooms. Encounter definitions also include `SwarmerHelmeted` 30+400, 6 per rush, 0.50 charge plus 0.30 pre-fire, 3–5 fire ticks (E910/W14645/P133), and other elite Bloodless pairs (Scripts/EncounterData.lua:4111, :4287, :4340, :4393). Those definitions alone do not establish regular Heat 0 room eligibility.

### Asphodel ordinary enemies and mini-bosses

| Enemy and HP+A | Attacks, cue, nominal lead and range | Avoidance / priority (inferred) |
| --- | --- | --- |
| Bloodless `BloodlessNaked` 310, `BloodlessNakedElite` 310+250 (E4103/E4160) | `BloodlessMelee` 9, lean/flash 0.42 + 0.10 pre-fire, AI 170, velocity 1800 and projectile fuse 0.15 (W2443/P3331). Hops reposition it onto land. | P2, leave the attack axis per flash and punish the return to idle. |
| Bone-Raker `BloodlessNakedBerserker` 400, elite 400+325 (E4218/E4307) | `BloodlessMeleeBerserkerCombo1/2` raised arms/flash 0.50, AI 500 for opening combo. `BloodlessMeleeBerserker1/2` 7 per swipe, chained with little or animation-dependent wind (W2478/W2508/W2534/W2569/P3394/P3468). | P1 up close. Leave the whole sequence, then re-enter; avoid trading through armour. |
| Inferno-Bomber `BloodlessGrenadier` 500, elite 500+700 (E4459/E4543) | `BloodlessGrenadierRanged` 12, A280 × 0.58; toss pose, nominal default wind 0.30 with animation wait, then 0.30 fuse from touchdown. Display uses a shadow and touchdown graphic. `BloodlessGrenadierCluster` throws three lobbed bombs, 12 each, A280 × 0.58, 0.50 before jump + fuse. Death drop 12 (W2669–2758, P3562/P3648/P3656). | P1 when lobs constrain landing zones. Step out of the landing footprint and clear the body on final swing. |
| Slam-Dancer `BloodlessSelfDestruct` 500, elite 500+600 (E4571/E4655) | `BloodlessGrenadierDive` 14, A340 × 0.58, Anim crouch/jump, AI 200. Death lob 10, A200 × 0.58, fuse 0.30 (W2759/G2000/P3841/P8399). | P1 on dive, then punish. Leave corpse before its death bomb lands. |
| Burn-Flinger `BloodlessPitcher` 350, elite 350+400 (E4683/E4788) | `BloodlessPitch` straight and `BloodlessPitchCurve` bend both 10, R1400/1200 and A200 × 0.58; spinning toss, Anim with nominal 0.8–1.8 wind. Elite straight wind 0.8–1.0, curve volley 1.7; death-lob projectile 10 (W2816–2895/P3727/P3797/P3810). | P1 in crossfire. Move across early flight path, then check the bend and floor marks. |
| Wave-Maker `BloodlessWaveFist` 430, elite 430+450 (E4331/E4430) | Wave 7, R1300, speed 150. Fist-up/flash 0.80, AI 700; elite can repeat pattern (W2896/W2937/P3849). | P2. Cross perpendicular to the wave front, or use a free lane. |
| Spreader `SpreadShotUnit` 150, elite 150+225 (E1807/E1881) | `SpreadShotWeapon` five projectiles configured in the weapon, 5 each, R1600, speed 450, fan charge 0.25/0.50 normal/elite (G1409/P2738). | P1 in groups. Exit the fan before closing or cross after visible lanes open. |
| Gorgon `FreezeShotUnit` 150, elite 150+280 (E5242/E5337) | `FreezeShotWeapon` 2 plus nominal 6 s `FreezeStun` with drawn `StatusIconPetrified`, homing R3000, speed 410 with 2.2 fuse, charge/flash 0.30, elite five ticks (G1535/P2868/P2894). | P1. Prioritise petrification over raw pebble damage, and avoid lateral moves into magma. |
| Dracon `RangedBurrower` 120, elite 120+180 (E3003/E3096) | Burrow 0.10 locomotion wind. Ranged strike 7 plus homing, muzzle pose 0.30, R1600, AI1000 (W14401–14496/P1889). | P2 while burrowed, P1 if a visible surfaced Dracon is accessible and shooting across the crossing. |
| Skull-Crusher `CrusherUnit` 420 (E4860) | Tracked shadow and falling FX, Anim; AI 75 is positioning. Landing weapon `CrusherUnitTouchdown` 12, A380 × 0.60, fuse 0.02 (U2445/P1084). | P1 dodge once landing position settles, then punish grounded recovery. Check dash endpoint for magma. |
| Skullomat `LightSpawnerElite` 500+500 (E3553), Numbskull and Brimstone in eligible sets | Spawner repeats Numbskull summons; skull/beam attacks as in Tartarus. Asphodel's challenge set includes elite Brimstone (Scripts/EnemySets.lua:206). | P1 for spawner pressure and active beams. |
| Megagorgon `HitAndRunUnitElite` 1200+2000 plus `CrusherUnitElite` 500+1200 (E5972/E4986, Scripts/EncounterData.lua:4446) | `FreezeShotSpray/Spread` 2 per shot with petrify, 0.50 before single repeated or six-way spread, R3000 (W15050/W15071/P2933). Elite Crusher landing 16, A420 × 0.60 (U2486/P1179). | P1 for both, lead with Megagorgon if reachable. Preserve a dash for the shadow and avoid the freeze-to-slam chain. |
| Witches' Circle `SpreadShotUnitMiniboss` 425+850 each (E1935, Scripts/EncounterData.lua:4486) | Four spreaders; charge 0.50, radial 18, fan 5 or cross 4 projectiles, 5 each, R1600 (W14746–14815/P2738). | P1 whichever is safest to isolate. Stay off the central intersection and exploit clear lanes between volleys. |
| Barge of Death `WrappingAsphodel` (Scripts/EncounterData.lua:2787) | Mixed elite Bloodless on moving terrain; attacks above. Dire `ShieldRangedMiniBoss` 1200+3750 appears in the upgraded encounter `WrappingAsphodel2`, applies shields with 0 direct damage, A875 and 1.05 flash (E2944/P2623, Scripts/EncounterData.lua:2960). | Target a ranged Bloodless or off-axis melee foe; stay on the barge and route away from marked blasts first. |

### Elysium ordinary enemies and mini-bosses

| Enemy and HP+A | Attacks, cue, nominal lead and range | Avoidance / priority (inferred) |
| --- | --- | --- |
| Brightsword `ShadeSwordUnit` 700, elite 700+400 (E6764/E6857) | Dash slash 10 + chained reverse slash 10; shoulder charge 0.42 + 0.10 pre-fire, next slash 0 configured, AI 240. Overhead wave 13, R900, tell 0.50, one or two shots (W2989–3159/P4102/P4170/P4392). | P2, stop swinging for both slashes. Sidestep the wave and strike the recovery or the Eye. |
| Greatshield `ShadeShieldUnit` 650, elite 650+550 (E6609/E6690) | `ShadeShieldMelee/Elite` 9, 0.55 stance/flash, AI 310, immediate elite repeat possible; `ShadeHunkerDown/Elite` 13 per wave, R1100, 0.35 brace, one/three waves. Unit has 140° invulnerable coverage (W3202–3399/P3973/P7095/U1227). | P2 if exposed flank, P3 while frontal guard is held. Attack the Eye before taking another front-guarded fight. |
| Longspear `ShadeSpearUnit` 850, elite 850+500 (E6443/E6539) | `ShadeSpearThrustSingle/Thrust` 15 per jab, 0.50 pose/flash, R450, AI 230 for single; elite chain 0.30 and 0.15. Leap 0.55 pose, AI 400, landing 10, A350 × 0.60 (W3844–4103/U1172/P5633/P6154). | P1 while landing or jabbing towards the hero. Move cross-axis through the chain and spatially clear the landing ellipse. |
| Strongbow `ShadeBowUnit` 450, elite 450+350 (E6280/E6371) | `ShadeBowRanged` arrow 10, R1200 at speed 3000; drawing bow and targeting reticle, configured 1.35 + 0.50 pre-fire. Elite `ShadeBowRangedRapidFire` uses 1.10–1.80 + 0.35, three fire ticks (W3444/W3697/P5333). | P1. Use pillar/line break or timed cross-axis dash. Check for the next arrow before re-entering. |
| Exalted Eye `ShadeNaked` 150, elite 150+50 (E6099/E6208) | `ShadeSideDash` displacement only. Respawn action replenishes a fighter if the exposed soul reaches its rearm condition. | P1 when a quick hit finishes it. An Eye can outrank an intact enemy with armour if the immediate lane is safe. |
| Flame Wheel `ChariotSuicide` 60, elite 60+60 (E3308/E3395) | `ChariotRamSelfDestruct` 10, A310 × 0.50, rush pose/fuse 0.50, Ram 10 with up to 6.0 chase; death blast 10, A220 × 0.50 (W13693/W13706/P658/P715). | P1 if actively converging. Kill at range or bait outward, then dodge the area. |
| Nemean Chariot `Chariot` 1100, elite 1100+700 (E3144/E3244) | `ChariotRam` 19, wind 0.50 pose, Ram 80, up to 2.0 chase (W13676/P550). Can re-contact; corridor and obstacles matter. | P1 during charge. Evade across axis or break the line; attack after pursuit ends. |
| Soul Catcher `FlurrySpawner` 1100 (E3696) | `FlurrySpawnerWeapon` 3 per butterfly, 18 configured, speed 200, fuse 15; flash 1.0 and drawn swarm (W4122/G2861/P5680). | P1 if butterflies accumulate. Attack through the free side and clear a path through the swarm. |
| Voidstone `ShieldRangedElite` 350+350 (E2846) | Shield pulse 0 damage, A650 × 0.56, 1.05 flash; `ShieldRangedSelfDestruct` with no allies, 0 damage and 2.0 configured flash segment (E2746/W14998/P2579/P2656). | P1 when actively shielding a group, P3 as last enemy if self-destruction is imminent. |
| Splitter `SplitShotUnit` 250, elite 250+345 (E1981/E2059) | Orb 10, R1200; ten split children 5 each, R1200, charge/flash 0.50. Elite fires three parents (G1506/G1528/P2756/P2809). | P1 in corridors. Give the orb a wide berth where it breaks; avoid being the nearest point to the split. |
| Dire Soul Catcher `FlurrySpawnerElite` 2000+2400 and `ShadeNakedElite` (E3785, Scripts/EncounterData.lua:4523) | Same 3-damage butterflies at speed 250, 1.0 flash. Visible respawning Exalted compound the pressure (G2880/P5727). | P1 main Catcher, then clean up near-dead Eyes where safe. Do not let an Eye pull the target selector across a swarm. |
| Asterius `Minotaur` 14,000 (E20381, Scripts/EncounterData.lua:4015) | Same axe, leap and rush family as stadium. Phase change 50%; solo ends at 20% (E20459, Scripts/RoomEvents.lua:1902). | Solo plan below. Winning gives an 80%-HP stadium Minotaur in that run (E20411, Scripts/RoomManager.lua:4070). |

`MiniBossShadeMagic` is referenced by the debug-only `C_MiniBoss03` room (Scripts/RoomDataElysium.lua:1063–1077). It schedules `ShadeMagicUnit` (Scripts/EncounterData.lua:4616). It falls outside the normal Heat 0 route.

### Temple of Styx

| Enemy and HP+A | Attacks, cue, nominal lead and range | Avoidance / priority (inferred) |
| --- | --- | --- |
| Crawler `Crawler` 1 (E7147) | `CrawlerRush` initiates pursuit; `CrawlerRam` 3, idle/shake/flash 0.25, Ram 50, up to 1.0 chase (G460/G475/P838). | P1 when clustered in one swing, otherwise do not chase a single rat through hazards. |
| Gigantic Vermin `RatThug` 1600, elite 1600+1400 (E7298/E7403) | Bite 25, raised head/flash 0.50, AI 250, A210 × 0.55; 120 barrel. Shake 0.40, base 0 and 4–6 puddle shots; puddles inflict Styx Poison (W4385/W15298/P9681/P9760/P9831). | P1 while emitting pools, P2 for safe recovery hits. Do not use a radial dash if it ends in a puddle. |
| Satyr Cultist `SatyrRanged` 1300, elite 1300+1100 (E7004/E7063) | Poison dart 1 plus poison; normal one, 0.80 crouch; elite three, 0.60, R1000 at speed 2000 (W4333/W4351/P9884/P9983). | P1, get off the dart axis or behind cover. Cure upon observing poison if reachable safely. |
| Snakestone `HeavyRangedForked` 850, elite 850+650 (E2280/E2378) | Tracking 3/5 beams, 2 per tick, R1300, crystal wind Anim (G3138/G3149/P6262). | P1 under sustained beams. Move through a gap early or close from the side, with a clear exit. |
| Bother `ThiefImpulseMineLayer` 500, elite 500+500 (E1353/E1456) | Grenade 25, R1700, base A410 with X/Y scales 0.85/0.40, 0.10 toss wind, `BlastWarningDecal` (W14939/G1648/P3132). | P1 when overlapping rings cut off an exit. Attack on clear ground when its retreat opens. |
| The Verminancer `SatyrRangedMiniboss` 1300+2500 (E7094) | `SatyrMinigun` 5–7 darts per sequence, 1 each plus poison, 0.35 pose/flash, R2000 (W4251/P9954). | P1. Wait out the visible volley before crossing it and watch for fodder. |
| Dire rat `RatThugMiniboss` 1600+5500 (E7425) | Bite 25, 0.50, A140 × 0.55 with forward velocity 3000; shake 0.40, 25–35 attempts to create poison pools (W4426/W15320/P9713/P9876). | P1, burst during recovery, preserve clean lanes to the curing pool. |
| Dire Bother `ThiefImpulseMineLayerMiniboss` 500+2500 (E1519) | Six bombs with 25 each, base A410 with X/Y scales 0.85/0.40, R1700 (G1668/P3132); treat the entire visible pattern as occupied. | P1. Hold an exit in reserve and burst one flank after detonation. |
| Dire Snakestone `HeavyRangedForkedMiniboss` 850+4500 (E2419) | 12 beams, 2 per tick, R1800, nominal projectile tracking rate 0, Anim crystal charge (G3154/P6270). | P1 unless an immediate poisonous add blocks the exit. Move into a visible gap before committing. |
| Tiny Vermin `CrawlerMiniBoss` 12,000 (E7254, Scripts/EncounterData.lua:541) | Rush 22, 1.50 charge dust, fast forward velocity; reburrow cue 1.50 pre-teleport, 0.50 after teleport plus 0.10 wind, eruption weapon actually uses `CrusherUnitTouchdown` 12 with A380; howl 1.0 summons `RatThug` (W13230/W13263/W13337/W13394, G5596/P890/P1084). | P1 main rat. Leave dust path and eruption area. Kill a blocking rat add when needed for safe approach or cure. |

Poison darts apply 1 per stack per scripted 0.13 s tick after 0.50 delay, duration 8, cap 10 stacks (P9938). Puddles can apply poison on contact with zero direct hit damage (P9760). Use the drawn green vignette/effect and the visible curing pool, which clears poison and blocks reapplication for 0.75 s (Scripts/Combat.lua:1462). Cerberus is a gate interaction with the Satyr Sack at Heat 0 (Scripts/RoomDataStyx.lua:625, :1180). See Pact phase 2 of Hades for the separate Cerberus assist outside this target (E22563).

### Furies

| Boss / weapon | Damage and base cue | Attack extent and counter (inferred) |
| --- | --- | --- |
| Megaera `Harpy` 4400. `HarpyLunge` | 13; `FuryLungeCharge` 0.82 then dash; lacks target tracking during charge (E9963/W4432/P6327). | AI 600, R700 plus body travel. Step sideways as the line sets, then strike the post-lunge recovery. |
| `HarpyWhipWhirl` | 15; `FuryWhipWhirlCharge` 1.0 (W5170/P6739). | A550 × 0.58, AI 200. Exit the ellipse early; if trapped, time an unmodified dash across the blow. |
| `HarpyBeam` | 4 per orb; `FuryBeamCharge` 0.50; 15 ticks, 5 shots configured, nominal interval 0.25 (W5507/G3453/P6913). | R2000 at 800. Move across the fan and keep an exit from the next fan. |
| `HarpyLightning` | 9 per flame circle; 0.50 AI wind, then 0.75 from each placed hazard's fuse. Five waves, base AI cooldown 1.2 (W6186/P6983). | A300 × 0.50, 3–4 selected slots at and around the hero; adjacent offsets 425. Use actual open sectors. |
| Alecto `Harpy2` 4600. `HarpyLungeAlecto` and `HarpyWhipArc` | Lunge 13, `Fury2LungeCharge` 0.70; arc 7, `Fury2BeamCharge` 0.50 (W4484/W4541/P6395/P6461). | Lunge AI 600/R700. Arc AI 300/R360. Move laterally past each line, then punish. |
| `HarpyBuildRage` and rage shots | Rage pose at onset, projectile bursts of 4; build attack slots 5 × 0.75 s spacing. Rage adds lunge/whip beams of 4, a visible aura, wait multiplier 0.65 and nominal 12 s for temporary Rage (E13155/W7144/W7188/W7251/W5855/W5907/P6953). | Do not close through a ring at point-blank. Attack from a gap and keep a dash for faster follow-ups. |
| `HarpyLightningChase/Rage` | 9 per circle, 0.20 wind plus 0.75 fuse; 6 ticks at 1.2 or 8 at 0.8 in Rage (W6346/W6407/P7067). | A300 × 0.50. Keep moving laterally in clear lanes; check new circles each step. |
| `HarpyWhipShot/Rage` | 7 per contact, 1.0 distinct charge, moving/spinning projectile at 400 (W4943/W5021/P6625/P6679). | A125/A175 × 0.70 moving disk, AI 600. Detour around its bounce path; continue tracking visible motion after first pass. |
| Tisiphone `Harpy3` 5200. `HarpyWhipLasso` → `HarpyLassoLunge` | Lasso stripe 3 and disable, 1.0 wind; lunge 13, 0.70 charge; surge orbs 4, eight quick fire ticks (E15255/W4787/W4884/W5826/P6569/P6400/P6962). | Lasso AI 850, follow-up R1200 plus body travel. Cross the lasso line before fire and save a dash for the follow-up. |
| `HarpyWhipCombo1–3` | 10 and 10 from the moving slashes, then 11 whirl. Pose and flash 0.65, chained 0.10 and 0.30 (W4638/W4691/W4741/P6528/P6862). | Opening AI 200, final A450 × 0.58. Re-enter only after the third hit. |
| `HarpySlowBeam360`; `HarpyLightningLine/Cardinal` | 4 per orb, three rings, 0.50 wind; line or cross of 9-damage circles, 0.20 attack wind plus 0.75 fuse (W5743/W6678/W6759/P6972/P7081). | Orbs R2000 at 475; lightning A300 × 0.50. Move through the radial gaps and across rows, accounting for the shrinking walls. |

Megaera starts with lunge and whirl. At 75% she equips either flame or volley. At 50% the stage equips `HarpySpawns`, with up to six Witch or Thug spawn attempts, capped at five active; at 25% it equips the other attack because `StagedAI` filters already-equipped weapons (E10037/E10124/E10215/W7144, Scripts/EnemyAI.lua:4273). Treat visible shield, adds and readiness as the policy cues. Alecto adds chase at 75%, whip shot at 50%, and permanent Rage at 25% (E13209/E13230/E13261). Tisiphone uses 0.66 and 0.33 and calls the map shrink on both transitions (E15288/E15313/E15338, Scripts/RoomPresentation.lua:5160). The other Fury rooms require six Megaera kills (Scripts/RoomDataTartarus.lua:441, :539).

### Bone Hydra (Lernie)

| Unit / attack | Damage, cue, nominal lead and range | Counter (inferred) |
| --- | --- | --- |
| Main `HydraHeadImmortal` 6000; variants below. `HydraLunge` | 16; rears back 1.50 with final 0.60 flash segment; R400, large body motion, tethered (E16411/W7328/G643/P1243). | Dash perpendicular to the head's line and punish on safe ground; do not retreat into magma. |
| `HydraBite` → `HydraSnap` | 5; mouth pullback and snap, nominal 0 before each, movement and animation supply visual lead. AI 175 prep and 375 snap, low dwell time (W7270/W7296/P1186). | Maintain side angle and minimise time inside snap line. |
| `HydraSlam` / `HydraSlamFrenzy` / scattered variants | 0 on initial projectile, 16 on `HydraTouchdown`; body rise `EnemyHydraSlamCharge`, nominal wind 0, impact on landing; A510 × 0.55. Frenzy repeats three times. Scattered rockfall 9, A180 × 0.50, with 0.75 placed fuse (W7390/W7435/W7518/U2706/P1376/P1469). | Back out at the rise, use a clear dash endpoint, and let all repeats finish. |
| Dartmaker, yellow main and `HydraHeadDartmaker` support | Dart/volley 7, ranged pose, Anim for dart or 1.30 wind for volley, R1600/2000; tracking and repeated shots (E16467/E17246/W7826/W7867/P1533/P1602). | Take a lateral path clear of other heads; side-step late enough that tracking cannot follow the entire dodge. |
| `HydraHeadImmortalLavamaker` and `HydraHeadLavamaker` | Spit 5 impact, A200 × 0.75, 1.0 mouth charge; marked pools add persistent magma risk, projectile speed 600 or 1000 (E16687/E17279/W7639–7825/P1611/P1662). | Keep an exit on firm terrain, target this head early when it removes safe pathways. |
| `HydraHeadImmortalSummoner` and `HydraHeadSummoner` | Mouth opens 1.0; tooth projectiles 0. `HydraTooth` 50, `HydraTooth2` 50+35, 5.0 nominal incubation then Bloodless. Main also has crusher 12, 1.0 roar, A380 × 0.60 (E16805/E17344/E17533/E17563/W14332/P1420). | Clear an exposed tooth cheaply before it hatches. Do not cross a lunge route for it. |
| `HydraHeadImmortalSlammer` and `HydraHeadSlammer` | Main has lunge, bite and scattered slam/rocks. Support has bite and slam (E16933/E17407). | Attack on its flank once the slam chain and rock tells resolve. |
| `HydraHeadImmortalWavemaker` and `HydraHeadWavemaker` | Roar waves 11, R1600 at 300, 1.10 wind; 3/5/12 configured by weapon variant, with staggered fan variants (E17047/E17470/W7989–8202/P1730). | Cross through gaps on land and finish an isolated head to reduce lanes simultaneously occupied. |

All five main variants inherit 6000. Support heads inherit 410+410 and the bite/snap, alongside their secondary move (E17169–17479). Main invulnerability and support waves begin at 66% and 33%; exact head set is encounter-dependent (E16485–16620, Scripts/EncounterData.lua:3731, :4642). Switch target on the visible shield and support heads. Use the 16-damage lunge as the main threat from the opening bar.

### Elysium champions

| Attack | Damage, cue, nominal lead and range | Counter (inferred) |
| --- | --- | --- |
| Asterius `Minotaur` 14,000. `Minotaur5AxeCombo1–5` and `MinotaurLeapCombo1–5` | Arc 18 per swipe; 0.80 wind for first, 0.25 nominal second and 0.35/0.30 later. Leap 0.40 nominal raised-axe pose, landing 13 (W8871–9307/U2969/P7457/P7523/P7530). | Initial AI 390 and forward velocities 1450/2250. Cross behind an axe attack and wait for the chain rather than punishing first contact. |
| `MinotaurAxeOverhead` and crescent chain | 13 landing; `MinotaurOverheadShockwave` 16 per wave, three shots R900. Crescent follow-up 6 per wave, three R900, pre-attack 0.20 when chained (W9365/W9404/W9462/W9500/P7399/P7607). | Overhead AI 675, 0.40 leap wind. Dodge across the landing axis and avoid the projected spread. |
| `MinotaurBullRush/BullRush2` | 23 on the ram, pawing charge 0.70/1.0, AI3000. Phase two adds crescent after rush (W9565/W9658/W9713/P7323). | Use an arena pillar or wall to make the rush terminate. Turn tight after he commits, then check for follow-up. |
| Theseus `Theseus` 9000. `TheseusSpearSpin` | 17, spin pose and `TheseusSpinPreview` 0.60, AI275, A400 × 0.70, owner advances (E17638/W9747/P4210). | Clear rendered sweep or cross behind him with a timed dash; wait for the moving hit to pass. |
| `TheseusSpearThrow` and `TheseusSpearThrowReturn` | 20 out and 20 back, R1200/3000, speed 4000/6000. Reticle and pose 1.35–1.8 before throw; catch pose nominal 0.30 for recall (W10010/W10383/P5797/P6030). | Put a pillar between hero and spear line, then remain off the recall line. Attack as he turns to reposition. |
| Partner `MinotaurTheseusThrow_Theseus` and `MinotaurTheseusSlamNova` | Launch 16, R700, crouch partner cue and 0.25 pre-attack on both throw components. Slam nova 20, A2200 × 0.50; bull-rush cue 0.70 plus combo assembly and chase (W8404/W8455/W8585/W8603/W8657/P7154/P11388). | Kill Asterius first. Until then read both silhouettes and dodge the nova through its expanding front. |
| Olympian aid at 50% | Invulnerable call and drawn circles. Zeus, Poseidon, Aphrodite, Athena and Ares 10 per opening ring; Artemis, Dionysus and Demeter 5. Base fuse 0.75 except Artemis 1.0, Dionysus and Demeter 1.5. Passive patterns and enhanced spear moves can also apply status, waves or blades (W10689–11445/P4453–5220). | Keep moving along open sectors until the opening barrage ends, then use drawn hazard paths and rear attack windows. |

Theseus's unit specifies 140° of invulnerable coverage (U2896). Use off-angle or post-attack hits (inferred). Asterius changes at 50% in both arenas. Solo Asterius stops at 20%, while the stadium threshold override keeps the fight live to zero (E20439–20502). Completing the solo encounter in the same run starts the arena at 80% of his bar (E20411, Scripts/RoomManager.lua:4070). Policy sees the rendered bars.

### Hades, the surface boss

| Attack | Damage, tell and nominal timings | Counter (inferred) |
| --- | --- | --- |
| `Hades` 17,000 × 2. `HadesInvisibility` | 0 damage on vanish; pose 0.40, alpha fades over 1.0 then exact position is hidden. A visible reappearance can add a 0.30 fade, and snow effects can give clues (E22358/E22406/W11459, Scripts/EnemyAI.lua:3629, :3735). | Stop pursuing the body, watch the drawn floor/appearance and preserve dash. Treat footprints only as sampled points. |
| `HadesBidentStrike` | 30, forward pose 0.35, AI350, moving strike and R700 (W11840/P10140). | Perpendicular dodge; fixed 90–180 lies well within the danger line. |
| `HadesBidentSpin`, `HadesBidentArcCombo3` and final mobility chain | 40, `HadesSpinPreview` at 0.60 or 0.35 for arc finisher, A600 × 0.70, owner advances. Mobility sequence precedes the final spin (W12134/W12447/W12092/P10767). | Clear the actual footprint or time dash on contact. Do not punish the early mobility/recovery pose before confirming the spin is over. |
| `HadesCast` and ranged strike combo | Skull 25, 0.50 pose/flash, R2000 at 1250, tracking. Phase-one later chain casts twice at 0.50/0 then lunges 30 with 0.10 nominal wind (W12682/W11969–12086/P10242). | Move across flight then check the lunge. Embedded skull marker means Hades damage can double until skull dislodges after 6.5 s (E22398/W12720). |
| Ground skull `HadesAmmo` 250 | `HadesAmmoWeapon` nova 20, A1600 × 0.50, 5.0 nominal lifetime; visible skull, charge and expanding wave (E17585/P10358). | Break a nearby skull if there is a confirmed short kill, otherwise move/dash through the drawn wave when it reaches you. |
| Phase-two `HadesBidentArcCombo1–3` | 30/30/40, wind 0.65/0/0.35, first AI390, closing movement throughout (W12379/W12422/W12447/P10936/P11014/P10767). | React to opening pose, wait for both arcing swings and finisher, then land one safe sword sequence. |
| Phase-two `HadesCastBeam` / `HadesCastBeam360` | 20 per damaging contact, 3/18 rays, R2200; beam start pose 2.0/1.5, graphical previews and sustained fire up to nominal 3.5 s (W12744/W12823/P10549). | Plan pillar cover. Point-blank inner opening is a separate option only after clip verification, especially with urns. |
| Phase-two `HadesWrath` and urn hazards | Wrath pose 0.60; zero-damage placement projectile with 0.90 fuse. Broken urns use `HadesGraspingHands`, 30 per contact, A380 × 0.55, fuse 0.30 with restraining hands (W13151/G5410/P10608/P10684). | Mark visible urns as unsafe endpoints, with added clearance during boss swings. Avoid gratuitous sword hits near them. |
| Phase-one summons | Spawn at 66% and 33%, visible phase event; encounter sets choose from upgraded variants of earlier enemies (E22433–22535, Scripts/EnemySets.lua:465–485). | Prioritise actual bow/shield/beam pressure while Hades is down or a safe lane opens. Resume boss damage when adds stop threatening it. |

Base fight stages switch from summons during phase one to urns and three beams in phase two, then 360° beams below 50% of that bar (E22513–22569). The aid from Cerberus, vase healing and the third bar are Extreme Measures content (E22347/E22563–22577).

Phase-one reinforcement HP+A by family (Scripts/EnemySets.lua:465–485): `BloodlessPitcherSuperElite` 350+2000 (E4822), `ShadeShieldUnitSuperElite` 650+1400 (E6722), `ShadeSpearUnitSuperElite` 850+1100 (E6570), `ShadeSwordUnitSuperElite` 700+1400 (E6887), `ShieldRangedSuperElite` 350+650 (E2884).

Other eligible summons are `ShadeBowUnitSuperElite` 450+1300 (E6403), `PunchingBagUnitSuperElite` 210+1400 (E1121), `LightRangedSuperElite` 80+1200 (E1746), `BloodlessNakedSuperElite` 310+1600 (E4184), `ChariotSuperElite` 1100+1700 (E3275), `SwarmerSuperElite` 30+250 (E856), `RangedBurrowerSuperElite` 120+2000 (E3122), and `DisembodiedHandSuperElite` 140+2000 (E675). In particular, the super-elite Witch fires three 10-damage splitting orbs (G1375/P2809), the bow salvo has nine fire ticks of 10 (W3751/P5333), the super-elite sword overhead fires four waves of 13 (G2372/P4392), and the super-elite spear selects its leap (E6577/W4051). These variants make the visible add type and action relevant even late in a boss punish window (inferred).

### Optional Charon

`Charon` 16,500 displayed max, staged at 66%, 33%, and encounter end at 11% (E25613–25695). `CharonGhostCharge` 40, broad visible ghost waves, 1.0 charge, R2000 travel budget (W15418–15685/P11183). Oar left, right and rear arcs hit for 50, pose leads 0.40/0.38/0.80 (W15819/W15864/W15899/P11302/P11373/P11381). Floor-wave attack has 0.70 cast pose, 25 per wave, R2000 (W15924/W15959/P11240). Radial push has 0 direct damage, A600 × 0.58, 0.60 tell (W15373/P11126). Avoid the optional fight while clearing the Heat 0 milestone. If training it later, learn whole combo avoidance and use the visible gaps after each cover change (inferred).

### Wiki versus build data

- *Furies*: Megaera's whirl is 15 and flame circles 9 rather than 13 and 8 (P6739/P6983). The stage entries equip an attack at 75%, spawns at 50% and make the second flame/volley selection at 25% (E10037/E10124/E10215). This is more specific than the wiki's 75%/50% unlock description.
- *Furies*: Tisiphone's arena transitions use thresholds 0.66/0.33, not 50%/25% (E15308/E15314/E15332/E15339). Her lasso hit is 3, follow-up is 13, and combo damage is 10/10/11 (P6569/P6400/P6528/P6862). Alecto's base `SpawnOptions` is empty (E13170); a changelog or wiki mention of Louts alone does not establish present Heat 0 summons.
- *Bone Hydra*: The main opens with `HydraLunge` at 16 (E16467/G643/P1243). The 5 value belongs to `HydraSnap` in the separate bite chain (W7270/W7296/P1186). The wiki's 5-to-16 transition combines those attack records.
- *Spreader/Asphodel*: regular Spreader weapon is configured for five shots (G1409). The regional wiki describes three. Any live screening or spread-count discrepancy is worth a clip check.
- *Splitter/Elysium*: the parent orb configures ten children (P2809) where the regional wiki describes eight. Damage is 10 on the parent and 5 on each child (P2756/P2809).
- *Bloodless*, *Inferno-Bomber*, *Gorgon* and *Megagorgon*: P3331 gives Bloodless 9 rather than 11, P3562 gives a lobbing bomber 12 rather than 14, and P2868/P2933 give the petrifying shots 2 rather than 1. The separate Slam-Dancer dive does 14 (P8399).
- *Doomstone* and *Brimstone*: raw beam damage is 1.5/1 (P6280/P6228) versus the wiki's 2/1. The wiki's full-soak totals require live verification because beam fuse timing, hit immunity and geometry all matter.
- *Charon/Combat*: displayed 16,500 agrees. The 11% stop threshold implies about 14,685 damage to reach the stop in an unmodified fight (inferred), while the wiki says 13,200 effective. Verify the exact cut-off in a clip if the optional fight enters scope (E25686/E25693).
- *Temple of Styx*: the regional article implies an elite ordinary Crawler. The ordinary Styx sets list `Crawler`, the elite-tagged `CrawlerMiniBoss` is a distinct 12,000 HP encounter (Scripts/EnemySets.lua:374–438, E7254).

## 3. For the agent

### 3a. Perception (visible only)

| Cue to export, in order | Current coverage | Safe source and gate |
| --- | --- | --- |
| Fury lunge/whirl charge pose, Thug/Lout charge, Wringer grab wind, armed Bloodless pose | Bridge enemies have name/position/angle and `firedAgo`, after firing. The heuristic ignores `firedAgo` and the observation encoder only embeds age (mod/AgentBridge.lua:163, :739 and agent/env/observations.py:140). | Observe actual `SetAnimation` requests matched to a verified visible clip and rendered enemy, or detect poses on screen. Use `PreAttackAnimation` as an allowlist for the applied animation, excluding hidden weapon selection. |
| Visible late charge flash | No live flash signal. | After a verified `Flash` presentation call in `AttackOnce`, export an observed flash class and age. `PreAttackEndShake` gates the call, but a property on the weapon is insufficient. |
| Hades and Theseus spin previews; body/ground rings for warning attacks | No warning geometry. | Allowlist actual `CreateAnimation` for `PreAttackFx` and `AttackWarningAnimation` (with applied `ScaleRadius`). Read the effect anchor only once drawn. `HadesSpinPreview` and `TheseusSpinPreview` are asset-backed examples (Game/Animations/Fx.sjson:64383, :69084). |
| Strongbow and Theseus reticles | No crosshair in the current bridge. | `CreateTargetMarker` creates the attached animation and records `TargetMarkerCreated`; clear on `FinishTargetMarker` and on cancellation/animation expiry/map load. After screen verification, export reticle presence and observed age only (Scripts/EnemyAI.lua:1689–1707). |
| Falling Crusher shadow, Fury lightning decals, projectile arcs and Hades beam preview | Traps have positions and `firedAgo`; arena projectiles are `info.shots` only. Static state notes list lack of a known generic live projectile enumerator (docs/game_state_reference.md:376). | Verify `FallingCrusherShadow` and relevant projectile presentation in clips. Derive visible hazard centre/ellipse or line from pixels if engine-owned graphics are inaccessible. Use drawn decals for the lane, never `AttackSlots` before they appear. |
| Armour break, invulnerable shells, Rage, poisoned hero, embedded skull, unarmed Eye, visible summons | Enemy bars, armour, nearby bodies and elite attributes partly present; no general cue lifecycle or typed hazard vector. | Use exact presentation signal or recognised sprite/icon. `ArmorBreakPresentation` at Scripts/CombatPresentation.lua:781; poison vignette and side effects at :2928; `StoredAmmoIcon` in W12718–12722. Gate boss phase to the visible refill/shield. |
| Invisible Hades/Sneak, burrowed Dracon and other absent bodies | `Sections.units` loops `ActiveEnemies` without a rendered-body gate; it can expose coordinates for invisible Hades (inferred from mod/AgentBridge.lua:163–213 and Scripts/EnemyAI.lua:3629–3697). | Gate geometry and pose/shot age on calibrated rendered-body visibility. Keep a visible boss bar as its own signal during invisibility. Capture a visible footprint at its rendered position, without resolving the hidden actor from its id. |
| Facing, tracked threat lanes and obstacles | Enemy angle and optional `los` in bridge; encoder mostly uses offsets, bar/boss flags and velocity history for nearby enemies. `los` semantics unverified (mod/AgentBridge.lua:184, agent/env/observations.py:114, :216). | Calibrate screen-space motion and obstruction from drawn pixels. Expose compass-neutral relative vectors and hazard boundary distance; learn motion from observed positions rather than target ids or future trajectories. |

**Does a pre-attack pose/flash hook in `AttackOnce` count as visible information?** Yes, when it reports an allowlisted, verified pose or flash **as it is actually rendered** on a visible on-screen body. The player can react to that same cue. Entry to `AttackOnce` precedes the animation call and can fail before any visual signal (Scripts/EnemyAI.lua:1360–1429). Start at the actual pose call (`SetAnimation`, :1429), preview draw (:1432–1440) or late flash (:1525–1528), with screen verification and cancellation handling. A sound-only branch, selected weapon name with no distinguishing on-screen cue, countdown, hidden target, and raw `PreAttackDuration` are outside the visible observation boundary.

A presentation hook is a candidate for a separately reviewed, reversible, passive bridge change. The current reference favours polling and passive event subscribers (docs/game_state_reference.md:9, :662). Use a verified animation read or pixels if no supported passive presentation event exists. Never wrap `AttackOnce` entry as a proxy for the draw, nor change its game logic, randomness or timing.

In particular, `AttackWarningAnimation` is configuration. `AttackWarningDestinationId` is set even without a decal, and branches can return early. `TargetMarkerCreated` should not be interpreted as a live countdown. Track rendered expiry/cancellation, despawn, hidden fade, room/stage change, pause and camera clipping. Several enemies use other paths: `RamAILoop` (:2127), `SkyAttackerAI` (:3011), and the earlier direct-wind-up paths (:100, :215, :302). A hook specific to `AttackOnce` will miss some genuinely drawn cues.

### 3b. Decisions (inferred)

**Action ordering.**

1. If the hero is visibly poisoned and a clean route to a curing pool is open, go there. Treat a damaging area that would intersect the next step as a higher-priority route constraint.
2. When the projected next action intersects a visible wind-up footprint, active beam, projectile lane or ring, suspend offensive inputs. As a starting margin use 40 world units outside a calibrated footprint and a 0.15 s minimum decision/input buffer. Use a lateral safe step first; use plain dash if walking cannot clear that step before the visible late flash/contact. These are trial thresholds, not game constants.
3. When no immediate impact is projected, select a threatening exposed enemy before a nearer guarded or hiding one. Within a tier, favour one confirmed hit to kill, then a clean <200 approach. Swap by visible cues, not fixed identity alone. Wait for a visible first recovery on every new combo.
4. During an opening, try one attack at 100–160 or cast at 160–550 if visible ammunition and a clear lane exist. Withhold further attack on renewed tell, camera shift, armour interrupt failure or frontal block cue. Test a short wait or lateral move after the first swing before using a longer combo.

**Why the present spacing fails.** `agent/policy/heuristic.py:13–18` sets 90–180, attack at ≤200, and dash when hit recently and inside 95. At 180–200 it is willing to advance and attack. Nothing moves it off the projected attack axis while still outside 95 and at full HP. The following are checks against configured initiation/impact geometry, not measured safety distances.

As a cross-check, the furthest positive local X vertex is 50 for the Numbskull, 80 for the Lout, 310 for the Thug, 110 for the Wringer, 200 for the Sneak stab and 200 for the Bloodless jab (P72/P497/P410/P11064/P294/P3331). It is 125 for the Fury lunge shape, 195 for Hydra lunge or snap, 240 for Brightsword slash, 275 for Greatshield melee, 160 for Chariot ram, 350 for Asterius's first axe swipe and 125 for Hades's forward strike (P6327/P1243/P1186/P4102/P3973/P550/P7457/P10140). These are polygon coordinates relative to a moving projectile, before combining projectile speed, unit motion, launch offsets and the hero's collision size. The Blade's opening projectile has R260 (Game/Projectiles/PlayerProjectiles.sjson:2382). Other combo steps use different hit volumes, so 200 is an action threshold to calibrate for each step (inferred).

| Melee lunge/charge family | What 90–180/200 does | Cue-specific action (inferred) |
| --- | --- | --- |
| Numbskull / Lout | Entire band at or inside AI 350/600, with substantial forward motion. | Step across their locked line before firing; hit after the dash passes. |
| Thug / Wringer | Entire band inside Thug's AI 200. Lower half lies inside Wringer AI 150 and the hero may walk into it from 180–200. | Circle the club and keep away from the hand's front. Use one cast or rear punish. |
| Sneak | Teleport can create a new rear threat inside the band. | While it is gone move laterally, then choose a target using the reappearance. |
| Bloodless jab / Bone-Raker / Slam-Dancer / Crusher | Jab AI170 covers most of the band, Berserker AI500 covers it all, dive AI200/A340 threatens the whole commitment, and the Crusher lands around a moving shadow. | Exit axis or marked landing, then punish only after the visible sequence/landing. |
| Megaera / Alecto / Tisiphone | 600 AI lunges, Tisiphone lasso at 850 and follow-up R1200, and whirl footprints at A550/A450 all overlap static melee. | Keep 200 as an attack opportunity, turn the next move into a lateral dodge on pose, leave whirl footprint or time dash. |
| Hydra bite and main lunge | 175 prep means most of the band is in bite range, and snap AI375 plus lunge motion crosses all of it. Slam A510 also covers it from its centre. | Wait for a commitment, go sideways along dry land, and hit from there after the head settles. |
| Brightsword / Greatshield / Longspear | AI 240/310/230 with moving attacks or R450 thrust. Longspear leap A350 and elite additional jabs extend exposure. | Choose a side first, avoid the chain, then attack on visible recovery or finish the Eye. |
| Wheels / Chariot / Asterius | Chariots close before hitting at their Ram thresholds; Asterius axe opens at AI390 and rush initiates out to 3000. | Give rush a wall/pillar or a safe perpendicular endpoint. Keep moving till chase/chain ends. |
| Theseus / Gigantic Vermin / Tiny Vermin | Theseus spin AI275 and A400 follows a moving owner. Rat AI250 and A210 with barrel offset cover the band; mini-bosses move faster and have area attacks. | Respond to ring or bite pose before committing, and leave a lane away from poison or partner attacks. |
| Hades / Charon | Hades strike/spin AI350, arc AI390, spin A600 with advance. Charon starts oar combo within AI330. | Use a committed flanking approach to attack only in a recovery. Prioritise cover and explicit spin preview. |

**Rankings by region.**

- Tartarus: active Doomstone beam/Sneak reappearance > exposed Brimstone/Skullomat/Wringer > Witch or isolated Numbskull pack > Lout/Thug > retreating Pest. A safe kill on one bomber outranks chipping both.
- Asphodel: shadow about to land or active petrify crossfire > bomber, Pitcher and Slam-Dancer with marked lanes > Gorgon/Spreader/Skullomat/visible Dracon > exposed melee or waves. Recompute after each island crossing.
- Elysium: close charge, visible loaded crosshair or converging Splitter burst > rearming Eye reachable in one action > Voidstone/Dire Soul Catcher > exposed ranged or melee end of chain > shield-fronted intact unit. In arena prioritise Asterius.
- Styx: poison/cure route and visible attack intersection > Satyr and beam pressure > mass Crawler if one action clips several > Bother or Vermin when their next attack constrains the route. Re-rank if a dire target's death stops the wave.
- Surface: phase transitions and active preview lanes > close skull at fuse risk > ranged/guarding summons that close a lane > Hades during a safe attack recovery. Preserve the nearest clear route to a pillar as soon as he starts laser pose.

**Boss plans in milestone order.**

1. **Megaera.** First learn two reactions: side-step `FuryLungeCharge` and leave the whirl ellipse at `FuryWhipWhirlCharge`. Let the lunge carry her past before turning to sword; break line or weave the volley as it appears. Keep movement through flame waves, using actual gaps. Attack adds during shield or if they pin an exit. Record both Fury main poses and their first landed hit separately.
2. **Alecto and Tisiphone.** Alecto needs shorter commitments once the aura appears. Choose cast from a clean line during the stationary rage build and react to whip and floor cues with the same melee stop rule. Tisiphone requires two-stage lasso avoidance and patience through a third whip hit. Reset the arena mapping after shrink and use the new centre or a clear lane.
3. **Bone Hydra.** Begin at an angle with one dash reserved for the 16-damage lunge. Separate the slam and lunge classifiers; try one landed sword sequence after the head settles. Switch away from the main shield immediately and clean one side of support heads at a time, entering deeper only along dry routes. Re-acquire a safe island before the main becomes vulnerable.
4. **Asterius, solo then arena.** Bait on land with room to sidestep, lead rush around a pillar in the stadium, then attack after the final visible swing/landing. In the stadium retain Theseus reticle as a separate interrupt signal while targeting Asterius. Minimise accidental damage to Theseus before the bull falls.
5. **Theseus.** Strafe with a pillar on the throw axis. Leave both outbound and return lanes, then punish his back while he repositions. At 50% use visible deity circles to choose a clear lane, then resume rear attacks when the initial storm finishes.
6. **Hades.** Pick a clean route beside a pillar. Phase one: one punish after a certain recovery; treat absence as a stop signal, avoid the skull line and prioritise a safe skull kill when needed. Phase two: recognise urn locations before moving, head to cover on laser wind, wait for the whole arc chain, then attack a short opening. As 360° beams become visible, favour the same pillar route and avoid breaking fresh urns with blind attacks.

### 3c. Learning and measurement (inferred)

- Add a small cue vector separate from `firedAgo`: class (line, moving arc, ground ellipse, beam, target reticle, summon), observable age, optional rendered centre/angle/extents, owner id association and visibility mask. Allocate one slot to any imminent threat beyond nearest-enemy slots. Tie position histories to render samples so chamber movement and camera transitions cannot look like a charge.
- Use episode logs for damage by projectile/source and boss stage. Log hidden weapon name, exact damage, actual attack start, impacts, armour break, phase change and death for attribution only. A visible policy feature can share the cue timestamp after the draw. Keep separate logging and policy schemas, with old logs explicitly missing new cue fields.
- Measure cue-to-action and action-to-hit latency by frame and attack family, hit rate per eligible occurrence, damage and deaths per room, first damage source, damage dealt per punish window, attacks into a visible guard, and Death Defiances spent per boss. Long-fight survival and sustainable damage matter more than position accuracy.
- Reward candidate: net damage efficiency plus survival and clear, with bounded explicit strike/whiff cost tested against current settings. Use exact dealt/taken damage for diagnostics or reward, not features. A dodge itself earns no fixed reward; it could otherwise displace damage and room completion.
- Collect rendered cue and matched negative frames, stratify by attack and stage, and split evaluation by run. In behaviour cloning inspect first-action accuracy when the teacher changes action, and recovery attack precision. Evaluate heuristic cue-on/off and PPO under the same Mirror/keepsake state and 1.0 speed.

## 4. Top 10 recommendations

| Rank | Change (inferred) | Effort |
| ---: | --- | :---: |
| 1 | Learn Megaera lunge versus whirl from verified pose timing; wire one stop-attack and one safe dodge path for each. | M |
| 2 | Add projectile/decal avoidance and safe dash endpoints so a hazard overrides pursuit, especially in Tartarus and on Asphodel islands. | M |
| 3 | Fix rendered-visibility gating for invisible units and verify that position, angle, fired ages and target slots carry no hidden body data. | M |
| 4 | Replace nearest-only choice with ranged/control/spawner priorities and allow an easy visible kill to override a high-HP target. | S |
| 5 | Distinguish recovery, second tell and actual hit readiness. Use calibrated Blade ranges and stop advancing into an active cue at 180–200. | M |
| 6 | Add a shield-transition target switch and use dry-land reachability to clear Hydra support heads. | M |
| 7 | Export the rendered Strongbow/Theseus target reticles and spin previews, then learn Asterius-first routing with pillar cover. | M |
| 8 | Add poison detection, curing-pool routing, and threat-driven mini-boss choice in Styx. | M |
| 9 | Add Hades skull, urn, beam and spin cues with cover navigation and persistence across the second health bar. | L |
| 10 | Attribute damage per attack and build a clip-aligned reaction dataset before large PPO sweeps. | M |

## 5. Open questions to verify live

- Can the engine report the currently rendered actor animation and effect visibility through a passive query/subscriber? Measure Hades/Sneak fade-out leakage and suppress hidden origins at room edges and behind camera transitions.
- What is the clip-aligned lead from first visible pixel to first damaging frame for Fury pose, flash, Crusher shadow, Hydra body rise, reticles and beam preview? Test interrupted attacks, overlapping cues, and animation remaps.
- Confirm effective horizontal/vertical reach at 90, 180 and 200 along and across the body axis for Thug, Wringer, Megaera, Hydra, Longspear, rat and Hades. Observe how sword combo steps, dash and attack input interact in actual hit windows.
- Verify Megaera's first regular reinforcement timing, whether Alecto has any base reinforcements in this build, and live scope of optional encounter definitions.
- Verify actual follow-up damage in the Doomstone fragment beam and Tiny Vermin eruption once early bosses are routine. Compare on-screen hit text with both the projectile and the configured active weapon it uses.
- For Hades, measure wall/beam occlusion, minimum useful point-blank sight line, and hands zone persistence. For Styx, measure safe route margin around poison pools, angular spread of poison darts and whether any visible distinction identifies a route-ending versus ordinary rat pack.

## 6. Disagreements with the first pass

| First-pass claim | Resolution from the build or repo |
| --- | --- |
| Flame Wheel hits for 19 using the regular Chariot ram. | Its `RamWeaponName` and engine collision weapon are `ChariotRamSelfDestruct`, 10; its death blast is also 10. Scripts/EnemyData.lua:3338, Game/Units/Enemies.sjson:2294–2296, Game/Projectiles/EnemyProjectiles.sjson:658, :715. |
| Hydra slam and Slammer slams do 0, and the two base health cuts add untethered lunge. | The 0 projectile is the launch. `OnTouchdownWeapon` uses `HydraTouchdown`, 16. Untethered replaces the tethered lunge in the Pact-specific branches. Game/Units/Enemies.sjson:2706, Game/Projectiles/EnemyProjectiles.sjson:1376, Scripts/EnemyData.lua:16605–16654. |
| Asterius's 50% and 20% cuts are taunts with no extra weapons. | At 50% he equips overhead, crescent and second rush, removes first rush, and enrages. At 20% solo stops, while `C_Boss01` changes that stop threshold to zero. Scripts/EnemyData.lua:20451–20460, Scripts/RoomEvents.lua:1902. |
| The Strongbow uses a 1.35–1.8 plus 0.5 pre-fire wind. | Ordinary `ShadeBowRanged` uses 1.35 + 0.50. The elite equips rapid fire, using 1.10–1.80 + 0.35 before the first of three shots. Scripts/WeaponData.lua:3444, :3697 and Scripts/EnemyData.lua:6380. |
| Greatshield front block is inferred from the melee arc. | Its unit defines invulnerable coverage directly, at 140°. The effective frontal boundary during turning is a clip check. Game/Units/Enemies.sjson:1227. |
| The Inferno-Bomber uses `BlastWarningDecal` and 0.85/0.40 radius scaling. | Those fields are on Styx `GrenadierWeapon`. The Bomber lob uses 0.58 Y scale, a shadow/activated projectile and a 0.30 touchdown fuse. Game/Projectiles/EnemyProjectiles.sjson:3132–3143, :3562–3622. |
| Tiny Vermin howls out Crawlers. | The boss's `SpawnOptions` selects `RatThug`. Its reburrow chain adds an eruption whose active weapon points to 12-damage `CrusherUnitTouchdown`. Scripts/EnemyData.lua:7264, Scripts/WeaponData.lua:13337, Game/Weapons/EnemyWeapons.sjson:5596, Game/Projectiles/EnemyProjectiles.sjson:1084. |
| A recent fire event starts a punish window and is sufficient within a per-enemy recovery time. | Firing can start a persistent hitbox or a multi-tick burst and precedes post-attack waits. Examples include the Fury's 15-tick volley and Hades's 3.5 s beam fire. Gate punishment on visible recovery and hazards (inferred). Scripts/EnemyAI.lua:2350–2374, :1642–1686, Scripts/WeaponData.lua:5507, :12744. |
| Current enemy coordinates are available as an ordinary observation throughout boss mechanics. | `ActiveEnemies` membership survives an alpha fade; the bridge's current eligibility check can pass the invisible actor's location (inferred). Mask it during verified invisibility and use rendered footprints or reappearance. Scripts/EnemyAI.lua:3629–3662, mod/AgentBridge.lua:163–213. |
| Hades and Theseus spin previews belong to projectile fuse graphics, and the learned vector lacks armour or recent-fire slots. | Spin previews are `PreAttackFx` drawn before the projectile call. The vector already has separate armour and recent-fire fields. Scripts/WeaponData.lua:9761, :12150, Scripts/EnemyAI.lua:1431–1433, agent/env/observations.py:114–119, :140–148. |
