# 237: the fights in the Temple of Styx, and Hades
Status: DONE (offline; for review)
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
| Hades, spin | `HadesSpinPreview` 0.6, turns with the hero | lunge, then an ellipse 660 by 420 round him, 0.14 to 0.32 after the launch | 40 | WD:12134, EP:10767 | new: walk out if there is time, else fight on and dash at the blow |
| Hades, thrust | `HadesBattleBidentFlurry_Start` 0.35, does not turn | lane, about 100 each side, 700 and his lunge | 30 | WD:11840, EP:10140 | new: step off the line, dash if late |
| Hades, skull | `HadesBattleAttackRange_StartHold` 0.5, turns | follows at 70 degrees/s, 1250 fast, 2000 far | 25, and he takes double while it sticks | WD:12682, EP:10242 | new: dash across as it arrives |
| Hades, two skulls to the sides, then a thrust | same pose but turned away, then `HadesBattleAttackRange_Start`, then the thrust's pose for 0.1 | as the thrust | 30 | WD:11969 to 12073 | new: no dash for the skulls, one for the thrust |
| Hades, stone he leaves | a unit with a health bar, 5 s | ring, 875/s, to 1600, half as far up and down | 20 | ED:17585, EP:10358 | new: dash through the ring if the stone was left alone |
| Hades, going unseen | `HadesBattleInvisibility` 0.4, fades in 1 s, gone 1 to 2 s | back at most 0.5 s before his next blow | that blow | WD:11459, `EnemyAI.lua`:3735 | new: keep moving; dodge out of hiding. **Pose was not exported** |
| Hades, calling shades | `HadesBattleSpawn_Start` 0.65, then 2.5 | - | theirs | WD:12969, `EnemyAI.lua`:3425 | general rules |
| Second bar: clearing ring | `HadesBattleAttackArcTwo_Start` 1.0 | ring through the room, breaks the pillars | 35 | WD:12550, EP:10713 | new: dash through it |
| Second bar: three beams | `HadesBattleCastBeam_Start` 2.0, turns with the hero | 2200, 30 degrees apart, 3 s, then turns 30 degrees/s | 20 each 0.1 s | WD:12744, EW:5331, EP:10549 | new: dash out to the side at the launch, walk on round to his back, hit him |
| Second half of it: 18 beams | same pose, 1.5 | 20 degrees apart, turns 22.5 degrees/s | 20 each 0.1 s | WD:12823, EW:5365 | new: go out to 520, then walk in a gap |
| Second bar: two swings and a spin | `HadesBattleAttackArcOne_Start` 0.65, the spin 0.35 | 400 and a lunge, 250 degrees each, 0.35 apart | 30, 30, 40 | WD:12379 to 12463, EP:10936 | new: leave at once, dash at the first blow |
| Second bar: urns | `HadesBattleWrathTwo_Start` 0.6, then nine urns | a broken urn: 380, about half up and down, after 0.3 | 30 and 1 s held | WD:13151, EP:10608 | **none, open** |
| RatThug, bite | `EnemyRatThugAttackBite_Start` 0.5, does not turn | 210 round a point 120 ahead, about half up and down | 25 | WD:4385, EP:9681 | new: walk out, dash if late |
| RatThug, poison | `EnemyRatThugShake_Start` 0.4 | 4 to 6 puddles of 75 | poison | WD:15298 | general rules |
| Satyr, dart | `SatyrRangedAttack_Start` 0.8 (elite 0.6, three darts) | 1000, 2000 fast | 1 and poison | WD:4333, EP:9884 | new: dash as it arrives |
| Satyr mini-boss | `SatyrMinibossRangedAttack_Start` 0.35 | 5 to 7 darts, 2000 | 1 and poison each | WD:4251 | new: the same, once |
| Small rats | none (their pose is their idle one) | touch | 3 | ED:7147 | general rules |
| Rat mini-boss, rush | `CastDustBullRushLeft` 1.5 | straight, 3000 fast | 22 | WD:13230, EP:890 | general rules: the bull rush's sidestep already knows this cue |
| Snakestones | the crystal itself | 3, 5 or 12 beams, 1300 to 1800 | 2 each 0.1 s | WD:14685, EW:3138, EP:6262 | general rules; **their forked beams are not followed** |
| Bother (mine layer) | none I found | thrown bomb, about 410 | 25 | ED:1353 | general rules |
| Gas trap | `GasTrapPoisonActivated` 1.5, not exported for this trap | 425, about half up and down | poison | ED:26403 | general rules |

**Poison** (`StyxPoison`, EP:8237, 9813, 9938): 1 damage each 0.13 s for 8 s, about 60 from one dart if left alone. It shows as the green edge of the picture, `hero.poisoned`. A pool clears it and keeps it off for 0.75 s (`Interactables.lua`:912). The end of the fight clears it too.

### 2. What changed
- `agent/policy/styx.py` (new): turns drawn wind-ups into zones and says when only a dash helps. The policy's ordinary dodging does the rest.
- `agent/policy/heuristic.py`: asks it in rooms `D_` only; walks to a ready pool within 900 while poisoned (dodges come first; the runner already presses use at its prompt, and already goes to one after the fight); walks round to Hades' back beside the three beams; keeps walking while he is unseen.
- `mod/AgentBridge.lua`: Hades starts the wind-up of a strike out of hiding while invisible, so its pose was dropped. It is now read from the picture he is drawn in, just after he appears, aged from then. One function, one line where units are written, two for its table inside `AgentBridge` (so no new global). It only reads.
- `tests/offline_hades_fight.py`, `tests/offline_styx_compare.py`, `tests/test_styx_fights.py`, two tests in `tests/test_bridge_mod.py`.

### 3. The made-up fight against Hades
`python tests/offline_hades_fight.py OLD --geometry DIR --fights 20`, OLD being the policy at 13bac251. 20 fights each, seeds 0 to 19, both bars, no end when the hero would die.

| Decision each | Policy | Damage a minute | Swings landed a minute | Damage for each swing landed |
|---|---|---|---|---|
| 0.10 s | old | 2224 | 98.2 | 22.6 |
| 0.10 s | new | 409 | 52.5 | 7.8 |
| 0.15 s | old | 2295 | 67.0 | 34.2 |
| 0.15 s | new | 621 | 39.2 | 15.9 |

By attack, a minute, at 0.10 s, old to new: beams 1270 to 217, spin 445 to 107, thrust 233 to 20, swings 101 to 45, skull 89 to 7, stone's ring 61 to 3, clearing ring 25 to 10.

The price: he lands about half as many swings a minute, so the fight lasts almost twice as long (212 s against 114 s). One modelled fight still costs about 1440 damage (4230 before), **several lives' worth without boons or healing: this is no claim that he beats Hades.** With slower decisions the spin and the beams cost more again.

**It compares policies and forecasts nothing.** The dodges and the model come from the same numbers, so a wrong number is wrong in both. I also chose some settings while looking at it. Assumed: how far his lunges carry, that a blow hits at any moment of its blast, his order of attacks, that a swing holds the hero 0.2 s, 90 swings to a bar, where he faces in the two-skull combo. Left out: urns, shades, boons, casts, Calls, being thrown back or held, and pillars.

### 4. Points for the lead
- **The beam's cover is not used.** The room map has the pillars, but his clearing ring breaks them before the first beam, and the map cannot tell. A live look must show whether anything stands in the second bar.
- **Hard rule 5, please confirm:** (a) the skull's and dart's arrival is worked out from a launch he saw, the distance and the shot's speed, only for a source in view. I read the ruling of 2026-12-22 as allowing it. No shot row is made and `shot_view.py` is unchanged. (b) When Hades reappears and no pose is known, he is treated as about to spin within 0.5 s.
- **Not done, worth a brief:** Hades calls up Elysium's shades and others (`EnemySets.lua`:465, `SuperElite` kinds), but several of our rules against bows and spears apply only in rooms `C_`. In his room those shades meet the general rules. I left it, because those rules rest on their own live measurements.
- 236 edits the mod too: my part is `AB.UncoveredWindup` and `AB.UncoveredPoses`.

### 5. Checks
- `python -m pytest -q tests`, two parts at once: 2423 passed, 121 skipped; 1629 passed, 89 skipped.
- `python -m pyflakes scripts agent` and the three new test files: clean.
- `tests/test_styx_fights.py`: 25 passed. With one rule switched off at a time tests fail: zones 13, pool 2, the walk while he is unseen 1, the walk round the beams 1.
- `tests/offline_styx_compare.py`, 800 made-up fights in rooms A_, B_ and C_, some with the Styx's own units: 64,000 decisions, none different.
- Time of a decision in the made-up fight: median 0.1 ms, one in a thousand over 1.8 ms, slowest 5 ms. Earlier versions, run at the lowest priority, showed single ones of 54 and 92 ms; the old policy had none over 10. I did not find a cause, and the last runs do not repeat it.
- The walk to a pool, on the real maps of the Styx with made-up pools within 850: arrived in 112 of 112, slowest decision 22.5 ms.

### 6. Only a live run can show
- Whether the bridge names these poses as expected and Hades' pose out of hiding is read.
- The real times and reaches, first of all the spin's blow and how far his lunges carry.
- Whether a dash carries through the rings and beams, and whether the beams start at his body.
- The fights with several enemies: many wind-ups at once, one dash.
- Whether the walk to a pool in a fight saves more than it costs, and the urns.
