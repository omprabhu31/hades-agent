# 057: Reach the exits of Asphodel's B_Combat06 after the fight
Status: DONE
Owner: Codex

## Goal
After clearing B_Combat06 (Asphodel), the agent must walk from where the fight left it to a lit exit door and leave, instead of standing still until the 240 s out-of-combat watchdog stops the run.

## Evidence (session 056, ppo-v12b-c3, 2026-12-05)
- First ever visit to B_Combat06 (no earlier run record has it). Depth 17, cleared by the learned policy, a consumable collected, then `take_door` returned None three times ("door None" x3) and the watchdog stopped the run: `stuck in ('B_Combat06', 17, None, (), False, 0, 2) for 240 s out of combat`.
- Final observation: hero at (4379, 6318.7); two lit doors west, 519107 StackUpgrade at (2694.1, 5792.3) and 519111 RoomRewardMaxHealthDrop at (1994.2, 6146.5); all GasTrapPassive traps disabled; no pickups or interactables; `exitsUnlocked: true`.
- After the fight the hero walked roughly (4947, 6919) -> (4646, 6599) -> (4516, 6282) and then stayed near (4380, 6313) / (4440, 6283) for the rest of the visit (over 20,000 observation frames).
- Screenshot after the stop: Zagreus on the north-west tip of the eastern rock island, facing a magma channel that separates it from the western floor where the doors are.
- Evidence files in the main checkout's git-ignored `runtime/`: `analysis/bc06-056-obs.jsonl` (21,155 bridge lines for B_Combat06; each line is a log prefix then JSON whose `d.obs` holds `room`, `hero`, `doors`, `traps`, `enemies`, `pickups`), `analysis/bc06-056-stuck.png`, the walk map `geometry/B_Combat06.json`, the door-route cache `door_routes.json`, and the run log `logs/ppo-v12b-c3.txt`. The lead gives the absolute path of the main checkout in your task message.

## Context
- `agent/macro/driver.py` `take_door` (line ~2025), `_walk_geometry`, `dash_towards`, `allows_geometry_gap_dash`; `agent/macro/planner.py` (lava and gap handling); task 043 (Asphodel lava) and 044 were the earlier lava and gap work.
- Previous Asphodel runs reached depth 20 (B_MiniBoss01), so most Asphodel exits work.

## Hard rules (repeat)
- Visible information only: positions, drawn hazards, door icons. No hidden values.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it (the game is open and idle; the lead drives it).
- No absolute home paths in committed files.

## Scope
May edit: `agent/macro/driver.py`, `agent/macro/planner.py`, `agent/macro/walkgraph.py`, the geometry tooling under `agent/` or `scripts/` if the B_Combat06 map itself is wrong, tests under `tests/`.
Must not touch: `mod/`, `agent/policy/`, `agent/learn/`, saves, the game, files under the main checkout's `runtime/` (read only; if a regenerated geometry file is needed, put the generator change in code and say exactly what the lead must run).

## Task
1. Establish from the evidence why `take_door` found no route from (4379, 6318.7): is the eastern island truly cut off on foot (then the game expects a magma crossing or a dash, as a human would do), is the map wrong, or is the route refused by a planner rule? Show it with the geometry file.
2. Fix it in the general mechanism (not a hard-coded B_Combat06 waypoint unless the evidence shows nothing general works, and then say why), keeping all earlier reviewed lava, gap and trap rules. A short magma crossing that a human would make is acceptable if it is the only way; keep its damage exposure minimal and explain the choice.
3. Tests that replay the final position against the real B_Combat06 geometry (skip cleanly without `runtime/`) and show a route to a lit door.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (skips expected in a worktree without runtime/; also run the new tests with the main checkout's runtime available and report the result).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/057-bc06-door-route` only. Fill in the Report below.

## Report
- Cause. The 3x run logged three `door None` results before the 240 s watchdog. The recorded final position at (4379, 6318.7) is dry but lies in the bank clearance raster. Using the live visible obstacle zones and the B_Combat06 geometry, neither lit boat has a dry route from there. The existing crossing search does find a route to each boat with one dash from (4487.5, 6237.5) towards (4219.2, 6103.3), over about 120 world units of mapped magma. The full landing window is dry. The door-route cache has no entry for this room. This is an execution stall: the existing 3x speed makes the minimum guarded walking pulse reach too far into lava on the approach to the launch. A delayed-frame replay at 3x reproduced `take_door` returning None with the old speed behaviour.
- Change. `agent/macro/driver.py` runs mapped boat approaches that require a lava crossing at 1x during accelerated training and restores the original speed before interacting or leaving the approach. The existing route preference and live clearance checks still apply. The B_Combat06 replay uses one dash and keeps every walking sample dry. `tests/test_bc06_door_route.py` tests the dry-route failure, the delayed-frame crossing at both speeds, and speed restoration on a failed walk. `tests/test_macro_walk_detours.py` gives the shared simulator configurable movement headings and speed.
- Verification. `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` reported 1029 passed and 19 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` were clean. With `HADES_TEST_RUNTIME` pointing at the main checkout's runtime directory, `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc06_door_route.py` reported 4 passed.
- Lead follow-up. After independent review and integration, replay the live exit from the current B_Combat06 bank if still available. Check that the hero crosses and leaves via a lit boat and that training returns to 3x. Use the existing geometry export. Live movement, speed changes and the room transition remain unverified.
