# 082: Rotate boats by earlier misses (073 P3)
Status: OPEN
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
(owner fills in)
