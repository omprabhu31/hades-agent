# 198: Walk away from a pose off the mapped floor (live106's stall)
Status: DONE (merged 2026-12-25; not yet live)
Owner: Claude (lead)
## Goal
A character or door walk that starts beside an island's edge no longer ends a session.
## Context
- live106 (`22d2e25`, seed 111) ended after 20 of 100 minutes in B_Combat06 (depth 19). Thanatos keeps the exits locked until he is spoken to. After the contest he moved across the lava, and the hero stood 68 units outside the walkable cells of the map, with no mapped polygon touching him.
- From there `planner.plan` returned None for Thanatos and every door. The wide searches had no cell to start from; the narrow one had, but led nowhere. All 12 approaches failed on the spot and the 240 s watchdog fired.
- A checked step of 68 units back to the floor exists, and from its end there is a route to Thanatos. Only walks to blocking pickups asked for that step, and only when no search could start.
- The recovery then failed as well: macOS Vision read the pause menu's title as "P" and "AUSED", so the menu was never recognised, although "CONTINUE" and "GIVE UP" were read correctly.
## Changes
- `agent/macro/driver.py`: `_walk_geometry(recover_off_floor=True)`: when no route is found and the start is off the walkable cells, take the existing guarded step back (`_leave_pickup_clearance`: no lava, pit, wall or drawn hazard on the way) once, then plan again. Used by `talk_to` and by door walks, not by boat rides. Pickup rings are unchanged.
- `scripts/stall_recovery.py`: the title may also read "AUSED"; "CONTINUE" must still be there, and no confirmation dialog.
## Verification
- `tests/test_off_floor_start.py` (synthetic nook with the real walking code, and the recorded pose on the extracted map), `tests/test_stall_recovery.py` (`split_title`, with Vision's own reading). Two archived screenshots of live106's menu now give the Give Up button.
- Not played live.
## Live check
No 240 s stall whose start pose is off the mapped floor. A stall recovery that reaches the pause menu gets to the House.

## Reviews
**Antigravity (`92dbeb5`): merge after fixes. All taken:** the step back now ends when the caller has what it wanted (a prompt, a dialogue, open exits); it takes at most 3 s; within 300 units of a door there is none, because it could lead him away from a door he can use; tests for the ten faults that survived.

**Codex (`92dbeb5`): merge after fixes.** Its door case (145 units from the door, the step back used up the time) is covered by the 300 units and 3 s above. Taken: "AUSED" counts only with a "P" before it on the same line.
