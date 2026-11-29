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
Implementation commit `5dc7624` on `039-combat-far-enemy`, based on `e64f97b`.

- The planner takes the nearest reachable free cell within four cells of a clearance-band start. It emits the entry as the first leg and checks the segment against physical polygons and current hazards. Nominal A* and dynamic-only start behaviour remain in place.
- The teacher starts routing to the nearest enemy beyond 600 units (or the configured attack or cast reach if greater) when mapped walking clearance blocks the direct line. The default cast reaches 550 units, so this gate leaves the normal cast approach available. It aligns with visible door anchors, keeps the current route through missing anchors in the same visit, and replans after reaching a leg, when the target changes planner cell or when visible hazards change. It follows an established route until melee range and sight, subject to combat reflexes. It checks the full 105-unit movement pulse against polygons and live zones, including mapped gaps, lava tiles, armed traps and lit fuses. Missing maps, unavailable plans and stalled walking fall back to the existing policy. The existing reflex flag keeps Unstick and the live navigator from rerouting the selected legs, so geometry-driven decisions also count towards the existing paused-navigation counter. Observation layout v4 is unchanged.
- Offline projection from live032 A_Combat15 frames 17284, 17383, 17783, 18283, 18783 and 19283. Run `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/replay_039.py 50` in the implementation worktree. The local, ignored helper advances hero position and facing from the heuristic's eight-way decisions, keeps the logged hazards and Lout fixed, and requires terrain sight and distance at most 240. At 50 units per pulse the six trajectories reached that stance in 41, 51, 55, 50, 49 and 54 decisions, ending 227.1, 202.9, 220.0, 194.6, 220.5 and 217.0 units away. All six also reached it at 40 units per pulse (51–68 decisions) and 65 units per pulse (34–43 decisions). This is a projection at fixed pulse lengths. Live movement, attack success and behaviour under changing hazards remain to be verified.
- Ran `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/before` on the parent and repeated with `--output runtime/after` after the planner change. Combat opportunities with a route went from 489/578 to 495/578, including A_Combat08A from 15/23 to 19/23. Walking plans for blocked clearances stayed at 243/404, grounded combat door approaches stayed at 167/179, and confirmed exits in range stayed at 123/123 across combat and other rooms. Both had zero plans using dash links.
- Ran `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` (591 passed, 1 skipped), `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` (both clean). Ran the three new tests against a local archive of the parent. The snap and multi-decision approach regressions failed as expected, and the no-route fallback test passed.
- The initial validator invocation used its default output through a shared runtime symlink and rewrote 28 generated room-map JSON files in the main checkout before it was stopped. Those maps match the isolated parent validator's generated JSON byte for byte. Subsequent validator runs wrote only into the worktree's ignored output directories. The live process, game files, saves and logs were untouched. No disagreement with the implementation brief.
