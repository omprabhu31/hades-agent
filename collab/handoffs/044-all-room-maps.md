# 044: Planner maps for every room, built from game data
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Every Tartarus room (and every Asphodel room, already done in 043) has a prepared planner map, built from the installed game files alone. This means a room the agent has never logged still gets walls, gaps, door anchors and validated dash crossings.

## Context
- **The stall.** In live032m (2026-11-29) the run stood 240 s in A_Combat08B at depth 12:
  - no prepared map exists for that room (`runtime/geometry` has maps only for the rooms seen in live029/030, built by `scripts/validate_walk_planner.py` from logs);
  - the door lay across a chasm;
  - the legacy dashes need a landing already recorded in the logs.

  The lead dashed across by hand: `up_left` from (4656, 8093) landed at (4361, 7946).
- **What 043 already does.** It builds the 25 Asphodel maps from static data: `python -m scripts.validate_walk_planner --asphodel`, which writes to runtime/geometry. It also adds validated lava crossings: a dash whose landing span (225-420 units, clear by HERO_RADIUS) is dry.
- **What to do here:**
  - extend static building to Tartarus (A_*), Elysium (C_*) and the Styx (D_*) rooms where the map files allow;
  - include door anchors (from the room data and obstacle files) and alignment landmarks, so `grid.alignment` works without logs;
  - add gap (pit) crossings validated the same way as lava crossings: the landing span lies on mapped floor, clear of pits by HERO_RADIUS, with the takeoff on floor;
  - keep the log-derived extras (observed door anchors, dash links) when logs are given, and merge them.
- **Background:** docs/knowledge/room_geometry.md, handoffs 030, 038, 039 and 043; agent/macro/planner.py; scripts/room_geometry.py; scripts/validate_walk_planner.py.
- **Hard rule 5:** map geometry is static, visible terrain. Fine.

## Scope
- **May edit:** scripts/room_geometry.py, scripts/validate_walk_planner.py, agent/macro/planner.py (crossing logic only, without changing behaviour for existing maps unless that is needed and argued), docs/knowledge/room_geometry.md, tests/.
- **Must not touch:** agent/policy/heuristic.py (another task is editing it), mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/, or game files.
  - No home paths in committed files.
  - Write all outputs to a worktree-local directory; never rewrite the main checkout's runtime/geometry.

## Acceptance criteria
- **Build command:** one command builds maps for every combat, mini-boss, boss, story and shop room in A, B, C and D, from game files alone. Report the counts per biome, and any rooms that fail, with the reason.
- **A_Combat08B:** the map plans a route, with a validated dash, from the logged stall position (4806, 8017) (live032.jsonl, last A_Combat08B frames, depth 12) to its lit door (4186, 7617).
- **Parity:** for the 28 log-built Tartarus rooms, the static maps agree with the log-built ones. Run the validator on live029, live030 and live032; nothing regresses: confirmed exits in range, routed opportunities.
- **Connectivity sweep:** every authored entrance reaches every exit door by walking, or with at most two validated crossings. List the exceptions.
- **Checks:** pytest and pyflakes are clean.

## Report
(Codex fills in.)
