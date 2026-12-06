# 082: Rotate boats by earlier misses (073 P3)
Status: DONE (merged; Antigravity and Claude APPROVE at acf4acf). P3 open: a less-missed boat with a magma walk now beats a dry route to a missed boat (watch health in the first live boat room); no boat-specific refusal or stall test. Needs live confirmation.
Owner: Grok

## Goal
In Asphodel boat rooms, after a boat has been chosen and the hero failed to reach or use it, the next door attempt prefers a lit boat with fewer misses in this visit, as 073 already does for ordinary doors (`_door_by_misses`). A boat the agent keeps missing must not end the batch while another lit boat is reachable.

## Context
- `agent/macro/driver.py`: `_boat_choice` (about line 2168) sorts lit boats only by `door_score` and distance, so the same boat is picked every time. 073 added `_door_walk_failures[visit]`, `_door_by_misses` and `_record_door_miss` for ordinary doors; 077 added `record_door_refusal` and the close-retry radius, excluding boats (`known_boat`). Read handoffs 073 (Report and Round 2), 077 (both rounds) and 057 if present.
- Boats use `grid.boat_interactions` radii, `_boat_goal` pose checks and `_boat_press_poses`.
- Check whether boat misses are already recorded in `_door_walk_failures` (via `take_door` wrapping `_take_door`) and only the choice ignores them.

## Scope
- May edit: `agent/macro/driver.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/macro/house.py`, `agent/macro/mirror.py`, `agent/macro/house_route.py` (handoff 081). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (lit doors and their reward icons, positions, mapped geometry).
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- A test (fail before, pass after): two lit, reachable boats; after a miss on the higher-scored boat, the next `take_door` chooses the other one; after misses on both, it returns to the fewest-missed. Dry routes still come before lava-walk routes within the same miss count (or explain the order you chose).
- Existing boat, door and 073/077 tests pass.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean. Worktrees lack `runtime/geometry/B_*.json` (about 24 fewer tests than the main checkout); boat tests may need those, so say which ones you could not run.
- Commit on branch `fix/082-boat-rotation` only. Do not push.

## Report
Owner: Grok, branch `fix/082-boat-rotation` from 560b6c3. Not pushed.

### Cause
Boat misses were already recorded. `take_door` sets `_door_attempt` to the chosen door, including a boat, and `_record_door_miss` counts it in `_door_walk_failures` when the call returns nothing. `_boat_choice` never read that map, so it kept the higher-scored lit boat.

### Changes
- `agent/macro/driver.py`: `_boat_choice` groups lit boats by misses this visit, fewest first. Within one count the search is unchanged: a dry plan, then a crossing plan, and a magma walk only if nothing else in that count has a route. Score, then distance, still orders boats inside a count. A boat whose plan returns nothing is skipped, so a later count is tried. Close-retry rules for boats are unchanged.
- `tests/test_boat_rotation.py`: two lit boats. After a miss on the higher-scored one, the next `take_door` takes the other; once both have been missed it returns to the fewer misses. At the same count a dry route still beats a magma walk on the higher-scored boat. A magma walk with fewer misses is tried before a dry route with more.
- `docs/knowledge/room_geometry.md`: one sentence on that order.

### Tests before the change
- `test_a_missed_boat_yields_to_another_lit_boat` failed: every call chose `(900, 0)`.
- `test_dry_routes_precede_lava_walks_within_one_miss_count` failed on the second call: with one miss on the dry boat it still chose `((0, 400), False)` rather than the unmissed magma walk `((900, 0), True)`. The same-count dry-before-lava check already held.

### Verification
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 1307 passed, 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`: clean. `git diff --check`: clean.
- The 16 skips are the usual local extracts (`runtime/asphodel.jsonl`, live032 combat geometry, the agent3 bridge log, A_Story01). `test_live032_boat_choice_with_delayed_frames` (9) and `test_frame_582899_escapes_with_slowed_walks` need `runtime/asphodel.jsonl`, which is not in this worktree or the main checkout, so they were not run.
- `test_asphodel_boat_connectivity` reads the worktree geometry directory, not `HADES_TEST_RUNTIME`. With that directory pointed at the main checkout's geometry for one command: 24 passed, 1 xfailed (`B_Wrapping01`, the existing expected failure). B_Combat06 boat tests ran through `HADES_TEST_RUNTIME` and passed.

### Open
- Review not started. No live boat room has been watched.
