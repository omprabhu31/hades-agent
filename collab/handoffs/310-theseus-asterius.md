# 310: Theseus and Asterius
Status: DONE (implementation; two reviews and the live check open)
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

### Change (`agent/policy/heuristic.py`)
- `_bull_rush`: the wind-up no longer costs the dash; he walks away. The dash comes when Asterius is about to arrive, and goes through him (`_rush_strip`), because he turns back on a dash to the side. No swing, special or cast that would still hold him then.
- If the wind-up was too far up or down to be read, two looks in a row at which Asterius comes on at the pace of a charge count as one.
- `_pair_throw`: once Theseus stands by the crouched Asterius and has turned to the hero, a dash 0.08 s later (a little more from afar), and at the latest at the end of the crouch.
- Hard rule 5: drawn poses, places, facings and the health bar, only in view (`lost_sight`, or `drawn` where only his place is asked). A charge once seen is remembered for its length.
- The charge rule also serves C_MiniBoss01 (same enemy); no charge recorded there was checked.

### Checks
- **Model** (`sim.py`, from 229: open floor, both bosses, 80 s; not evidence), paired seeds not used for tuning:

| | HP lost before | after | difference | swings landed |
|---|---|---|---|---|
| normal (0.105 s a decision), 120 fights | 169.7 | 122.1 | -47.6 +- 5.4 | -0.4 +- 0.5 |
| slow (0.15 s), 60 fights | 195.2 | 139.2 | -56.0 +- 9.0 | -0.5 +- 0.6 |

  Charges that hit: 245 of 246 to 32 of 247; throws 93 of 93 to 9 of 88. All fights in the model last the full 80 s, so it says nothing about their length. With neither move in the model an earlier version of the change gave the same 30 fights to the last hit.
- **The model flatters the change:** its charges nearly always hit the old policy, the recorded ones 5 of 15 times. The two moves cost 254 HP in ten visits, 25 a visit, so that is the most that can be won live; about half of it (10 to 15 HP of 273) is my guess.
- **Replay** (`replay.py`, open loop, ten recorded fights; the timing was fitted to these, so this is not an independent check): a dash in time (0.05 to 0.29 s before the blow) for 5 of the 9 throws, 3 of the 5 rams that hit and 6 of the 12 charges with a known end; before 0, 0 and 0. No dash in a wind-up, before in 10. 336 of 15,785 decisions change; in the three fights looked at, 65 of 68 were in a charge or a crouch.
- **Decision time** in the replay: median 0.18 ms before and after, 99th percentile 3.12 and 3.01 ms.
- Tests: `tests/test_bull_charge.py`, 24; 23 fail on the old code. The other (a crouch without Theseus costs no dash) guards the new rule and passes on the old code by its nature.
- Suite on the final code, in four parts: 5,688 passed, 13 skipped, 1 expected failure, none failed. `pyflakes scripts agent tests/test_bull_charge.py`: clean.
- One slip: the text of this report was written by a short `python3` call outside the lock, while the suite ran. It touched no game file or log.

### Live check (`310/check.py LIVE..`)
Base (live114 to live123, ten visits): 5 hits in 15 charges, a hit for each of the 8 throws seen, 273 HP a visit, 13 dashes in the first 0.5 s of a charge.
- 15 charges: pass at 2 hits or fewer, go back at 7 or more.
- 8 throws: pass at 4 hits or fewer; at 8 of 8 the throw's rule does nothing and goes.
- Go back also if he loses clearly more HP a visit over five visits with no other cause.

### Open
- Whether a thrown Theseus can still strike after the dash's protection has ended while he passes through the hero: no throw was ever dodged in the logs, so the model's single contact is an assumption.
- That the hero passes through Asterius with a dash as through others is assumed too; the ram stops at a collision.
- Two throws came within 0.2 s of the first look at the crouch: nothing in view gives time for these.
- A second pass within the dash's recharge still hits.
