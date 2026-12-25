# 212: off a closed ledge under fire
Status: IN PROGRESS
Owner: Claude (lead)
## Goal
He no longer stands on a closed ledge until he dies because the enemies across the lava never stop shooting.
## Context
- live109, B_Combat05 (depth 19), three elite Spreaders: he stood at (4718, 7492) for 30 s with no movement and no button, lost 90 HP and a Death Defiance, and died there. Every walk from that spot is vetoed by the lava guard.
- 179's rule (`_leave_ledge` in `agent/policy/heuristic.py`) knows the way off (one dash down over a low obstacle) on every one of those decisions. It never ran: `_drawn_stuck_threat` counts any drawn shot or windup as a reason to wait, and Spreaders always have one drawn.
- Not caused by 207: no hold or search was active (replay of the logged frames).
## Change
- After `_LEDGE_FIRE_SECONDS` (6 s) without a step, drawn shots and windups no longer block the rule. Circles, beams, waves, lightning, blasts and lava contact still do.
- Such a dash waits until its landing span is clear of the drawn shots. A try begun under fire goes on under fire.
## Scope
`agent/policy/heuristic.py`, `tests/test_ledge_exit.py`.
## Evidence
Open-loop replay of all Asphodel combat decisions, old against new: live109 2 of 4,336 differ, live108 3 of 12,869, live107 0 of 12,030. All five are at long stands (B_Combat05 as above, 8 s into the stand; B_Combat21 in live108, a 17 s stand). The replay cannot show where he would have gone next.
## Live check
Stands of 6 s or more in Asphodel fights that lose HP: none on a closed ledge past about 10 s. Revert if such a dash lands in lava twice.
