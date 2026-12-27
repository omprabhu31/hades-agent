# 275: out from under the armoured Pest's bombs
Status: IN REVIEW (with 274, on one branch)
Owner: Claude (lead)

## Goal
The armoured Pest of the Temple of Styx (`ThiefImpulseMineLayer`) throws bombs that come down where the hero stood. The agent is gone when they do.

## Context
- live117: 6 launches, 4 hits, 100 HP; live116: 12 launches, no hit (`runtime/analysis/275/bombs.py`). The policy did not know this enemy, and stood still through most of the flights.
- `GrenadierWeapon` (`EnemyProjectiles.sjson`): a lob, 25 damage, radius 410 by 0.85 across and 0.4 deep, with a warning decal on the ground where it lands. From the four hits: in the air for 0.06 s times the root of the distance (1.95, 1.36, 1.57 and 1.57 s at 1,066, 496, 679 and 679 units; within 0.03 s), at the place where he stood at the throw. A Pest throws twice, 0.2 s apart.
- One of the two throws from far away was in the picture but outside CueView's box for attacks; the policy does not learn of those.
- The mini-boss (`ThiefImpulseMineLayerMiniboss`) throws six at once in a fan; it is not covered, and none has been recorded.

## What it does
- `agent/policy/pest_bombs.py`: a bomb for each throw seen (`firedAgo` through CueView), with place and time. Nothing hidden is used.
- `_out_of_marks` in `heuristic.py` is the dodge of 274, now for any strikes of known place and time: keep the meant action if it costs no strike; else the heading, with a second leg, that costs least; a dash only if it saves enough (two strikes of Wrath, one bomb).
- A first try with the ring of a falling rock (`_RockZone`) as a ranged threat halved the hits only (27 of 36 to 14 of 47): the walk out dithered along the long side of the ellipse.

## Scope
`agent/policy/pest_bombs.py`, `agent/policy/heuristic.py`, `tests/test_pest_bombs.py`.

## Report
Model (`runtime/analysis/275/sim.py`): the whole policy, closed loop, on two real rooms, Pests that throw and walk away, 10 fights a row, all won.

| Room | Pests | HP a fight before | after | bombs that hit before | after | seconds before | after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D_Mini10 | one | 67.5 | 15.0 | 27 of 36 | 6 of 44 | 6.4 | 8.3 |
| D_Mini10 | two | 242.5 | 75.0 | 97 of 114 | 30 of 178 | 13.3 | 20.1 |
| D_Combat03 | one | 82.5 | 10.0 | 33 of 39 | 4 of 49 | 7.5 | 9.0 |
| D_Combat03 | two | 247.5 | 52.5 | 99 of 136 | 21 of 168 | 16.1 | 19.6 |

Not modelled: other enemies in the room.
