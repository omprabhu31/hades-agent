# 226: held walks in all of Asphodel's ordinary and mini-boss fights
Status: IN PROGRESS (built; to review)
Owner: Claude (lead)
## Goal
Less time out of sword reach in Asphodel, where he lost half of all HP in live107 to live111 (6,010 of 11,879).
## Context
- Out of reach he walks on an Asphodel route by timed steps: a press of 0.1 s, then two frames with every key up. 194 lets the key stay down during those two frames, in B_MiniBoss02 only, where the floor ahead is clear.
- **Measured** (`runtime/analysis/226`, live107 to live111, Asphodel fights without B_MiniBoss02): 56% of the time he walks with the nearest enemy over 250 away, at 277 units a second of 540 (`pace.py`). There were 6,961 timed steps of 0.27 s and 48 units each, 175 a second (`check.py`; without B_Boss01 too).
- **194 live** (live107, 108, 109, 111; five visits): 526 held steps of 0.14 to 0.18 s at 195 to 248 units a second, beside presses at 109 to 169 (`194/step_speed.py`). Lava entries (`lava.py`): 1 after 601 held steps, 0 after 302 presses, 2 after something else.
- **How often it would apply** (`allow.py`, live107, 109 and 110, every fourth timed step's pose through `clear_ahead`): 776 of 1,103 (70%) had the floor for a hold, 660 of them for 0.2 to 0.3 s; 226 had too little, 101 came within 0.6 s of a dash. Pools of magma counted.
## The change
- `HELD_WALK_ROOMS` (`agent/env/navigation.py`) is now a pair of name prefixes, `B_Combat` and `B_MiniBoss`, read by `held_walk_room`. All of 194's conditions and margins stay: normal speed, an observation at most 0.1 s old, no dash in the last 0.6 s, no other heading's key down, clear floor for 760 units a second plus 100, all keys up before he decides.
- With it, as in 194, a route is given up after three steps without progress instead of two in these rooms, because the pose may not show a held step yet.
- Not in the Hydra's arena (the heads' magma falls there all the time) and not on the raft (B_Wrapping01).
## Checks
- 194's margins rest on 1,303 recorded walks outside Asphodel and its live visits; nothing new was measured for them here.
- No model of a whole fight in these rooms. If 70% of the timed steps took 0.15 s instead of 0.27 s, about 600 of 5,350 s would go. An estimate.
- Tests: `tests/test_held_walk.py` (three more rooms have it, the raft and the Hydra not), `tests/test_bc03_combat_approach.py` (the recorded stall gives up its route after three steps).
- Suite in two halves: 2,094 passed, 10 skipped, 1 xfailed and 1,879 passed; pyflakes clean.
## Live check (`226/check.py`)
Base (live107 to live111, 89 minutes): 0.45 lava entries, 0.58 HP by lava tiles and 42 HP in all a minute; timed steps at 175 units a second. After 30 minutes in such rooms: pass if timed steps (held and pressed) reach 210 units a second and lava entries stay under 0.7 a minute; revert at 0.9 lava entries a minute or 2 HP a minute by lava tiles.
