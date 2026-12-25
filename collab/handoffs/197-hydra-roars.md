# 197: the main Wavemaker's Roars: where the waves fly, volleys joined late, fans at the head
Status: IN REVIEW (branch on top of 196)
Owner: Claude (lead)

## Goal
Lose less HP to the main head's Roars: 105 of the 273 HP of live105's fight, 10 hits (handoff 195). Only what is drawn is used: the head's pose, its facing and its fire cues while it is in view.

## What was wrong (`runtime/analysis/196/roar.py`, live105)
1. **Direction.** The policy sent a wave along the head's facing. The logged deaths say otherwise: for the 143 shots of the Left and Right volleys (live101, live105) the wave flies along that facing with its vertical part times 0.65, 0.0 degrees off in the median, 0.1 at the 90th percentile. The facing itself is up to 12 degrees off, 170 units at 800. This settles what 184 left open ("the reading itself is not confirmed"): the squash applies to facing and fan together. The InsideOut volley (33 shots, median 5.9) turns as it fires and is less exact.
   Recorded Roar hits inside a wave's lane of 110 units: 44 of 47, before 39; within 80 units: 40, before 35.
2. **Volleys joined late.** If the opening pose was not in view, every shot was read as a slam and no wave was followed (3 hits at 26 to 28 s).
3. **Fans at the head.** Beside the head the waves hit 0.08 s after they leave. The policy waited for the fire cue, though the pose had been drawn for 1.1 s (3 hits).

## What changed (`agent/policy/heuristic.py`)
- `_HydraRoar.drawn`: the direction of the middle wave, used for the lane.
- Two cues of the main Wavemaker 0.12 to 0.45 s apart are a volley. A slam's cues are 0.07 or 0.55 s and more apart.
- `_hydra_due_roars`: from 0.22 s before the drawn pose ends, the fan counts as about to leave. Not for a pose first seen late, whose age is unknown.

## Check
Open-loop replay of live105: a dash in the last 0.4 s before 5 of the 10 hits, before 1; all three fans at the head are among them. Of the other five, three came from a head out of view (not helped by this) and two belong to a volley he walked into: one was in the air before he could know it, and the other he followed without a dash. Open loop: it shows what he would press, not what he would lose.

11 deliberate faults, all caught (one only after a test was added).

## Live check
In fights with a main Wavemaker (one of its four kinds): fans that hit within 250 units of the head, 3 of 10 hits in live105. Look for dashes 0.1 to 0.3 s before those launches. Revert the due Roars if he leaves the head without a fan following in more than 1 of 5.

## Later
Gated rows for the waves (`HydraRoarVolleyLeft`, `Right`): distance error 5 to 8 units, angle 0.1 degrees, so they should pass the log limits. That is what the heads out of view need. A clip check is due first.
