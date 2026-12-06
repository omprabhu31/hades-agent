# 068: B_Combat03 island approach livelock
Status: OPEN
Owner: Codex

## Goal
In combat rooms with lava islands (B_Combat03 first), the hero must reach and kill enemies that stand on another landmass instead of pacing in place until the step limit. A room the policy cannot finish must not end a whole training session.

## Context
Live session live068 (2026-12-06, run dir `runs/20261206T044435Z-heuristic-live068`, obs log `runtime/logs/live068.jsonl`, inputs `runs/.../inputs.jsonl`; all git-ignored, read them locally). Episode 1, B_Combat03 depth 17, ended `step_limit` after 1800 steps (368 game s): 2 kills, 0 damage taken, `paused_steps` 1753 of 1800. The batch then stopped ("episode truncated; stopping so the scene can be checked", `scripts/run_agent.py:813`), wasting the session six minutes in.

Lead diagnosis (offline replay; scripts in `runtime/analysis/068/`, run with `PYTHONPATH=. conda run -n hades python <script> runtime/logs/live068.jsonl runs/20261206T044435Z-heuristic-live068/inputs.jsonl [lo hi]`):

1. The three remaining enemies (BloodlessNaked ids 1000002/4/5) wandered on other landmasses 1000 to 2400 units away at full health and never came to the hero. The hero stayed in a strip x 3100 to 3360, y about 7360, for six minutes.
2. `CombatApproach.move` (`agent/env/navigation.py`) returned 0 (hold) on about 1150 decisions: island searches report `SEARCH_PENDING`, each target gets up to `MAX_ISLAND_SEARCH_HOLDS` = 64 holds, then `_fallback` records an island failure. The enemies drift more than `ISLAND_RETRY_DISTANCE` (150), so the failure no longer matches, the hold count is cleared and a fresh 64-hold search starts. With three targets alternating this is a livelock: hold, fail, retry, hold.
3. When a route was found (e.g. replay frame 4477, target 1000002, 4 legs), it was dropped two decisions later via `_fallback` and the hero walked back left. The route's first waypoint in real coordinates is about (3428, 7338) followed by a bank crossing up to about (3452, 7012); the hero never got past x 3360. Find what turns him back (candidates: lava guard `_guard_lava`, the "not near_bank and not terrain_step_clear" island fallback, fuse/BlastCubeFused avoidance near (3418, 7507), the ranged guard).
4. `srch.py`: from the final pose, `grid.combat_search` with an unlimited budget finds a one-bank route to every enemy at once; with budget 1536 per send it finishes in 3, 7 and 41 sends. So the route exists and is cheap; the failure is in holding, invalidation and following, not in the planner.
5. `ranged_guard_only` (heuristic.py around line 964) set `reflex_movement` on about 1170 idle steps, which sets `env.navigation_paused`, so the live Navigator never helped either. Check whether that is right when the hero is idle with no ranged threat.
6. Caveat: the replay does not reproduce the live inputs exactly (live sent moves where the replay holds), because hold counters and timing depend on decision cadence. Do not trust a fix that only passes the replay; add deterministic unit tests on the B_Combat03 geometry.

## Scope
May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/macro/planner.py`, `scripts/run_agent.py`, tests under `tests/`, `docs/knowledge/*.md`, this handoff's Report. Work on branch `fix/068-island-livelock` and commit there (stage specific paths). Do not touch the mod (`mod/`), saves, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `docs/blog-draft.md`, `docs/meg-fights.png`. Do not launch the game or send input.

Required changes:
- Break the hold/fail/retry livelock: a per-room, per-target cumulative cap that is not reset by target drift, and keep moving (follow a found route or close distance on dry ground) instead of standing still while a search is pending.
- Make a found island route actually get followed to the takeoff and across; fix whatever turns the hero back at x about 3360 in this room.
- Stall safety net: if a combat room makes no progress (no damage dealt and no route progress) for a bounded time well below the step limit, escalate to a different strategy (e.g. follow the unlimited-budget route, walk the planner route ignoring soft vetoes, or approach the nearest reachable enemy) rather than idling.
- Batch: a single `step_limit` truncation must not end the session. After a truncation that the existing rescue cannot resolve, continue (the room stays in combat; let the next episode try again) and stop only after 2 consecutive truncations in the same room visit. Keep `dead`/`interrupted`/input-lost behaviour unchanged, and keep the STOP file working.

Hard rules: visible information only as policy input (positions, health bars as shown, drawn telegraphs); hidden values only for reward/logging. No absolute home paths or personal details in committed files. British English, no em-dashes.

## Acceptance criteria
- New deterministic tests on the B_Combat03 geometry (`runtime/geometry` / `planner.load("B_Combat03")`, skip cleanly without runtime like the existing BC03 tests) covering: drifting island targets do not cause indefinite holds; a found route is followed to the takeoff from the live068 pose (hero about (3348, 7362), enemies about (5669, 7418), (5280, 6933), (4256, 6840) real coordinates); the batch continues after one truncation and stops after two.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` clean, with and without `HADES_TEST_RUNTIME`.
- Re-run the replay scripts and report holds and paused counts before and after.

## Report
(owner fills in: changes, verification commands and output, open issues, disagreements)
