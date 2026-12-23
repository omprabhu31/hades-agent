# 190: Boxed in by rocks he never swung at
Status: MERGED
Owner: Claude (lead)
Branch: `fix/190-exit-stall`

## Goal
Rocks in Asphodel no longer hold him at a room's exit.

## Context
- live104, B_Combat08, depth 21, 17:28 UTC: room cleared, both boats lit, 87 HP. He stood at about (4849, 6899) until the 240 s watchdog gave up the run.
- Four rocks (`AsphodelTerrainRock01` and `02`) stand within 50 units of that spot, beside the tip of a magma pool. They are part of the room: they were there when he entered. The planned route to either boat passes through them (4838, 6988) to (4862, 6712).
- `walk_to` swings at whatever blocks a stalled walk (`blocking_pot`), but only at names starting with `Breakable`. So he sidestepped, got in among the rocks, and had rock or magma on every side.
- The rocks have 1 health (`ObstacleData.lua:2047`), skulls 100 (`:2077`), so a skull takes several swings.

| Scenery, live097 to live104 | How near his centre gets | Reading |
| --- | --- | --- |
| `TartarusRubble` | down to 0; evenly for `05`, `06` and `02c`, seldom for `02` and `02b` | walks through it |
| `AsphodelTerrainRock` (without this stall) | 53 of 20,500 frames within 20 units | blocks |
| `AsphodelSkull` | 14 of 707 frames within 20 units | blocks |
| `ElysiumRubble` | too few frames | left out |

The row for the rocks counts ten sessions, live084 to live104.

## Change
`agent/macro/driver.py`: `BLOCKING_SCENERY` adds `AsphodelTerrainRock01` to `03` and `AsphodelSkull` to the names a stalled walk swings at. The veto near bombs and mines is unchanged.

## Verification
- Simulated walk with the real magma map and guard, solid rocks (ellipses fitted to where he stood) that break when hit. From the stuck spot: main never gets out in 24 s, the change needs 4.3 to 4.7 s and two swings. 60 random starts around the rocks: 42 against 60 arrive within two tries, median 5.9 against 2.2 s.
- The rocks' solid size and the arc that breaks them are assumptions of the simulation.

## Reviews (of 7f33a25)
Claude (fresh session): approve with changes, wording only; all taken. Its own checks: the real `take_door` in the simulated world gets out of the stuck spot in 3.9 s (main: not in 60 s), and in 3.9 to 4.9 s if a swing breaks only the nearest rock. On all 5,167 logged frames at the stuck spot the rule finds a rock. A single swing does not move him (median 0.0 units over 118 standing swings), so magma beside him is no risk from it. The simulated rocks are probably too small: main gets past them from the south, which the real run did not.

Antigravity (on 7f33a25): approve with changes. It reproduced the simulated numbers and, over all 22 logs of live084 to live104, counts 47 of 28,034 frames within 20 units of a rock.
- Taken: the names are now 01 to 03, since 04 to 06 can't be broken. None of those was ever seen among the breakables.
- Not taken: leaving out the skull until one holds him. The evidence that it blocks is weaker (15 of 969 frames within 20 units, all in fights) and it takes up to five swings, more than one `walk_to` may allow. But he swings only when a walk has stalled already, and without it he has nothing to try.
- Noted: with the same simulated delay for both, 46 against 60 of 60 starts arrive.

## Open
- The planner ignores these rocks, so each one in the way still costs a stall before the swing.
- No committed test covers the whole escape (solid rocks beside magma, through `take_door`); only the scratch simulations do.
- Fights: near these rocks the policy itself does not know them either.
- Not played live. Check: no stall beside a rock in the next session.
