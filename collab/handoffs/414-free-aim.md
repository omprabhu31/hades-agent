# 414: casts aimed at the enemy, not at the nearest of eight headings
Status: DONE, reviewed by a fresh Codex and a fresh Claude session; live check passed in live154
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

The heuristic supplies a sector and bearing for the selected cast using the enemy's last drawn position. Before using the bearing it checks the fuse corridor at that angle, line of sight and mapped projectile-blocking walls. A remembered or unconfirmed position, blocked line or unsafe fuse leaves the cast on its checked sector. The live runner passes the bearing to the fight loop for one step. The loop compares the button and sector after navigation. The decoder uses the sector cursor if the bearing falls outside it or the window edge would force the exact ray to turn. The watchdog reuses the cursor it was sent.

### Replay

Compared policy decisions from base `50cd2abc` and this branch on three cuts of closed log live152, using only recorded observations for decisions and at least three bridge frames between decisions. Recorded fire frames identify the cuts and provide a timing cross-check. They do not identify the historical policy's intended target. The angles below measure absolute cursor error against the replay policy's selected target, after rounding to window coordinates at 1512 × 982.

| Room | Bridge frames in cut | Cast orders | Measured errors in degrees, before → after |
| --- | --- | ---: | --- |
| Tartarus, A_Combat16 | 1079–1495 | 5 | 4.44 → 0.15, 4.58 → 0.15, 4.83 → 0.15, 0.48 → 0.12, 19.24 → 0.08 |
| Elysium, C_Combat05 | 28134–28521 | 8 | 9.16 → 0.14, 16.54 → 0.15, 19.29 → 0.08, 5.59 → 0.03, 15.13 → 0.15, 5.18 → 0.13, 13.31 → 0.15 |
| Temple, D_Mini01 | 45248–45585 | 12 | 21.82 → 0.16, 21.88 → 0.16, 15.41 → 0.15, 14.87 → 0.09, 20.51 → 0.06, 6.27 → 0.15, 7.05 → 0.03, 6.02 → 0.03 |

Both versions made the same orders throughout, so zero casts were dropped. Five of the 25 cast decisions lacked a camera view for measuring the cursor's angle. The tests exercise sector fallback for an unsafe fuse, a blocked line and a bearing that would have to turn at the window edge. The replay establishes cursor placement. Live turn, projectile and hit behaviour remain unverified.

The brief's list of geometry checks needed one qualification. Ordinary casts can already be ordered without a mapped clear line, outside the branches that require one. The clear-line guard for the exact bearing falls back to that cast's existing sector in this case.

### Checks

- Ran `-m pytest -q -p no:cacheprovider` through the shared lock, one file per invocation. `test_free_aim.py` passed 18, `test_aim_from_him.py` 298, `test_env_combat.py` 144, `test_call.py` 161, `test_rail.py` 12, `test_snakestones.py` 76, `test_fetch_stones.py` 45, `test_opening_cast.py` 169 and `test_far_crystals.py` 60. An initial test fixture lacked a navigator field, and a later moving-target test asked for a second cast during the first cast's root. Both fixtures were corrected and rerun.
- `-m pyflakes scripts agent` through the lock and `git diff --check` both passed.
- Ran `cut_414.py` and `replay_414.py` through the lock for Tartarus, Elysium and Styx. Cuts, scripts and the per-frame result are in the local analysis directory for 414.

## Review
Both: merge after fixes. Taken: a test that the runner hands the bearing on, through `UnstickPolicy` too, and clears it at the end (Claude); the rail's look for a shot in a dodge no longer overwrites the bearing of the cast (Claude, from reading); a test for a throw at a crystal over a pit. Left as it is: the bearing is checked from his place at the decision and sent a frame or a few later (both; Codex built a case with a move of 20 units in which the line then sent would light an urn). The eight headings had the same lag; in 24 recorded casts his own way turned the bearing by under 1.5 degrees mostly, 5.2 at worst (Claude). The fixes are the lead's, tested (six planted faults, all caught), not re-reviewed.
## Live check
`runtime/analysis/414/casts.py LIVE`: the share of casts more than 7.5 degrees off the enemy nearest to their line (of those up to 22.5), base 3,220 of 8,273 (39%) in live143 to live152. Pass at 20% or less after 300 casts. Hits per cast, base 5,019 of 8,273 (61%; 43 to 93% under 7.5 degrees by session): only a sign. Look at any cast that lights an urn beside him.
