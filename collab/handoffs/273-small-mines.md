# 273: Wretched Pests' mines close no way
Status: DONE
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
- `_out_of_mines` (policy): in the blast of a mine seen to light 0.65 s ago (0.70 s before the reviews) he dashes, first the way he is walking, else away from it, by the checks of `_safe_dash` (walls, pits, shots, landings), and only when no other attack asks for the dash, so that the safe part of the dash covers the blow. Before, he dashed away the moment a mine was lit, which took him back and left the dash recharging at the blow. A dash still avoids landing in a lit mine's blast if another heading is free.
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

## Reviews
Antigravity and Grok, both on `80c6287d`: merge after fixes. Both found the first fault below.

- Fixed: with no shot in the air the dash was checked against no wall or pit. It now goes through `_safe_dash`. If walls leave no way, he still dashes where no pit, plate, lit mine or shot is, because the dash protects him on the spot too; else he takes the 5 HP.
- Fixed: the mine dash came before the dodges of rams, wind-ups and shots, which hurt more. It now comes after them.
- Fixed: the clock of a mine did not start while a barrel or lava came first. It now starts at the first sight, is dropped in a new room, and ignores a mine without a number. The oldest mine decides, not the nearest.
- Fixed: 0.70 s left little room at slow decisions (and missed by rounding on the 0.05 s frames). In the model with uneven steps and fuses of 0.90 to 1.00 s, 0.60, 0.65 and 0.70 s came out alike (8 fights a row); 0.65 s is the middle.
- Fixed: a small mine no longer decides the side of a sidestep; the opening cast's test asks the policy's own list, and a small mine on the line lets the cast go.
- Not changed: a cast or swing may begin in the blast of a lit mine (5 HP); `driver.blocking_pot` still counts small mines, which only makes it stricter.

After the fixes, with uneven steps (`273m/sim.py 10 jit`, 90 fights): 2.4 HP a fight, 3.6 s, 90 of 90 won. The old policy was not run with uneven steps. The fixes were tested, not reviewed again. Suite: 1,120, 1,834 and 2,170 passed, 10 skipped, 1 xfailed; pyflakes clean.
