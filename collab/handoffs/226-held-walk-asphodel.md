# 226: held walks in all of Asphodel's ordinary and mini-boss fights
Status: DONE (reviewed twice, fixed and merged; live check open)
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
- **The longest hold is 0.15 s, not 0.3 s** (after the reviews, in B_MiniBoss02 too). Of 601 live holds the median was 0.099 s and 95% ended within 0.153 s, when their frames came; only a late frame made one longer, and that could carry him past a turn, a takeoff or the end of a bank plan. At 540 units a second the most a hold now adds to a press is about 27 units.
- **A step that turns after a timed step is a plain press** (after the reviews), but for B_MiniBoss02 with its wide floor: he still drifts the old way for a moment, and these rooms have narrower banks. The next step on the same heading may be held again.
- Not in the Hydra's arena (the heads' magma falls there all the time) and not on the raft (B_Wrapping01).
## Checks
- 194's margins rest on 1,303 recorded walks outside Asphodel and its live visits; nothing new was measured for them here.
- No model of a whole fight in these rooms. If 70% of the timed steps took 0.15 s instead of 0.27 s, about 600 of 5,350 s would go. An estimate, made before the turn rule, which makes it smaller.
- Tests: `tests/test_held_walk.py` (three more rooms have it, the raft and the Hydra not), `tests/test_bc03_combat_approach.py` (the recorded stall gives up its route after three steps).
- Side room (`side.py`): of 595 poses 0.75 had floor for a hold; asking for 20, 30, 40 or 50 units of room at the sides as well leaves 0.63, 0.55, 0.48 or 0.43. Not asked for: the turn rule deals with the drift.
- Suite in two halves: 2,095 passed, 10 skipped, 1 xfailed and 1,879 passed; pyflakes clean.
## Reviews (Codex, Antigravity): both merge after fixes
- Fixed: overshoot of planned steps and takeoffs on late frames (the 0.15 s limit); sideways drift on turns (the turn rule); the live check (below). The lead's own fixes: tested, not reviewed again.
- Not a fault: `terrain_step_clear` returns early when a step crosses none of `grid.cells`. Those cells are the ones near obstacles, so crossing none means open floor.
- Kept: three stalls instead of two also after plain presses in these rooms. The pose does not tell which kind of step it lags behind.
## Live check (`226/check.py`; without B_MiniBoss02, which 194's own check covers, and B_Boss01)
Base (live107 to live111, 89 minutes): 0.45 lava entries, 0.58 HP by lava tiles and 42 HP in all a minute; timed steps at 175 units a second. After 30 minutes in such rooms:
- **Pass** if timed steps (held and pressed) reach 210 units a second and lava entries stay at 0.7 a minute or less.
- **Revert** at 0.9 lava entries or 1.2 HP by lava tiles a minute. From 0.7 to 0.9: 30 more minutes, then revert if still above 0.7.
- Look at every lava entry within 0.3 s after a held step (the script lists them), at the numbers of each room (narrow banks hide in the average), and at HP by weapon: Pitchers, petrifying looks and splashes hit a walk that cannot be broken off.
- 194 asked for its margins to be checked before other rooms had the walk. That was not measured offline; the list of entries is the check.
