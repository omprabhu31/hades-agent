# 256: running from a Flame Wheel until the dash is ready
Status: OPEN
Owner: Codex
## Goal
When his dash is spent and a Flame Wheel (`ChariotSuicide`, `ChariotSuicideElite`) still chases him, he runs on and is not caught before the dash is ready again, also with two or three wheels.
## Context
- 240 (`collab/handoffs/240-flame-wheels.md`) gave him a dash through an arriving wheel. In live114 6 of 15 wheels still hit him (limit for a revert: 0.35 over 20 wheels). Five of the six were rams in one C_Combat04, 50 HP.
- `runtime/analysis/255/wheels_live114.txt` (made by `wheels.py` beside it) has every decision of that fight: time, his place, his movement and buttons, and for each wheel its id, distance, facing and the age of its pose. HIT marks the blasts. What the lead sees in it:
  - 5441.03 he dashes; from 5441.46 to 5441.67 he stands still in three decisions while two wheels come from 214 to 89 units; hit twice (5441.76, 5441.87). The dash would have been ready at about 5441.88.
  - 5448.44 he dashes; to 5449.47 he runs, and the gap shrinks slowly (150 to 115 units in 0.6 s, a wheel is only a little faster than he is); at 5449.58 he turns back towards the wheel and is hit at 5449.66, although the dash should have been ready by then.
  - 5427.68 he dashes; to 5428.44 he changes direction at nearly every decision while a second wheel comes from 590 to 67 units; hit at 5428.50.
  - 5432.14 he dashes; hit at 5432.81 after direction changes and one decision standing.
- So: find for each of the five which rule gave the standing still, the turn and the zigzag, and why the ready dash was not used at 5449.5. These are the lead's readings of the log, not proven causes.
- Facts: he walks 540 units a second; a dash starts 0.052 s after its decision, protects for 0.24 s and is ready again after 0.85 s; wheels run at about 592 (elite 639) units a second, turn 520 degrees a second and chase for up to 6 s. A decision comes about every 0.105 s. The log's `spent` rows in `inputs.jsonl` show slower ones.
- `runtime/analysis/240/sim.py` simulates wheels against the real policy.
## Rules
- Only what a player can see (AGENTS.md, hard rule 5): rows marked `lastSeen` or named `SearchPlace` are no threats.
- Rams of real Chariots, arrows, spears, bolts and orbs keep their place in the order.
- He does not run in circles for whole fights: a lone wheel is still broken or dashed through as in 240.
- Nothing changes in rooms without a Flame Wheel.
## Scope
`agent/policy/heuristic.py`, `tests/test_flame_wheels.py`, this file. Not `mod/`, not STATUS, LOG or README.
## Acceptance criteria
- For each of the five recorded hits: the rule at fault, and what the new code orders from the dash to the hit.
- Simulation (240's, 96 starts): hits per wheel before and after for one, two and three wheels, normal and elite, at 0.105 and 0.15 s, with swings landed and time to clear beside it. No case worse by more than 5 points.
- Replay `runtime/analysis/233/cmp.sh OLD NEW live114 1`, run in its folder: differences only in rooms with wheels.
- `python -m pytest -q tests/test_flame_wheels.py tests/test_elysium.py` and pyflakes clean on scripts and agent. The lead runs the whole suite.
## Report
