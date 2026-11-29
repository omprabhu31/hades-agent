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

### Review fixes against `43b973e`

- Combat planning uses the plate's 100-unit trigger plus the existing 10-unit margin. Live032 frame 59904 passed SpikeTrap 410102 at 132.2 units without triggering it. Pots use their 55-unit body clearance. Combat routes check continuous hazard clearance, including the visible fuse ellipse. The planner can also search cell centres with exact hero-width edge checks when the conservative terrain raster closes a narrow walkway. The normal macro validator retains its padded zones.
- The selected target keeps melee or cast priority when in range with sight. Only actual trap triggers and damaging areas can start a route escape. Failed escape headings are excluded and the route hands back to normal navigation after two stalls or when it cannot find a safe heading. Failed A* searches are reused for the same cells under the same observed zones and enemy. A clearance-band start can search the other reachable snap cells if its nearest one is disconnected.
- The route checks the full 105-unit pulse and keeps its chosen heading through the teacher and the paused navigator on the same observation. The policy records that filtered movement for stall detection. At input time a fresh trap observation can still veto a pulse, and the navigator cannot substitute a different, unchecked heading. The teacher receives no acknowledgement of that post-policy veto, so it observes the resulting lack of progress on its next decision.
- Recorded diagonal movement in A_Combat11 has a 2:1 horizontal-to-vertical ratio (frames 59805–59925). The route uses that ratio to check pulses and looks one pulse ahead at turns when a heading would reverse, revisit a recent position or lead into a dead end. Observation layout v4 and the action indices are unchanged.

#### Offline verification

From the implementation worktree, run `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/final039/project.py 50 A_Combat11` and repeat for `A_Combat15`. The helper advances the chosen direction by 50 world units per decision using the measured diagonal ratio. Each projection freezes the logged obstacles and selected target. The route regression additionally passes each decision through Navigator and checks the issued 105-unit pulse. The comparison uses an archive of `43b973e` and the same projection.

| Room | Starts reaching melee range with sight, before → after | Decisions after | Minimum terrain clearance, including initial pose | Minimum terrain clearance after leaving initial overlap | Closest approach to SpikeTrap 410102 |
|---|---:|---:|---:|---:|---:|
| A_Combat11, LightSpawner | 0/8 → 8/8 | 41–49 | 18.44 | 20.00 | 117.95 |
| A_Combat15, Lout | 6/6 → 6/6 | 40–54 | 18.74 | 20.93 | — |

All eight A_Combat11 starts used routed movement to arrival. Three A_Combat15 starts used one normal movement decision each. The A_Combat11 starts were frames 56622, 56867, 57117, 57365, 57627, 58702, 58961 and 59234. A_Combat15 uses the six frames listed above. These results model fixed travel per decision. Live movement and damage remain unverified.

The walk validator ran from both revisions with `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/final039/validator-after` and the corresponding worktree-local `validator-before` directory. Both returned 494/578 routed combat opportunities, 243/404 routed blocked clearances, 167/179 grounded combat door approaches, 123/123 confirmed exits in range across all rooms, and zero dash-link plans.

`/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` returned 605 passed and 1 skipped. The seven new regression tests failed against `43b973e` with the same local logs and maps, and all seven passed here. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. The game was untouched. Logs were read-only and validation outputs stayed inside the worktree.

#### Live032 decision audit and cost

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/final039/audit.py` in the implementation worktree and `../audit.py` from the baseline archive. The audit runs the teacher once per combat observation with enemies in the same 85,971-line prefix, with stall inference disabled. It records whether the mapped route returns a movement when the selected target has terrain sight and is within melee reach or the current cast window. This is a replay of logged observations.

- Across 53,715 replayed decisions, 12,523 reached the route check with an in-range target and sight. Route overrides dropped from 535 to **0**.
- For A_Combat11 (4,100 decisions), p95 went from 5.580 to 11.527 ms and max from 33.406 to 98.468 ms. These are wall-clock times for teacher decisions with the audit hooks. Exact clearance searches can still produce slower individual decisions.
- Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/final039/moving.py` with each revision. On the disconnected synthetic wall, the hero is fixed and the enemy alternates across a cell boundary for 110 decisions. The planner made 10 → 2 calls, p95 fell from 13.720 to 0.095 ms and max fell from 30.414 to 18.292 ms.

No disagreement with the lead's decisions. The replay additionally identified the measured diagonal ratio and the need for continuous terrain checks at the pinch. No live run was performed.

### Review fixes against `90e618c`

- The approach estimates steering stride from the last successful walking pulse and keeps a nearby waypoint when a fixed pulse briefly carries the hero out of sight of it at a corner. Every issued route heading keeps the 105-unit terrain and hazard check. A corner with only a reversal available can back out while the recent trail steers the next decision away from the same dead end. Repeated returns still hand back to normal navigation.
- Before input, Navigator checks the selected reflex walk from the fresh hero position against armed traps and visible fuse ellipses. It vetoes a heading that enters a blast and preserves outward escape. The regression adds the fuse after the policy chooses its heading and verifies that only the fresh pose brings the pulse into range.
- Combat A* has a cooperative 22 ms wall-clock budget. It checks the deadline during setup, expansion and route reconstruction. It uses exact clearance directly when hazards are present, with the prepared solid raster as a prefilter, and prioritises progress towards attack range over shortest path length. Budget exhaustion enters the existing failed-plan cache for the same start and target cells under the same observed hazards. Macro calls use their existing search settings. Observation layout v4 is unchanged.

#### Wall-collision projection

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/recheck039/project.py` in the worktree. For the baseline, ran the same helper with `PYTHONPATH=runtime/recheck039/baseline` against the archive of `90e618c`. The helper freezes the selected enemy and hazards, runs Unstick and Navigator, and blocks simulated motion across mapped polygons. Each result is decisions to reach melee range with terrain sight, followed by final distance in world units.

| Live032 A_Combat11 frame | 40 units/decision | 50 units/decision | 65 units/decision |
|---|---:|---:|---:|
| 56943 | 54 / 192.4 | 45 / 230.3 | 39 / 201.0 |
| 57963 | 51 / 237.7 | 44 / 206.6 | 37 / 197.7 |
| 58982 | 53 / 221.0 | 52 / 218.8 | 32 / 194.4 |

All nine projections finished with zero fallback decisions or simulated wall collisions. The closest point on any issued 105-unit segment to SpikeTrap 410102 was 112.02 units, against a 110-unit routing radius. On the baseline, frame 57963 at 65 units per decision remained 950.8 units away at the 200-decision limit and entered fallback on the sixth decision.

#### Decision cost and checks

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/recheck039/audit.py` and `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/final039/moving.py` from the worktree.

| Timed decisions | Count | p95 (ms) | Max (ms) |
|---|---:|---:|---:|
| A_Combat11 logged replay, with audit hooks | 4,100 | 0.731 | 11.220 |
| Disconnected synthetic map, moving target | 110 | 0.084 | 18.551 |

The audit also recorded zero route overrides in 12,523 decisions with a target in range and sight. The disconnected fixture made two plans for two target cells. The budget test uses a controlled clock to verify that an exhausted search falls back and the same key is cached. Wall-clock measurements can vary with host scheduling.

Ran `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/recheck039/validator-after` in the worktree and repeated from the archive with `--output ../validator-before`. Both validators reported 494/578 routed combat opportunities, 243/404 routed blocked clearances, 167/179 grounded combat door approaches, 123/123 confirmed exits in range across all rooms and zero dash-link plans. The reported per-room counts also matched. Both output directories are worktree-local.

The three new regression cases failed against the `90e618c` archive and passed with the fixes. Full checks used `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` (608 passed, 1 skipped), `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` (clean).

Open issue from handoff 033: at 3× speed, extra lag can keep movement keys held long enough to exceed the 105-unit guard. This affects combat movement generally. Live movement, damage and input timing remain unverified. No game process, files or saves were modified. No disagreement with the lead's decisions.

### Review fixes against `eaa0b9c`

- Attack and cast sight checks use wall polygons. Walking and pulse clearance still reject mapped gaps. The same attack sight check covers new plan goals, existing route endpoints and release to the normal attack or cast.
- The live runner passes the policy's approach flag through the combat environment to Navigator. That required a one-line runner change for the review instruction to pass the flag through. A trap can veto a newly unsafe route heading. Other paused reflexes can turn around a fresh trap as before, and the resulting heading still goes through the fresh fuse check.
- Combat A* uses a **4× distance heuristic** with a budget of **384 heap pops per decision**, including stale heap entries. Route simplification yields after **48 shortcut checks**. Both operations retain their state when they yield. The policy holds position during a pending search and retains its estimated movement stride. Up to four searches can resume across cell jitter. A completed no-route search is the only result entered in the failed-plan cache. A cleared or changed route context invalidates old work. BC labels use the same deterministic decision budget. The macro planner retains its existing search weight and completion behaviour. Observation layout v4 is unchanged.

#### Fixed-stride projections

Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/reviewfix039/project.py` and `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/reviewfix039/project15.py <stride> A_Combat15` for strides 40, 50 and 65. These are offline walk projections through the policy and Navigator with the logged enemy and hazards held fixed. They start with empty cast ammo to measure walking all the way to melee range. Each cell gives decisions including search pauses, followed by distance at arrival in world units.

| Room and live032 frame | 40 units/decision | 50 units/decision | 65 units/decision |
|---|---:|---:|---:|
| A_Combat11 56943 | 63 / 228.5 | 60 / 230.3 | 55 / 201.0 |
| A_Combat11 57963 | 56 / 237.7 | 49 / 206.6 | 42 / 197.7 |
| A_Combat11 58982 | 59 / 221.0 | 58 / 218.8 | 38 / 194.4 |
| A_Combat15 17284 | 52 / 216.4 | 43 / 200.5 | 34 / 216.3 |
| A_Combat15 17383 | 67 / 213.8 | 54 / 210.5 | 44 / 187.2 |
| A_Combat15 17783 | 71 / 212.4 | 60 / 202.8 | 47 / 194.2 |
| A_Combat15 18283 | 66 / 205.7 | 59 / 204.0 | 42 / 214.1 |
| A_Combat15 18783 | 67 / 215.7 | 55 / 239.5 | 45 / 188.6 |
| A_Combat15 19283 | 93 / 208.8 | 57 / 208.7 | 45 / 225.3 |

All 27 projections reached melee range with wall sight and used zero fallback steps. A_Combat11 also recorded zero simulated polygon collisions. The closest issued 105-unit segment passed 112.02 units from SpikeTrap 410102, outside its 110-unit routing radius.

#### Audit, timing and checks

- Ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/reviewfix039/audit.py` over 53,715 live032 combat decisions. The same audit against an archive of `eaa0b9c` used `PYTHONPATH=runtime/reviewfix039/baseline`. Of the eligible in-range checks, 848 had a pit with no wall, 527 had a wall, and 12,523 had clear terrain sight. Route movement overrides were **484 → 0** for pits, **471 → 456** for walls, and **0 → 0** for clear sight. The updated search also paused on **23** wall-blocked checks and zero pit-only or clear checks. The wall rule still forbids release through walls. This audit counts every in-range check controlled by the route, including cases where the legacy attack button would be cooling down, so its baseline is broader than the reviewer's 63 attack and cast presses.
- Ran the same audit with argument `A_Combat11` for room-only replay timings and ran `/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/reviewfix039/moving.py` for the disconnected fixture. The fixture keeps the hero fixed and alternates the target across a cell seam. It started two searches, one per target cell.

| Timed decisions | Count | p95 (ms) | Max (ms) |
|---|---:|---:|---:|
| A_Combat11 room-only replay | 4,100 | 4.167 | 12.125 |
| A_Combat11 within the full-log audit | 4,100 | 3.580 | 29.310 |
| Disconnected synthetic map | 110 | 1.257 | 6.658 |

The full-log audit measured one sample above 25 ms, at frame 57849. The fixed budgets limit search work per decision. Wall-clock time also depends on geometry and host scheduling.

- Ran `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/reviewfix039/validator`. It reported 494/578 routed combat opportunities, 243/404 clear routes for blocked direct combat paths, 167/179 grounded combat door approaches, 123/123 confirmed exits in range across all rooms and zero dash-link plans. The counts matched the previous validator. Audit, replay and validator outputs are worktree-local.
- Ran `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` (612 passed, 1 skipped), `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` (clean). The two gap cases, trap reflex case, U-pocket case and dataset-label comparison all failed on the `eaa0b9c` archive as expected. The baseline U-pocket search never recovered within 200 decisions after the forced timeout.
- No disagreement with the review decisions. The game and saves were untouched. Live input timing and performance remain unverified.

### Review fixes against `f6c7ab1`

- The map exporter resolves inherited `Thing.StopsProjectiles` and `Life.ProjectilesAlwaysPenetrate` from the installed obstacle definitions. Combat sight skips projectile-passable polygons. Their walking footprints still apply. The new map field is additive and old maps use conservative wall sight. Rebuild the main checkout's maps with the [documented validator command](../../docs/knowledge/room_geometry.md#out-of-combat-planner) after merge. Observation layout v4 is unchanged.
- Combat route simplification checks up to 400 shortcuts per decision. The approach holds for up to three decisions while a search is pending, then lets the heuristic, Unstick and Navigator act while the search continues or restarts. It keeps pending work through changes to zones outside the bounded search area. A completed failure caches the exact original positions and relevant zones, with separate keys for exact-edge and raster-only searches.
- The default live heuristic runner warms the first available combat map and freezes the GC heap once at episode entry. New allocations remain eligible for collection, and the runner unfreezes on exit. The offline timing replay replicates that sequence.

#### Offline verification

The fixed-stride projection runs the teacher through Unstick and Navigator with
logged hazards and the target held fixed. Every start reached 240 units with
attack sight. Each cell shows decisions to arrival and final distance in world
units. The last column shows stationary decisions before the first movement
across all three strides, before and after. Both revisions used the same
rebuilt maps.

| Live032 start | 40 units/decision | 50 units/decision | 65 units/decision | Initial holds before → after |
|---|---:|---:|---:|---:|
| A_Combat11 56943 | 55 / 228.5 | 48 / 230.3 | 42 / 201.0 | 5 → 1 |
| A_Combat11 57963 | 52 / 237.7 | 45 / 206.6 | 38 / 197.7 | 5 → 1 |
| A_Combat11 58982 | 54 / 221.0 | 53 / 218.8 | 33 / 194.4 | 6 → 1 |
| A_Combat15 17284 | 51 / 216.4 | 42 / 200.5 | 33 / 216.3 | 3 → 2 |
| A_Combat15 17383 | 63 / 213.8 | 50 / 210.5 | 40 / 187.2 | 5 → 1 |
| A_Combat15 17783 | 67 / 212.4 | 56 / 202.8 | 43 / 194.2 | 5 → 1 |
| A_Combat15 18283 | 62 / 205.7 | 55 / 204.0 | 38 / 214.1 | 5 → 1 |
| A_Combat15 18783 | 63 / 215.7 | 51 / 239.5 | 41 / 188.6 | 5 → 1 |
| A_Combat15 19283 | 89 / 208.8 | 53 / 208.7 | 41 / 225.3 | 5 → 1 |

All 27 projections used routed movement through to arrival. A_Combat11 had
zero simulated wall collisions. The smallest distance from any issued 105-unit
A_Combat11 route pulse to SpikeTrap 410102 was 112.02 units, outside the
110-unit routing radius.

The walk validator reported 494/578 routed combat opportunities, 243/404
routed blocked clearances, 167/179 grounded combat door approaches, 123/123
confirmed exits in range across all rooms and zero dash-link plans. Per-room
counts matched the previous validator. Only timings differed in the summary.

The override audit replays 53,715 combat decisions from the same 85,971-line
live032 prefix. It classifies the selected target at the point where the
approach policy has a melee or cast window. The cause comes from the exact
polygons intersecting the attack segment in the rebuilt maps.

| Cause | Eligible | Routed movement before → after | Search holds before → after |
|---|---:|---:|---:|
| Clear | 12,523 | 0 → 0 | 0 → 0 |
| Pit only | 848 | 0 → 0 | 0 → 0 |
| Projectile-passable obstacles only | 168 | 164 → 0 | 0 → 0 |
| At least one projectile blocker | 359 | 292 → 304 | 23 → 9 |

The 456 baseline movement overrides match the review total. Using exact
segment intersections and resolved obstacle fields, the projectile-passable
subset was 164, compared with the review's 174. All seven named obstacle
definitions resolve as passable, including TartarusGhost01. There is no
disagreement with the requested behaviour.

Measured teacher decision cost for A_Combat11 (4,100 decisions per run):

| Replay | GC | p95 (ms) | Max (ms) |
|---|---|---:|---:|
| Full log, baseline | Default | 3.747 | 37.928 |
| Full log, updated | Default | 2.427 | 8.768 |
| Full log, updated | Frozen after first map | 2.262 | 27.793 |
| A_Combat11 only, updated | Default | 2.223 | 12.579 |
| A_Combat11 only, updated | Frozen after map load | 2.226 | 8.531 |

The frozen maximum was lower in the room-only replay and higher in the
full-log replay. These wall-clock samples do not establish a reliable
maximum-latency improvement from freezing. The 53,715 full-replay action
labels had identical SHA-256 hashes under both GC settings
(`f182f1c7ab1baa133c9827b2bf8911a52c6cde27c20d3deff27498fdd2f80134`).
The BC dataset clock-independence regression also passed.

Commands from the worktree, with audit helpers and outputs under ignored
`runtime/projectile039/`:

- `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/projectile039/final/geometry`
- `HADES_MAP_DIR=runtime/projectile039/final/geometry PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/projectile039/project.py` and the equivalent `project15.py <40|50|65> A_Combat15`.
- `HADES_MAP_DIR=runtime/projectile039/final/geometry PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/projectile039/audit.py`, with `HADES_AUDIT_FREEZE=1` for the frozen heap and the optional `A_Combat11` argument for room-only timing. The baseline used the same flags and map inputs with `PYTHONPATH=runtime/projectile039/baseline` and ordinary GC.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` returned 618 passed and 1 skipped. Seven targeted cases failed against the `f6c7ab1` archive as expected. One earlier full run overlapped the local map symlink swap and failed the 65-unit spawner test. Both spawner cases and the full suite passed after the maps settled.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

The game, saves and main checkout's maps were untouched. The exporter read
the installed obstacle data and the replays read archived logs. Live combat
and input timing remain unverified.

### Review fixes against `d0e89b4`

The combat approach keeps its forward frontier while fallback movement can
still connect safely to its origin. If fallback turns beyond that connection,
a search from the attack positions keeps a frontier that can connect to the
hero's new cell on each slice. The three-hold budget and pending search
survive short combat interruptions. A route or a new target identity resets
the hold count. The optional failure-cache expansion was left for later.
Failures still retain exact endpoint keys. A reverse search that ends with
the hero away from its original start does not populate that cache.

#### Closed-loop and room projections

The two U-pocket fixtures use 50-unit pulses through HeuristicPolicy,
UnstickPolicy and Navigator. The baseline hit the 300-decision cap in both
fixtures. The wider pocket at budget 384 reached melee range with sight in
**52 decisions**, including one applied fallback move. The original pocket at
budget 32 reached melee range with sight in **56 decisions**, including eight
applied fallback moves. A separate regression checks that a fallback turn
switches to the reverse frontier once and sends later cell crossings to that
same search.

The SpikeCube fixture retained one search through 12 distant position
updates and started 12 searches for nearby updates. Both held exactly three
times. The 321 to 309 case retried the new exact target after the old search
exhausted and selected a route. The same-cell hero-movement case passed.

The 27 fixed-stride room projections matched the previous table's decisions
and arrival distances for all starts and strides. All arrived within 240
units with attack sight and zero fallback decisions. A_Combat11 had zero
simulated polygon collisions and a minimum guarded plate clearance of
112.02 units against the 110-unit routing radius.

#### Verification commands

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` returned 622 passed and 1 skipped. The targeted run used `python -m pytest -q -s tests/test_combat_approach.py -k 'fallback_movement_does_not_starve or short_interrupt or pending_reverse_search or trap_jitter or exhausted_search_does_not_poison or dataset_route_labels'` in the same environment and returned 9 passed. All four new cases failed on the worktree-local `d0e89b4` archive.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/projectile039/project.py` and `project15.py <40|50|65> A_Combat15` from the same directory used the existing worktree maps.
- `/opt/miniconda3/bin/conda run -n hades python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl --output runtime/pending039/validator` returned 494/578 routed combat opportunities, 243/404 routed blocked clearances, 167/179 grounded combat door approaches, 123/123 confirmed exits in range and zero dash-link plans. Per-room and aggregate counts matched the previous run.

#### Live032 replay audit

The audit used the same 85,971-line prefix, covering 53,715 eligible combat
decisions. It ran with
`PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python runtime/pending039/audit.py`
and repeated with `HADES_AUDIT_FREEZE=1`. The `d0e89b4` run set
`PYTHONPATH=runtime/pending039/baseline`.

| Attack or cast window | Eligible | Movement overrides before → after | Holds before → after |
|---|---:|---:|---:|
| Clear | 12,523 | 0 → 0 | 0 → 0 |
| Pit only | 848 | 0 → 0 | 0 → 0 |
| Projectile-passable obstacles only | 168 | 0 → 0 | 0 → 0 |
| Projectile blocker | 359 | 304 → 310 | 9 → 6 |

Search starts fell from 4,992 to 3,523. Total search holds rose from 517 to
538, including a decrease from 127 to 111 in A_Combat11. The longest
consecutive search hold was 3 decisions in both replays. The longest streak
with zero movement and an idle button was 10 decisions in both replays.

| Replay setting | All rooms p95 / max (ms) | A_Combat11 p95 / max (ms) |
|---|---:|---:|
| Baseline, default GC | 4.151 / 46.317 | 2.706 / 22.048 |
| Updated, default GC | 2.692 / 37.391 | 2.691 / 11.104 |
| Updated, frozen GC | 2.693 / 36.241 | 2.744 / 32.587 |

Replay decision costs include the audit hooks and vary with scheduling. The
updated labels matched across both GC settings with SHA-256
`0bec3b1442325f7ac441a52fbdf24b184f9d866946de5c04854d18f38170ff1b`.
The BC label test also passed with different clock behaviour.

Observation layout v4 is unchanged. The game process, installed files and
saves were untouched. The validator read installed geometry definitions and
wrote its results within the implementation worktree. Combat behaviour was
verified offline. No disagreement with the lead's review decisions.
