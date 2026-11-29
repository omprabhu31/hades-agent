# 039: Combat: reach an idle enemy the hero cannot walk to in a straight line
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
In combat, when the remaining enemies are far away and not coming to the hero, the hero walks to them along a route around walls and pits, so that a fight cannot stall until the step limit.

## Context
- **Live032, A_Combat15 (depth 2):**
  - One Wretch Lout (`PunchingBagUnit`) stood still at (3591, 6163) for the whole fight. It is out of its aggro range, so it never approaches.
  - The hero oscillated around (4700-5100, 6800-7050), about 1,400 units away, on the other side of a central block.
  - The episode hit the 1,800-step limit: 1 kill, 0 damage taken, `rerouted_steps` 250. The run then stopped itself ("episode truncated").
  - Log: `runtime/logs/live032.jsonl`, room A_Combat15; the run's stdout is `runtime/logs/run_agent_live032b.out`.
- **Why the planner returned nothing:** the hero's own cell was inside the inflated clearance cells (`grid.cells`), so `RoomGrid.plan` (agent/macro/planner.py) had no valid start. The lead snapped the start to the nearest free cell (within 4 cells), and `plan(start, lout, 150)` gave 6 legs. Walking them with `Macro.walk_to` reached the Lout (143 units), and the fight then cleared in 30 steps. The probe used the room's door alignment (`grid.alignment(obs["doors"])`) and `planner.transform` for every point.
- **Combat movement today:** the heuristic (`agent/policy/heuristic.py`) moves through `agent/env/navigation.py` (rerouting, `rerouted_steps`, `paused_steps`). Neither uses the room geometry; `_walk_geometry` in `agent/macro/driver.py` returns None in combat on purpose.
- **Planner background:** handoff 038 and `agent/macro/planner.py` (RoomGrid, transform, alignment, live_zones). Prepared maps are in `runtime/geometry/`.
- **Decisions already made:**
  - Use only visible information (hard rule 5): enemy positions are visible, so routing to them is fine.
  - The heuristic stays the teacher for BC. Any change goes through `HeuristicPolicy`/navigation, so that BC labels and live play agree. Obs layout v4 must not change, unless that is unavoidable and argued.
  - Trap and lava safety (walkgraph trap zones, `COMBAT_GUARD_STEP`) must still hold on route legs.

## Scope
- **May edit:** agent/policy/heuristic.py, agent/env/navigation.py, agent/macro/planner.py (start-snapping or a helper), and tests under tests/.
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game; a live session is running on the main checkout.
  - Work in your own worktree and branch, and commit there only.
  - Never commit runtime/, runs/ or backups/.
  - No absolute home paths in committed files.

## Acceptance criteria
- **`RoomGrid.plan` start-snapping:** if the start lies in a clearance cell, it starts from the nearest free cell (bounded search). The macro callers and the replay validator must keep their behaviour or improve it. Report `python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl` before and after.
- **Combat route-following:** if no enemy is within reach, the nearest target is beyond a threshold you justify (e.g. 600 units), and the direct line is blocked by geometry, the heuristic follows the planner's route legs towards the nearest enemy. It re-plans as the enemy moves or a leg is reached. Trap zones, lit fuses and lava stay avoided. It falls back to today's behaviour when there is no map or no plan.
- **Offline replay of live032 A_Combat15:** from the hero's logged positions, show that the new decisions move him along a route that reaches within attack range of the Lout (projected movement is fine; label it as a projection).
- **Tests:** several decisions in a row, updating position and facing each step, not a single call. They must fail on the parent commit.
- **Checks:** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` are clean.

## Report
(Codex fills in: branch and commit; changes; commands and outputs; validator before/after numbers; open issues.)
