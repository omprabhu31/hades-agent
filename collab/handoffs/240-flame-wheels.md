# 240: Flame Wheels that run into him
Status: OPEN
Owner: Codex
## Goal
In Elysium, Flame Wheels (`ChariotSuicide`, `ChariotSuicideElite`) no longer reach him and explode: he dashes through the run as it arrives, steps out of the blast, or breaks the wheel from outside the blast.
## Context
- live107 to live113: 16 blast hits, 160 HP; 13 of them in live113, in the two rooms where he died (C_Combat11, C_Combat05). In 14 of the 16 the wheel came at him at about 590 units a second and exploded on arrival; only 2 followed his own blow. 54 wheels were gone in all, 19 of them with a hit (`runtime/analysis/240/wheel.py LIVE...`, run from the main checkout).
- Game facts (EnemyData.lua, WeaponData.lua and the .sjson files; check them): 60 HP; the pose `SuicideChariotAttackCharge` is drawn for 0.5 s; then it chases for up to 6 s at 200 (elite 250) + 450 units a second, turning 520 degrees a second; it dies within 10 units of him. The blast `ChariotRamDeathWeapon` does 10 damage 0.02 s after its death, on an ellipse of 198 by 110, also when he breaks it close by.
- What exists in `agent/policy/heuristic.py`: 219's rule for the Chariots' rams (`_chariot_pursuit`, `_chariot_escape`: a dash through as it arrives; 6 of 55 rams hit since, 21 of 55 before) leaves the wheels out (`_CHARIOTS`). `_flame_wheel_escape`, `_elysium_close_escape` and `_flame_wheel_contains` cover a wheel in its drawn pose close by, not its run.
- `runtime/analysis/219/sim.py` simulates the rams against the real policy; adapt it for wheels under `runtime/analysis/240/` (git-ignored).
- The hero: walks 540 units a second; a dash starts 0.052 s after its decision, protects for 0.24 s, goes about 400 units and is ready again after 0.85 s. A decision comes about every 0.105 s. A cast roots him for 0.62 s.
## Rules
- Only what a player can see (hard rule 5): a wheel out of the picture has no place; rows marked `lastSeen` or named `SearchPlace` are no threats (`agent/env/last_seen.py`).
- Rams of real Chariots, arrows, spears and the Splitters' orbs keep their place in the order; a dash that they will need sooner is not spent on a wheel.
- Several wheels at once are common: the dash must not end in another one's blast if there is another way.
- Nothing changes in rooms without a Flame Wheel.
## Scope
`agent/policy/heuristic.py`, a new `tests/test_flame_wheels.py`, this file. Not `mod/`, not other handoffs, STATUS or LOG.
## Acceptance criteria
- The simulation: hits per wheel before and after, for one, two and three wheels, normal and elite, decisions at 0.105 and 0.15 s, with swings landed and time to clear beside it, so that the gain is not bought by running away. State what it assumes.
- Replay (`runtime/analysis/233/cmp.sh OLD NEW LIVE 4`, run in its folder) of live112 and live113: differences only in rooms with wheels.
- Recorded hits: for each of the 16, what the new rule does in the last 0.6 s before it.
- Suite passes, pyflakes clean on scripts and agent.
## Live check
20 wheels gone in the game (`wheel.py`): pass at 0.15 with a hit or less, revert at 0.35 (base 19 of 54), or if fights with them get longer by a quarter.
## Report
