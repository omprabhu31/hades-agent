# 073: Exit door never reached from a pit-edge ledge (A_Combat11), ending the batch
Status: DONE (awaiting review)
Owner: Claude subagent (Codex out of usage until 15:24 UTC)

## Goal
After combat, the agent must reach a lit exit door from wherever combat left the hero, including a ledge or peninsula where the straight line to the door crosses a pit. A room where the door walk keeps failing must not end a live batch (user rule: one stuck room must not waste a session).

## Context
- live070b (2026-12-06, run dir `runs/20261206T140111Z-heuristic-live070b`, observation log `runtime/logs/live070b.jsonl`, batch log `runtime/batch_live070b.log`):
  - Episode 52, A_Combat11 (Tartarus, depth 12), cleared at 14:46:34 UTC. The GiftDrop reward was collected. Then `macro.take_door` returned None three times (`door None` in the batch log, printed at `scripts/run_agent.py:1005`), and the stall guard stopped the batch after 240 s: `stuck in ('A_Combat11', 12, None, (), False, 0, 2) for 240 s out of combat; stopping` (`scripts/run_agent.py:613`).
  - Two lit doors: Shop at (3099.6, 7636.9) and RoomRewardMaxHealthDrop at (3645.7, 7363.4). `room.exitsUnlocked` was true. There were no enemies, pickups or screens.
  - The hero sat between (3795, 8341) and (3944, 8405), walking a short way and coming back, for the whole 240 s.
  - The screenshot `runtime/analysis/073/screen_stuck.png` shows the hero on the tip of a stone ledge with a Styx blood pit on two sides. The doors are beyond the pit to the north-west, so the route has to go back along the ledge first.
  - Evidence extract: `runtime/analysis/073/ac11_live070b.jsonl` (9,631 A_Combat11 obs lines). Room geometry: `runtime/geometry/A_Combat11.json`.
- Read: `agent/macro/driver.py` (`take_door`, walk helpers), the walk planner in `agent/env/planner.py` / `agent/env/navigation.py`, `scripts/run_agent.py` (door failures, `MAX_DOOR_FAILURES`, `ROOM_STALL_S`), `scripts/validate_walk_planner.py` (offline planner check against geometry), and handoffs 042 and 060 (door use and post-boss stairs).

## Scope
- May edit: `agent/macro/*.py`, `agent/env/planner.py`, `agent/env/navigation.py`, `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game, send it input or install the mod.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (positions, mapped geometry, doors shown). Hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Explain from the evidence and the geometry why `take_door` fails from that pose: no planned route, a route vetoed by a guard, a stuck-detection loop, or something else. Give numbers.
- Fix it so that a door walk from that pose (and similar ledge poses) reaches a door. If a room's door walk still fails after the retries, fall back to something that keeps the session alive, without unsafe input (for example re-plan from a different start, walk back to the room entry, or retry with a relaxed guard), and only stop as a last resort.
- A test using the A_Combat11 geometry and the stuck pose (skip cleanly when `runtime/` data is absent, as other runtime tests do). It must fail on main and pass after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/073-door-from-ledge` only. Do not push.

## Report
Owner: Claude subagent, branch `fix/073-door-from-ledge` (commit f8a693c, not pushed).

### Cause: no planned route (the search box), then retries that repeated the same failure
- The last out-of-combat observation puts the hero at (3823.1, 8340.9), cell (152, 333). That cell is in the planner's clearance band and in the solid raster (the ledge tip is 15.5 units from a pit polygon and 30.9 from an impassable oval). The start snap works: the nearest free cell (3837.5, 8387.5), 49 units away, passes `walk_clear`.
- From there the floor is one enclosed component of 3,694 free cells. It reaches cells within 85 units of each door (8 goal cells with sight per door), but the shortest way goes east round the pit: 93 cells to the RoomRewardMaxHealthDrop door and 111 to the Shop, reaching column 193 (x = 4812 to 4838).
- `RoomGrid._plan` bounds A* to the endpoints' box plus `SEARCH_PAD` = 32 cells. For the HealthDrop door that is columns 113 to 185 and for the Shop 91 to 185. The route needs column 193, so every cascade variant (plain, narrow, tight, static gaps) returned None, with or without the 17 pot zones. This was checked offline with the A_Combat11 map and the logged observation.
- `_walk_geometry` then cached the target as failed for the visit, so the second and third `take_door` calls skipped the planner and went straight to the legacy fallbacks (a straight walk, dashes towards the door, walkgraph, detours, ring points, recorded routes). Those all head north-west into the pit, which matches the hero's 495 s of short walks out and back between (3795, 8341) and (3944, 8405). Each call took about 80 s, so three calls used up the 240 s stall window.

### Changes
- `agent/macro/planner.py`: if the bounded cascade finds nothing, `plan()` runs it again over the room box (`room_extent`, the cell bounds of the raster and polygons plus 2). That search stays on enclosed floor only: `room_exterior` flood-fills the free cells joined to the box's edge and treats them as blocked, so a map with an open edge gets no route instead of a false one round the outside. It is capped at `ROOM_SEARCH_EXPANSIONS` = 60,000. Plans the bounded search already found are unchanged, because the first cascade is the same as before. Combat searches (`combat_search`, `_combat_route`) are not changed.
- `agent/macro/driver.py`: `take_door` now wraps `_take_door` and counts a door it chose but did not reach in `_door_walk_failures[visit]` (reset in `new_visit`). On a later call in the same visit it (1) clears that room's `_geometry_failures`, so it plans afresh from the new pose; (2) picks the lit door with the fewest misses, then choose_door's order (`_door_by_misses`); (3) if the geometry approach fails again, walks back towards the map's `starts`/`entrances` with `_walk_geometry(retry=True)` and then plans to the door from there (`_door_via_room_start`). Boats and the post-boss early exit are excluded. All of this is walking only, with no new kind of input.
- `scripts/run_agent.py`: `DOOR_ATTEMPT_S = ROOM_STALL_S / 4` (60 s) caps each `take_door` budget, so about four differently planned attempts fit before the 240 s stall guard. `MAX_DOOR_FAILURES` and the stall guard are still the last resort.
- Tests: `tests/test_door_from_ledge.py` (new). It checks the logged pose; that the bounded search fails while `plan` returns a walk-only route that crosses column 185 and arrives with sight; that the room search is bounded; a `take_door` replay in a fake world that stops the hero at the mapped walls and pits (it presses within 120 units of a lit door and never crosses a polygon); and the retry order. It skips when `runtime/` data is absent. `tests/test_macro_walk_detours.py`: the runner helper lifts the new cap by default, so the four window-accounting tests still check the full remaining window, and a new test checks the 60 s cap and that a failed attempt is retried without stopping.
- `docs/knowledge/room_geometry.md`: one note on the wider search and the door retries.

### Verification
- On main's planner (HEAD `agent/macro/planner.py` restored temporarily): `test_take_door_from_the_ledge` fails (`take_door` returns None). The two tests of the new planner API fail with AttributeError. On main's `run_agent.py`, the cap test would get 240, not 60.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 1267 passed, 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean. `git diff --check`: clean.
- Offline, from the stuck pose: the HealthDrop route takes 0.010 s to plan and the Shop route 0.058 s. In the walls-and-pits fake world at 1x (540 units/s), the HealthDrop walk arrives 100 units from the door after 6.42 game s. The Shop walk stalls at (4815, 8512) on a zig-zag step that clips a polygon, but the fake world has no wall sliding and the Shop is not the chosen door.
- Offline sample of 976 out-of-combat door plans from `runtime/logs/live070b.jsonl`: 36 newly routed (all A_Combat11), none slower than 0.2 s. The 82 that still return None are B_Combat02, B_Combat05 and B_Intro (boat or lava approaches that use their own targets) and A_PostBoss01 (the stairs use the region-exit approach). Those rooms were not changed.

### What the next live session must check
- In a Tartarus room where combat ends on a ledge or peninsula (A_Combat11 in particular), the batch log shows `door <reward>` and not `door None`, and the clip shows the hero walking round the pit.
- If `door None` appears, the next attempt should head for the other lit door or back towards the room entry, not repeat the same walk. Each attempt should last no more than about 60 s.
- The door geometry walk is still capped at 10 s (`limit = left(10.0)` in `_take_door`). The A_Combat11 route (about 3,400 units) took 6.4 game s at 1x in the fake world. A longer route, or one slowed by confirmed steps near traps, could be cut short, but the next attempt plans again from where the hero stopped.

### Open issues
- The fake world stops the hero at a polygon instead of letting him slide along it, so only the chosen door's walk is end-to-end tested. Wall contact in the real game may differ.
- The room-wide search only helps where the map's walls and pits enclose the floor. A room with an open map edge gets the old behaviour (no route) and relies on the retries.
- Door rotation can take a lower-value door after a single miss on the preferred one. That is deliberate: leaving the room matters more than the reward.

### Round 2 (lead, after Antigravity review of 3df02ff)

- P2 fixed: the walk back to the room start no longer runs at the post-boss stairs (a refused stairs press makes `early_exit` false, and the stairs' anchor is in solid tiles, so the walk always fails), and no longer runs after a door walk that gained 50 units or more towards the door before its 10 s cap. The next attempt plans again from the new pose instead.
- P3 fixed: a walk back towards a start that moved the hero less than 50 units skips that start's door leg (it would repeat the failed plan from the same pose).
- P3 fixed by 082 (merged): `_boat_choice` rotates boats by earlier misses.
- Tests: `test_no_walk_back_after_headway_towards_the_door`, `test_no_walk_back_from_the_post_boss_stairs` and `test_a_walk_back_that_went_nowhere_skips_its_door_leg` fail on 3df02ff and pass after. Full suite 1,270 passed, 16 skipped; pyflakes and `git diff --check` clean.
