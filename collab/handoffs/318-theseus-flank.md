# 318: past Theseus' shield
Status: IN PROGRESS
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
(owner fills in)
