# 273: Wretched Pests' mines close no way
Status: IN REVIEW
Owner: Claude (lead)

## Goal
He walks through the mines of a Wretched Pest (`ThiefMineLayer`) and loses little to them.

## Context
- live117, RoomOpening at depth 1 (game time 5302 to 5580): one Pest stood 870 units west of him and tossed 366 mines (`BloodMine`) between them. He stood by the east wall for over four minutes, lost 185 HP and a Death Defiance, and the lead ended the session.
- A mine was a zone nobody may enter, lit or not: 300 by 174 units in `planner.fuse_zones` and 450 round in `walkgraph.hazard_zones`. But an unlit one is harmless: it lights when he comes within 225 units, blows a second later for 5 HP, and goes after 15 s (`EnemyData.lua`, `MineAI`).
- Seen in the logs (`runtime/analysis/273m/mines.py`): lit to gone 0.90 to 1.00 s in live114 to live117, bar one mine that came into the picture late.
- `ImpulseMine` (the armoured Pest's) has never been seen as a row in these four logs; it stays as it was. The 100 HP lost to `ThiefImpulseMineLayer` in live117 were thrown bombs (`GrenadierWeapon`), another matter.

## Change
- `walkgraph.small_mine`: a `BloodMine`, lit or not, is no zone for walks, routes, swings or casts.
- `_out_of_mines` (policy): in the blast of a mine seen to light 0.70 s ago he dashes, first the way he is walking, else away from it, so that the safe part of the dash covers the blow. Before, he dashed away the moment a mine was lit, which took him back and left the dash recharging at the blow. A dash still avoids landing in a lit mine's blast if another heading is free.
- The clock starts when he sees the mine lit (the drawn flash), so nothing hidden is used.

## Acceptance criteria
- `273m/sim.py 10`: the whole policy against one or two Pests that stand still or walk away, in three real rooms, ten mines down at the start (a pessimistic start).
- Tests, whole suite, pyflakes; two reviews.

## Report
The model, 10 fights a row and 90 in all (a dash safe 0.05 to 0.29 s after its decision):

| Room | Pests | HP a fight before | after | seconds before | after |
| --- | --- | ---: | ---: | ---: | ---: |
| RoomOpening | one, still | 13.5 | 3.0 | 12.9 | 2.3 |
| RoomOpening | one, walks away | 10.0 | 3.0 | 10.1 | 3.2 |
| RoomOpening | two | 40.0 | 1.0 | 26.6 | 5.0 |
| A_Combat10 | one, still | 6.0 | 2.5 | 4.2 | 2.0 |
| A_Combat10 | one, walks away | 6.0 | 1.0 | 5.4 | 2.6 |
| A_Combat10 | two | 4.0 | 0.5 | 14.6 | 4.3 |
| A_Combat13 | one, still | 4.0 | 0.5 | 9.3 | 2.2 |
| A_Combat13 | one, walks away | 5.0 | 0.0 | 11.7 | 3.1 |
| A_Combat13 | two | 14.5 | 0.5 | 21.2 | 6.4 |

Fights won within 60 s: 88 of 90 before, 90 of 90 after.

Not modelled: other enemies in the room, the walk guard at input time (`navigation.py`), which also no longer stops for these mines. Six older tests that used a small mine as their example of a blast now use another one; one of them (the dash out of unmapped lava) lost its case of an elliptical unlit blast.
