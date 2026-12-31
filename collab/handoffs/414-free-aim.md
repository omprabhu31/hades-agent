# 414: casts aimed at the enemy, not at the nearest of eight headings
Status: IN PROGRESS
Owner: Codex (implementer), Claude lead
## Goal
A cast flies straight at the enemy it is meant for. A player aims freely with the mouse; the agent's cursor knows eight headings, so a cast can start up to 22.5 degrees off.
## Context
- `runtime/analysis/414/casts.py LIVE` (results of live143 to live152 in `casts.txt`): casts by the angle between his facing and the enemy nearest to that line (100 to 700 units away), and the share that hit something. All ten sessions together: under 7.5 degrees off 3,280 of 5,053 (65%), 7.5 to 15 off 932 of 1,645 (57%), 15 to 22.5 off 807 of 1,575 (51%). In each of the ten sessions the third is below the first, by 7 to 24 points. The nearest enemy need not be the target, so the numbers show a tendency, not the gain.
- Handoff 413 (merged) put the cursor round the place where he is drawn: `aim_point(angle, window_size, obs)` in `agent/env/actions.py` takes any angle. `decode_action` gives it one of eight.
- Policies pass extra fields to the fight loop as attributes (`known_enemies`, `wading`, `approach_pulse`; see how the runner and `CombatEnv` hand them on).
## Wanted
1. For a cast the policy also says the exact bearing of its target from where he stands, as last drawn. The fight loop uses it for the cursor if it lies in the chosen sector (22.5 degrees either side, a hair more for rounding); else the sector as now.
2. The action itself stays (move, button, sector): the learned policies, the logs and `inputs.jsonl` keep their form.
3. Every check that a cast passes today (`_safe_to_fire` with its line, clear lines, urns, walls) must hold for the line the cast really takes. Where a check is made for the sector's line, make it for the bearing, or fall back to the sector.
4. No leading of moving targets in this step. Swings and specials stay as they are.
5. A target he only remembers (`lastSeen`) or that is off screen gets no bearing.
6. Nothing is left over: the bearing holds for one decision, and a cast that a later pass turns into something else, or whose sector it changes, drops it. The input watchdog repeats the same cursor, as before.
## Scope
May edit: `agent/env/actions.py`, `agent/env/combat.py`, `agent/policy/heuristic.py`, the runner's one place that hands policy fields to the environment if there is no other way, new `tests/test_free_aim.py`, this file's Report. Nothing else.
## Hard rules that matter
The policy reads `obs`, never `info`. Never touch the game, saves, mod or the main checkout. Public repo: no home paths, no personal details.
## Acceptance criteria
- Tests for points 1 to 6, each failing without its part of the change.
- A replay of a few recorded casts from three small cuts (one room each of Tartarus, Elysium and the Temple): the angle between cursor and target before and after, and any cast that is no longer ordered, with the reason.
- `-m pytest` on the new tests, `test_aim_from_him`, `test_env_combat`, `test_call`, `test_rail`, `test_snakestones`, `test_fetch_stones`; `-m pyflakes scripts agent`; `git diff --check`.
- Commit on `fix/414-free-aim`; do not push.
## Report
