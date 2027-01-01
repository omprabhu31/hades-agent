# 422: a slot he cannot walk through
Status: DONE (merged 2027-01-01)
Owner: Claude (lead)
## Goal
He does not stand in front of a slot his own step checks refuse while there is an open way round it.
## Why
live160, B_Combat02 (depth 18): one Wave-Maker, at full health for 247 s, took 427 HP and the run. He held all three casts and threw none: he stood some 950 units off, round (3480, 7350), and dodged. Every search gave the same walk, by (3488, 7262) and (3438, 7212), between an outline of the map and the lava. The search has that way open (exact edges, used as soon as a pot stands anywhere in the room); the step checks (105 units of guard, 10 units off the lava) let no heading on from there. The route was dropped within a few decisions, the failure kept all searches out within 150 units, he drifted off, and the same route came back. An open dry way lay to the left the whole time. The stall rules did not help: every hit starts them anew. The cast rules were not to blame, he was out of reach.
## Change
`agent/env/navigation.py`, `CombatApproach`, only in rooms with lava and not for bosses; all of it kept by enemy and visit:
- A walk of more than one leg that is given up for want of a step towards its next waypoint shuts that waypoint (`_fallback(slot=True)`, `_shut_slot`): the next searches go round it, in a circle of up to 60 units that always leaves him outside. Such an end is not written down as a failure of the enemy, and that enemy's failures so far are forgotten. An end at a takeoff, before a pot, trap or splash, or by a spent allowance shuts nothing.
- A waypoint that begins four new routes without being reached, and without him coming 50 units nearer, is shut too (`_note_slot`; dodges end a route without `_fallback`).
- If a search ends with no way round, the slot opens again, for the rest of the visit for good, with 16 search slices kept for the old way (`_open_slots`).
- Only the searches use these circles, never the step checks. They do not switch the search to exact edges (`combat_search(narrow=...)`), so a room without pots keeps its routes.
- The labels for behaviour cloning in `B_` rooms change with it.
## Checks
- Replay of the recorded looks (`runtime/analysis/422/search.py`, `legs.py`): 24 searches by the slot in 75 s before.
- Closed loop, the recorded enemy and a hero moved by his own orders over the map (`422/loop.py START SECONDS OFF`), seconds until he is in reach (clear line and within sword or cast reach). Start 15, offset 0: 10.7 before, 4.7 now; 15/1: none in 40, now 4.8; 60/0: 36.0, now 2.1; 120/1: 36.8, now 4.2; 200/0: none in 30, now 6.3. No lava in any. The loop has no blows, and the enemy does not react to him. The figures first given to the reviewers came from a loop with wrong action codes.
- `tests/test_spawner_approach.py`, same room, still enemies: 61 s with 85 taps before, 2.9 s without a tap now. The test of those taps now switches the rule off.
- `tests/test_slot_way_round.py` (22). Planted faults (`422/mutate2.sh`): 18 of 19 caught; the one left, a restart when the slots change, is also brought about by the changed zones.
- Related test files: 226 passed.
## Reviews
Codex and Claude, of bd19a88a: slots opened for good when he stood inside the circle; rooms without pots switched to exact edges; a used-up allowance taken for "no way round"; a reopened slot kept in a widened search; takeoffs and hazards blamed on waypoints; wrong action codes in the loop. All fixed by the lead and tested, not reviewed again.
Known limit: right on the slot no step at all is allowed, and there the rule opens it again and all is as before.
## Live check
Visits of 60 s or more to a `B_` room with few enemies left: look whether he stood before a slot. Revert if he walks to and fro between two ways, or if a way round costs more than 40 HP in lava.
