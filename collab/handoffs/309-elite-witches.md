# 309: the elite Witches' shots
Status: IN PROGRESS
Owner: Grok; reviewed by two others

## Goal
Elite Witches (`LightRangedElite`, weapon `LightRangedWeaponElite`) cost him clearly less HP, without longer fights.

## Context
- 881 HP in eleven sessions (live112 to live121, live123), the fourth most of all attacks. Every hit is listed in `runtime/analysis/307/hits/LIVE.jsonl` (room, depth, time, weapon, attacker, HP).
- What exists: handoffs 294 (timing of a dash by the launch he saw), 163 and 168 (rows for the shots, `obs.shots`, behind six gates), 288, 304; the policy in `agent/policy/heuristic.py` and `agent/policy/*.py`; the export in `mod/AgentBridge.lua`. Read what is done for the ordinary Witches (`LightRanged`) first and find out why the elite ones still hit: other speed, number of shots, salvo, range, launches out of sight, or a rule that names only the ordinary kind.
- Tools: `runtime/analysis/294/check.py`, `runtime/analysis/regions.py`, `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`. Logs: `runtime/logs/LIVE.jsonl`, rows {"t","k":"obs","f","d":{"obs","info"}} about 0.05 s apart; game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-309` (branch `fix/309-elite-witches`); own folder `runtime/analysis/309/`.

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

