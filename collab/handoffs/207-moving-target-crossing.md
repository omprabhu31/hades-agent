# 207: the way to an island while its enemy walks about
Status: DONE (merged 2026-12-25, not yet live)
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
`agent/env/navigation.py`, `agent/macro/planner.py`:
- `_crossings_to()`: the part of a route that still leads to the enemy: up to the first crossing that lands on his ground. `RoomGrid.dry_ground()` says what ground can be walked to from a point without touching lava. Crossings he is over already are taken off first. The place to attack from is planned after landing. Used for 1 and 2; the hazards may have changed too, as the legs that are left are checked against them anyway. A search that ends so is closed, so landing is no failure.
- `_without_far_splashes()`: splashes more than 300 units off are left out of the way to an island. The check before a dash still sees all of them (a dash reaches up to 420 units).
- At a takeoff where only such a splash forbids the dash he waits, at most 80 decisions, without counting it as a failed try or a stall.

Inputs are unchanged: places of enemies and splashes on screen.

## Evidence
Model `runtime/analysis/203/sim.py` with `MOVE=1 LAG=.15 CROSS=1 SPENT=1` (enemy and hazards as logged, 0.15 s more a decision), until he has crossed, limit 120 s; before is main with 203 and 206:

| Visit | Runs before, after | Wave hits | Seconds |
|---|---|---|---|
| live108 B_Combat05 | 20, 40 | 24.6 to 9.8 | 117 to 59 |
| live108 B_Combat07 | 20, 30 | 4.1 to 3.6 | 21 to 18 |
| live107 B_Combat07 | 20, 24 | 6.7 to 4.4 | 42 to 34 |

No dash into lava in any run. The B_Combat07 gain of live108 is within one standard error, that of live107 about two. The planner's routes for still targets do not change (299 of 299).

Live the two rooms took far longer than any model run, so the model still leaves something out.

## Reviews
Codex (of `d0ac9797`): merge after fixes, four findings, all taken: landing on the first island dropped the next crossing if the enemy had moved; a splash could make a takeoff count as failed for good; "he moved over dry ground" did not prove that the route reached his island (now `dry_ground`); a harmless splash could drop a route as the enemy moved.

Antigravity (of `d0ac9797`): merge; all findings low. No dash or walk of the approach into lava or a splash in eight replayed visits (7,881 decisions) and six variations of the model; no change outside lava rooms. Taken: every kept crossing is checked, a splash without a place, a double call. **Known:** a failed search next to a splash is forgotten when he steps out of its 300 units, so it may be repeated; decisions in such rooms take 15 instead of 7 ms on average, as he plans more. The fixes were tested, not re-reviewed.

## Live check
With 203: 10 Wave-Maker visits. Revert at 2 dashes into lava or into a splash on a crossing.
