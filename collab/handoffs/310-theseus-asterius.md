# 310: Theseus and Asterius
Status: DONE, merged 2026-12-29 (reviewed at 793f02ac and 23b436d9; the last fixes tested, not re-reviewed; the live check is open)
Owner: Claude (subagent); reviewed by two others

## Goal
He wins the fight in `C_Boss01` more often: now 285 HP a visit and 4 deaths in 12 visits, the deadliest boss room for its number of visits.

## Context
- HP in eleven sessions (3,261 in all): Theseus' spear thrown 419 (24 hits) and on its way back 157 (8), Asterius' axe combos 2, 4 and 5 544 (34), his leaps 297 (20), his charge 158 (7), the pair's throw 142 (9), Theseus' spins with a god's boon 235 (16), Athena's Wrath 109 (13). Every hit is in `runtime/analysis/307/hits/LIVE.jsonl` (room, depth, time, weapon, attacker, HP).
- What exists: handoffs 227 (Asterius' swings), 228 (the thrown spear), 229 and 269 (the spin), 268, 274 (the Wrath), 281; all have a live check in `collab/STATUS.md`. Do not redo what passed; look at what still hits.
- Look at the fight as a whole too: which of the two he fights first and how long each lives, how much time he spends out of reach of both, whether the hits come from the one he is not looking at, and whether his casts and Call are used. The order of the kill and where he stands may be worth more than one more dodge.
- Tools: `runtime/analysis/227/*`, `229/spin.py`, `263/*`, `281/fight.py`, `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`. Logs: `runtime/logs/LIVE.jsonl` (live112, 114 to 121 and 123 have such fights), rows {"t","k":"obs","f","d":{"obs","info"}} about 0.05 s apart; game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-310` (branch `fix/310-theseus-asterius`); own folder `runtime/analysis/310/`.

## Hard rules
- Visible information only: the policy reads `obs`, never `info` or anything a person cannot see on the screen (`AGENTS.md`, rule 5 and the user instructions on estimated shots and on launches seen). When unsure, treat a value as hidden and say so. No precision or foresight well beyond a person's.
- A live game may be running from the main checkout. Never touch the game, its saves, the main checkout or `runtime/`, except for reading logs and for one new folder of your own (named below). Never write a shell command that contains the name of the agent's start script, and no `pkill`.
- Every python command goes through `/usr/bin/lockf -k ~/projects/hades-agent/runtime/analysis/one.lock nice -n 19 ...`, one at a time; others wait on the same lock, so keep each run under about two minutes and stream the logs (300 to 600 MB each) once into a small extract.
- No subagents. Public repository: no home paths with a user name, no personal details, no game files. British English, no em-dashes.

## Acceptance criteria
- The cause of the hits shown from the recorded fights (counts, distances, times), not assumed.
- A change that is as small as it can be, with a model or replay in paired seeds before and after (HP lost, seconds of the fight, swings landed), and the standard error. If nothing pays, say so with the numbers and change nothing: that is a good result too.
- Decision time: no slower than now by more than 2 ms at the 99th percentile.
- Tests in a new file, each failing without its change; the suite and `python -m pyflakes scripts agent` clean.
- A live check with a base figure, a pass bar and a bar for going back, and a script that measures it from a log.
- Commit on the branch. Do not edit `AGENTS.md`, `collab/STATUS.md`, `collab/LOG.md` or `README.md`.

## Report
Scripts in `runtime/analysis/310/` (ignored by git); eleven fights of live112 and live114 to live123, 1,880 s.

### Causes
- **The throw of the pair:** in live114 to live123 it hit 9 times (142 HP), and none of the 8 throws seen to follow a crouch missed. Asterius crouches (`Minotaur_Crouch`), Theseus walks up to within 150, turns to the hero and is let go 0.22 to 0.40 s later. No rule knew the cue; the hero went on swinging at Asterius. In 2 of the 11 crouches nothing was thrown, and in one of the 9 hits no crouch was seen.
- **Asterius' charge:** 15 charges, 5 hits, 112 HP (live112 has two more hits, 46 HP). 13 of 15 times the dash went in the first 0.5 s of the wind-up (0.7 s, or 1.0 s with his bar at half), and he arrives 0.45 to 1.5 s after it. Then the hero stood and swung in his way. He runs at about 1,030 units a second (median), turns with the hero, and by the game's data stops only at a collision.
- **The fight as a whole** (live112 included):

| | seconds | HP lost a second | damage a second | within 260 of the one he fights |
|---|---|---|---|---|
| both alive | 1,140 | 1.81 (Asterius 1.30, Theseus 0.51) | 117 to Asterius, 17 to Theseus | 0.51 |
| Theseus alone | 739 | 1.57 | 77 | 0.45 |

  He always goes for Asterius first, and Asterius does most of the damage while both live, so the order was left alone. Three of the eleven fights were lost, all with both still alive. With Theseus alone nearly half of the time near him (0.21 of 0.45) is spent in front of his shield, at 55 damage a second against 188 from the side or back. That is the largest thing left; not tried here. Casts are used (7 to 34 a minute), the Call 0 to 6 times a minute.
- Not touched, because their checks passed: the axe swings, the thrown spear and its return, the spin, the Wrath.

### Change (`agent/policy/heuristic.py`, as it is after the reviews)
- `_bull_rush`: he fights on in the wind-up until Asterius may arrive within 0.45 s, then keeps clear, and dashes through him when he is 0.2 s away (`_rush_strip`). If the wind-up could not be read, two looks at which he comes on at the pace of a charge count as one.
- `_pair_throw`: a dash 0.12 s after Theseus has come to stand by the crouched Asterius, turned to the hero (a little later from afar, or if he turned only after he had stopped), or at the end of the crouch.
- No special or cast while either is about to arrive (for the charge by the time alone), no swing either except with the rail, which fires on while he walks out of the way; no weapon at all for 0.25 s after the order of a dash made for one of the two.
- Hard rule 5: drawn poses, places, facings and the health bar, only once there is a picture and only in view (`lost_sight`, or `drawn` where only his place is asked). What was seen is remembered for a moment.
- The charge rule also serves C_MiniBoss01 (same enemy).

### Checks
- **Replay** (`replay2.py`, open loop, main at a1c1370b against new), a dash 0.05 to 0.29 s before the blow:

| | main | new |
|---|---|---|
| live114 to live123, rams that hit (used for tuning) | 0 of 5 | 3 of 5 |
| the same, charges with a known end | 0 of 12 | 6 of 12 |
| the same, throws | 0 of 9 | 6 of 9 |
| live124, the ram that hit (not used for the charge's rule) | 0 of 1 | 1 of 1 |
| C_MiniBoss01 in live116, live117, live121, rams that hit | 0 of 3 | 2 of 3 |

  375 of 15,785 decisions differ in the ten fights, 21 of 2,168 in live124, 61 of 2,171 in the mini-boss rooms. The third ram there (live116) came while the recorded dash of 0.75 s before was still recharging. Of the three throws without a dash one had no crouch in view and two came within 0.2 s of its first look.
- **False alarms** (`due.py`, the eleven fights): the throw's dash came due in six throws, 0.12 to 0.27 s before each hit, and never otherwise.
- **Decision time**, 99th percentile, main and new: 3.00 and 3.20 ms in the ten fights, 2.7 ms for new in live124 (main 2.7). Repeated runs of the same code differ by 0.2 ms.
- **Model** (`sim2.py`; not evidence), corrected as below, 80 s a fight, seeds not used before, a ram counted at a third of its 22 HP so that main loses by charges what was recorded (5 of 15 hit):

| | fights | HP lost, main | new | difference | swings landed |
|---|---|---|---|---|---|
| he turns back at once after passing | 200 | 135.6 | 116.4 | -19.2 +- 3.5 | -0.2 +- 0.4 |
| he does not turn back | 200 | 133.1 | 111.2 | -21.9 +- 3.4 | -2.6 +- 0.5 (4%) |
| slow decisions (0.15 s), turns back | 120 | 151.0 | 135.7 | -15.3 +- 4.9 | -0.1 +- 0.4 |
| neither move | 20 | 125.0 | 125.0 | 0 | 0 |

  Charges that touch him: 373 of 376 to 238 of 371, or 336 of 383 to 137 of 380 if he does not turn back; throws 153 of 154 to 46 of 150 (38 of 149). Two earlier seed blocks of 200 gave -12.4 and -15.0 for the same code, so the spread between blocks is larger than one standard error suggests. Fights last the full 80 s, so their length was not measured.
- **What to expect live:** the two moves cost 25 HP a visit, and that is the ceiling. By the model's shares (charges 36 to 59% fewer, throws about 70% fewer) it would be 14 to 17 HP of 273. This is an inference.
- Tests: `tests/test_bull_charge.py`, 85. Faults planted (`mutate4.py`, 57 with the control, from the reviewers' lists and for the new parts): all noticed but one, the charge's time limit, which the check for a stop makes superfluous in nearly every case.
- Suite at 23b436d9, in four parts (not run again after the second review's fixes; the lead runs it): 5,811 passed, 13 skipped, 1 expected failure, none failed. `pyflakes scripts agent tests/test_bull_charge.py`: clean.

### Live check (`310/check.py LIVE..`)
Base (live114 to live123, ten visits): 5 hits in 15 charges, a hit for each of the 8 throws seen, 273 HP a visit, 13 dashes in the first 0.5 s of a charge. live124 (one visit): 1 of 1, 0 of 1 (he was out of its reach), 375 HP.
- 15 charges: pass at 2 hits or fewer, go back at 7 or more.
- 8 throws: pass at 4 hits or fewer; at 8 of 8 the throw's rule does nothing and goes.
- Go back also if he loses clearly more HP a visit, or deals a tenth less damage a second to Asterius, over five visits with no other cause.

### Open
- No dodge of either move is in the logs. That a dash passes through Asterius is assumed, and so is what he does afterwards: he turned at 6 to 7 rad/s towards a hero in front of him, but in live118 (5031) he ran on for 1.5 s with the hero beside or behind him.
- The dash's window for a throw is about as long as one decision, so some 30% still hit in the model.
- Theseus who looks at Asterius with the hero right behind him cannot be told from one who looks at the hero: the dash may then come too early.
- `MinotaurTheseusSlam` has the same crouch and is aimed at Theseus. No log shows one; the rule would spend a dash on it at most.
- The rule for the throw rests on nine throws, of which two or three show each way he comes to it.

## Reviews
Codex and Antigravity at 793f02ac, both "merge after fixes". Tested on `integration` (a1c1370b).
1. **Gap at the start of a run, late poses: fixed.** Wind-up, run and stop are kept apart (`_Rush`). The launch after the pose gives the start, motion since then shows that he runs, a stop or another pose ends it. A pose he came upon counts as one that may end at any moment.
2. **Weapon after the dash: fixed,** as in 311 but for these two dashes only. The buttons are tested, also with the cue gone and with the rail.
3. **False cues: fixed.** A wind-up gone 0.1 s too soon is broken off; one dash a crouch unless he walks up anew; another pose ends the pair; the lanes end with their threat.
4. **Throw before its time: fixed.** What tells it is that he walks up or turns during the crouch and then stands, or has just thrown his spear. The crouch's age does not (throws came 0.05 to 3 s into it). In both windows named (live119, live124) there is no early dash and the cast is no longer lost.
5. **Way out that flips: fixed.** The lane lies 40 units to the side he is not walking to, and keeps to it.
6. **Out of reach, rail: fixed.**
7. **Reset, empty bar, Slam: fixed or noted above.**
8. **Model: corrected, with one difference.** Contact goes on while he is immune, and the throw's half-width is 200. The run however still ends at the first touch without a dash, at 110 units and not at the box's 200: in the logs he stops at the hero's body, and the ram leaves at 112 to 50 units (live119 1822.38, live120 3358.66, live123 3426.36), mostly without damage. The old model's -47.6 HP was mostly these faults.
9. **Tests: done,** see above.

Found on the way: walking away through the whole wind-up cost 1.8 to 4.0 swings a fight in the corrected model (200 fights each), so he now fights on until 0.45 s before.

### Second review
Codex at 23b436d9, "merge after fixes". Tested with `integration` (59dd45a5) merged; "before" is 23b436d9 with the same merge. Each point has a test that fails without its fix.
1. **No picture yet: fixed.** `_in_sight` reads no row of the two until the visit's first picture. The older rules share the fault and were left: without a picture `_bull_swings` still builds a pair and orders its dash, and the general wind-up reflex still dashes at the charge's pose (tried with `view` absent). `_spin_zones` asks `lost_sight` alone as well (read, not tried).
2. **Stale or wrong throw: fixed.** After more than 0.3 s without Theseus in view nothing of his walk, his turn or his spear counts; an empty bar ends the throw at once, and a row that is gone does so by the same gap. A walk counts only if at least half of it brings him nearer to Asterius, and a walk elsewhere disarms. The turn (made standing) and the spear stay separate ways.
3. **Hold: fixed,** by the time to contact alone. **Slow decisions: changed for the throw only.** The dash is now also due if the next decision would come later than 0.30 s after he has come to stand. At 0.25 s a decision that gives 30 of 46 throws against 33 of 45, which is within the noise. The charge already dashes at the last decision that can help: 60 of 119 hit, and 17 of 57 (30 fights) if he does not turn back, so a good part are second passes within the dash's recharge. More would take a second way out for those, and for the throw a dash before he has come to stand, that is on a guess. Not tried, as his real rhythm is about 0.106 s.
4. **Rail: fixed.** In the lanes of the charge and the throw alone he walks and fires, with the rail's own choice of target, no bomb; in another attack's way as well he does not fire. Tested through the unmodified `act`. The replay of live124 found a crash in the first version of this (the rounds were read from the wrong place, and the test had the same mistake); both are corrected.
5. **Change of room: fixed.** 6. **Reservation: tested,** for the charge and the throw.

| | before | now |
|---|---|---|
| replay, live114 to live123: rams, charges with a known end, throws with a dash in time | 3 of 5, 6 of 12, 6 of 9 | the same; 0 of 15,785 decisions differ |
| live124 (rail) | 1 of 1 ram | the same; 1 of 2,168 differs: he fires as he walks |
| live125 (no charge, no throw) | | 0 of 1,789 differ, also against main: no false alarm |
| C_MiniBoss01, three visits | 2 of 3 rams | the same; 0 of 2,171 differ |
| model, 200 fights not used before, he turns back: HP lost (main 132.0) | 119.0 | 119.0, no fight differs |
| the same: charges that hit (main 372 of 374), throws (main 164 of 164) | 223 of 359, 45 of 156 | the same |
| model, 0.25 s a decision, 60 fights: HP lost | 205.6 | 204.3 (-1.3 +- 3.6) |

Against main the model gives -13.0 +- 3.4 HP a fight on these seeds (-19.2 above), and as many swings landed. The model had sent no picture; `sim3.py` sends one centred on the hero, to all three policies. The six fixes are for cases that the recordings and the model at his rhythm hardly contain, so neither shows a gain from them, nor a loss.
