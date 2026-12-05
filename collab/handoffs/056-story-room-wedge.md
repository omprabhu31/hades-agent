# 056: Reach Sisyphus when the story-room approach is wedged
Status: DONE (merged; Grok and Antigravity signed off, P3s only; verified live 2026-12-05, first approach from the wedge reached Sisyphus)
Owner: Codex

## Goal
In the Tartarus story room (A_Story01) the agent must reach Sisyphus, open his dialogue and leave, even when its first approach leaves the hero wedged. The run must not stop on "exit still locked after 12 approaches" in that situation.

## Evidence (session 055, eval-ppo-v12b-c2, 2026-12-05)
- Two visits to A_Story01 in the same run. NPC rows were identical both times: 370001 at (4942.7, 4980.5) and 506340 at (4686, 4951.3), both `usePrompt: false` until close.
- Visit 1 (works): the hero walked (5753, 6198) -> (5308, 5744) -> (4917, 5090); a Dialog opened on the 7th approach, a consumable dropped, `exitsUnlocked` became true, the run continued.
- Visit 2 (fails): the hero went (5562, 5998) -> (5423, 5852) and then did not move at all for about 70 s while `scripts/run_agent.py` made 12 `talk_to` approaches (alternating 370001 and 506340). No screen opened. The run stopped itself with the exit locked.
- The lead's screenshot after the stop shows Zagreus pressed against the iron fence beside a Medusa statue on the south edge of the walkway.
- Evidence files are in the main checkout's git-ignored `runtime/analysis/`: `story055-obs.jsonl` (1,532 bridge observation lines for A_Story01, both visits; each line is a log prefix then JSON whose `d.obs` has `room`, `hero`, `npcs`, `doors`, `screens`, `pickups`, `breakables`) and `story055-stuck.png`. The walk map is `runtime/geometry/A_Story01.json`. The lead gives the absolute path to the main checkout in your task message.
- Log excerpt: `runtime/logs/eval-ppo-v12b-c2.txt` (search for "door Story").

## Context
- `agent/macro/driver.py` `talk_to` (line ~847): a straight approach once per visit, then ring points round the character, each leg via `_walk_geometry` (planner) then `walk_to` fallback, capped at 4 s and 2 s.
- `scripts/run_agent.py` story-room branch (search "story room: approaching character"), `MAX_STORY_APPROACHES = 12`.
- Earlier story-room work: commits beb7cce, eb1a2a5, c807fcb, 481d6b9, 5644f09.

## Hard rules (repeat)
- The policy and macro see visible information only (positions, prompts that are drawn, screens). No hidden values.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it.
- Write no absolute home paths into committed files.

## Scope
May edit: `agent/macro/driver.py`, `agent/macro/walkgraph.py`, `scripts/run_agent.py` (story-room branch only), new or existing tests under `tests/`.
Must not touch: `mod/`, `agent/policy/`, `agent/learn/`, `agent/macro/planner.py` (unless you show it is the cause; then explain and keep the change minimal), saves, the game.

## Task
1. Find from the evidence why visit 2 made no progress: did the planner refuse every leg from (5423, 5852) (for example the start cell is off the walk map or inside a blocked mesh), did `walk_to` push straight into the fence, or something else? Reproduce offline with the geometry file and the logged positions where you can, and state the cause with evidence.
2. Fix it so a wedged or off-map start recovers (for example: detect no hero movement over a leg and step back to the nearest walkable cell or retrace the walked trail before replanning). Keep the existing reviewed behaviour for the cases earlier commits handled.
3. Tests that reproduce the visit-2 start position against the real A_Story01 geometry (skip cleanly if `runtime/` is absent, like the existing geometry tests) and show the hero is routed towards Sisyphus.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (skips are expected in a worktree without runtime/; also run the new tests with the main checkout's runtime available and report the result).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/056-story-room-wedge` only. Fill in the Report below.

## Report

- Visit 2 stayed at (5422.6, 5852.3) for 1,165 consecutive observations over 67.9 seconds, with the screenshot showing the hero against the fence. The recorded door and breakables align the geometry without a mirror. The start cell (216, 234) is clear in both rasters. With the recorded live obstacles, the planner returned a route via (4937.5, 5037.5) for Sisyphus and routes for three of his six ring points. All four begin with an up-left heading. The other points and Bouldy's approaches had no route. That explains how ostensibly different approaches can repeatedly meet the same obstruction. The trace records positions and screens, so the exact collision and sent inputs are inferred.
- `agent/macro/driver.py` detects an A_Story01 approach that failed and moved less than 10 units. It tries a different heading checked against the aligned terrain and visible hazards, then replans from the new observed pose. The recovery uses the existing guarded walker with sidesteps disabled for that step. Its attempts share the original dialogue deadline.
- `tests/test_story_room_recovery.py` uses the original geometry and observations with simulated movement and dialogue. It covers starting at the wedge and walking into it first. Both cases escape up and approach Sisyphus via the real planner. Both fail at the dialogue assertion when recovery is disabled.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,028 passed and 16 skipped. The same command targeting `tests/test_story_room_recovery.py` with the main checkout's runtime linked temporarily passed both cases. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- Open verification is a live visit through dialogue, reward and the exit. The replay models the stall and prompt, so it cannot verify the actual recovery input against the in-game fence. Independent review is pending.
