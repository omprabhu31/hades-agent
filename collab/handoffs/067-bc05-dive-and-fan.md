# 067: Avoid Bloodless dives and Spread Shot fans at Asphodel's magma banks
Status: DONE (merged; Grok and Antigravity signed off 2e07bc5 after one fix round; live check pending)
Owner: Codex

## Goal
Cut the damage the heuristic takes in B_Combat05 (and other Asphodel magma rooms with these enemies), using task 065's diagnosis: Bloodless dives (10 hits, 140 raw in live059 episode 39) and Spread Shot fans (16 hits, 80 raw in episode 1), taken mostly while holding at or walking along a magma bank.

## Evidence
- `collab/handoffs/065-bc05-deaths.md` on branch `research/065-bc05-deaths` (commit e9e9b46): `git show e9e9b46:collab/handoffs/065-bc05-deaths.md`. All 30 damage rows with hero position, last input, preceding visible cue and terrain; reflex breakdown for episode 39 (744 guarded approaches incl. 708 holds, 566 lava-guard replacements, 47 wind-up); ranked proposal.
- Main checkout runtime: `runtime/logs/session059.jsonl`, `runtime/logs/heuristic-live059.txt`, `runs/20261205T095423Z-heuristic-live059/` (episodes 1, 39; clips), `runtime/geometry/B_Combat05.json`.
- These visits ran before 062 (bounded island search, timed bank pulses) merged; replay against current main.
The lead gives the absolute path of the main checkout in the task message.

## Context
- 061/062 (island search, bank pulses, lava walk clearance 10, landing 20) and 064 (Alecto) are merged in `agent/policy/heuristic.py` and `agent/env/navigation.py`; keep their behaviour and tests.
- 065's proposal: (1) a Bloodless dive escape that checks the visible charge and dry exits together; (2) track the Spread Shot fan from visible charge through release and time bank movement around it; (3) keep visible death-lob hazards active after the enemy disappears; (4) verify the temporary magma footprint seen in the clip before feeding it to the lava guard. Implement 1-3; for 4, only if the footprint is visible and measurable from the logs, otherwise report.

## Hard rules (repeat)
- Policy input is visible information only (drawn poses, projectiles, decals, positions, displayed health). `d.info` ledgers are for analysis and offline scoring only.
- Do not touch `mod/` (066 is editing it), saves or the game. Do not launch Hades or send input. No absolute home paths in committed files.
- Keep every earlier reviewed lava, pit, trap, fuse, Doomstone, Meg, Alecto and 059-064 behaviour and test. Any escape must pass the existing lava (10-unit walk, 20-unit landing), terrain and trap checks.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/env/navigation.py` (only if needed), tests under `tests/`, `docs/knowledge/enemies_bosses.md` (Bloodless and Spread Shot notes). Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `agent/env/combat.py`, `agent/input/`, `scripts/`, saves, the game, `runtime/`, `runs/`.

## Task
1. Implement the responses above from visible cues, with timings from game data (cite short excerpts).
2. Recorded-frame tests for each cue (skip cleanly without runtime/) plus synthetic tests, and a replay of both visits reporting damage-exposed decisions, holds and attack presses before and after (a fixed-position replay does not model hits; say so).
3. Re-run the 062 B_Combat03 and B_Combat05 projections and the recorded replays; they must still meet their bounds.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes, also with `HADES_TEST_RUNTIME` set; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` clean.
- Commit on branch `fix/067-bc05-dive-and-fan` only. Fill in the Report below.

## Report

### Implementation

- `agent/policy/heuristic.py` projects the Slam-Dancer blast 150 units ahead of the visible charge and retains its observed release bearing for the 0.32 s fire window. It starts walking during the charge and checks for a clear dash when the charge is late or no walk improves clearance. Fuse escapes retain priority. The new reflex scores terrain, lava, traps and other active attacks together. Walks pass the 10-unit lava guard and dashes pass the 20-unit clearance over the landing span.
- The base Spreader's visible charge and release define a five-lane fan. The policy keeps each release independently and checks the current and imminent projectile travel, so it can still take safe bank pulses and crossings between volleys. The death-lob estimate uses the last visible position of a near-defeated Slam-Dancer when its row disappears and lasts 0.95 s. Enemy pose, position, facing, health fraction and release age are visible observations.
- `docs/knowledge/enemies_bosses.md` cites the installed game definitions and the clip observations. `tests/test_bc05_hazards.py` covers simultaneous fire, a fuse, blocked exits, a safe crossing during an outbound volley, lob persistence and room reset. The optional recorded tests replay both bank dive poses, a dive release, two fan volleys and both recorded lob-source disappearances.

### Fixed-position BC05 replay

`tests/offline_bc05_hazards_replay.py` compares the task base `b51a2dd` with this change using the 062 timed bank pulses, live059 decision frames reconstructed as in 065, and the same visible positions and hazard scorer for both policies. Run with `PYTHONPATH=.`, `HADES_TEST_RUNTIME` pointing to the main checkout runtime, and `python tests/offline_bc05_hazards_replay.py` in the `hades` environment.

| Episode | Decisions | Exposed projected endpoints | Unsafe entries or no improvement from exposure | Movement holds | Fully idle | Attack presses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 730 | 148 → 45 | 72 → 15 | 139 → 128 | 107 → 100 | 31 → 25 |
| 39 | 1,468 | 161 → 145 | 60 → 0 | 181 → 128 | 174 → 123 | 12 → 10 |

The second exposure metric counts an input whose projected move enters a cue footprint or fails to improve clearance from an existing overlap. A walk uses the decision's nominal stride or its shorter bank pulse. The score uses the nominal dash endpoint. A movement hold can include a button press.

Motion-based stall inference is disabled in the table because each recorded position follows the historic input. As a sensitivity check, `--infer-stalls` produced these results with the default live setting. Episode 1 projected exposure fell while movement holds increased.

| Episode | Exposed projected endpoints | Unsafe entries or no improvement from exposure | Movement holds | Fully idle | Attack presses |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 138 → 88 | 78 → 56 | 154 → 278 | 122 → 244 | 31 → 25 |
| 39 | 162 → 156 | 123 → 33 | 860 → 782 | 488 → 442 | 12 → 10 |

### 062 bounds and checks

- Focused BC03 and BC05 projection/replay tests retained first crossings at decisions 5, 7, 10 and 12 for BC03 walk strides 50, 35, 25 and 20. The BC03 projections reached all three enemies, with two idle decisions each. Both 1,800-decision BC03 replays had 53 search holds and 58 idle decisions. In BC05 the northern enemy was reached after first crossings at decisions 28 and 71. Across the six projections the minimum walk clearance was 10.14 units and the minimum landing clearance was 20.75.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,107 passed and 49 skipped. With `HADES_TEST_RUNTIME` set it passed with 1,140 passed and 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

### Open

The fixed-position replay cannot model hits, enemy reactions, damage dealt, route progress from the new inputs or survival. Live timing and clearance remain to be verified. The death-lob estimate can miss a kill between observations if the last seen bar was above one quarter. The orange pool in episode 1 is visible in the clip, but the bridge does not supply a world-space footprint or a reliable onset for that pool, so the existing temporary-magma handling was left in place.

### Fix round 1

The dive and fan guards now retain each source's last visible charge for up to 0.12 s when both pose and fire cues are missing. In live059 the missing sample spans one bridge frame, about 0.05 s. The next visible release arrives two frames after the final pose, within about 0.11 s. A confirmed dive release consumes the charge and preserves the 0.32 s blast window. The fan retains its last drawn bearing through the gap. A disappearance, different pose or an expired gap clears the pending charge.

| Dive gap frame | 372745f | Round 1 | Next recorded frame |
| --- | --- | --- | --- |
| 1663 | No dive guard, northwest walk | Charge guard, southeast walk | f1664 now arms the release blast |
| 45287 | No dive guard, hold | Charge guard, southeast walk | f45288 now arms the release blast |
| 45418 | No dive guard, hold | Charge guard, east walk | f45419 records death and drops the enemy row, so no release is visible |

The new walks at those frames pass the lava, terrain and trap guards. Recorded tests also retain the Spreader fan at f1344, f1689, f1778 and f1793, then track the release. All three synthetic gap cases fail on 372745f and pass with this fix.

The elite Spreader inherits the five-pellet weapon. `Scripts/EnemyData.lua` specifies a 0.5 s charge and three fire ticks 0.3 s apart. The policy tracks each observed volley, with synthetic coverage for all three releases. The death-lob flight calculation now uses a multiplication sign in the notes.

Using the expanded cue model to score both sides of the comparison, the replay still lowers projected exposure versus the original base `b51a2dd`.

| Stall inference | Episode | Exposed endpoints | Unsafe entries or no improvement | Movement holds | Attack presses |
| --- | --- | ---: | ---: | ---: | ---: |
| Off | 1 | 149 → 48 | 74 → 15 | 139 → 128 | 31 → 25 |
| Off | 39 | 167 → 151 | 61 → 0 | 181 → 128 | 12 → 10 |
| On | 1 | 139 → 90 | 80 → 58 | 154 → 280 | 31 → 25 |
| On | 39 | 168 → 163 | 128 → 36 | 860 → 781 | 12 → 10 |

With `--baseline-ref 372745f`, the shared scorer gives identical exposed endpoint totals without stall inference, with one fewer unsafe entry or no-improvement decision in each visit. With stall inference enabled, episode 1 had the same exposed endpoint count and one more unsafe entry or no-improvement decision. Episode 39 had one more exposed endpoint and two fewer unsafe entries or no-improvement decisions. A fixed-position replay cannot measure live damage, survival or the elite burst response in combat.

The 29 focused 062 tests passed. BC03 retained first crossings at 5, 7, 10 and 12, and 53 search holds and 58 idle decisions in both recorded replay configurations. BC05 retained crossings at 28 and 71. Across the six projections the minima were 10.14 units of walk clearance and 20.75 units of landing clearance.

`/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,111 passed and 59 skipped without runtime, and 1,154 passed and 16 skipped with `HADES_TEST_RUNTIME` set. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

## Lead notes
Grok P3 (round 1): the recorded gap tests step one bridge frame per decision; live decisions are two frames apart, so a 0.10 s grace would still pass them but would drop the charge live. 0.12 s is correct; tighten the tests with elapsed_frames=2 in a later change.
