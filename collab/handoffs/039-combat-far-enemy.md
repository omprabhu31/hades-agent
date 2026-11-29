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

### Review fixes against `3456207`

- G1 and G2. Routing and aim use the teacher's selected target, including Brimstones and bosses. A blocked approach can start below 600 units and releases at a clear, usable cast window or at melee range with sight. Close threats still close to melee.
- A1 and A3. Look-ahead uses the inflated walk raster and retires waypoints once it safely bypasses them. Walking pulses check a 20-unit radius against mapped polygon edges. Start escape permits strictly outward movement from edges the hero already overlaps. Every other edge must keep full clearance, so a snap cannot cross a narrow seam. The same check guards macro waypoints that use start escape.
- A2. Within the same room and alignment, target motion preserves stall and retry state. A cached route survives target movement while its endpoint has attack reach and sight and its legs remain clear of changed hazards. A changed target identity drops the legs while preserving the retry budget.
- A4. For each circle or lane buffer that already contains the hero, a guarded step must increase distance without dipping closer along the segment. The step must miss every other buffer. If every direction fails, the approach holds position for that decision. The full 105-unit pulse guard remains in place, including near a waypoint.

#### Live032 offline projection

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/review039/project-full.py 50` in the implementation worktree. The baseline helper in that same ignored directory used sources archived from `3456207`. Both used the same prepared geometry and the logged positions and hazards. The minima below are continuous segment-to-polygon distances in world units, including the initial position. The last column starts with the first full segment after the hero has reached 20 units of clearance.

| Frame | Decisions before → after | Final range after | Minimum before → after | Minimum after initial clearance |
|---|---:|---:|---:|---:|
| 17284 | 41 → 44 | 221.6 | 22.32 → 22.32 | 22.32 |
| 17383 | 51 → 54 | 231.9 | 5.53 → 18.74 | 40.95 |
| 17783 | 55 → 57 | 234.6 | 18.90 → 19.99 | 41.41 |
| 18283 | 50 → 54 | 223.9 | 4.35 → 18.96 | 39.70 |
| 18783 | 49 → 52 | 220.1 | 14.63 → 19.14 | 33.06 |
| 19283 | 54 → 58 | 232.1 | 12.60 → 20.93 | 20.93 |

All six also reached melee range with sight at 40 units per pulse (54–72 decisions) and 65 (34–46 decisions). Three of the 65-unit projections used one legacy movement decision each before arrival. All 18 projections kept full clearance after leaving any initial overlap. These projections use fixed pulse lengths and fixed hazards. Live movement and combat remain unverified.

#### Walk validator and checks

Ran `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/review039/validator-before` at `3456207`, and with `--output runtime/review039/validator-after` after the planner changes. Both completed successfully. The logs were read from the main checkout through the worktree's existing links. Both output directories are worktree-local and ignored by Git.

- Combat opportunities with routes went from 495/578 to 494/578. A_Combat08A gained two, RoomOpening lost two and A_Combat21 lost one. The stricter escape check changes which starts qualify.
- Plans for blocked straight clearances remained at 243/404. Grounded combat door approaches remained at 167/179 and confirmed exits within interaction range remained at 123/123. Both validator runs recorded zero plans using dash links.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 599 passed and 1 skipped. The eight new regressions failed on the archive of `3456207`. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- Observation layout v4 is unchanged. The game was not launched or driven. No game files, saves or main-checkout geometry were modified during the review fixes.

#### Decision cost with a moving enemy

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/review039/moving.py` after the fixes and with `PYTHONPATH=runtime/review039/baseline` for the archived baseline. This times 110 full teacher decisions per synthetic room with a fixed hero, stall inference disabled and the enemy alternating between y=24 and y=26 across a planner cell boundary on every decision.

| Synthetic geometry | Plans before → after | Median before → after (ms) | Mean before → after (ms) | p95 before → after (ms) |
|---|---:|---:|---:|---:|
| Short wall with detour | 110 → 1 | 1.339 → 0.067 | 1.836 → 0.103 | 3.891 → 0.240 |
| Tall wall disconnected within search bounds | 110 → 10 | 7.410 → 0.016 | 7.544 → 1.396 | 8.412 → 14.801 |

Failed searches still incur a latency spike when the retry window opens. The highest decision time in the disconnected case was 23.256 ms after the fixes, compared with 11.172 ms in the baseline run. No disagreement with the required findings.
