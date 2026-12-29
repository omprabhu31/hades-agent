# 318: past Theseus' shield
Status: READY FOR REVIEW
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
- Tests in a new file, each failing without its change; the suite and `python -m pyflakes scripts agent` clean.
- A live check with a base figure, a pass bar and a bar for going back, and a script that measures it from a log.
- Commit on the branch. Do not edit `AGENTS.md`, `collab/STATUS.md`, `collab/LOG.md` or `README.md`.

## Report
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
