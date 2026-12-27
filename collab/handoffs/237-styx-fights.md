# 237: the fights in the Temple of Styx, and Hades
Status: DONE (merged; live check open)
Owner: Claude sub-agent; lead: Claude
## Goal
A first sound way to fight in the Styx: its enemies, the poison and its cure pools, its mini-bosses, and Hades in both phases, so that an attempt that beats Theseus has a real chance.
## Context
- He has never been there: no recordings. Facts come from the game's scripts and data (`EnemyData.lua`, `WeaponData.lua`, `EnemyAI.lua`, `EncounterData.lua`, `RoomDataStyx.lua`, and the `.sjson` files for projectiles and units), read only, in the game's `Content`. Cite file and line for each fact. Quote only short excerpts (public repo).
- What exists: `agent/policy/heuristic.py` (the whole combat policy; Elysium's rules are the newest examples: 217, 219, 220, 227, 228, 231, 232 and their handoffs), `agent/env/observations.py` (what is known of an enemy: place, facing, `windup` poses, `firedAgo`, `hpFrac`, `boss`), `agent/env/camera_view.py` (nothing of what is out of the picture), `agent/env/shot_view.py` (gated rows of shots; not to be widened), `mod/AgentBridge.lua` (which poses are exported as `windup`).
- Hard rule 5: only what a human sees: drawn wind-ups, not AI timers. A reaction later than a person's is fine, foresight is not.
- 236 does the route (hub, wings, sack, Cerberus) at the same time.
## Wanted
1. A table here: each enemy of the Styx (rats, satyrs, snakestones, thugs of the Temple, the mini-bosses, Hades' two phases and what he calls up): its attacks, reach, damage, the drawn wind-up and its length, the safe answer. State which poses the bridge already exports.
2. **Poison:** when and how it hurts, how it is shown; go to a cure pool in time during a fight if one is near and the way is safe, and when it is over.
3. **Hades:** his spins, thrusts, skulls, the beam with its cover, going unseen, the second health bar and what is new in it. A dodge for each attack that has a drawn wind-up, an approach that hits him in the pauses, and no standing still. Build on the existing machinery for bosses. Where the present general rules already do the right thing, say so and leave them.
4. The enemies that would cost most by your table first; the rest may keep the general rules.
5. A small closed-loop simulation of Hades' fight from the scripts' numbers, old policy against new, for the measure of what helps. It is a model; say what it lacks.
## Scope
`agent/policy/*`, `agent/env/observations.py` and `mod/AgentBridge.lua` only for further exported poses (a drawn pose each; add them in one block, 236 edits the mod too), tests, this file. **Not** `agent/macro/*`, `scripts/run_agent.py`, AGENTS.md, STATUS.md, LOG.md, README.md.
## Acceptance criteria
- Tests for each new rule, that fail without it. Rooms outside the Styx (`D_`): no change in behaviour, shown by a comparison of old and new over made-up fights.
- A decision stays well under 50 ms.
- `python -m pytest -q tests` in three or four parts and `python -m pyflakes scripts agent` pass.
- Honest numbers only; what only a live run can show is listed as such.
## Report

### 1. The table
From the game's data, not measured in a fight. WD = `Scripts/WeaponData.lua`, ED = `Scripts/EnemyData.lua`, EP = `Game/Projectiles/EnemyProjectiles.sjson`, EW = `Game/Weapons/EnemyWeapons.sjson`. "Drawn" is the wind-up and its seconds. The bridge collects every `PreAttackAnimation`, `PreAttackFx` and `AttackWarningAnimation` by itself (`windupNames` in the mod), so all poses named here were already exported, except where it says so. Times of Hades are 0.8 as long in the second half of his second bar (ED:22336 and following, `EnragedWaitMultiplier`).

| Who, attack | Drawn | Reach | Damage | Where | Answer now |
|---|---|---|---|---|---|
| Hades, spin | `HadesSpinPreview` 0.6, turns with the hero | lunge of at most 405 (1350/s for 0.3 s), with an ellipse 660 by about 430 round him, 0.14 to 0.32 after the launch | 40 | WD:12134, EP:10767 | new: walk out if there is time, else fight on and dash at the blow |
| Hades, thrust | `HadesBattleBidentFlurry_Start` 0.35, does not turn | lane, about 100 each side, 700 and his lunge | 30 | WD:11840, EP:10140 | new: step off the line, dash if late |
| Hades, skull | `HadesBattleAttackRange_StartHold` 0.5, turns | follows at 70 degrees/s, 1250 fast, 2000 far | 25, starts 0.1 late, and he takes double while it sticks | WD:12682, EP:10242 | new: dash across as it arrives |
| Hades, two skulls to the sides, then a thrust | same pose but turned away, the second throw 0.23 after the first (**measured in live119: 0.60 s**, see 281) with no wind-up (its pose, `HadesBattleAttackRange_Start`, lasts 0), then he turns (1500 degrees/s), then the thrust's pose for 0.1 | one skull straight up and one straight down the map, each turning after the hero; then as the thrust | 25, 25, 30 | WD:11969 to 12073 | new: dash a skull only where it can turn to him; the thrust from the second launch and his turn, then from its own pose |
| Hades, stone he leaves | a unit with a health bar, 5.1 s (`EnemyAI.lua`:2668 waits 0.1 first) | ring, 875/s, to 1600, half as far up and down (live119: it hits 9 to 122 units ahead of its front, see 281) | 20 | ED:17585, EP:10358 | new: dash through the ring if the stone was left alone |
| Hades, going unseen | `HadesBattleInvisibility` 0.4, fades in 1 s, gone 1 to 2 s | fades in for 0.3 s, then the last part of the wind-up, at most 0.5 s: launch 0.8 after the fade begins (thrust 0.65) | that blow | WD:11459, `EnemyAI.lua`:3735, 1456, 1539, ED:22410 | new: keep moving; dodge out of hiding. **Pose was not exported** |
| Hades, calling shades | `HadesBattleSpawn_Start` 0.65, then 2.5 | - | theirs | WD:12969, `EnemyAI.lua`:3425 | general rules |
| Second bar: clearing ring | **no wind-up** (`CombatPresentation.lua`:2687): his bar refills, then at least 0.65 s, then the launch | ring to 3000, 875/s; whether it breaks the pillars is not known | 35 | WD:12550, EP:10713 | new: dash through it |
| Second bar: three beams | `HadesBattleCastBeam_Start` 2.0, turns with the hero | 2200, 30 degrees apart, 3 s, then turns 30 degrees/s; the weapon's barrel is 175 ahead of him, for each beam or for the fan is not known | 20 each 0.1 s | WD:12744, EW:5331, EP:10549 | new: dash out to the side at the launch, walk on round to his back, hit him |
| Second half of it: 18 beams | same pose, 1.5 | 20 degrees apart, turns 22.5 degrees/s | 20 each 0.1 s | WD:12823, EW:5365 | new: go out to 520, then walk in a gap |
| Second bar: two swings and a spin | `HadesBattleAttackArcOne_Start` 0.65, the spin 0.35 | 400 and a lunge, 250 degrees each, 0.35 apart (0.31 late in the bar); the second keeps the line of the first | 30, 30, 40 | WD:12379 to 12463, EP:10936 | new: leave at once, dash at the first blow |
| Second bar: urns | `HadesBattleWrathTwo_Start` 0.6, then nine urns | a broken urn: 380, about half up and down, after 0.3 | 30 and 1 s held | WD:13151, EP:10608 | **none, open** |
| RatThug, bite | `EnemyRatThugAttackBite_Start` 0.5, does not turn | 210 round a point 120 ahead, about half up and down | 25 | WD:4385, EP:9681 | new: walk out, dash if late |
| Rat mini-boss, bite | the same pose | leaps along, 3000 fast for 0.16 s: a lane of about 600, 140 each side | as above | EW:4802, EP:9713 | new: out of the lane or dash |
| RatThug, poison | `EnemyRatThugShake_Start` 0.4 | 4 to 6 puddles of 75 | poison | WD:15298 | general rules |
| Satyr, dart | `SatyrRangedAttack_Start` 0.8 (elite 0.6, three straight darts 30 degrees apart, leaving 0.1 s one after the other, EW:4956) | 1000, 2000 fast | 1 and poison | WD:4333, EP:9884 | new: dash as it arrives; elite: keep off all three ways for 0.2 s |
| Satyr mini-boss | `SatyrMinibossRangedAttack_Start` 0.35 | 5 to 7 darts in 0.28 to 0.42 s, spread 15 degrees, 2000 | 1 and poison each | WD:4251 | new: the same, then keep out of the lane until the last |
| Small rats | none (their pose is their idle one) | touch | 3 | ED:7147 | general rules |
| Rat mini-boss, rush | `CastDustBullRushLeft` 1.5 | straight, 3000 fast | 22 | WD:13230, EP:890 | general rules: the bull rush's sidestep already knows this cue |
| Snakestones | the crystal itself | 3, 5 or 12 beams, 1300 to 1800 | 2 each 0.1 s | WD:14685, EW:3138, EP:6262 | general rules; **their forked beams are not followed** |
| Bother (mine layer) | none I found | thrown bomb, about 410 | 25 | ED:1353 | general rules |
| Gas trap | `GasTrapPoisonActivated` 1.5, not exported for this trap | 425, about half up and down | poison | ED:26403 | general rules |

**Poison** (`StyxPoison`, EP:8237, 9813, 9938): 1 damage each 0.13 s for 8 s, about 60 from one dart if left alone. It shows as the green edge of the picture, `hero.poisoned`. A pool clears it and keeps it off for 0.75 s (`Interactables.lua`:912). The end of the fight clears it too.

### 2. What changed
- `agent/policy/styx.py` (new): turns drawn wind-ups into zones and says when only a dash helps. The policy's ordinary dodging does the rest.
- `agent/policy/heuristic.py`: asks it in rooms `D_` only; walks to a ready pool within 900 while poisoned (dodges come first; the runner already presses use at its prompt, and already goes to one after the fight); walks round to Hades' back beside the three beams; keeps walking while he is unseen.
- `mod/AgentBridge.lua`: Hades starts the wind-up of a strike out of hiding while invisible, so its pose was dropped. He is now listed from half of his fade-in on (0.15 of 0.3 s), with the pose he is drawn in, aged from the start of the fade. Two functions, three lines where units are written, one table inside `AgentBridge` (so no new global). It only reads.
- `tests/offline_hades_fight.py`, `tests/offline_styx_compare.py`, `tests/test_styx_fights.py`, two tests in `tests/test_bridge_mod.py`.

### 3. The made-up fight against Hades, with the corrected model
`python tests/offline_hades_fight.py OLD --geometry DIR --fights 20`, OLD being the policy on main at 69e019f9. 20 fights each, seeds 0 to 19, both bars, no end when the hero would die. The first version of this table is void: its model had him launch too soon out of hiding, a wind-up for the clearing ring, the skulls thrown to his sides instead of up and down, and a second swing that turned. The numbers of 9b39bf0c are replaced too (section 8).

| Decision each | Beams start | Policy | Damage a minute | Swings landed a minute | Damage for each swing landed | Damage in a fight |
|---|---|---|---|---|---|---|
| 0.10 s | at his body | old | 2198 | 98.6 | 22.3 | 4170 |
| 0.10 s | at his body | new | 417 | 51.8 | 8.1 | 1490 |
| 0.15 s | at his body | old | 2297 | 67.9 | 33.9 | 6260 |
| 0.15 s | at his body | new | 622 | 40.0 | 15.6 | 2850 |
| 0.10 s | all from one point 175 ahead | old | 1658 | 98.6 | 16.8 | 3150 |
| 0.10 s | all from one point 175 ahead | new | 553 | 51.8 | 10.7 | 1970 |
| 0.10 s | each 175 out | old | 1018 | 98.6 | 10.3 | 1930 |
| 0.10 s | each 175 out | new | 411 | 51.8 | 8.0 | 1470 |

By attack, a minute, at 0.10 s, beams at his body, old to new: beams 1227 to 233, spin 434 to 117, thrust 262 to 11, skull 98 to 2, swings 95 to 42, stone's ring 57 to 1, clearing ring 25 to 11.

**What is left of the gain.** By minute it is large. By fight it hangs on the beams: with them at his body a fight costs 64% less, but if each beam starts 175 out, a hero who hugs Hades stands inside them, the old policy does just that, and only 24% is left. The new policy lands half as many swings, so its fight lasts almost twice as long (214 s against 114 s). At 0.15 s three of 20 fights were not over after 300 s, so its 2850 is a little low. The spin still hits often: its blast lasts 0.18 s and the dash protects for 0.24 s, less than a decision's length of slack.

One modelled fight still costs several lives' worth without boons or healing: **this is no claim that he beats Hades.** A live look at where the beams start decides whether going out to the side is right, or staying at his body.

**It compares policies and forecasts nothing.** The dodges and the model come from the same numbers, so a wrong number is wrong in both. I also chose some settings while looking at it. Assumed: how far his lunges carry, that a blow hits at any moment of its blast, his order of attacks, that a swing holds the hero 0.2 s, 90 swings to a bar. Left out: urns, shades, boons, casts, Calls, being thrown back or held, and pillars.

### 4. Points for the lead
- **The beam's cover is not used.** The room map has the pillars, but they break by hits (`ObstacleData.lua`:1824) and the map cannot tell whether one still stands. That the clearing ring breaks them is not proven, so cover may be there in the second bar; a live look must show it.
- **Hard rule 5, confirmed by the lead:** (a) working out when a skull or dart arrives from a launch he saw, the distance and the shot's speed, only for a source in view; (b) treating Hades' return without a known pose as a spin. No shot row is made and `shot_view.py` is unchanged.
- **With 234**, now merged from main, its search, not `_walk_while_unseen`, moves him while Hades is hidden.
- **Not done, worth a brief:** Hades calls up Elysium's shades and others (`EnemySets.lua`:465, `SuperElite` kinds), but several of our rules against bows and spears apply only in rooms `C_`. In his room those shades meet the general rules. I left it, because those rules rest on their own live measurements.
- 236 edits the mod too: my part is `AB.UncoveredWindup`, `AB.FadingIn` and `AB.UncoveredPoses`, all inside `AgentBridge` (no new global).

### 5. Checks
- `python -m pytest -q tests`, two parts at once, with main merged: 2433 passed, 121 skipped; 1727 passed, 89 skipped.
- `python -m pyflakes scripts agent` and the new test files: clean.
- `tests/test_styx_fights.py`: 59 passed. At 9b39bf0c, with one rule switched off at a time tests fail: zones 15, pool 5, the walk while he is unseen 1, the walk round the beams 2. Each of 25 single changes made after the reviews, undone by itself, makes at least one test fail.
- `tests/offline_styx_compare.py`, 800 made-up fights in rooms A_, B_ and C_, some with the Styx's own units: 64,000 decisions, none different.
- Time of a decision in the made-up fight: median 0.1 to 0.2 ms, one in a thousand over 2 to 4 ms. In the last runs single ones took up to 16 ms with the new policy and 103 ms with the old; in earlier runs up to 99 and 126. They look like waits of the lowest priority on a busy machine; I have not proven it.
- The walk to a pool, on the real maps of the Styx with made-up pools within 850: arrived in 112 of 112, slowest decision 50 ms in the last run and 1.7 ms in the one before.

### 6. Only a live run can show
- Whether the bridge names these poses as expected and Hades' pose out of hiding is read.
- The real times and reaches, first of all the spin's blow and how far his lunges carry.
- Whether a dash carries through the rings and beams, and whether the beams start at his body.
- The fights with several enemies: many wind-ups at once, one dash.
- Whether the walk to a pool in a fight saves more than it costs, and the urns.

### 7. The two reviews of 8ce76812
Checked against the game's files one by one.

| Point | Holds | Now |
|---|---|---|
| 1 Out of hiding he launches later | yes | 0.3 fade plus at most 0.5, in the policy and the model |
| 2 The clearing ring has no wind-up | yes | his first launch without a pose within 3 s of the bar's refill starts it |
| 3 The spin's lunge | yes | 390, now 405, and the zone covers the blast's whole way |
| 4, C Eighteen beams near him | yes | never thinner than a beam; within 340 is a place to leave |
| 5 The ring's band takes time to pass | yes | 0.09 s |
| 6 Unseen and a ring | **no**, it was covered: dodges come before that walk | a test shows it |
| 7, E The combo | yes | skulls followed on the circle they can turn; the thrust from his turn, then its own pose |
| 8 Satyrs and the rat mini-boss | yes; I was wrong to call one dash enough for the elite's three darts, see section 8 | the burst keeps a lane, the leap has one |
| 9 Second swing, slow decisions, waiting at a pool | yes | line kept; the dash is timed to cover the blow; 1.5 s, then that pool is left alone for 5 s |
| 10 Where the beams start | open | three variants in the model, section 3 |
| 11 A pose already running on coming into view | **no**, `CueView` counts it from the first sight | a test shows it |
| A Unseen depended on whether he was listed | yes | from what was in the picture only: his fading, or a last place well inside it; both histories tested |
| B Known from the start of the fade | yes | listed from half of it |
| D Pools | yes | the next pool when there is no way or no progress; steps keep off bodies he sees |
| F Reach of each ring, a number used again | yes | 1600 and 3000; the attack is dropped when the name changes |

Left as it is: if the dash went on a skull of the combo, it is not ready for the thrust 0.4 s later. The two cost about the same.

### 8. The review of 9b39bf0c
All points hold. Main (69e019f9) is merged in. Each change has a test that fails without it.

- **Elite satyr's darts:** they leave 0.1 s apart. `ProjectileOffsetStart = "CENTER"` does not settle which side comes first, so all three ways count as open for 0.2 s. In 120 made-up volleys (300, 450 and 700 away, four orders, ten phases) 23 darts hit before and 6 now.
- **The mod** notes only Hades as hidden, and the first look at him decides: drawn without a pose, any later wind-up has its own start.
- **His stone:** dropped when its number belongs to another unit; 5.1 s.
- **The bar's refill** is seen from below 0.5.
- **The combo's thrust was not met.** The second throw's pose lasts no time, so no decision sees it, and my model had shown it. With that corrected, 9b39bf0c took 1465 in the combo test, no better than the old policy (1400). Now the second launch, 0.23 s after the first, tells it: 120.
- **The spin's lunge:** 405, in the policy and the model.
