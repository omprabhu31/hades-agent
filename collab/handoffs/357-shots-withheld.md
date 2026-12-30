# 357: enemy shots withheld without need
Status: IN REVIEW
Owner: Claude (lead)
## Goal
The policy gets the estimated shots that the gates of 163 allow, and no longer loses two groups of them for a reason that does not hold.
## Finding
17 hits by Elysium's ballistas in live128 and live130 to live133, 20 HP each. In most he walked onto the bolt's line in the last half second. The policy had been given no row for the bolt (`runtime/analysis/357/gate.py`, `why.py`, `align.py`):
- **6 under a boon of Demeter:** the ballista was not in `CHECKED_WITH_CHILL` (303). Three more came under `SlowProjectileTrait`, which stays out (user, 2026-12-27).
- **4 in C_Combat14:** gate 4 ended the bolt at an outline (`_Impassable_OvalUnitsOnly`) that stops units, not shots. The map says so (`stops_projectiles`: false, from the game's `StopsProjectiles`), but the filter did not look at it. 199 had seen two such hits and put them down to a wall.
## Changes (`agent/env/shot_view.py`)
1. An outline that the game's data marks as letting shots through is no wall for a shot. Gate 4 is otherwise unchanged. This holds for every weapon with rows. For Elysium's spear statues (`PhalanxTrap`) the mark is our own assumption (272), and no joined shot of the two sessions crossed one.
2. `CHECKED_WITH_CHILL` takes in the ballista, the Hydra's dart and her side heads' Roar. They pass the test of 303 (at least 15 shots with a boon of hers; median and 90th percentile no more than 15 units above those without one).
## Evidence
**Outlines** (`through.py`, live132 and live133): of 347 shots that crossed such an outline and were joined to their end, 333 ended more than 60 units beyond it. Most were Spreaders' bolts in Asphodel (`ChallengeSwitchBase`, `AsphodelTerrainTomb04`).

**The test of 303** (`chill_all.py`; live130 and live133 with a boon, live130, live131 and live133 without; error in units, median and 90th percentile):

| weapon | with a boon | without |
|---|---|---|
| ballista | 69 shots: 9, 28 | 251: 10, 14 |
| Hydra's dart | 29: 11, 60 | 39: 16, 259 |
| side heads' Roar | 62: 14, 25 | 78: 8, 24 |

- The ballista's 28 is close to the limit of 29. With live132 the figure without a boon is 27 (314 shots). It lies in the statues, not in the boon: the two of C_Combat13 give 35 and 29 with one, 37 and 39 without (`chill_owner.py`). live133's 19 shots by themselves (22, 35) would not pass against its own 62 without (9, 13).
- Still out, too few with a boon: the Wave-Makers' three waves (5 or 6 each), the saw (8), the elite Dracon (0). `MaximumChillBonusSlow` and the other slowing traits stay out.

**Warning** (`warn.py`; hits by all weapons with rows whose shot had a row at least 0.3 s before): live130 6 to 23 of 63, live133 20 to 26 of 48. No row after a shot's end in either. It shows warning, not hits avoided.
## Tests
`tests/test_shot_view.py`: 188 passed.
## Live check
- **Ballista, with a boon of hers or in C_Combat14:** base 10 hits in the five sessions above. Hits per visit to a room with ballistas that fire, all visits: base 17 in 25. After 20 visits pass at 7 or fewer, revert at 17 or more.
- **Hydra with a boon of hers:** hits by dart and Roar a fight, against fights without one.
- **Guard:** rows after a shot's end stay at 0 (`warn.py`).
- **Statues:** count shots that cross a `PhalanxTrap` (`through.py`), and whether they end there.
## Open
`planner.shot_stopped` (ballista lanes in the wind-up, Splitter orbs) still takes such outlines for walls. With the flag none of 2,500 replayed decisions changed (the Claude review). A separate change.
## Reviews
- **Claude** (`f9a708d1`, code and effect on the policy): merge. In four replayed fights 169 of 6,294 decisions change, swings 637 to 636, dashes 109 to 132, decision times within noise, no row after a shot's end. All seven ballista hits of C_Combat13 (live130) and C_Combat14 (live132) came within 0.8 s after changed decisions. Its remark on the statues is taken in. A replay does not show whether the hits are avoided.
