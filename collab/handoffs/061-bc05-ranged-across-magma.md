# 061: Reach ranged enemies across magma in Asphodel's B_Combat05
Status: DONE (merged 82ac291; Grok and Antigravity signed off on 0153227 after two fix rounds; zero-ammo crossing is a known limitation; live: no stall, still dies (session 059))
Owner: Codex

## Goal
When the remaining enemies in an Asphodel combat room stand on ground the hero cannot walk to directly (across magma), the heuristic must still reach and kill them, the way a human would (a dry route round, a short dash across a narrow channel, or luring them), instead of standing still until the 1,800-step limit stops the run.

## Evidence (session 058, heuristic-live058b, episode 95, 2026-12-05)
- B_Combat05, depth 17: `outcome: step_limit`, 1,800 steps (180.85 game s), damage dealt 0, damage taken 0, kills 0, `rerouted_steps: 62`, `paused_steps: 3`. The run stopped ("episode truncated; stopping so the scene can be checked").
- Final observation: hero at (5099.6, 7953.2); three `SpreadShotUnit`s at (5176.7, 6763.3), (4282.7, 7848.9), (4282.2, 8095.9), all at full health.
- Screenshot after the stop: Zagreus on the central rock beside urns; two of the enemies on the western island across a magma channel; a raft/bridge to the south-east.
- Evidence files in the main checkout's git-ignored runtime: `runtime/analysis/bc05-058-obs.jsonl` (4,406 bridge observation lines for B_Combat05 in session 058; each line is JSON with `t` and `d.obs`: `room`, `hero`, `enemies`, `traps`, `doors`), `runtime/analysis/bc05-058-stuck.png`, walk map `runtime/geometry/B_Combat05.json`, run log `runtime/logs/heuristic-live058b.txt`, run record `runs/20261205T065224Z-heuristic-live058b/` (`episodes.jsonl`, `inputs.jsonl`). The lead gives the absolute path of the main checkout in your task message.

## Context
- `agent/policy/heuristic.py` combat targeting and approach (`_choose_combat`, `_retry_lava_approach` for Crushers, the lava guard `_guard_lava`), `agent/env/navigation.py` (re-routing), tasks 043/044/052b (Asphodel lava, Crusher retry, lava escape) and 057 (lava crossings for door walks, `agent/macro/driver.py`).
- Task 059 (Doomstone) just merged into the same file; keep its behaviour and tests.

## Hard rules (repeat)
- Policy input is visible information only (positions, drawn hazards, health bars as shown). No hidden values.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it.
- No absolute home paths in committed files.
- Keep earlier reviewed lava, pit, trap and fuse guards; a magma crossing must be short and only when no dry route exists.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/env/navigation.py`, `agent/macro/planner.py` / `walkgraph.py` if needed for route queries (060 is editing `agent/macro/driver.py`; do not touch that file), tests under `tests/`. Must not touch: `mod/`, `agent/learn/`, `agent/macro/driver.py`, saves, the game, `runtime/` and `runs/` (read only).

## Task
1. From the evidence and geometry, establish why the hero made no progress: no dry route to the enemies, a route refused by the lava guard, targets out of reach with no fallback, re-routing oscillating (62 reroutes), or something else. Show it.
2. Fix it in the general mechanism (not a B_Combat05 waypoint unless nothing general works; then say why).
3. Tests replaying the logged position against the real B_Combat05 geometry (skip cleanly without `runtime/`) showing the hero heads for a reachable attack position.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/061-bc05-ranged-across-magma` only. Fill in the Report below.

## Report

The late inputs at frames 130400–130464 comprised 17 left, 12 up and four down actions, all without a button press. In frame 130661 the hero was outside magma at (5099.6, 7953.2), with three visible casts available. At that pose all eight 105-unit movement pulses intersect either terrain or a live urn buffer. The planner found no route with the observed obstacles in place. Even with obstacles removed from the query, the nearer western enemies had no dry or guarded dash route to a 190-unit melee approach, but did have dry routes to 500-unit casting positions. The hero was boxed in by ordinary urns and the shoreline while the melee-only planner kept trying the nearest western target. The 62 reroutes recorded for the episode did not resolve either blocker.

The heuristic now swings at a nearby ordinary urn when urns block every otherwise safe dry step and the swing passes the existing fuse check. For mapped cross-magma targets, combat search can route to a visible casting position when the HUD shows available ammo. Exhausted routes defer that target so another visible enemy can be tried, and the chosen route stays selected while it is being followed. The search remains bounded and still exhausts dry routes for the selected target before considering a guarded dash. No room-specific coordinates are used by the policy.

On the recorded pose, the offline projection took two stationary urn-clearing swings and seven dry walking pulses, then chose a stationary cast at the western enemy from 532.9 units with clear projectile sight. With zero cast ammo, the replay starts a dry walk towards the farther northern enemy after the western melee searches fail. An extended fixed-stride projection reached the bank but did not complete the northern crossing. Live pot destruction, enemy damage, room clear, and the no-ammo dash launch remain unverified.

Verification

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,061 passed and 22 skipped.
- With `HADES_TEST_RUNTIME` set to the main checkout's runtime directory, `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc05_combat_approach.py tests/test_asphodel_crossings.py tests/test_bc06_door_route.py` passed with 27 passed and 11 skipped. All three BC05 cases ran.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

### Fix round 1

- Island searches hold a separate per-target slice allowance. The selected target stays selected while a search is pending. A target change or interruption resets the allowance, and exhausting it marks the search as having no route so the policy can try another visible enemy. The ordinary combat search keeps its existing room-wide budget. Doubling each island slice from 384 to 768 expansions brought the first movement from decision indices 63 and 73 to 31 and 36 in the two zero-ammo projections.
- Cast routes check the actual shot cone and fuse positions at candidate endpoints. Direct target selection uses the same shot check. Goals must be within melee reach or beyond the lower cast limit, with attack sight. The recorded replay with a fusing urn at (5600, 8200) still clears the blocking pots, walks on dry ground and casts at the western target.
- Blocking pot swings use the smaller of attack range and the 160-unit maximum distance at which a pot can intersect the walking guard. A synthetic 145-unit pot and an unsafe fuse in the swing arc exercise the two branches directly. Synthetic mapped tests also cover the cast dead band, off-line fuse target selection and island search interruption and exhaustion.
- A planned island dash can launch from within 50 units of takeoff if the actual pose has a dry connection to the planned bank and the existing full dash corridor, landing span and route rejoin all pass terrain and hazard checks. The synthetic zero-ammo projection launched 30.5 units from takeoff, landed dry at (282, 12.5), and attacked the enemy 143 units away.

BC05 remains open. Across 300 projected policy and navigator decisions at the recorded pose, with two or three western enemies, both runs made zero dash launches and came within 573.0 units of the northern enemy. A separate bounded local search using a 50-unit nominal stride and its full 105-unit guard, mixed with a 12.5-unit shorter stride and a 36-unit guard, found no safe launch that could rejoin the planned northern landing from the sampled approach poses. The 36-unit guard represents a nominal 25 ms movement at normal speed, allowing for 760 units/s, one 120 Hz update and 10 units of margin, rounded up. These are offline projections. The shorter timing path was discarded and combat input timing remains as before. The recorded no-ammo cases are strict expected failures specific to zero launches. No live run or save changes were made.

Verification

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,066 passed and 24 skipped.
- The same full suite with `HADES_TEST_RUNTIME` pointed at the main checkout's runtime directory completed with 1,072 passed, 16 skipped and two expected failures.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

### Lead fixes (Claude)

- 4b9e7ff: a failed or capped island search was keyed by exact coordinates, so any enemy drift restarted the 64-decision search and the hero idled in 64-step blocks (Grok: 197 of 200 decisions). A per-enemy record now suppresses a new search until the hero moves ISLAND_RETRY_DISTANCE (150).
- 0153227: the record also lapses when the enemy moves 150, the strike range grows (cast ammo returns) or a recorded hazard zone clears; a failure clears partial searches and a found route clears the record (Antigravity review of 4b9e7ff).
- abfb90a: test that a cleared hazard re-enables a search and an added one does not (both reviewers' P3).
- Known limitation: with zero cast ammo the recorded BC05 crossing to the northern enemy still does not launch (strict xfail); the run stops on the step limit there as before.

## Live check (lead, session 059)
Live session 059: B_Combat05 no longer stalls (two visits fought, 7 and 2 kills) but both died; a new step_limit stall in B_Combat03 (reflex 96%) is under investigation.
