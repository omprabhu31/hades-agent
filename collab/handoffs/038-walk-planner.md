# 038: Walk planner on the room geometry
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium), in its own worktree and branch `038-walk-planner`

## Goal
Out-of-combat walks (to the reward, the door, pickups, fountains) go round walls, corners, stones and tables instead of walking into them, and cross gaps with a dash when that is the way through. The user (2026-11-28) called the pathfinding round walls, corners, stones and tables "atrocious" and noted that gap dashes are used in combat but not after it. Offline implementation and offline validation only; the lead runs it live later.

## Context
- Read `AGENTS.md` (hard rules), `collab/handoffs/030-room-geometry.md` and `docs/knowledge/room_geometry.md` (what the parser gives and its limits), `collab/STATUS.md` rows 029 and 030.
- Parser: `scripts/room_geometry.py` (signed off by Antigravity and Grok). It reads `Content/macOS/Maps/<Room>.thing_bin` and `Content/Game/Obstacles/*.sjson` from the local game install (read only) into blocking polygons in bridge world coordinates, plus `elevated_polygons`, after door alignment. In combat rooms 1.17% of logged hero samples overlap a blocker (70% of those at room exits, 2% dashes, 27% unexplained). Pots, lava and traps are not in the export; they come live from the bridge obs (trap and pot rows). The A_Combat08A gap has no proven polygon marker.
- Rule 5: walls, pillars, pits and gaps are drawn on screen, so static geometry may be planner input. Hidden values (unused spawn points, triggers, reward tables) may not. Geometry is extracted at run time from the user's own install into `runtime/geometry/` (git-ignored); never commit it.
- Current walking (`agent/macro/driver.py`): `walk_to` (pulsed straight walk with trap guard `_off_traps` using `guard_step(speed)`, stall sidesteps), `walk_planned` (trail-first, then ring points round the target), `_walk_trail`, `walk_with_detours`, `take_door`, `dash_towards`, `_known_landing`; `agent/macro/walkgraph.py` (walk graph from logged positions, `runtime/door_routes.json`). Do not regress the measured walk_to constants (`pulse_seconds`, `guard_step`, `walk_reach`, `MIN_PRESS_S`): they come from live031 and were signed off.
- Logs for validation: `runtime/logs/live0*.jsonl` (0.3-1.7 GB each; stream, memory well under 4 GB). Rooms where the agent got stuck: A_Combat08A (door across a gap), A_Combat07, A_Combat24.

## What to do
1. A planner module (e.g. `agent/macro/planner.py`): an occupancy grid or visibility graph from the room's blocking polygons inflated by the hero's radius, plus live pot and trap rows from the obs; A* (or similar) from hero to target; a path simplified into waypoints that `walk_to` can follow. Unknown room or no geometry: fall back to the current behaviour unchanged.
2. Dash edges: where the logs show dashes that crossed areas no walk could (gaps), learn dash edges per room from logged dash start/end positions (the walk graph already records trails); the planner may use one when no walking path exists or it is much shorter, and the macro then calls the existing dash path. Do not invent gap geometry the logs do not support.
3. Wire it into `walk_planned` / `take_door` / pickup walks with the least change; trail-first can stay where a recorded trail exists if it is better, your call with evidence.
4. Offline validation: for every logged out-of-combat walk in live029/live030 (combat rooms first), plan from the logged start to the logged target and report: share with a path found, share whose straight line crossed a blocker while the plan does not, and whether logged successful trails lie inside the planner's free space. Also report the three stuck rooms individually, with a PNG under `runtime/geometry/` showing blockers, the old logged track and the new plan.
5. Elevated polygons, attachments, and the door-exit overlaps (70% of the 1.17%) must not make doors unreachable: test that every logged door in those rooms is reachable from the room's logged spawn.

## Scope
- May edit or create: `agent/macro/planner.py` (new), `agent/macro/driver.py`, `agent/macro/walkgraph.py`, `scripts/room_geometry.py` (only additions needed to load geometry at run time; keep its CLI and tests passing), a new offline validation script under `scripts/`, tests under `tests/`, `docs/knowledge/` notes.
- Must not touch: `agent/policy/*`, `agent/env/*`, `mod/*` (another agent owns them now), `agent/runs.py`, `scripts/run_agent.py` beyond a minimal hook if unavoidable (say so in the report), `AGENTS.md`, `collab/STATUS.md`, `collab/handoffs/017*`. Append to `collab/LOG.md` only at the end, one entry.
- No game launch, no input to the game, no mod install, no network. Never touch saves. Game install read only; never commit game files, logs or derived geometry. No absolute home paths in committed files; build the install path the way `scripts/room_geometry.py` does.
- No new dependencies unless pinned in `environment.yml` and justified.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests` clean.
- Tests on synthetic geometry (built in the test, never game files): a path round an L-shaped wall, round a table between hero and door, through a corridor narrower than the unsafe inflation fails over to the fallback, a dash edge used across a synthetic gap, live trap and pot rows avoided, planner absent leaves walk_to calls identical to today.
- Planning time per call well under 50 ms on the largest combat room (report the measured time).
- Commit on branch `038-walk-planner` in your worktree. Do not merge to main.

## Report
Fill in below: what changed (files, commits), the offline validation numbers with the commands that produced them, the three stuck rooms, timings, test results, what needs live validation.
