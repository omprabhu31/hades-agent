# 424: out of the lava in one go between fights
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Between fights he walks out of lava with a held key, not a tap and a wait at a time.
## Why
live159, B_Combat09, after the fight: he drifted over the edge and needed some 70 units to dry ground; he went them in taps of about 15 units, one each 0.6 s, for 4.3 s, and lost 80 HP. live148, B_Combat03: 3.9 s, 63 HP. `walk_to` makes every step near lava a confirmed pulse (50 ms, release, wait until he is seen at rest), also when he is already in it, where waiting is what costs.
## Measured
His pace in lava with a walking key held: 305 units a second (`runtime/analysis/424/speed.py`, looks of live153 to live159 with both ends wet on the map: the upper cluster, 22 of 56 pairs; lower values are pairs with a tap in them). On dry ground 540.
## Change
`agent/macro/driver.py`, `walk_to`'s `step()`: where the map or a visible tile says he is in lava, `lava_hold` gives the seconds to hold the key: for the lava left on the way out plus 20 units at 300 units a second, at most 0.5 s. Condition: terrain and zones (plates, blasts, obstacles) clear, and no second pool, for 1.4 times that way plus 25 units; if not, half the time is tried, down to the old pulse. It applies to the way out (plain walks and `leave_lava`) and to the wet part of a planned walking crossing. Walks whose every step the caller checks (`step_ok`) keep the pulse, as does the last step onto dry ground. Fights do not use this code.
## Checks
- On the recorded looks (`424/hold.py`): at live159's spot (71 units to dry ground) the first hold is 0.30 s, clear along its whole guard, where he then tapped for 3 s; on the very first look 0.15 s. At live148's, by the nearest exit, a second pool lies 84 units on, so the holds are 0.05 to 0.09 s until he is nearer the other exit, then 0.35 s. He went up-right there, which looks like a planned crossing; its branch is only shown by the tests.
- Tests: `tests/test_leave_lava.py` (the fake game now slows him in lava), `tests/test_asphodel_crossings.py`. Nine planted faults, all caught (`424/mutate.sh`, the first one by the crossing test).
## Live check
`runtime/analysis/422/lavastay.py N`, stays over 1.5 s in `B_` rooms after the fight (combat False): none expected over 2 s. Revert if he overshoots into another pool or off his way more than once in four sessions.
