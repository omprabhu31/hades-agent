# 207: the way to an island while its enemy walks about
Status: IN REVIEW
Owner: Claude (lead)

## Goal
In rooms with lava he gets to a Wave-Maker on another island although it walks about and lava splashes come and go.

## Cause
live108, before 203 and 206: B_Combat05 (depth 17) 230 s opposite one Wave-Maker, 375 HP, dead; B_Combat07 (depth 18) 290 s, 322 HP, the visit cut off once for time. Waves took 733 HP in the session, more than anything else.

The model used for 203 and 206 was too kind: the Wave-Maker stood still, decisions came faster than live, and hazards were frozen. With the enemy, the hazards and the pace as logged, 206 alone still takes 117 of 120 s in B_Combat05. Three faults:

1. A wider search takes about 3 slices, more than a second. If the enemy had moved so that the last point of the route no longer had a shot, the whole route was thrown away.
2. A route under way was dropped for the same reason, unless its first crossing already led to the enemy's island. With two crossings it never does.
3. A lava splash (150 units, 6.1 s) anywhere on the way counted as a wall, also 900 units off. In B_Combat05 one on the second island closed the only way over in 4 of 14 samples.

## Change
`agent/env/navigation.py` only:
- `_crossings_to()`: the part of a route that still leads to the enemy. If he has moved over dry ground only, he is still on the same island, and all crossings hold; the place to attack from is planned after the last. Used for 1 and 2. A search that ends so is closed, so landing is no failure.
- `_without_far_splashes()`: splashes more than 300 units off are left out of the way to an island. The check before a dash still sees all of them (a dash reaches up to 420 units).

Inputs are unchanged: places of enemies and splashes on screen.

## Evidence
Model `runtime/analysis/203/sim.py` with `MOVE=1 LAG=.15 CROSS=1 SPENT=1` (enemy and hazards as logged, 0.15 s more a decision), until he has crossed, limit 120 s; before is main with 203 and 206:

| Visit | Runs before, after | Wave hits | Seconds |
|---|---|---|---|
| live108 B_Combat05 | 20, 40 | 24.6 to 10.2 | 117 to 61 |
| live108 B_Combat07 | 20, 30 | 4.1 to 3.6 | 21 to 18 |
| live107 B_Combat07 | 20, 24 | 6.7 to 4.9 | 42 to 35 |

No dash into lava in any run. The last two gains are within about two standard errors. The planner's routes for still targets do not change (299 of 299).

Live the two rooms took far longer than any model run, so the model still leaves something out.

## Live check
With 203: 10 Wave-Maker visits. Revert at 2 dashes into lava or into a splash on a crossing.
