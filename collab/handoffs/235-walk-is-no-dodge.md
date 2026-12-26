# 235: the walk to an enemy is no dodge
Status: IN PROGRESS (reviews)
Owner: Claude (lead)
## Goal
While a bow Shade's arrow flies he crosses its line one way, also when he is on his way to an enemy.
## Context
- live112: 20 of 185 arrows hit (0.11; 220 passes at 0.08). In 19 of the 20 he had moved under 60 units across the line, although the rule was active: he stepped across, back, across, back.
- Cause: the planner sets `reflex_movement` on its own ordinary walk to an enemy, only so that no wrapper turns its route. `_cross_bow_lines` (220) and `_splitshot_step` leave every reflex as it is, because it may be a dodge. So the walk to the enemy went first and took him back into the line. In 128 of the 576 decisions of live112 with a live line the flag came from that walk; from real dodges (Chariots, wind-ups, ranged) in about 45.
- Alecto's saw orbit already tells the two apart (`approach_pulse`).
## The change
- `_plain_approach`: the step is the planner's walk (`_following_approach` and `approach_pulse`), with no ranged walk, spawn hold or stall recovery.
- `_cross_bow_lines` and `_splitshot_step` no longer give way to such a walk. Real dodges, emergencies, dashes, lava and Brimstone escapes keep priority as before.
## Checks
- Replay of the recorded arrows that hit (`220/replay.py live110 live111 live112`, his moves as recorded): he crosses throughout the flight in 20 of 26 (before 6), for a part in 2 (13), not in 4 (7). Decisions with a crossing: 725 of 4,926 (before 570).
- Decision by decision with his recorded moves (`233/cmp.sh`): live112 192 of 34,162 decisions differ, live111 14 of 23,240, all in Elysium, all but one in the heading only.
- The simulation of 220 has no room map, so the planner does not walk in it: unchanged, it says nothing here.
- Suite in three parts: 1,371 passed; 1,455 passed, 10 skipped, 1 xfailed; 1,412 passed (before the three new tests, which pass, and fail for the planner's walk without the change); pyflakes clean.
## Live check
As in 220: pass at 0.08 hits an arrow or less over 100 arrows, revert at 0.17.
