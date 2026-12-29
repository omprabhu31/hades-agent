# 318: past Theseus' shield
Status: DONE (merged 29 December 2026; the live check is open)
Owner: Claude (subagent); to be reviewed by two others

## Goal
The part of the fight in `C_Boss01` in which Theseus is alone gets shorter, so that he loses less HP in it, without more hits a second.

## Context
- Measured in 310 (`collab/handoffs/310-theseus-asterius.md`, "Causes"): in eleven fights Theseus was alone for 739 s, 1.57 HP lost a second, 77 damage a second. Within 260 of him nearly half of the time (0.21 of 0.45) is spent in front of his shield, at 55 damage a second against 188 from the side or back. More than half of the time he is not within 260 at all.
- A walk round the shield exists (`_shield_side`, `_shield_blocked`, `_SHIELD_*` in `agent/policy/heuristic.py`, the method near line 7340). First find out from the logs why he is still in front so often: does the walk start late, get broken off by dodges, lose against Theseus' turning, or is it refused by the threat rules? Then why he is away from him for the other half: spears, the spin, the Wrath, or needless distance? Fix the cause that costs most. Dashes past him, attacking right after his own throw (while his turning is slow or locked), and casts or the Call in his back are all open to you. If no fix is worth it, say so with the numbers; that is a good result too.
- Do not redo what passed: 227, 228, 229, 269, 268, 274, 281, 310 (the dodges in this fight). A gain in damage must not switch a dodge off.
- Tools: `runtime/analysis/310/*` (`phase.py`, `lib.py`, `lib2.py`, `replay2.py`, `sim2.py` and others), `281/fight.py`, `229/spin.py`, `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`. Copy what you need into your own folder. Logs: `runtime/logs/LIVE.jsonl` (live112, 114 to 121, 123 to 125 have such fights; some may be `.jsonl.zst`, unpack with `zstd -dc`), rows {"t","k":"obs","f","d":{"obs","info"}} about 0.05 s apart, written with a space after each colon; game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`. live124 was played with the Adamant Rail, all others with the sword.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-318` (branch `fix/318-theseus-flank`); own folder `runtime/analysis/318/`. Another agent changes the fight with Hades (`D_Boss01`) in the same file on another branch: keep your diff local to Theseus.

## Hard rules
- Visible information only: the policy reads `obs`, never `info` or anything a person cannot see on the screen (`AGENTS.md`, rule 5 and the user instructions on estimated shots and on launches seen). When unsure, treat a value as hidden and say so. No precision or foresight well beyond a person's.
- A live game may be running from the main checkout. Never touch the game, its saves, the main checkout or `runtime/`, except for reading logs and for one new folder of your own (named below). Never write a shell command that contains the name of the agent's start script, and no `pkill`.
- Every python command goes through `/usr/bin/lockf -k ~/projects/hades-agent/runtime/analysis/one.lock nice -n 19 ...`, one at a time; others wait on the same lock, so keep each run under about two minutes and stream the logs (300 to 600 MB each) once into a small extract.
- No subagents. Public repository: no home paths with a user name, no personal details, no game files. British English, no em-dashes.

## Acceptance criteria
- The cause of the hits shown from the recorded fights (counts, distances, times), not assumed.
- A change that is as small as it can be, with a model or replay in paired seeds before and after (HP lost, seconds of the fight, swings landed), and the standard error. If nothing pays, say so with the numbers and change nothing: that is a good result too.
- Decision time: no slower than now by more than 2 ms at the 99th percentile.
- Tests in a new file, failing without the change (26 of the first 31 do; the other five guard what must stay); the suite and `python -m pyflakes scripts agent` clean.
- A live check with a base figure, a pass bar and a bar for going back, and a script that measures it from a log.
- Commit on the branch. Do not edit `AGENTS.md`, `collab/STATUS.md`, `collab/LOG.md` or `README.md`.

## Report
(First part, df5c4e79, for Theseus alone. The rule, its tests and the live check are replaced by "Second part: every room" at the end; the figures for Theseus are the same with the general rule.)

A small gain from a small fix: he no longer takes the half second in which a cast holds him for a wall. About 4% more damage in Theseus' openings; two larger ideas were tried and left out.

### Where the time goes (`runtime/analysis/318/`: `budget.py`, `near.py`, `openings.py`, `check.py`)
Nine fights with Theseus alone (live114, live116 to live121, live123, live125; live124 with the rail left out): 842 s, 76 damage and 1.55 HP lost a second. "Opening" is the time from the end of his blows, or the spear's return, to his next wind-up. For about the first 2 s of it he keeps his facing.

| | seconds | within 260 | in front of the shield | damage a second |
|---|---|---|---|---|
| openings after a spin | 288 | 0.63 | 0.44 | 121 |
| openings after a spear's return | 191 | 0.38 | 0.38 | 69 |
| he aims, or the spear is out | 114 | 0.12 | 1.00 | 27 |
| spin wind-up | 69 | 0.60 | 1.00 | 70 |
| his blows and the rest | 179 | 0.36 | 0.78 | 43 |

- Much of the time in front is forced: he turns with the hero while he aims, and turns to him before a spin.
- The openings give three quarters of the damage, and that is where time is lost. Of the openings after a return 55% have no swing at all, after a spin 23%; those had 2.0 and 3.1 casts.
- **Casts hold him.** A cast roots him for about 0.55 s and pushes him back some 50 units; after a return Theseus meanwhile walks off at 257 units a second.
- **Then comes a false alarm (the fault fixed here).** `UnstickPolicy` turns him by 90 degrees for eight decisions when six decisions with a move sent brought under 40 units. After one to three casts that is so without any wall. In the record: 41 such sidesteps, 39 after a cast, 36 in openings, 36 s in all. They start 454 units from Theseus and end at 526. live117 alone has 21.
- 145 of 287 casts go into the shield (37 damage each, against 110 from past it).
- Not the cause: headings wrongly marked as blocked (`_shield_blocked`), 20 in nine fights. How many of them follow a cast or swing could not be told, as the script compared two clocks.

### Change
- `HeuristicPolicy.rooted_by_cast`: Theseus is the one he goes for in `C_Boss01`, and his own last cast was less than 0.62 s ago (`_CAST_ROOT_SECONDS`, as before).
- `UnstickPolicy.act`: while that holds, nothing counts as being stuck. A sidestep already begun goes on, and a real wall is noticed six decisions after the root.
- Hard rule 5: it uses his own key press, the clock and which enemy he goes for. Nothing hidden. No dodge is touched.

### Checks
- **Replay, open loop** (`trace.py`, `rep.py`), 7,756 decisions with Theseus alone: before Unstick none differ, after it 588. Unstick overrides 543 decisions before and 178 now.
- **Openings, closed loop** (`opening.py`, `ocmp.py`): 276 recorded openings with Theseus as recorded and only the hero steered by the policy, paired. The base comes close to the record (swings 1.43 against 1.54, casts 1.12 against 1.09, seconds within 260 1.04 against 1.08). Damage is counted at the recorded means and comes out higher than recorded (183 against 163).

| an opening | base | new | difference |
|---|---|---|---|
| after a spin (162) | 194 | 201 | +6.3 +- 1.8 |
| after a return (114) | 168 | 175 | +7.3 +- 3.0 |
| all: damage | 183 | 190 | +6.7 +- 1.6 (3.7%) |
| all: swings landed | 1.38 | 1.44 | |

- **Whole fights** (`sim.py`, `scmp.py`, 40 paired seeds, open floor): 248 to 166 s (-82 +- 5), HP lost 143 to 86 (-57 +- 4), swings landed 61 to 65 (+3.5 +- 0.9). **Do not take the size as a forecast:** the model's base deals 28 damage a second against 76 live and is near him 21% of the time against 44%. It shows the direction only.
- **To expect live** (inference): 3.7% in the openings is some 3% over the phase, so 2 to 3 s and about 4 HP a fight. That is too little to see in HP.
- **Decision time**, 99th percentile a fight: 1.1 to 4.2 ms before, 1.3 to 4.6 ms now, largest rise 0.44 ms.
- **Tests:** `tests/test_theseus_cast_root.py`, 8. Without the change 7 fail; the eighth guards a sidestep already begun. Seven planted faults (`mut.py`) are all noticed.
- **Suite** in twelve parts: 5,877 passed, 10 skipped, 1 expected failure, none failed. `pyflakes scripts agent tests/test_theseus_cast_root.py`: clean.
- The first comparisons were wrong and are not used: the copy of the base did not find `runtime/walk_graphs.json`. All figures above are from the repeat.

### Tried and left out (same 276 openings, on top of the fix)
- No cast from in front of the shield: +2.6 +- 2.9 against the base, so less than the fix alone. He swings more, but some casts from the front do land because Theseus turns.
- A dash at Theseus in an opening: nothing after a spin. After a return +27.9 +- 7.4 against the base, where the fix alone gives +7.3. That is some 3% more damage over the phase, for a new dash nobody has seen live and that is then missing against a god's strike for 0.85 s. This was a prototype with a loose cue; a version with strict visible cues dashed about half as often and gained less. It could be a task of its own if this phase stays costly.

### Live check (`318/check.py LIVE..`)
Base (nine fights): 39 sidesteps after 287 casts, 0.136 a cast (0.091 without live117); 76 damage and 1.55 HP lost a second.
- After 100 casts with Theseus alone (three or four fights): pass at 2 sidesteps after a cast or fewer. At 7 or more the fix does nothing and goes.
- Go back also if he stands at a wall or pillar for over 3 s after casts, or deals under 68 damage a second over five fights with no other cause.

### Open
- Not seen live. `opening.py` knows no pillars and does not model hits on the hero, so whether he takes more or fewer hits is unknown.
- The same false alarm exists while Asterius lives (26 sidesteps in 1,235 s, 22 after casts), and probably in every room, since Unstick is general. Left alone as out of scope; dropping the condition on Theseus would cover it, after a check of its own.
- He fetches stones in 4% of his decisions in the openings after a return. Not looked into.

## Second part: every room
Asked for by the lead after the first part. The false alarm is common everywhere, so the rule now holds in every room and with every weapon.

### How common (`all/`: `index.py`, `stream.py`, `count.py`)
live118 to live121 and live123 to live125, 441 fights, 22,798 s, 5,657 casts, replayed open loop with Unstick as it was before 318. A sidestep counts if the replay turns him and the record shows the same turned heading in at least six of nine decisions: 428. "After a cast": at least one of the five steps it judged lay within 0.62 s of a cast; nearly always it was three or more.

| | all sidesteps | after a cast | seconds of those | HP lost in those | signs of a real obstacle |
|---|---|---|---|---|---|
| Tartarus | 95 | 81 | 75 | 12 | 10 |
| its bosses | 15 | 3 | 3 | 0 | 1 |
| Asphodel | 47 | 42 | 41 | 13 | 2 |
| Hydra | 67 | 50 | 49 | 0 | 1 |
| Elysium | 103 | 85 | 82 | 33 | 3 |
| Theseus and Asterius | 61 | 52 | 49 | 39 | 6 |
| Styx | 18 | 17 | 15 | 8 | 0 |
| Hades | 22 | 20 | 19 | 7 | 2 |
| **all** | **428** | **350** | **334** | **112** | **25** |

- Four of five sidesteps are false alarms, one for every 16 casts and 1.5% of the fighting time.
- What it costs is time, not hits: he lost 0.34 HP a second in them against 0.97 over all fights.
- "Signs of a real obstacle": at least two of the five steps with a move sent, under 15 units of way and no cast, swing or dash to explain it.
- **Weapon** (`root.py`): the root is the same with sword and rail. At 0.3 s after the last cast he is moving in 9% and 3% of the cases, at 0.6 s in 89% and 71%, at 0.7 s in 91% and 85%. So one length, 0.62 s, for both. The rail's row rests on 17 to 86 cases a step.

### Change
- `rooted_by_cast`: his own last cast was less than 0.62 s ago, in any room, and casts have not held him without a break for 1.5 s or longer (`_CAST_ROOTS_LONGEST`). After that Unstick decides as before 318, until a decision on which no cast holds him. (Until the review a press just after a root began the 1.5 s anew.)
- `UnstickPolicy`: the root is now **cut out** of the trail instead of emptying it. The steps before and after it are joined, so evidence of a wall adds up over several casts. The first form began anew after each cast, and casts with fewer than five free steps between them would have hidden a wall.

### The risk: a real obstacle that is no longer noticed (`rules.py`, `four.py`; `real.py` runs the branch's own `UnstickPolicy`)
At each recorded sidestep the hero was held where he was and still sent the same way, until the new rule turned him.

| decisions later than before | 0 | 1 | 3 to 5 | more |
|---|---|---|---|---|
| no cast near (56) | 56 | | | |
| signs of an obstacle (25) | 21 | 1 | 3 | |
| after a cast, no such sign (347) | | | 7 (4 or 5) | 340 (6 to 11) |

- The three at 3 to 5 are no obstacles. In each a second cast, pressed within the first one's root, held him for up to 1.2 s (live120 A_MiniBoss03 frame 112334, live124 C_Boss01 102090, live125 C_Combat11 36125). In the last he stood on for three more decisions after the turn; in the others he was moving as it came. So every sidestep off a real obstacle still comes, at most one decision later.
- In the last row nobody can tell a wall from the root while the root lasts, and a turn during it moves him nowhere. If there was a wall behind any of them, he turns at most 11 decisions (1.2 s) later than before.
- Along the recorded way it turned him 508 more times within 1.3 s of a cast before, 3 times now; away from casts 138 times both.
- **Casts without end at a wall:** five free steps in all are enough, however many casts lie between them (tests with one, two and three free decisions between casts). With none between them, the rule as first committed (`a6d64339`) never noticed the wall. The suite found that, see the next point.
- **The gap the suite found, and the limit of 1.5 s** (`caps.py`, `ledge.py`): `test_recorded_ledge_frames_reach_the_spawner` failed on `a6d64339`. Its picture never changes, so his stones never ran out; he cast every second decision and the root never ended. In play his stones end it, but the longest unbroken root in 2,401 was still 3.75 s, and 29 were over 2 s. Hence the limit. Of the 347 false alarms 8 come back with a limit of 0.8 s, 3 with 1.0 s and none with 1.5 s; the table above is the same with it.
- **That test's scene was changed, please look at it in review.** With the limit he does reach the spawner from all 12 poses with endless stones, but from three of them (frames 355750, 356250, 356750) after 197 decisions, where the test allows 120 and the old rule took 75. `walk` in `tests/test_combat_room_search.py` now takes a stone away for each cast, as the game does; the limit of 120 and what is asserted are as they were, and the old rule passes the changed test too. From the 12 poses with 1, 3 or 5 stones, with and without the root holding him (72 pairs), the new rule never takes more decisions than the old one. Casts without a break at a wall now have two tests of their own.
- **A_Combat20 in live124** is not a case for Unstick: a move was sent in only 13% of the 1,800 decisions, with 9 casts in 194 s, and Unstick looks only at moves sent. This change makes it neither better nor worse.

### Checks
- Tests: `tests/test_cast_root.py`, 31, in place of the first file. Fifteen planted faults (`mut2.py`), among them the first form of the rule and five in the limit: all noticed.
- Openings with Theseus alone, again, on the merged tree with the limit: +6.7 +- 1.6 damage (183 to 190), the same as with the first form.
- Decision time, 99th percentile, before and after 318: live117 2.54 and 4.25 ms to 2.38 and 4.22, live121 3.31 to 2.99, live125 2.95 to 2.95. Measured before the limit was added, which is one more comparison.

### After the merge (`4d9449ef`, with `integration` at `e90c28e4`)
- Suite in twelve parts: 5,957 passed, 10 skipped, 1 expected failure, none failed. An earlier run, on `3a5ddbe1` without the limit, had the one failure described above.
- `pyflakes scripts agent tests/test_cast_root.py tests/test_combat_room_search.py`: clean.

### Live check (`318/check2.py LIVE..`; `check2.py base` gives the base)
From the record alone, so its counts differ a little from the table above. Base: 341 sidesteps after a cast in 5,657 casts (0.060 a cast), 10 others an hour; the longest time with a move sent all along and under 60 units of way 4.0 s.
- One session with at least 600 casts: pass at 0.020 sidesteps a cast or fewer; at 0.045 or more the rule does nothing and goes.
- Go back also if he stands at an obstacle for over 6 s with a move sent and casts in between.

### Open
- Outside the Theseus fight no gain was modelled. The 334 s are what the sidesteps took, not what will be saved.
- Some false sidesteps may have carried him out of a blow by chance. That is not in any figure here.
- The rule for a double cast is the same 0.62 s after the last press; three of 25 cases above lasted longer. Five free steps come on top, so a root of about 1.1 s still gives no false alarm.
- `agent/learn/dataset.py` uses Unstick as a teacher, so labels made from now on differ after casts.

## Reviews
- Claude, of f9490c25: merge after fixes. Fixed by the lead (tested, not re-reviewed): a press 0.62 to 0.72 s after the last (56 of 5,657 casts) began the 1.5 s anew, so that casts every 0.65 s could hide a wall as long as they last; in the reviewer's model of the trail the fix brings back 2 of the 347 false sidesteps. A cast replaced by a wrapper no longer counts as a root, and a dash out of a root clears the trail.
- Left as it was before 318: the navigator (`agent/env/navigation.py`) leaves out 0.4 s after a press, less than the root of 0.62 s, and `_note_stall` and `_observe_motion` make no exception for a cast. To be counted in the live check as reroutes after casts.
- Antigravity, of f9490c25: merge after fixes. The same gap in the limit, and: a dash cuts the root short (354 of 5,645 casts have a dash within 0.62 s, and he moves in 83% of the steps after it), so it now ends the root here too. Two figures above corrected.
- Known limits: Flurry Cast (`RapidCastTrait`) and Curse of Drowning (`PoseidonAresProjectileTrait`) shorten the root by the game's data; neither came up in live118 to live125, and with either a wall is noticed later by 1.5 s of casts at most. The casts of Beowulf and Hera have no root, but he plays neither weapon. A stand in which each decision is a reflex clears Unstick's trail, limit or not (12.8 s in the ledge scene with endless stones); that was so before.
- After the fixes (`runtime/analysis/318/real2.py`, the rule with the dash and the presses just after a root, on the committed Unstick): of the 347 false sidesteps 2 come at the same decision or one later, the rest 4 to 11 later if he stayed held; the 25 at obstacles come as in the table above, and along the recorded way he is turned 8 times within 1.3 s of a cast (508 before 318) and 140 times elsewhere (138).
