# 155 Bone Hydra damage and arrival health

Status: analysis complete. Base `93513b6` (local `origin/main`), branch `fix/155-hydra`. This handoff is the sole commit on the branch.

Continued as 155b on `fix/155b-hydra-darts`: see "155b" at the end. It corrects some Part A statements and again ends without a policy change.

## Part A. Darts and Roar

**Decision: retain the current policy.** Prioritise observation of drawn projectiles and their separation from the firing heads. A single point-blank dash rule does not cover all three sources of dart damage.

| Run / opening frame | Main head | Side heads seen | Entry HP | Defiances in → out | Episode result and game s | Raw HP | Ordinary darts | Volley | Roar | Lava spits | Touchdown |
|---|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| live084 / 51013 | Standard | Wave, Summoner | 86/225 | 1 → 0 | Died, 141.00 | 205 | 56 | 14 | 55 | 0 | 0 |
| live085b / 31057 | Standard | Lava, Wave | 74/225 | 1 → 0 | Won on 105, 144.95 | 86 | 14 | 0 | 46 | 14 | 0 |
| live086 / 21277 | Standard | Lava, Slammer | 243/250 | 3 → 3 | Won on 99, 143.15 | 149 | 21 | 22 | 0 | 18 | 65 |
| live087 / 48048 | Standard | Lava, Wave | 62/225 | 2 → 0 | Won on 113, 150.00 | 206 | 70 | 14 | 55 | 31 | 0 |
| live089 / 37442 | Standard | Lava, Wave | 126/200 | 1 → 0 | Won on 31, 155.80 | 217 | 91 | 28 | 22 | 37 | 0 |
| live089 / 66451 | Lavamaker | Dartmaker, Summoner | 214/225 | 0 → 0 | Won on 1, 193.45 | 213 | 98 | 0 | 0 | 75 | 0 |
| live090 / 21072 | Summoner | Dartmaker, Wave | 68/250 | 0 → 0 | Died, 78.10 | 82 | 17 | 0 | 33 | 0 | 32 |
| live093 / 42820 | Standard | Lava, Wave | 56/200 | 0 → 0 | Died, 86.30 | 60 | 35 | 0 | 0 | 10 | 0 |
| Total | | | | | 5/8 | 1,218 | 402 | 78 | 211 | 185 | 97 |

Snap accounted for the other 163 raw HP, Lunge 64 and Bloodless melee 18. Damage uses the deduplicated `heroDamage.amount` ledger before the zero-HP floor. Episode summaries give credited damage after that floor. Episode game seconds include room overhead. Win HP and the Defiance column use the episode result and the visible last-stand pips, respectively.

The four earlier losses were in bridge logs `live082.jsonl` and `live083.jsonl`, linked by their run metadata. Their code predates 128. They provide historical context and do not enter the eight-fight comparisons.

| Run / opening frame | Entry HP | Defiances in → out | Game s | Raw HP | Darts | Volley | Roar |
|---|---:|---|---:|---:|---:|---:|---:|
| live082b / 83879 | 81/225 | 2 → 0 | 80.10 | 359 | 126 | 0 | 0 |
| live082b / 108033 | 119/225 | 2 → 0 | 95.70 | 364 | 146 | 0 | 132 |
| live083b / 67125 | 24/225 | 2 → 0 | 83.25 | 262 | 49 | 35 | 0 |
| live083b / 90908 | 23/225 | 1 → 0 | 67.85 | 142 | 49 | 7 | 22 |

### What the dart evidence supports

1. **Ordinary main-head darts, 41 hits and 287 raw HP.** The latest compatible launch matched an aimed dart constructed by 128 for hits worth 266 HP. At decisions in the last 0.35 s before those hits, the dart routine frequently put all its estimates outside the 0.30 s dash window (175 HP across the full main-head ordinary group) or found the dash gate busy (133 HP). These groups overlap, and the imminence check can refer to another shot still in flight. The reported aim is the owner's angle. Individual spread and obstacle collisions can invalidate the estimate. This is primarily a trajectory and timing problem, with two ordinary hits worth 14 HP matching the close-range cutoff below 150 units.
2. **Dartmaker side heads, 17 hits and 115 raw HP.** All 115 came from the Dartmakers, across two non-standard main heads. The dart tracker stayed empty before these hits. `_hydra_threats` constructs darts through the immortal-head path. Adding every fresh side-head fire cue would include bites. A distinguishable draw cue or projectile observation would let a later change cover these heads while keeping the 127 offensive priority.
3. **Main-head volleys, 12 hits and 78 raw HP.** The latest compatible cue at a head range of 150–195 matched 28 HP, all in live089/37442. All four had several possible projectiles and the range cutoff fired in replay. On the record, zero of those four impact snapshots showed the lava vignette. An earlier puddle or route restriction is possible. The accepted gap accounts for a small share of recent dart damage. A further 36 volley HP had contact inside 150, consistent with the starburst coming back towards the hero. The owner-distance cutoff is particularly weak for a projectile spawned at an offset.
4. **Roar, 20 hits and 211 raw HP.** It was all from Wavemakers. Replay had a lane from the inferred owner in the preceding 0.25 s for 123 raw HP. Owner attribution was ambiguous for 88 HP, so the recorded hits do not establish that the lane geometry was wrong. The current alternating cue heuristic tracks one three-ray shape and can mistake snaps for Roar. A short-range case also exists: 27 HP landed within 150 of the inferred Wavemaker. Widening lanes on this evidence would spend movement and swings without showing it clears the actual waves.

Installed game data, read only:

- `Game/Weapons/EnemyWeapons.sjson:844–871` gives a 150-unit barrel, one projectile and 45° spread for an ordinary shot. `Game/Projectiles/EnemyProjectiles.sjson:1533–1557` gives 550 units/s, 90°/s steering and 2.9 s fuse, with obstacle checks. `Scripts/WeaponData.lua:7826–7850` schedules five aimed shots 0.6 s apart.
- `Scripts/WeaponData.lua:7867–7912` uses thirteen slots with 0.10 s spacing and target-facing offsets at distance 1,500 for the late volley. `Game/Projectiles/EnemyProjectiles.sjson:1602–1609` gives initial speed 900, maximum 1,300 and a 4 s fuse. The handoff 128 estimator starts both kinds at the mouth and assigns the late volley 1,200 units/s and a 1.7 s lifetime. `Scripts/EnemyData.lua:17246–17255` pairs a Dartmaker's bite with ordinary darts.
- `Game/Weapons/EnemyWeapons.sjson:918–940` lists 3, 5 and 12 projectile forms. `Game/Projectiles/EnemyProjectiles.sjson:1730–1754` gives a start delay of 0.08 s, initial speed 300, acceleration 450 and range 1,600.

### Decision-time check and validation gate

Replayed `policy.act` on visible snapshots joined to the observed input decision frames, using both `origin/main` and the archived policy from each run's `code.tar.gz`. The archived Hydra logic produced the same counts as current for these eight fights. The replay fed previous applied button feedback from the input logs and did not reconstruct the full navigator, key timing or guard state. A verdict that it tracked a launch is stronger than a verdict about why the live hero took damage.

Scored a dart hit in the next 0.30 game seconds from each decision, with no fitting. Compared a dart-specific dash returned by 128 against a naive alert for any Hydra head within 195 with a generic fire cue aged at most 0.15 s. TP and FP are decision counts. Overlapping windows can count one hit more than once. The score describes association under the recorded actions, whose successful dodges can remove positives.

| Run / opening frame | Hit-positive decisions | 128 TP / FP | Naive TP / FP |
|---|---:|---|---|
| live084 / 51013 | 19 | 1 / 15 | 1 / 64 |
| live085b / 31057 | 4 | 0 / 15 | 0 / 80 |
| live086 / 21277 | 14 | 0 / 19 | 6 / 84 |
| live087 / 48048 | 26 | 2 / 13 | 2 / 57 |
| live089 / 37442 | 36 | 2 / 18 | 9 / 76 |
| live089 / 66451 | 34 | 0 / 0 | 0 / 23 |
| live090 / 21072 | 7 | 0 / 0 | 0 / 8 |
| live093 / 42820 | 13 | 0 / 8 | 0 / 39 |

For future tuning on this corpus, start with live084, live085b, live086 and live089/66451. Reserve live087, live089/37442, live090 and live093 for evaluation of that tuning. These logs are now familiar, so treat fresh seeds as the independent test. The old fixed-head replay explicitly had no kill mechanism and overpredicted ordinary dart contacts (66 of 78 versus 40 of 79 recorded in 128). It cannot reproduce baseline hit rates or fight length and omits lava and variant mechanics. A favourable change in that model or an open-loop change in actions would supply no HP estimate. There is no candidate, so there is no closed-loop interval, outside-room behavioural delta or regression test for a policy change.

For a future candidate, first reproduce the baseline rates and fight duration by head and phase. Use matched fresh seeds and report paired intervals for damage, swings, kill time and longest inter-swing gap, with Roar, lava and touchdown broken out. Proposed first-live gate, relative to comparable baseline fights with similar starting health, Defiances and sword loadout: keep for further evaluation if median dart damage falls by at least 14 HP and total damage also falls, swing rate stays within 5%, clear time within 10%, and the longest gap between swings during an open phase increases by at most 1 s. Revert on repeated loss of swing cadence or a repeatable new hazard exposure, or if Roar, lava and touchdown increases erase the dart reduction. These are proposed decision thresholds, not measured effects. With only a few live fights, record individual failures and keep any apparent improvement provisional.

Only live play can establish how the enemy redirects on the changed hero path, whether attack input ends dash immunity before impact, and whether a dodge preserves damage output on vulnerable heads. The ledger and applied inputs can time actual fires but carry no dash invulnerability state. If the lead wants an export, first establish which projectile sprites and Roar poses are actually drawn, then consider exporting their on-screen positions and animation with no hidden owner, intent or hitbox metadata. Measure with the same bridge build on baseline and candidate.

## Part B. Arriving hurt

**Decision: investigate upstream damage and routing before changing the pre-boss buyer.** The 084–095 window contained eight visits to B_PreBoss01, each followed by a Hydra fight. There were no other qualifying visits in live085 (without the b suffix), live088, live091, live092, live094 or live095.

| Run / Hydra opening frame | Pre-boss first visible HP → exit | Drawn wares or free reward | Purchases and healing there | Obols in → out | Pips at Hydra |
|---|---|---|---|---|---:|
| live084 / 51013 | 83/225 → 83/225 | Free Poseidon | Free boon | 445 → 445 | 1 |
| live085b / 31057 | 71/225 → 71/225 | Free Hermes | Free boon | 644 → 644 | 1 |
| live086 / 21277 | 240/250 → 240/250 | Aphrodite 150, Darkness 25, second consumable with unread label | Aphrodite | 307 → 157 | 3 |
| live087 / 48048 | 59/225 → 59/225 | Free Dionysus | Free boon | 135 → 135 | 2 |
| live089 / 37442 | 123/200 → 123/200 | Dionysus 150, Pom 100, Darkness 25 | Pom | 120 → 20 | 1 |
| live089 / 66451 | 106/200 → 211/225 | Artemis 150, food 50, Centaur Heart 125 | Food +80, Heart +25 current and max, Artemis | 529 → 204 | 0 |
| live090 / 21072 | 40/225 → 65/250 | Free Centaur Heart | +25 current and max | 588 → 588 | 0 |
| live093 / 42820 | 53/200 → 53/200 | Free Pom | Free Pom | 548 → 548 | 0 |

The first visible HP at the Hydra is after +3 transition healing in all eight. In other words the previous room's last visible HP is 83, 71, 240, 59, 123, 211, 65 and 53 respectively. Inside the boss rooms the ledger records Defiance healing of 113 (084 and 085b), 226 (087) and 100 (089/37442). It also records healing of 5 from Rally in 086, 16 from Rally in 089/37442 and 23 from an unspecified source in 087. The +3 transition heal leaving a cleared boss room is outside the episode end. Some HUD snapshots stop a frame before death; use the episode outcome.

**133/138 follow-up.** The long initial approach budget and early locked-entry start were demonstrated on older stocked visits, especially live083. Handoff 138 already verified that live084 and live085b contained free boons. live086 (run archive before 138) bought a boon, so it is not another failed opening. The two later stocked visits in live089 both reached prices and spent Obols. No recurrence of the old complete shop failure is visible in the later stocked sample. It is a sample of two. In live089/37442 the 25-Obol label resolved to Darkness. Skipping the Pom would not have made a drawn heal affordable because none was visible. The replay provides no route to a shop in a room with a free reward.

### Ranked arrival opportunities

1. **Preserve Defiances in the expensive rooms.** Three visits arrived with empty pips, and two of those died on 68/250 and 56/200. One surviving pip would supply about 100–125 effective HP at those maxima if triggered. In live090, B_Combat02, B_Combat08 and B_MiniBoss01 took 194, 124 and 88 raw HP and each consumed one pip. In live093, B_Combat06, B_MiniBoss01 and B_Combat07 consumed the pips, with 81, 59 and 128 raw HP respectively. The clear in live089/66451 spent two pips in B_Combat06 alone. Prioritise the marked miniboss, melee pressure and lava in those rooms by variant and run build. Saving one pip is a meaningful target. A room's raw total is an observed ceiling on savings and can include damage patterns already addressed after these runs.
2. **Target last-combat damage without assuming a new route.** The final combat room cost 81, 99 and 86 raw HP in 084, 085b and 087, respectively. A 20–30 HP reduction is a proposed target within that headroom. Since some examples crossed a Defiance boundary, compare final HP and pips together. Some shop routes have immediate healing but can select a dangerous following room, as in 089/37442 where B_MiniBoss01 cost 143 raw after the earlier shop.
3. **Route to healing when the visible door and budget allow it.** Actual fountains gave +80 and +100, and drawn food in a stocked shop gave +70 to +80 in these routes. A Heart gives +25 now and +25 maximum. The nominal regular shop food is 40% of max HP, capped at the missing amount (`Scripts/ConsumableData.lua:602–623,650–668`). live090 and live093 bypassed marked Shop doors while hurt and later reached free pre-boss rewards with 588 and 548 Obols. A regular affordable food offer could plausibly add about 70–100 HP, conditional on stock and intervening rooms. A Shop door icon establishes neither stock nor the downstream path. The two later stocked visits both processed purchases. No missed purchase of a visibly priced healing item accounted for the low arrivals in this sample. One live086 label was unreadable when the hero was already within 10 HP of full health.

Keep the buyer as-is. For any later routing or buying candidate, compare actual arrivals with the same route class and show more usable arrival HP or an extra pip, plus changes in Obols, damage boons and subsequent win rate. A proposed keep gate is at least +25 arrival HP on matched stocked/affordable visits or one extra pip on the expensive route. Revert if the change bypasses observed affordable healing, repeatedly stalls where the current buyer completes a purchase, or trades the gain for an equivalent loss before the boss. Stock behind a different door and the damage incurred down that route require live observations.

### Recorded routes and departure HUD

The runner’s door confirmations agree with the lit rewards at each departure. HP and Obols are from the last visible HUD in the room, after rewards collected there. All room names below are in Asphodel. Other lit Shop exits are marked where present. Healing is from the ledger. The +3 transition heal is already in the next room’s first visible HP and is omitted from the healing column.

| Run / frame | Depth and room | HP out | Obols out | Pips out | Healing within room, excluding transition | Door pressed | Other lit Shop |
|---|---|---:|---:|---:|---|---|---|
| live084 / 51013 | 16 B_Intro | 90/200 | 299 | 3 | none seen | RoomRewardMaxHealthDrop | - |
|  | 17 B_Combat04 | 102/225 | 321 | 3 | other +25 | HermesUpgrade | - |
|  | 18 B_Combat05 | 46/225 | 341 | 3 | none seen | Devotion | - |
|  | 19 B_Combat08 | 85/225 | 371 | 2 | Defiance +113 | Boon | yes |
|  | 20 B_Wrapping01 | 52/225 | 396 | 2 | none seen | LockKeyDrop | - |
|  | 21 B_Combat22 | 45/225 | 417 | 2 | none seen | StackUpgrade | - |
|  | 22 B_Combat01 | 80/225 | 445 | 1 | Defiance +113 | Boon | yes |
|  | 23 B_PreBoss01 | 83/225 | 445 | 1 | none seen | SuperGemDrop | - |
| live085b / 31057 | 16 B_Intro | 164/175 | 403 | 2 | none seen | WeaponUpgrade | - |
|  | 17 B_Combat05 | 147/175 | 420 | 2 | none seen | RoomRewardMaxHealthDrop | - |
|  | 18 B_Combat03 | 83/200 | 435 | 2 | other +25 | RoomRewardMoneyDrop | yes |
|  | 19 B_Combat21 | 68/200 | 558 | 2 | none seen | Boon | - |
|  | 20 B_Wrapping01 | 71/200 | 594 | 2 | none seen | RoomRewardMetaPointDrop | - |
|  | 21 B_Combat08 | 36/200 | 621 | 2 | none seen | RoomRewardMaxHealthDrop | - |
|  | 22 B_Combat01 | 68/225 | 644 | 1 | Defiance +100, other +25 | HermesUpgrade | yes |
|  | 23 B_PreBoss01 | 71/225 | 644 | 1 | none seen | SuperGemDrop | - |
| live086 / 21277 | 16 B_Intro | 165/225 | 118 | 3 | none seen | HermesUpgrade | - |
|  | 17 B_Combat07 | 164/225 | 140 | 3 | none seen | Story | - |
|  | 18 B_Story01 | 167/225 | 140 | 3 | none seen | RoomRewardMoneyDrop | - |
|  | 19 B_Combat21 | 133/225 | 257 | 3 | none seen | RoomRewardMaxHealthDrop | yes |
|  | 20 B_Combat04 | 161/250 | 278 | 3 | other +25 | Boon | - |
|  | 21 B_Wrapping01 | 134/250 | 307 | 3 | none seen | RoomRewardMetaPointDrop | - |
|  | 22 B_Reprieve01 | 237/250 | 307 | 3 | fountain +100 | Shop | - |
|  | 23 B_PreBoss01 | 240/250 | 157 | 3 | none seen | RoomRewardMetaPointDrop | - |
| live087 / 48048 | 16 B_Intro | 133/175 | 367 | 2 | none seen | Boon | - |
|  | 17 B_Combat01 | 50/175 | 383 | 2 | none seen | RoomRewardMaxHealthDrop | - |
|  | 18 B_Combat06 | 55/200 | 389 | 2 | other +25 | Shop | - |
|  | 19 B_Shop01 | 163/225 | 64 | 2 | food +80, other +25 | Story | - |
|  | 20 B_Story01 | 166/225 | 64 | 2 | none seen | Boon | - |
|  | 21 B_Wrapping01 | 139/225 | 101 | 2 | none seen | LockKeyDrop | - |
|  | 22 B_Combat04 | 56/225 | 135 | 2 | none seen | Boon | yes |
|  | 23 B_PreBoss01 | 59/225 | 135 | 2 | none seen | RoomRewardMetaPointDrop | - |
| live089 / 37442 | 16 B_Intro | 85/150 | 196 | 2 | none seen | StackUpgrade | - |
|  | 17 B_Combat04 | 44/150 | 219 | 2 | none seen | RoomRewardMaxHealthDrop | - |
|  | 18 B_Combat03 | 38/175 | 238 | 2 | other +25 | HermesUpgrade | - |
|  | 19 B_Combat06 | 79/175 | 263 | 1 | Defiance +88 | Shop | - |
|  | 20 B_Shop01 | 177/200 | 88 | 1 | food +70, other +25 | Boon | - |
|  | 21 B_MiniBoss01 | 37/200 | 120 | 1 | none seen | HermesUpgrade | - |
|  | 22 B_Reprieve01 | 120/200 | 120 | 1 | fountain +80 | Shop | - |
|  | 23 B_PreBoss01 | 123/200 | 20 | 1 | none seen | RoomRewardMetaPointDrop | - |
| live089 / 66451 | 16 B_Intro | 91/175 | 354 | 3 | none seen | StackUpgrade | - |
|  | 17 B_Combat03 | 36/175 | 385 | 3 | none seen | HermesUpgrade | - |
|  | 18 B_Combat05 | 48/175 | 412 | 2 | Defiance +88 | RoomRewardMaxHealthDrop | yes |
|  | 19 B_Combat21 | 57/200 | 443 | 2 | other +25 | StackUpgrade | - |
|  | 20 B_Combat22 | 31/200 | 507 | 2 | none seen | HermesUpgrade | - |
|  | 21 B_Combat06 | 100/200 | 529 | 0 | Defiance +200 | Story | - |
|  | 22 B_Story01 | 103/200 | 529 | 0 | none seen | Shop | - |
|  | 23 B_PreBoss01 | 211/225 | 204 | 0 | food +80, other +25 | RoomRewardMetaPointDrop | - |
| live090 / 21072 | 16 B_Intro | 108/200 | 434 | 3 | none seen | RoomRewardMetaPointDrop | - |
|  | 17 B_Combat10 | 111/200 | 459 | 3 | none seen | StackUpgrade | - |
|  | 18 B_Combat02 | 21/200 | 486 | 2 | Defiance +100 | HermesUpgrade | yes |
|  | 19 B_Combat08 | 4/200 | 514 | 1 | Defiance +100 | Boon | - |
|  | 20 B_MiniBoss01 | 20/200 | 540 | 0 | Defiance +100 | GiftDrop | - |
|  | 21 B_Combat21 | 23/200 | 561 | 0 | none seen | RoomRewardMaxHealthDrop | - |
|  | 22 B_Combat22 | 37/225 | 588 | 0 | other +25 | RoomRewardMaxHealthDrop | yes |
|  | 23 B_PreBoss01 | 65/250 | 588 | 0 | other +25 | RoomRewardMetaPointDrop | - |
| live093 / 42820 | 16 B_Intro | 175/175 | 299 | 3 | none seen | RoomRewardMoneyDrop | - |
|  | 17 B_Combat09 | 35/175 | 422 | 3 | none seen | Boon | - |
|  | 18 B_Combat06 | 49/175 | 437 | 2 | Defiance +88 | HermesUpgrade | yes |
|  | 19 B_Combat04 | 46/175 | 466 | 2 | none seen | Boon | - |
|  | 20 B_MiniBoss01 | 78/175 | 499 | 1 | Defiance +88 | LockKeyDrop | - |
|  | 21 B_Combat07 | 44/175 | 523 | 0 | Defiance +88 | RoomRewardMaxHealthDrop | - |
|  | 22 B_Combat08 | 50/200 | 548 | 0 | other +25 | StackUpgrade | yes |
|  | 23 B_PreBoss01 | 53/200 | 548 | 0 | none seen | RoomRewardMetaPointDrop | - |

## Checks

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` passed with 2,152 passed and 23 skipped.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` passed.
- None of the measured outcomes changed, as this branch contains analysis only. The existing policy's weak spot on the held-out decision frames is low hit coverage. Close-range naive alerts add false positives and also miss every positive decision on the held-out Summoner and live093 visits. The result gives no basis for trading swing time for more dashes.
- Reproducibility: scratch scripts, sampled observation replay and generated evidence tables are under the main checkout's ignored `runtime/analysis/155`. Sources are `runtime/logs/liveNNN.jsonl`, runner `runtime/liveNNN_agent.out`, and the associated `runs/*/meta.json`, `episodes.jsonl`, `inputs.jsonl` and `code.tar.gz`. The damage and healing ledgers were used for scoring and attribution only. No game session was run.

## Appendix. Per-hit attribution

Contact geometry is the first post-hit visible snapshot, with bearing from head to hero in degrees (0 east, 90 north in game coordinates). Range at launch is from the first snapshot for the latest compatible recorded shot. The elapsed cue column uses the game clock, with the number of plausible same-source launches in the projectile lifetime shown in parentheses. The bridge retains only two seconds of shot history at a time and records the owner pose, not actual projectile position, heading or hit owner ID. A latest cue is a lower bound within the available records. Distances with multiple simultaneous heads of the same type can be unknown. Asterisks mark the 150–195 launch-range candidates for darts.

Action comes from the last recorded applied input before the damage, using the game-clock offset to align the bridge and runner wall timestamps. Move only means no button on that packet. Dash and swing ages are from actual recent RushWeapon and SwordWeapon ledger fires (shown up to 0.75 s). The dash label does not prove invulnerability.

The last column gives the nearest matching replay cue and all dart decision outcomes in the preceding 0.35 s. Outside = trajectories tracked but no shot estimated within the dash window. Busy = imminent but dash cooldown or a prior dash blocked the call. Guard = imminent but no vetted direction. Earlier = a higher-priority branch returned before the dart check. Empty = dart check ran with no tracked shot. Dash = dart-specific dash selected. These are replay diagnostics for the state at those decisions, not definitive causal attributions for live contact. Roar lane means a matching inferred owner had a lane active just before impact. Early fights show current replay for comparison and had no 128 dodge at the time.

| Run | Hit frame | Attack / head | Raw HP | Range / bearing | Latest cue s (candidates) / launch range | Applied action | Dash / swing age s | 128 replay cue and pre-hit checks |
|---|---:|---|---:|---|---|---|---|---|
| live084 / 51013 | 51319 | Dart / main | 7 | 69 / 109° | 0.00 (2) / 69 | idle | ? / 0.24 | range gate aimed; Empty |
|  | 51794 | Dart / main | 7 | 613 / 238° | 0.26 (2) / 624 | up right, attack | >0.75 / 0.50 | tracked aimed, Outside, Dash, Busy |
|  | 51995 | Roar / Wavemaker | 11 | 1378 / 195° | 1.85 (1) / 1148 | left | >0.75 / >0.75 | Roar lane |
|  | 52071 | Dart / main | 7 | 672 / 191° | 0.30 (4) / 751 | down right | >0.75 / 0.55 | tracked aimed, Outside |
|  | 52343 | Roar / Wavemaker | 11 | 173 / 193° | 0.12 (1) / 119 | up | >0.75 / 0.31 | Roar lane |
|  | 52842 | Volley / main | 7 | 28 / 211° | 1.88 (13) / 16 | idle | >0.75 / 0.20 | range gate fan; Empty |
|  | 52950 | Volley / main | 7 | 82 / 206° | -0.00 (2) / 82 | up right | >0.75 / 0.39 | range gate fan; Earlier, Empty |
|  | 53230 | Roar / Wavemaker | 11 | ? | ? | up right | >0.75 / 0.51 | ambiguous owner |
|  | 53250 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / >0.75 | ambiguous owner |
|  | 53408 | Roar / Wavemaker | 11 | ? | ? | down left | >0.75 / >0.75 | ambiguous owner |
|  | 53462 | Dart / main | 7 | 709 / 218° | -0.00 (5) / 709 | up right | 0.65 / >0.75 | no matching cue; Busy |
|  | 53469 | Dart / main | 7 | 650 / 217° | 0.40 (5) / 709 | up right | >0.75 / >0.75 | tracked aimed, Outside |
|  | 53475 | Dart / main | 7 | 590 / 218° | 0.76 (4) / 709 | up right | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 53974 | Dart / main | 7 | 1321 / 346° | 0.31 (5) / 1300 | right | >0.75 / >0.75 | tracked aimed, Outside |
|  | 53984 | Dart / main | 7 | ? | 0.83 (4) / 1300 | idle | >0.75 / 0.09 | tracked aimed; Busy |
| live085b / 31057 | 31705 | Roar / Wavemaker | 11 | ? | ? | down | >0.75 / >0.75 | ambiguous owner |
|  | 32248 | Roar / Wavemaker | 8 | 125 / 299° | 0.07 (1) / 102 | down left | >0.75 / 0.39 | Roar lane |
|  | 32818 | Dart / main | 7 | 401 / 291° | 0.46 (1) / 401 | idle | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 32827 | Roar / Wavemaker | 11 | ? | ? | right | >0.75 / >0.75 | ambiguous owner |
|  | 32976 | Roar / Wavemaker | 8 | 235 / 158° | 0.27 (1) / 227 | up right | >0.75 / 0.30 | Roar lane |
|  | 33340 | Dart / main | 7 | 1060 / 240° | 0.11 (5) / 1058 | up left | >0.75 / >0.75 | tracked aimed, Outside |
|  | 33383 | Roar / Wavemaker | 8 | 144 / 323° | 0.08 (1) / 133 | up right | >0.75 / 0.37 | Roar lane |
| live086 / 21277 | 21877 | Dart / main | 7 | 424 / 328° | 0.44 (1) / 472 | right | >0.75 / >0.75 | tracked aimed, Outside |
|  | 21918 | Dart / main | 7 | 679 / 357° | 0.26 (5) / 633 | down right | >0.75 / >0.75 | tracked aimed; Busy |
|  | 22567 | Volley / main | 7 | 335 / 192° | 0.07 (5) / 388 | right | 0.47 / >0.75 | tracked fan; Busy |
|  | 23074 | Dart / main | 7 | 743 / 212° | 0.54 (3) / 663 | down left | >0.75 / >0.75 | tracked aimed, Outside |
|  | 23912 | Volley / main | 5 | 98 / 16° | 0.00 (2) / 98 | idle | >0.75 / 0.15 | range gate fan; Earlier, Empty |
|  | 23923 | Volley / main | 5 | 148 / 19° | 0.00 (7) / 148 | idle | >0.75 / 0.19 | range gate fan; Empty |
|  | 23928 | Volley / main | 5 | 148 / 19° | -0.00 (9) / 148 | idle | >0.75 / 0.43 | range gate fan; Empty |
| live087 / 48048 | 48352 | Dart / main | 7 | 86 / 158° | 0.00 (2) / 86 | idle | ? / 0.33 | range gate aimed; Empty |
|  | 48855 | Dart / main | 7 | 978 / 299° | 0.51 (4) / 996 | down left | 0.69 / >0.75 | tracked aimed, Outside, Busy |
|  | 48864 | Dart / main | 7 | 957 / 293° | 0.37 (5) / 977 | left | >0.75 / >0.75 | tracked aimed; Busy |
|  | 49144 | Dart / main | 7 | 1414 / 0° | 1.07 (4) / 1009 | left | >0.75 / 0.28 | tracked aimed, Outside |
|  | 49497 | Volley / main | 7 | 93 / 78° | 0.00 (3) / 93 | idle | >0.75 / 0.36 | range gate fan; Earlier, Empty |
|  | 49508 | Volley / main | 7 | 221 / 129° | 0.09 (7) / 262 | idle | 0.52 / 0.38 | tracked fan; Busy |
|  | 49651 | Roar / Wavemaker | 11 | ? | ? | attack | >0.75 / 0.53 | ambiguous owner |
|  | 49969 | Roar / Wavemaker | 11 | 239 / 113° | 0.29 (1) / 167 | left | >0.75 / 0.50 | Roar lane |
|  | 49977 | Roar / Wavemaker | 11 | 431 / 135° | 0.79 (1) / 167 | down right | 0.38 / >0.75 | Roar lane |
|  | 50019 | Dart / main | 7 | 655 / 355° | 0.25 (2) / 787 | idle | >0.75 / >0.75 | tracked aimed; Earlier, Dash |
|  | 50028 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / >0.75 | ambiguous owner |
|  | 50031 | Dart / main | 7 | 720 / 352° | 0.34 (3) / 662 | idle | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 50282 | Dart / main | 7 | 774 / 263° | 0.56 (3) / 790 | idle | >0.75 / 0.14 | tracked aimed, Outside, Busy |
|  | 50315 | Dart / main | 7 | 956 / 228° | 1.18 (3) / 876 | up, dash | >0.75 / >0.75 | tracked aimed; Busy, Dash |
|  | 50335 | Dart / main | 7 | 1123 / 215° | 2.21 (2) / 876 | idle | >0.75 / 0.24 | tracked aimed; Empty |
|  | 50367 | Roar / Wavemaker | 11 | 166 / 335° | 0.09 (1) / 116 | up | >0.75 / 0.37 | Roar lane |
|  | 50610 | Dart / main | 7 | 879 / 176° | 1.34 (3) / 1125 | right | >0.75 / >0.75 | tracked aimed; Busy |
| live089 / 37442 | 38065 | Dart / main | 7 | 667 / 168° | 0.25 (4) / 679 | left, cast | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 38087 | Dart / main | 7 | 643 / 192° | 0.92 (4) / 635 | right, cast | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 38278 | Dart / main | 7 | 783 / 171° | 0.04 (4) / 783 | down left | 0.67 / >0.75 | tracked aimed; Busy, Outside |
|  | 38290 | Dart / main | 7 | 884 / 176° | 0.06 (5) / 884 | attack | >0.75 / >0.75 | tracked aimed; Busy, Outside |
|  | 38565 | Dart / main | 7 | 423 / 332° | 0.44 (4) / 478 | down right | >0.75 / >0.75 | tracked aimed, Outside |
|  | 38578 | Dart / main | 7 | 660 / 341° | 0.55 (4) / 418 | down right | >0.75 / >0.75 | tracked aimed, Outside |
|  | 38590 | Dart / main | 7 | 812 / 337° | 1.18 (3) / 418 | down left | >0.75 / 0.23 | tracked aimed, Outside, Earlier |
|  | 38984 | Volley / main | 7 | 150 / 161° | 0.00 (3) / 150 \* | idle | >0.75 / 0.47 | range gate fan; Empty |
|  | 38989 | Volley / main | 7 | 150 / 161° | -0.00 (5) / 150 \* | idle | >0.75 / 0.18 | range gate fan; Empty |
|  | 38991 | Volley / main | 7 | 150 / 161° | -0.00 (6) / 150 \* | idle | >0.75 / 0.30 | range gate fan; Empty |
|  | 38995 | Volley / main | 7 | 150 / 161° | 0.00 (8) / 150 \* | attack | >0.75 / 0.55 | range gate fan; Empty |
|  | 39211 | Dart / main | 7 | 791 / 166° | 0.50 (2) / 677 | down left | >0.75 / >0.75 | tracked aimed; Dash |
|  | 39283 | Dart / main | 7 | 1291 / 176° | 2.61 (1) / 1065 | attack | >0.75 / 0.01 | tracked aimed, Outside, Busy |
|  | 39361 | Roar / Wavemaker | 11 | ? | ? | up right | >0.75 / 0.47 | ambiguous owner |
|  | 39409 | Dart / main | 7 | 907 / 178° | 0.14 (3) / 907 | down | >0.75 / 0.74 | tracked aimed, Outside |
|  | 39532 | Roar / Wavemaker | 11 | 122 / 219° | 0.07 (1) / 97 | up left | >0.75 / 0.21 | Roar lane |
|  | 39729 | Dart / main | 7 | 904 / 274° | 1.42 (3) / 902 | left | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 39883 | Dart / main | 7 | 925 / 302° | 0.20 (4) / 967 | up left | >0.75 / >0.75 | tracked aimed; Busy |
|  | 39903 | Dart / main | 7 | 1084 / 325° | 0.71 (4) / 992 | idle | >0.75 / 0.16 | tracked aimed, Outside, Dash |
| live089 / 66451 | 67277 | Dart / Dartmaker | 7 | 93 / 146° | -0.00 (1) / 93 | idle | >0.75 / 0.27 | no matching cue; Empty |
|  | 67290 | Dart / Dartmaker | 7 | 231 / 150° | 0.11 (2) / 288 | down right | 0.59 / 0.47 | no matching cue; Empty |
|  | 67299 | Dart / Dartmaker | 7 | 91 / 144° | 0.00 (3) / 91 | idle | >0.75 / 0.44 | no matching cue; Empty |
|  | 67314 | Dart / Dartmaker | 7 | 237 / 151° | 0.16 (4) / 345 | down right | 0.69 / 0.59 | no matching cue; Empty |
|  | 68936 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / 0.16 | ambiguous owner; Empty |
|  | 68946 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / 0.18 | ambiguous owner; Empty |
|  | 68957 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / 0.22 | ambiguous owner; Empty |
|  | 68968 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / 0.25 | ambiguous owner; Empty |
|  | 68979 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / 0.32 | ambiguous owner; Empty |
|  | 69252 | Dart / Dartmaker | 7 | 546 / 159° | 0.09 (2) / 546 | right, cast | >0.75 / >0.75 | no matching cue; Empty |
|  | 69263 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / >0.75 | ambiguous owner; Empty |
|  | 69275 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / >0.75 | ambiguous owner; Empty |
|  | 69285 | Dart / Dartmaker | 7 | ? | ? | idle | >0.75 / >0.75 | ambiguous owner; Empty |
|  | 69296 | Dart / Dartmaker | 7 | ? | ? | right | >0.75 / >0.75 | ambiguous owner; Empty |
| live090 / 21072 | 21657 | Dart / Dartmaker | 5 | 121 / 26° | 0.00 (1) / 121 | idle | >0.75 / 0.10 | no matching cue; Empty |
|  | 21669 | Dart / Dartmaker | 5 | 121 / 26° | -0.00 (2) / 121 | idle | >0.75 / 0.15 | no matching cue; Empty |
|  | 21672 | Roar / Wavemaker | 11 | 1755 / 183° | 2.12 (1) / 1712 | idle | >0.75 / 0.33 | Roar lane |
|  | 21852 | Dart / Dartmaker | 7 | ? | 0.65 (3) / 230 | right | 0.72 / >0.75 | no matching cue; Empty |
|  | 22015 | Roar / Wavemaker | 11 | 181 / 151° | 0.08 (1) / 159 | idle | >0.75 / 0.30 | Roar lane |
|  | 22021 | Roar / Wavemaker | 11 | 190 / 152° | 0.39 (1) / 159 | idle | >0.75 / 0.08 | Roar lane |
| live093 / 42820 | 43120 | Dart / main | 7 | 179 / 299° | 0.12 (1) / 253 | up | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 43729 | Dart / main | 7 | 756 / 259° | 0.06 (5) / 756 | attack | >0.75 / 0.40 | tracked aimed, Outside, Busy |
|  | 44328 | Dart / main | 7 | 992 / 342° | 0.34 (3) / 971 | left | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 44338 | Dart / main | 7 | 996 / 342° | 0.26 (4) / 987 | idle | >0.75 / >0.75 | tracked aimed, Outside, Guard |
|  | 44696 | Dart / main | 7 | ? | 0.30 (2) / 726 | up | >0.75 / >0.75 | tracked aimed; Earlier |
| live082b / 83879 | 84180 | Dart / main | 7 | 89 / 298° | 0.00 (1) / 89 | idle | ? / 0.40 | no matching cue; Empty |
|  | 84214 | Dart / main | 7 | 139 / 280° | -0.00 (4) / 139 | idle | >0.75 / 0.37 | no matching cue; Empty |
|  | 84225 | Dart / main | 7 | 139 / 280° | -0.00 (5) / 139 | idle | >0.75 / 0.44 | no matching cue; Empty |
|  | 84407 | Dart / main | 7 | 158 / 183° | -0.00 (3) / 158 \* | attack | >0.75 / 0.52 | no matching cue; Empty |
|  | 84429 | Dart / main | 7 | 158 / 183° | 0.00 (5) / 158 \* | idle | >0.75 / 0.12 | range gate aimed; Empty |
|  | 84617 | Dart / main | 7 | 893 / 185° | 0.07 (3) / 907 | up right | >0.75 / >0.75 | tracked aimed, Outside, Dash |
|  | 84650 | Dart / main | 7 | 510 / 190° | 0.59 (4) / 625 | right | >0.75 / >0.75 | tracked aimed, Outside, Dash |
|  | 85022 | Dart / main | 7 | 215 / 325° | 0.11 (2) / 215 | idle | >0.75 / 0.17 | tracked aimed; Empty, Dash |
|  | 85033 | Dart / main | 7 | 215 / 325° | 0.10 (3) / 215 | idle | >0.75 / 0.22 | tracked aimed; Empty, Dash |
|  | 85043 | Dart / main | 7 | 215 / 325° | 0.08 (4) / 215 | idle | >0.75 / 0.24 | tracked aimed; Empty |
|  | 85054 | Dart / main | 7 | 215 / 325° | 0.10 (5) / 215 | idle | >0.75 / 0.29 | tracked aimed; Empty, Dash |
|  | 85240 | Dart / main | 7 | 1058 / 334° | 0.42 (4) / 1106 | up left | >0.75 / 0.62 | tracked aimed, Outside, Busy |
|  | 85248 | Dart / main | 7 | 969 / 334° | 0.25 (5) / 1023 | up left | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 85256 | Dart / main | 7 | 905 / 334° | 0.71 (4) / 1023 | up left | >0.75 / >0.75 | tracked aimed; Dash |
|  | 85264 | Dart / main | 7 | 823 / 335° | 1.17 (3) / 1023 | up left | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 85432 | Dart / main | 7 | 213 / 191° | 0.05 (3) / 213 | idle | >0.75 / 0.17 | tracked aimed; Empty, Dash |
|  | 85442 | Dart / main | 7 | 213 / 191° | 0.03 (4) / 213 | idle | >0.75 / 0.19 | tracked aimed; Empty |
|  | 85453 | Dart / main | 7 | 213 / 191° | 0.02 (5) / 213 | idle | >0.75 / 0.23 | tracked aimed; Empty |
| live082b / 108033 | 108332 | Dart / main | 5 | 97 / 275° | 0.00 (1) / 97 | idle | >0.75 / 0.41 | range gate aimed; Empty |
|  | 108355 | Dart / main | 5 | 97 / 275° | -0.00 (3) / 97 | idle | >0.75 / 0.26 | no matching cue; Empty |
|  | 108366 | Dart / main | 5 | 97 / 275° | -0.00 (4) / 97 | idle | >0.75 / 0.12 | no matching cue; Empty |
|  | 108377 | Dart / main | 5 | 97 / 275° | -0.00 (5) / 97 | idle | >0.75 / 0.17 | range gate aimed; Empty |
|  | 108548 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.22 | ambiguous owner |
|  | 108594 | Dart / main | 7 | 193 / 282° | 0.11 (1) / 250 | up | >0.75 / >0.75 | tracked aimed; Empty, Dash |
|  | 108626 | Dart / main | 7 | 69 / 305° | -0.00 (4) / 69 | attack | >0.75 / 0.48 | no matching cue; Empty |
|  | 108737 | Roar / Wavemaker | 11 | ? | ? | attack | >0.75 / 0.16 | ambiguous owner |
|  | 108920 | Roar / Wavemaker | 11 | ? | ? | attack | >0.75 / 0.28 | ambiguous owner |
|  | 108934 | Roar / Wavemaker | 11 | ? | ? | left | 0.75 / 0.75 | ambiguous owner |
|  | 109108 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.14 | ambiguous owner |
|  | 109229 | Dart / main | 7 | 150 / 33° | -0.00 (1) / 150 \* | idle | >0.75 / 0.10 | no matching cue; Empty |
|  | 109240 | Dart / main | 7 | 150 / 33° | -0.00 (2) / 150 \* | idle | >0.75 / 0.21 | no matching cue; Empty |
|  | 109251 | Dart / main | 7 | 150 / 33° | -0.00 (3) / 150 \* | idle | >0.75 / 0.00 | no matching cue; Empty |
|  | 109262 | Dart / main | 7 | 150 / 33° | 0.00 (4) / 150 \* | idle | >0.75 / 0.31 | range gate aimed; Empty |
|  | 109274 | Dart / main | 7 | 150 / 33° | 0.00 (5) / 150 \* | idle | >0.75 / 0.15 | range gate aimed; Empty |
|  | 109299 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.15 | ambiguous owner |
|  | 109312 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.09 | ambiguous owner |
|  | 109460 | Dart / main | 7 | 764 / 333° | 0.46 (2) / 872 | up left | >0.75 / >0.75 | tracked aimed, Outside, Dash |
|  | 109468 | Dart / main | 7 | 679 / 333° | 0.30 (3) / 759 | up left | >0.75 / >0.75 | tracked aimed, Outside, Earlier |
|  | 109476 | Dart / main | 7 | 580 / 333° | 0.13 (4) / 620 | up left | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 109485 | Dart / main | 7 | 515 / 333° | 0.02 (5) / 515 | up left | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 109497 | Dart / main | 7 | 526 / 331° | 0.64 (4) / 515 | down left | >0.75 / >0.75 | tracked aimed; Earlier |
|  | 109511 | Roar / Wavemaker | 11 | ? | ? | down left | >0.75 / >0.75 | ambiguous owner |
|  | 109671 | Dart / main | 7 | 151 / 151° | -0.00 (3) / 151 \* | attack | >0.75 / 0.22 | no matching cue; Earlier |
|  | 109689 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.09 | ambiguous owner |
|  | 109870 | Roar / Wavemaker | 11 | ? | ? | idle | >0.75 / 0.13 | ambiguous owner |
|  | 109881 | Dart / main | 7 | 323 / 331° | 0.25 (2) / 317 | up left, cast | 0.49 / 0.73 | tracked aimed; Earlier |
|  | 109889 | Roar / Wavemaker | 11 | ? | ? | down left | >0.75 / >0.75 | ambiguous owner |
|  | 109895 | Dart / main | 7 | 433 / 330° | 0.46 (3) / 358 | down left | >0.75 / >0.75 | tracked aimed; Earlier, Guard |
|  | 109907 | Dart / main | 7 | 465 / 325° | 0.53 (4) / 420 | up right | >0.75 / >0.75 | tracked aimed, Outside, Dash, Busy |
|  | 109914 | Dart / main | 7 | 335 / 328° | 0.30 (5) / 472 | up left | >0.75 / >0.75 | tracked aimed; Empty, Outside, Busy |
|  | 110059 | Roar / Wavemaker | 11 | ? | ? | right | >0.75 / 0.11 | ambiguous owner |
|  | 110101 | Dart / main | 7 | ? | 0.61 (3) / 93 | attack | >0.75 / 0.20 | range gate aimed; Empty |
| live083b / 67125 | 67470 | Dart / main | 7 | 196 / 241° | 0.09 (2) / 196 | idle | >0.75 / 0.12 | tracked aimed; Empty, Busy |
|  | 67481 | Dart / main | 7 | 196 / 241° | 0.09 (3) / 196 | idle | >0.75 / 0.23 | tracked aimed; Empty, Dash |
|  | 67868 | Dart / main | 7 | 571 / 300° | 0.19 (5) / 571 | up right | >0.75 / >0.75 | tracked aimed; Busy |
|  | 68105 | Dart / main | 7 | 479 / 319° | 0.00 (2) / 479 | left | >0.75 / >0.75 | no matching cue, Outside, Dash |
|  | 68114 | Dart / main | 7 | 408 / 310° | 0.50 (2) / 479 | left | >0.75 / >0.75 | tracked aimed; Busy |
|  | 68325 | Dart / main | 7 | 622 / 198° | 0.21 (2) / 649 | up right | >0.75 / >0.75 | tracked aimed, Outside, Dash |
|  | 68333 | Dart / main | 7 | 532 / 197° | 0.64 (2) / 649 | up right | >0.75 / >0.75 | tracked aimed, Outside, Busy |
|  | 68483 | Volley / main | 7 | 200 / 193° | 0.01 (1) / 200 | idle | >0.75 / 0.03 | tracked fan; Empty |
|  | 68485 | Volley / main | 7 | 200 / 193° | -0.00 (2) / 200 | idle | >0.75 / 0.13 | tracked fan; Empty, Dash |
|  | 68489 | Volley / main | 7 | 200 / 193° | 0.00 (4) / 200 | idle | >0.75 / 0.39 | tracked fan; Dash, Busy |
|  | 68491 | Volley / main | 7 | 200 / 193° | 0.01 (5) / 200 | attack | >0.75 / 0.00 | tracked fan; Busy |
|  | 68493 | Volley / main | 7 | 200 / 193° | 0.00 (6) / 200 | idle | >0.75 / 0.12 | tracked fan; Busy |
| live083b / 90908 | 91217 | Dart / main | 7 | 160 / 244° | 0.02 (2) / 160 \* | idle | ? / 0.15 | range gate aimed; Empty |
|  | 91228 | Dart / main | 7 | 160 / 244° | 0.02 (3) / 160 \* | idle | ? / 0.22 | range gate aimed; Empty |
|  | 91239 | Dart / main | 7 | 160 / 244° | 0.02 (4) / 160 \* | idle | ? / 0.27 | range gate aimed; Empty |
|  | 91250 | Dart / main | 7 | 160 / 244° | 0.03 (5) / 160 \* | idle | ? / 0.35 | range gate aimed; Empty |
|  | 91442 | Dart / main | 7 | 216 / 158° | 0.08 (3) / 216 | idle | >0.75 / 0.25 | tracked aimed; Empty |
|  | 91453 | Dart / main | 7 | 216 / 158° | 0.06 (4) / 216 | idle | >0.75 / 0.27 | tracked aimed; Empty, Dash |
|  | 91898 | Dart / main | 7 | 614 / 259° | 0.88 (4) / 390 | attack | >0.75 / 0.50 | tracked aimed; Dash, Busy, Outside |
|  | 91947 | Roar / Wavemaker | 11 | 1526 / 204° | 2.09 (1) / 1384 | down right | >0.75 / >0.75 | Roar lane |
|  | 92106 | Roar / Wavemaker | 11 | 224 / 213° | 0.26 (1) / 246 | up right | >0.75 / 0.33 | Roar lane |
|  | 92354 | Volley / main | 7 | 86 / 200° | -0.00 (4) / 86 | idle | >0.75 / 0.40 | range gate fan; Empty |

## 155b. Dart forecast: gate failed, present dart dash stays

**Decision: no policy change.** The corrected flight model fits the recordings, but the pre-registered held-out gate failed, and a policy built on the model was not better than the present one in replay. **Do not remove the "88 false" dashes: the record suggests that most of them are dodges that worked.** A small Dartmaker extension is kept as an unmerged proposal.

Scripts and outputs: ignored `runtime/analysis/155b`. The flight model was fitted on live084, live085b, live086 and live089/66451. live087, live089/37442, live090 and live093 were held out. The four live082b/083b fights are extra data from before any dart dash existed, so their hits are not thinned by dodging. Launch, damage and dash ledgers were used for fitting and scoring, never as forecast input.

### Corrections to Part A

- **Dartmakers do draw the dart pose** (`EnemyHydraRangedPreAttack`): 404 observation rows in live089/66451 and 61 in live090. Pose, then fire cue, then cues 0.6 s apart separates darts from bites. Handoff 128's "side heads never show a wind-up pose" held for the heads in its log.
- **The present estimator already starts shots at the 150-unit barrel**, not at the mouth centre.
- **Launches are not the problem.** On the fit fights, 267 of 267 true launches were seen and typed correctly from visible fields, with no false ones.
- **Volley aim.** `EnemyAI.lua:2462-2545` places each destination 1,500 units (0.55 in y) from the hero's current position, along the first head-to-hero bearing plus the slot angle, and turns the head towards it. The recorded head angle matches that destination to 0.3 degrees (median) in slots 1 and 2 and then drifts away from my reconstruction, by 8.5 degrees in slot 3 and more later. I did not resolve why. The drawn head angle fits the hits better than the computed destination, so use the head angle.

### Flight model against the recorded hits

True launches and the recorded hero path, scored as a point process on hit times.

| Shot | Best fit on fit fights | Hits within 0.12 s of a modelled contact, fit / held out | Modelled contacts, fit / held out |
|---|---|---|---|
| Main, ordinary | 45 degree spread, 90 degrees/s, contact 35: the game data's values | 10.7 of 13 / 20.8 of 28 | 43.7 / 42.3 |
| Dartmaker | Contact 70 preferred; turn rate not identified | 13.2 of 14 / 2.1 of 3 | 37.7 / 3.2 |
| Volley | Contact 70, almost no homing (0 to 55 degrees/s, data file 110) | 5.0 of 6 / 6.0 of 6 | 16.0 / 14.0 |

- The random spread matters less than expected for ordinary darts, because homing removes it within about 0.25 s. The larger gap is that many modelled contacts do no damage. Drawn rocks do not explain them, and dashes explain only some. The cause is unknown.
- Volley hits cannot be forecast in flight: most of the 12 land as the shot appears, with the hero 90 to 150 units from the head. That is a matter of where he stands (`_hydra_hug`), not of dashing.

### Registered gate: failed

Rule, fixed before any held-out forecast was computed: choose motion and per-kind thresholds on the fit fights for most hits warned 0.125 to 0.35 s ahead, with no more alarm events than now. Pass on the held-out fights at 15% event precision, three times the present precision, a third of hits warned, and at most 1.25 times the present alarms.

The rule chose no main-head alarm, Dartmaker share 0.73 and volley share 0.6. Entries are true / false decisions.

| Fight | Present main | Present Dartmaker | Present volley | Candidate main | Candidate Dartmaker | Candidate volley |
|---|---|---|---|---|---|---|
| live084 (fit) | 1 / 14 | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| live085b (fit) | 0 / 15 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| live086 (fit) | 0 / 18 | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 | 1 / 1 |
| live089/66451 (fit) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 17 / 31 | 0 / 0 |
| live087 (held out) | 0 / 14 | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| live089/37442 (held out) | 1 / 19 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| live090 (held out) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| live093 (held out) | 0 / 8 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

In this window the present estimator scores 2 / 91 over the eight fights (5 / 88 in the older 0.30 s window). On the held-out fights the candidate raised no alarm at all and warned of 0 of 37 hits.

### Why 5 true / 88 false misleads

This part is post hoc. The held-out fights had been seen by then. "Dash" means the ledger shows a dash from 0.05 s before to 0.35 s after the alarm.

| Present main-dart alarms | n | Main-dart hit within 0.35 s | 0.5 s | 0.7 s |
|---|---:|---:|---:|---:|
| Eight fights, dash followed | 79 | 0 | 0 | 3 |
| Fit fights, no dash | 5 | 20% | 20% | 20% |
| Held-out fights, no dash | 6 | 67% | 67% | 83% |
| live082b/083b, no dash | 31 | 48% | 48% | 68% |
| live082b/083b, dart in flight, no alarm, no dash | 835 | 15% | 21% | 26% |

**Correction to Part A:** its 5 true / 88 false table scored a dodged dart as a false alarm, so it does not show that the dart dash is almost never aligned with a hit. Keep the dash.

Caveats:

- The two groups mostly come from different fights and code versions. The 79 dashed alarms are from live084 to live093, whose policy had the dart dash. 31 of the 42 undashed ones are from live082b/083b, whose policy did not, and those alarms come from replaying the present estimator over the old recordings. Hero position, build and tactics differ too.
- Within the same eight fights there are only 11 undashed alarms (1 of 5 and 4 of 6 hit within 0.35 s). Whether a dash followed was not random there.
- Alarm decisions are not independent. The base rate is per decision, from live082b/083b only.

So this is an association, not a measured saving. Before the dodge existed, the alarms preceded a hit within 0.35 s about three times as often as the base rate (48% against 15%).

**Correction (157 review, 2026-12-19).** The replays in this part ran without the room's lava map. With it, the two undashed rows for the eight fights shrink from 5 and 6 alarms to 3 and 3 (0% and 33% hit within 0.35 s), so they support nothing on their own. Dashed alarms go from 79 here (82 in the review's count) to 83, still with 0, 0 and 3 hits. The older fights now give 44% of 34 undashed alarms hit within 0.35 s. The conclusion to keep the dash stands.

### Post hoc policy candidates, replayed through the whole policy

**Correction (157 review).** With the lava map, the present policy covers 1 of 13 and 3 of 28 main hits (not 2 and 5), and the ray estimator 3 and 4 (not 4 and 6); live082b/083b are unchanged at 18 and 8 of 54. Rejecting the ray estimator stands, mainly on the older fights.

Alarm events are dart dashes the policy returned, at least 0.6 s apart. "Covered" means a returned dash 0.1 to 0.7 s before the hit. Replay fixes the hero's path, so neither row shows a saving.

| Policy | Set | Events | Hit within 0.7 s if no dash followed | Covered main | Covered Dartmaker | Covered volley |
|---|---|---:|---|---|---|---|
| Present | Fit | 50 | 20% of 5 | 2/13 | 0/14 | 1/6 |
| Present | Held out | 43 | 83% of 6 | 5/28 | 0/3 | 0/6 |
| Present | live082b/083b | 32 | 63% of 30 | 18/54 | - | 3/6 |
| Rays for every shot | Fit | 49 | 48% of 23 | 4/13 | 8/14 | 0/6 |
| Rays for every shot | Held out | 28 | 100% of 6 | 6/28 | 0/3 | 0/6 |
| Rays for every shot | live082b/083b | 16 | 64% of 14 | 8/54 | - | 3/6 |
| Present, plus Dartmaker | Fit | 64 | 37% of 19 | 2/13 | 5/14 | 1/6 |
| Present, plus Dartmaker | Held out | 43 | 83% of 6 | 5/28 | 0/3 | 0/6 |

- **Ray estimator: rejected** (`rejected-ray-estimator.patch`). As a free-standing forecast it warned of 19 of 28 held-out main hits, but with the policy's cooldown and earlier branches that falls to 6. It gives up dashes of the kind that worked, halves coverage on the uncensored fights, and fails the close-range puddle test from handoff 128's review.
- **Dartmaker extension: proposal only** (`dartmaker-proposal.patch`). It feeds Dartmaker shots to the present estimator unchanged. It alters 14 decisions, all in live089/66451, where 36% of its 14 alarms were followed by a hit within 0.35 s against 17% for other decisions with a dart in flight. That is one fight, in the fit set. Held out there are only 5 launches and 3 hits, 2 of them at spawn, and it covers none. The evidence does not meet the brief's bar.

**Which data chose and which judged.** Nothing here qualifies for the policy.

- Registered candidate: chosen on the four fit fights, judged on the four held-out fights, failed.
- Ray estimator: flight values and the 0.73 share came from the fit fights. It was built in the working tree and replayed after the gate had failed, including on the opened held-out fights, then removed. It was never committed. Those held-out rows are descriptive only and selected nothing. live082b/083b were not used for tuning, and there it did worse than the present estimator.
- Dartmaker extension: nothing was tuned, but the idea came from looking at live089/66451, the only fight where it changes a decision. live082b/083b have no Dartmaker shots, and live090 has been opened and has 3 hits. No recording is left that can judge it independently, so it needs new fights.

### If the lead tries the Dartmaker proposal live

It needs review and the full test suite first. Only fights with a Dartmaker can judge it. These limits are proposals, not measured effects.

- Baseline: 17 hits from 45 Dartmaker launches (38%), 115 raw HP over two fights.
- Keep for further evaluation if, over at least 40 launches in at least two fights, hits fall to 25% of launches or fewer, total raw HP per minute does not rise, and swings per minute stay within 5%.
- Revert at once if a Dartmaker dash leads into lava, a slam or a Roar twice, or if clear time rises by more than 10%.

### Open

- Why many modelled contacts do no damage.
- Whether a swing soon after the dash ends its invulnerability (the 152 finding). Not tested here. Only 3 of 79 dashed alarms were hit within 0.7 s, so it is not a large loss for main-head darts.
- What else stops the remaining main-head hits: the 19 against 6 gap says the dash is often unavailable or another branch acts first. Dash availability looks like a better next question than a finer flight model.

### 155b checks

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2,225 passed, 23 skipped, after merging `origin/main` at d30b0c8 (152 and 156). Code and tests are identical to `origin/main`; this branch adds only this file.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent`: clean.
- With `dartmaker-proposal.patch` applied, only `tests/test_hydra.py` was run, before the merge: 26 passed. Both patches still apply after it.
- No game session was run.
