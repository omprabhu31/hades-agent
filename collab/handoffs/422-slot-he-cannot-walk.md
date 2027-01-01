# 422: a slot he cannot walk through
Status: IN REVIEW
Owner: Claude (lead)
## Goal
He does not stand in front of a slot his own step checks refuse while there is an open way round it.
## Why
live160, B_Combat02 (depth 18): one Wave-Maker, at full health for 247 s, took 427 HP and the run. He held all three casts and threw none: he stood some 950 units off, round (3480, 7350), and dodged. Every search gave the same walk, by (3488, 7262) and (3438, 7212), between an outline of the map and the lava. The search has that way open (exact edges, used as soon as a pot stands anywhere in the room); the step checks (105 units of guard, 10 units off the lava) let no heading on from there. The route was dropped within a few decisions, the failure kept all searches out within 150 units, he drifted off, and the same route came back. An open dry way lay to the left the whole time. The stall rules did not help: every hit starts them anew. The cast rules were not to blame, he was out of reach.
## Change
`agent/env/navigation.py`, `CombatApproach`, only in rooms with lava and not for bosses:
- A walk of more than one leg that ends in `_fallback` shuts the waypoint it was making for (`_shut_slot`): the next searches get it as a closed circle of 60 units. Such an end is not written down as a failure of the enemy, and the failures so far are forgotten.
- A waypoint that begins four new routes without being reached is shut too (`_note_slot`; dodges end a route without `_fallback`).
- If no way is found with it shut, it opens again, for the rest of the visit for good (`_open_slots`), and all is as before.
- Only the searches use these circles, never the step checks. Another visit forgets them.
## Checks
- Replay of the recorded looks (`runtime/analysis/422/search.py`, `legs.py`): 24 searches by the slot in 75 s before.
- Closed loop, the recorded enemy and a hero moved by his own orders over the map (`422/loop.py START SECONDS OFF`), seconds until he is in reach: before none in 45, 14.3, 37.1, 37.8; now 14.8, 7.0, 3.3, 4.7 (and 6.9 from a fifth start). The loop has no blows, and the enemy does not react to him.
- `tests/test_spawner_approach.py`, same room, still enemies: 61.5 s with 85 taps before, 2.9 s without a tap now. The test of those taps now switches the rule off.
- `tests/test_slot_way_round.py` (11). Planted faults: twelve, all caught (`422/mutate.sh`).
## Live check
Visits of 60 s or more to a `B_` room with few enemies left: look whether he stood before a slot. Revert if he walks to and fro between two ways, or if a way round costs more than 40 HP in lava.
