# 310: Theseus and Asterius
Status: IN PROGRESS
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

