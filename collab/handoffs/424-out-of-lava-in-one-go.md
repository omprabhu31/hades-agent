# 424: out of the lava in one go between fights
Status: DONE (merged 2027-01-01)
Owner: Claude (lead)
## Goal
Between fights he walks out of lava with a held key, not a tap and a wait at a time.
## Why
live159, B_Combat09, after the fight: he drifted over the edge and needed some 70 units to dry ground; he went them in taps of about 15 units, one each 0.6 s, for 4.3 s, and lost 80 HP. live148, B_Combat03: 3.9 s, 63 HP. `walk_to` makes every step near lava a confirmed pulse (50 ms, release, wait until he is seen at rest), also when he is already in it, where waiting is what costs.
## Measured
The game halves his pace in lava, and the slow lasts 0.5 s (`EnemyProjectiles.sjson`, `LavaSlow`). In the looks of live153 to live159 with both ends wet on the map the upper cluster is 305 units a second (`runtime/analysis/424/speed.py`, 22 of 56 pairs; the script joins no inputs, so lower values include taps). Nothing in the change depends on the exact pace.
## Change
`agent/macro/driver.py`, `walk_to`'s `step()`. Where the room map says he is in lava, the key is held on the way out (plain walks, `leave_lava`, a crossing he has left) and through the wet part of a planned walking crossing:
- `lava_hold` gives the distance after which to let go: the lava left, for a crossing at most up to 30 units before its landing. Until the key is up he may go on for 0.1 s at the fastest walk (76 units and 10); so far beyond it the map has to show clear floor, no second pool and no plate, blast or obstacle. If not, half the distance is tried; below 30 units the old pulse stays.
- `hold_through_lava` looks at every new frame and lets go when he is there, when the way ahead is no longer clear, when a screen opens, a fight begins, the room changes, the walk's `until` or `abort` holds, when no new frame has come for 0.1 s, and after 1 s at the latest.
- Walks whose every step the caller checks (`step_ok`), and places known only from visible tiles (no map, so no walls), keep the pulse. Fights do not use this code.
## Checks
- On the recorded looks (`424/hold.py`, written for the first version) live159's spot lay 71 units from dry ground with clear floor beyond, where he then tapped for 3 s. live148 went up-right, which looks like a planned crossing; that branch is shown only by the tests.
- `tests/test_leave_lava.py` (41; the fake game now slows him in lava) and `tests/test_asphodel_crossings.py`; with the other walking tests 441 passed before the last few were added. Twelve planted faults, all caught (`424/mutate2.sh`; the one on `step_ok` by the crossing test).
## Reviews
Of 66164a8e, which held the key blind for a computed time. Codex: merge after fixes (a faster hero got past the checked floor into a second pool; a landing overshot; a screen noticed only after the hold; weak evidence for the pace). Claude: merge (the same gap in the checked floor, rated low; speed above 1 untested). The hold now goes by frames. Reworked by the lead and tested, not reviewed again.
## Live check
`runtime/analysis/422/lavastay.py N`, stays over 1.5 s in `B_` rooms after the fight (combat False): none expected over 2 s. Revert if he overshoots into another pool or off his way more than once in four sessions.
