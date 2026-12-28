# 309: the elite bow Shades' rapid fire
Status: IN PROGRESS
Owner: Grok; reviewed by two others

## Goal
Elite bow Shades (`ShadeBowUnitElite`, `ShadeBowRangedRapidFire`) and the ones Hades calls up (`ShadeBowUnitSuperElite`, `ShadeBowRangedRapidSalvo`) cost him clearly less HP, without longer fights.

## Context
- 747 HP in eleven sessions (live112 to live121, live123) by the elites, 387 of it (39 hits) in `C_MiniBoss02` alone, where he died in 4 of 10 visits, and 177 HP (20 hits) by Hades' own in three visits to `D_Boss01`. Every hit is listed in `runtime/analysis/307/hits/LIVE.jsonl` (room, depth, time, weapon, attacker, HP).
- What exists: handoffs 220 and 235 (the ordinary bow Shades' single arrow: a step across the line; passed live), 286 (helpers in Hades' fight), 255 (in `C_MiniBoss02` he goes for the mini-boss Soul Catcher and leaves the Shades). Find out first whether the volley of the elites is known to the policy at all (its pose, the number of arrows, their pace, whether she turns after him between arrows), and what he does while it is on.
- Tools: `runtime/analysis/220/*`, `runtime/analysis/286/*`, `runtime/analysis/regions.py`, `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`. Logs: `runtime/logs/LIVE.jsonl`, rows {"t","k":"obs","f","d":{"obs","info"}} about 0.05 s apart; game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-309` (branch `fix/309-elite-bows`); own folder `runtime/analysis/309/`.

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

