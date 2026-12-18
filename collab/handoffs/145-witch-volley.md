# 145: stay across the elite Witch volley until its last bolt has passed
Status: DONE round 4 (offline; live check and clip check pending)
Owner: Claude subagent (Opus 5.5)
## Goal
Elite Witch bolts (`LightRangedElite` / `LightRangedWeaponElite`) stop draining Tartarus runs. The hero answers the drawn charge for the whole three-bolt volley, does not walk the line in towards a charging elite Witch, and keeps swinging.
## Context
Task 144 (`runtime/analysis/144/report.md`): 448 HP over live084-088, 407 of it in live087 and live088, and the live088 death (`A_Combat13`, 162 of the 215 HP taken there were elite Witch bolts). 76 of 97 hits came within 1.5 s of `EnemyWretchCasterAttackCharge`, and on 48 of them the hero was holding still during the 1.5 s Witch press from 124.
## Scope
`agent/policy/heuristic.py`, `tests/test_witch_volley.py`, `tests/offline_witch_volley_replay.py`, this file. The game was not touched.
## Acceptance criteria
Open-loop replay on live084-088: 0 changed decisions outside rooms with Wretch casters, counts inside them, swings old vs new, longest no-swing stretch. Tests for the new behaviour. Full suite and pyflakes clean.
## Report

### Game data (Steam Content folder, read only)
- `Scripts/EnemyData.lua` `LightRangedElite`: `PreAttackDuration = 0.25`, `AIFireTicksMin/Max = 3`, `AIFireTicksCooldown = 0.15`, `PostAttackDuration = 0.50`. The pose is `EnemyWretchCasterAttackCharge` (from `LightRanged`/`BaseCaster`), `AITrackTargetDuringCharge = false`.
- `Game/Weapons/EnemyWeapons.sjson` `LightRangedWeaponElite`: inherits `LightRangedWeapon` (`AutoLock = true`, `BarrelLength = 55`, one projectile) and adds `Spread = 20`.
- `Game/Projectiles/EnemyProjectiles.sjson` `LightRangedWeapon`: `Speed = 570`, `Range = 1200`, 5 damage, vertices at ±24 sideways.
- `Scripts/EnemyAI.lua` (fire loop near line 2397): each tick calls `FireWeaponFromUnit` with the target as `DestinationId`, then waits the cooldown. So every bolt is aimed at where the hero is when it is fired. A hero who stands still or walks along the line is hit by the later bolts even after stepping out of the first bolt's line.

Volley: the charge is drawn at t = 0, the bolts leave at 0.25, 0.40 and 0.55 s, and each reaches the hero (distance - 55) / 570 s later.

### Change
`_note_witch_volley` (called from `_ranged_threats` for each elite Witch) starts a volley when the charge pose is drawn and records any release (`firedAgo` reset) seen during it. `_volley_lines` keeps a Witch active until max(charge + 0.55, last release) + flight + 0.1 s. `_witch_volley_step` post-processes the final combat action (after the Alecto saw walk):

- Swings, specials, casts and dashes are not touched.
- A walk that already crosses every active line by enough is not touched.
- A hold becomes a step across the lines. A walk along a line turns to the nearest heading that crosses all of them and is never turned backwards.
- "Enough" is computed from the speeds. A bolt aimed at where the hero stood misses once the hero has moved 47.5 units sideways (bolt half-width 27.5 plus hero radius 20). Even walking straight in at 540 units per second, a bolt takes (d - 55) / (570 + 540) s to arrive. So the sideways share of the step must be at least 47.5 × 1110 / (540 × (d - 55)): 0.5 at 300 units, 0.19 at 700 units, capped at 0.89 (a diagonal against a vertical line) closer than about 190 units. A distant Witch still allows a diagonal approach.
- Candidate headings pass the same wall, pit, trap, beam-fuse, lava, stall and ranged-guard checks as the Alecto saw walk. The step keeps one side of the line for the rest of the volley. If no heading is clear, the action is kept.
- Only a drawn charge starts a volley. A release with no charge seen is left to the existing bolt-lane guard, which three existing tests rely on.
- `witch_volley_steps` (default on) exists only so the replay can build its baseline. The regular Witch (`LightRanged`) is not affected. Its one bolt follows a 0.5 s charge that the existing line dodge already covers, and 144's regular-Witch numbers (160 HP over 5 runs, none in the deaths) do not show the multi-bolt pattern.

### Open-loop replay
`tests/offline_witch_volley_replay.py`, outputs in `runtime/analysis/145/liveNNN.{out,json}`. At each logged action frame, the bridge observation of that frame (the policy view: obs plus drawn lightning) goes to two policies that are reset on every room visit, with stall inference off: baseline (`witch_volley_steps = False`) and new. Both are given the recorded action. `info.heroDamage` is used only as a label, to count how many elite Witch hits had a changed decision in the 1.2 s before them.

| Run | Rooms | Decisions | Changed | Swings old / new | Elite Witch hits | Hits with a change in the 1.2 s before |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| live084 | no casters | 18,785 | 0 | 1,507 / 1,507 | 0 | 0 |
| live084 | regular Witch | 2,387 | 0 | 225 / 225 | 0 | 0 |
| live084 | elite Witch | 312 | 26 | 31 / 31 | 8 | 4 |
| live085b | no casters | 9,510 | 0 | 700 / 700 | 0 | 0 |
| live085b | regular Witch | 3,470 | 0 | 322 / 322 | 0 | 0 |
| live085b | elite Witch | 346 | 0 | 25 / 25 | 0 | 0 |
| live086 | no casters | 11,783 | 0 | 964 / 964 | 0 | 0 |
| live086 | regular Witch | 300 | 0 | 30 / 30 | 0 | 0 |
| live086 | elite Witch | 231 | 9 | 16 / 16 | 3 | 2 |
| live087 | no casters | 10,998 | 0 | 1,084 / 1,084 | 0 | 0 |
| live087 | regular Witch | 3,527 | 0 | 292 / 292 | 0 | 0 |
| live087 | elite Witch | 656 | 154 | 67 / 67 | 33 | 24 |
| live088 | no casters | 4,653 | 0 | 368 / 368 | 0 | 0 |
| live088 | regular Witch | 914 | 0 | 86 / 86 | 0 | 0 |
| live088 | elite Witch | 2,055 | 311 | 158 / 158 | 53 | 36 |

In total, 0 of 66,327 decisions changed outside elite Witch rooms, and 500 of 3,600 changed inside them: 174 holds became steps and 326 walks were turned. 66 of the 97 elite Witch hits (the same 97 that 144 counted) had a changed decision in the 1.2 s before them. Swings and the longest no-swing stretch per room are identical, because no swing is ever replaced. Per room, from the `.out` files:

| Run | Room | Changed / decisions | Holds to steps | Turns | Longest no-swing (s), old = new |
| --- | --- | --- | ---: | ---: | ---: |
| live084 | A_Combat10 | 26 / 312 | 18 | 8 | 4.94 |
| live086 | A_Combat09 | 9 / 231 | 6 | 3 | 4.58 |
| live087 | A_Combat13 | 78 / 334 | 34 | 44 | 3.31 |
| live087 | A_Combat06 | 76 / 322 | 18 | 58 | 4.75 |
| live088 | A_Combat20 | 87 / 453 | 12 | 75 | 10.69 |
| live088 | A_Combat13 (death room) | 163 / 546 | 57 | 106 | 5.73 |
| live088 | A_Combat15 | 39 / 410 | 19 | 20 | 6.28 |
| live088 | A_Combat19 | 3 / 178 | 2 | 1 | 9.85 |
| live088 | A_Combat17 | 19 / 468 | 8 | 11 | 9.89 |
| live085b | A_Combat19 | 0 / 346 | 0 | 0 | 5.67 |

### Tests
`tests/test_witch_volley.py` (19 tests). They cover: hold to step, and turning a walk at or away from the Witch without ever turning backwards; a crossing walk is kept; swings, casts and dashes are kept; the window lasts past the pose until the last bolt has passed, and a late release extends it; a release with no charge seen is not a volley; the distance-scaled requirement; out of reach; the regular Witch is unaffected; the switch; the side is kept; a room change resets it; and a full `act()` press that walked the line in before the change (baseline asserted too) and now walks across it while still closing in by more than 150 units in 6 decisions.

Commands, all run:
- `/opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent tests/offline_witch_volley_replay.py tests/test_witch_volley.py`: clean.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2083 passed, 23 skipped.

### Open
- The replay is open loop: the recorded positions do not move. It shows where the policy now decides differently, not HP saved. Only a live run can show whether elite Witch HP per room falls (live087 and live088 are the comparison).
- A hold within attack range between swings (`attack_cooldown_steps = 5`) can now be a step across the line. At close range only a step straight across qualifies, which roughly keeps the distance, but the next swing may need a re-approach. Swings per room should be checked live against live087 and live088.
- 31 of the 97 hits had no changed decision before them. These are swings, dashes or dodges, or walks that already crossed by the computed share. The 20° random spread is not modelled.
- Bolts from a Witch that dies or leaves the target list mid-volley are not followed by this step. The existing lane guard still covers released bolts.

## Round 2 (reviews of d84fc0c: Grok request changes, fresh Claude approve)

### What Spread does: measured, and the model behind round 1 was wrong (corrected in round 3: this measures the Witch's facing, not the bolt's path)
`Spread` is read by the engine, not by the Lua scripts, so the game files alone cannot say what it means. I measured it from the logged shot angles instead (`runtime/analysis/145/spread2.py`, labels only). For live084-088 bolts fired at a hero over 400 units away, I compared each logged `info.shots` angle with the bearing from the caster to the hero's logged position some lag L before launch. The table gives the robust spread of the aim error (1.4826 × MAD, degrees) at each lag.

| Shots | n | L = 0 | 0.2 | 0.3 | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Elite, shot 1 | 136 | 4.8 | 1.8 | 0.5 | 0.6 | 0.9 | 1.8 | 2.4 | 3.6 |
| Elite, shot 2 | 110 | 8.4 | 4.9 | 3.3 | 0.9 | 0.5 | 0.8 | 1.0 | 3.8 |
| Elite, shot 3 | 90 | 10.6 | 7.9 | 5.8 | 4.4 | 1.8 | 0.6 | 0.7 | 1.1 |
| Regular (no Spread) | 185 | 10.4 | 7.1 | 5.2 | 2.6 | 1.0 | 0.7 | 1.2 | 2.2 |

The three shots fit best 0.15 s apart, at the same moment. So all three bolts of a volley fly along one fixed lane, from the Witch through where the hero stood about 0.33 s before the first shot, which is when the charge began. At the best lag the error is under 1°, the same as the regular Witch. `Spread = 20` therefore adds no scatter that can be seen, whether it is meant as a half-angle or a total. No bolt follows the hero. Round 1 assumed each bolt was re-aimed at the hero's position when it fired (from reading `FireWeaponFromUnit` in `EnemyAI.lua`), and the data contradict that.

### Change
The step now works on lanes, not on a constant sideways share:
- The lane runs from the Witch's position at the charge, through the hero's own recorded position at (pose start - 0.08 s). The 0.08 s is from the measurement.
- Half-width is 54 (bolt 24 + hero 20 + margin 10), plus 2° of aim error along the lane (twice the measured spread).
- It lasts until max(charge + 0.55 s, last release seen) plus the bolt's flight time.

During the volley, a hold or walk that keeps clear of every lane is kept. So once beside a lane, the hero can hold or walk straight at the Witch. Otherwise:
- The step leaves the lane it is in by at least 0.3 of the step, sideways, on the side the hero is already on. It crosses the centre only when every heading on that side is blocked (Claude's point 3).
- It never enters another lane, prefers a heading that is out of every lane in one step, then the heading closest to the plan.
- Swings, casts and dashes are kept.
- Lanes are kept from the stored charge, so a Witch who dies or leaves view mid-volley still leaves her lane guarded until its last bolt has passed (Grok's point 2).
- A release with no charge seen is still left to the existing bolt-lane guard. The regular Witch is unaffected.

### Clearance (Grok's table)
`runtime/analysis/145/clearance.py`, output in `clearance.txt`. The hero starts on the lane, reacts 0.1 s after the charge starts and walks at 540. The bolts follow the measured model, rotated by an aim error δ. The figure is the smallest bolt-to-hero distance minus 44, worst of either error side; negative means a hit. "Old" is d84fc0c's rule: a 2:1 diagonal towards her when the required share allowed it, else straight across, re-decided every 0.1 s. "New" goes straight across until outside the lane, then walks in parallel to it.

| d | δ = 0 old / new | 1° | 2° | 10° | 20° |
| ---: | --- | --- | --- | --- | --- |
| 250 | 139 / 64 | 136 / 61 | 133 / 58 | 108 / 34 | 76 / 4 |
| 400 | 88 / 64 | 86 / 60 | 84 / 55 | 56 / 21 | 18 / -23 |
| 550 | 86 / 64 | 81 / 58 | 77 / 53 | 40 / 7 | -7 / -38 |
| 700 | 120 / 64 | 114 / 57 | 108 / 50 | 60 / -6 | 0 / -40 |
| 850 | 153 / 64 | 146 / 56 | 139 / 47 | 81 / -20 | 7 / -14 |
| 1000 | 187 / 64 | 178 / 54 | 170 / 45 | 101 / -33 | 14 / 13 |

Within the measured error (up to 2°), both rules clear at every distance, the new one by at least 45. Old clears by more because it keeps walking sideways for the whole volley, which costs approach. New would fail at 10-20° of error, but the logs show no such error.

### Replay (same harness as round 1, plus lane metrics)
Outputs are in `runtime/analysis/145/liveNNN.{out,json}`. Rooms with no casters or only regular Witches: 0 of 66,327 decisions changed. Elite Witch rooms:

| Run | Decisions | Changed (holds to steps / turns) | Swings old = new | Elite hits | Hero in a predicted lane before the hit | Exposed steps old → new |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| live084 | 312 | 13 (9 / 4) | 31 | 8 | 4 | 18 → 7 |
| live085b | 346 | 0 | 25 | 0 | 0 | 1 → 1 |
| live086 | 231 | 15 (6 / 9) | 16 | 3 | 3 | 21 → 8 |
| live087 | 656 | 183 (48 / 135) | 67 | 33 | 32 | 270 → 118 |
| live088 | 2,055 | 296 (73 / 223) | 158 | 53 | 49 | 407 → 186 |
| Total | 3,600 | 507 (136 / 371) | 297 | 97 | 88 | 717 → 320 |

- On 88 of the 97 elite hits, the hero was inside a lane predicted from the visible charge on the decision before. This independently checks the lane model.
- An exposed step is a chosen step (54 units) that enters a lane, or stays in one without getting 16 units further out.
- Swings and the longest no-swing stretch per room are unchanged (open loop, and no swing is replaced). Per-room rows are in the `.out` files. The live088 death room `A_Combat13`: 144 of 546 changed, exposed steps 245 → 127, 31 of 33 hits in a lane.

### Tests
`tests/test_witch_volley.py`, rewritten for lanes (23 tests):
- a hold in the lane steps out;
- a walk down the lane first steps straight across;
- once beside the lane, a walk straight in and a hold are kept;
- a walk into the lane is turned away;
- the step keeps the hero's side, and a blocked side crosses to the other;
- every exit blocked keeps the action;
- swings, casts and dashes are kept;
- the lane lasts past the pose, and survives the Witch leaving view;
- a release with no charge is ignored, and a late release extends the volley;
- out of reach, regular Witch, switch off and room reset;
- an earlier `_evade_ranged` dodge in the same decision wins;
- a bolt-intersection test: three bolts flown down the lane at 570 hit a hold and a walk down the lane with the step off, and miss both with it on;
- an `act()` press, which before the change stayed in the lane on all 8 decisions, now leaves it on the first and still reaches swing range.

`tests/test_witch_press.py::test_the_hero_closes_in_after_a_quiet_spell` was relaxed from x > 350 to x > 250. Its four Witches charge every 0.5 s without end, so every spot the hero stood becomes a lane; the real elite cadence is at most one volley per Witch every 1.05 s or so.

Commands: pyflakes on `scripts`, `agent` and the two new test files is clean. `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` gave 2086 passed, 23 skipped.

### Open
- The replay is still open loop. HP saved and swings per room need a live run against live087 and live088.
- 320 exposed steps remain. They are not broken down yet; they are presumably swings, dashes and earlier reflexes, which the step leaves alone by design.
- 9 of the 97 hits were outside any predicted lane: a charge not seen, close-range geometry, or the aim lead.
- The aim lead (0.08 s) and the 2° allowance come from logs at speed 1.0, measured on wall-clock time.

## Round 3 (Codex review of 4620596: request changes)

### Correction to round 2
`info.shots[].angle` is `angle(owner.ObjectId)` (mod/AgentBridge.lua, the shot hook). That is the Witch's facing at launch, not the bolt's direction. Round 2 established that the **facing** stays where the hero stood about 0.33 s before the first shot. It did not establish the bolt's path. The Lua fire loop passes the hero as `DestinationId` to each shot of an `AutoLock` weapon with `Spread = 20`, so tracking, with an unknown spread, is still possible.

### Facing lane against tracking, on every logged bolt
`runtime/analysis/145/models.py` (labels only), output in `models.txt`. There are 1,390 elite Witch bolts in live084-088. Each bolt is flown at 570 from a 55 barrel against the hero's logged path, and a contact within 44 units counts as a predicted hit. Bolts stop at their first contact. Walls, dash invulnerability and other units are not modelled, so every model over-predicts. An observed hit (97 in all) is explained when a predicted contact falls 0.05 s before to 0.15 s after it. The three models are: the logged facing; the lane from the Witch through the hero 0.33 s before the first shot ("aim", the policy's lane); and tracking, aimed at the hero when that bolt is released.

| | facing | aim lane | tracking |
| --- | ---: | ---: | ---: |
| Predicted hits | 513 | 489 | 716 |
| Confirmed by an observed hit | 174 | 170 | 239 |
| Observed hits explained (of 97) | 70 | 69 | 76 |

Where the two disagree about the same bolt: aim-lane-only predictions 70 (14 confirmed), tracking-only predictions 297 (82 confirmed). Observed hits explained by both 63, tracking only 13, aim lane only 6, neither 15.

So the logs cannot separate the two. Both predict most hits, tracking explains a little more, and confirmations are loose: one observed hit can confirm several bolts' predictions, because the bolts are 0.15 s apart and the window is 0.2 s wide. The bolt path stays unresolved until the live clip check. Round 2's claims "no bolt follows the hero" and "Spread adds no scatter" are withdrawn. All that was measured is that the facing stays fixed.

### Change: guard both
- **Lane:** as in round 2.
- **Tracking:** while a volley can still reach the hero, the step must also go across every volleying Witch's line. Out of swing range (nearest target beyond `attack_range` 240) a sideways share of at least 0.4 is enough, which every diagonal meets, so the hero still closes in. Within swing range it must be at least 0.85 (straight across). A hold becomes such a step. Swings, casts and dashes are still never changed. The line is kept from the stored Witch position after she leaves view, and dropped beyond bolt reach (55 + 1200 + 54).
- **Order of preference:** a heading that satisfies the lane on the hero's own side and the tracking rule; then the lane on either side with tracking; then the lane alone (own side, then either). With nothing clear, the action is kept.
- **Point 2:** progress out of a lane (at least 0.3 of the step) and the ranking now use the step actually walked (`stride`, 54 at 0.1 s). The 105-unit guard is kept only for path safety: walls, pits, traps, lava and entering a lane. So from 30 off-centre with the hero's side blocked, the step across (which ends 24 the other side, deeper in) is no longer taken; the action is kept.

Risk of the tracking rule (`runtime/analysis/145/tracking_risk.py`, `tracking_risk.txt`). This is the per-bolt hit probability with a uniform aim error in ±S, for a hero holding one heading from the charge.

| d | S | straight at her | 2:1 diagonal | straight across |
| ---: | ---: | ---: | ---: | ---: |
| 250 | 0 / 10 / 20 | 100 / 100 / 100% | 33 / 24 / 20% | 0% |
| 400 | 0 / 10 / 20 | 100 / 100 / 93% | 0 / 0 / 15% | 0% |
| 550 | 0 / 10 / 20 | 100 / 100 / 67% | 0 / 0 / 6% | 0% |
| 700 | 0 / 10 / 20 | 100 / 90 / 47% | 0 / 0 / 2% | 0% |
| 1000 | 0 / 10 / 20 | 100 / 60 / 30% | 0% | 0% |

Straight across is the only heading that is safe everywhere, but with several Witches out of step it never closes in: with four Witches it never arrived. So the diagonal is accepted out of swing range. That is a residual risk between 250 and 400 units if bolts do track with spread. The test `test_the_chosen_steps_miss_bolts_aimed_at_the_hero_at_release` passes from -5° to +10°. At -7.5° to -10° (towards the hero's path) the third bolt catches the diagonal approach about 350 units out.

### Point 3
`tests/test_witch_press.py` now drives the press phase with the elite cadence from the game data: charge 0.25 s, three shots 0.15 s apart, `PostAttackDuration` 0.5, `TakeCoverDuration` 1.0, about 20 decisions per volley with the pose drawn on 3, and four Witches out of step. The original threshold (x > 350) still fails, at x 224, y 312. The press now goes round the four lanes instead of down them. The baseline reaches x 400 straight down the lanes. The assertion is now "closes at least 150 units on the nearest Witch" (700 at the start), with that reason in the test.

### Replay (same harness; new column: idle-button decisions during a volley that are not straight across, sideways share < 0.85, a strict measure)
0 of 66,327 decisions changed outside elite Witch rooms. Elite Witch rooms:

| Run | Decisions | Changed (holds to steps / turns) | Swings old = new | Elite hits / in a predicted lane | Lane-exposed steps old → new | Volley decisions | Not straight across old → new |
| --- | ---: | --- | ---: | --- | --- | ---: | --- |
| live084 | 312 | 30 (18 / 12) | 31 | 8 / 4 | 18 → 7 | 93 | 71 → 50 |
| live085b | 346 | 0 | 25 | 0 / 0 | 1 → 1 | 14 | 11 → 11 |
| live086 | 231 | 14 (6 / 8) | 16 | 3 / 3 | 21 → 8 | 25 | 21 → 15 |
| live087 | 656 | 236 (65 / 171) | 67 | 33 / 32 | 270 → 115 | 440 | 344 → 207 |
| live088 | 2,055 | 440 (105 / 335) | 158 | 53 / 49 | 407 → 181 | 839 | 647 → 467 |
| Total | 3,600 | 720 (194 / 526) | 297 | 97 / 88 | 717 → 312 | 1,411 | 1,094 → 750 |

71 of the 97 hits had a changed decision in the 1.2 s before them. The remaining "not straight across" decisions include the diagonal approach this rule allows out of swing range, which the strict column counts.

### Tests and checks
- `tests/test_witch_volley.py`: 30 tests. New in this round: a walk down the lane leaves it diagonally and still closes; beside the lane, a walk straight in is turned across her line and a hold becomes a step; in swing range the step goes straight across; a blocked side far off-centre is not crossed deeper in. The bolt-intersection test now also flies tracking bolts (with the step off, a hold and a walk straight in are hit; with it on, neither is hit from -5° to +10°).
- `tests/test_witch_press.py`: realistic cadence, as above.
- pyflakes on `scripts`, `agent` and the changed tests is clean. `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` gave 2096 passed, 23 skipped.

### Open
- The bolt path is unresolved; the live clip check should settle lane or tracking, and whether the spread is real. If bolts follow the lane, the tracking rule only costs approach. If they track with large spread, the diagonal band from 250 to 400 units remains a risk.
- The replay is open loop. Swings, approach and HP need the live run.

## Round 4 (Codex re-check of c4da5c2: guarding both paths accepted, stride fix confirmed)

### Changes
1. **Own side before crossing.** The fallback order is now: lane on the hero's own side with the tracking rule; then lane on his own side alone; then either side with the tracking rule; then either side alone. In Codex's case (a Witch 80 east, the lane just off the hero, only up-left and down clear), the hero now takes up-left on his own side. Before, he took down across the lane's centre.
2. **A safe hold out of reach is kept.** When no volleying Witch is within bolt reach (55 + 1200 + 54), there is no tracking line and the lanes alone decide, so a hold that clears them is kept. Before, a 1,500-unit volley turned the hold into a walk towards her.
3. **First swing, bounded.** `tests/test_witch_press.py` adds a 20-phase sweep: four elite Witches at the game's cadence, the hero pressing from 700 units, every stagger phase. With the step, the first swing comes after 17-41 decisions (mean 22.4). Without it, 16-20 (mean 18.05). The test bounds the worst phase at 45 and the mean at 25. The cost is about 0.4 s on average and up to 2.1 s in the worst phase. The earlier progress check (closes 150 or more on the nearest Witch) stays.

The test helper now sets the hero's recorded path, so a test's aim point really sets the lane. Before, `fresh()` left a trail at the origin, which overrode it.

### Model comparison, both matchings
`runtime/analysis/145/models.txt`, 97 observed hits, 1,390 bolts:

| | facing | fixed lane | tracking |
| --- | ---: | ---: | ---: |
| One-to-one within ±0.05 s | 64 | 62 | 64 |
| Any contact 0.05 s before to 0.15 s after (round 3) | 70 | 69 | 76 |
| Predicted contacts | 513 | 489 | 716 |

With strict one-to-one matching the three models tie. The data do not separate them. Codex got the same numbers (64 / 62 / 64).

### Replay (same harness)
0 of 66,327 decisions changed outside elite Witch rooms. Elite Witch rooms: 704 of 3,600 changed (live084 30, live085b 0, live086 14, live087 228, live088 432). Swings 297 = 297. Lane-exposed steps 717 → 312. Volley decisions not straight across 1,094 → 755 (strict 0.85; the diagonal is allowed out of swing range). 67 of 97 hits had a changed decision in the 1.2 s before them.

### Checks
- `tests/test_witch_volley.py`: 34 tests, including the two new cases for points 1 and 2. Both fail on c4da5c2 and pass now.
- `tests/test_witch_press.py`: 12 tests.
- pyflakes on `scripts`, `agent` and the changed tests is clean.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2099 passed, 23 skipped.

### Open
Unchanged from round 3: the bolt path (lane or tracking, and any spread) needs the live clip check; swings, approach and HP need a live run.
