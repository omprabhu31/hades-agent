# 190: Boxed in by rocks he never swung at
Status: IN REVIEW
Owner: Claude (lead)
Branch: `fix/190-exit-stall`

## Goal
Rocks in Asphodel no longer hold him at a room's exit.

## Context
- live104, B_Combat08, depth 21, 17:28 UTC: room cleared, both boats lit, 87 HP. He stood at about (4849, 6899) until the 240 s watchdog gave up the run.
- Four rocks (`AsphodelTerrainRock01` and `02`) stand within 50 units of that spot, beside the tip of a magma pool. They are part of the room: they were there when he entered. The planned route to either boat passes through them (4838, 6988) to (4862, 6712).
- `walk_to` swings at whatever blocks a stalled walk (`blocking_pot`), but only at names starting with `Breakable`. So he sidestepped, got in among the rocks, and had rock or magma on every side.
- The rocks have 1 health (`ObstacleData.lua:2047`).

| Scenery, live097 to live104 | How near his centre gets | Reading |
| --- | --- | --- |
| `TartarusRubble` | evenly down to 0 | walks through it |
| `AsphodelTerrainRock` (without this stall) | 53 of 20,500 frames within 20 units | blocks |
| `AsphodelSkull` | 14 of 707 frames within 20 units | blocks |
| `ElysiumRubble` | too few frames | left out |

The row for the rocks counts ten sessions, live084 to live104.

## Change
`agent/macro/driver.py`: `BLOCKING_SCENERY` adds `AsphodelTerrainRock` and `AsphodelSkull` to the names a stalled walk swings at. The veto near bombs and mines is unchanged. The planner still does not know the rocks.

## Verification
- Simulated walk with the real magma map and guard, solid rocks (ellipses fitted to where he stood) that break when hit. From the stuck spot: main never gets out in 24 s, the change needs 4.3 to 4.7 s and two swings. 60 random starts around the rocks: 42 against 60 arrive within two tries, median 5.9 against 2.2 s.
- The rocks' solid size and the arc that breaks them are assumptions of the simulation.

## Open
- A swing carries him a step forward; beside magma that step is not checked. The same holds for the pots he already swings at.
- Fights: near these rocks the policy itself does not know them either.
- Not played live. Check: no stall beside a rock in the next session.
