# 235: the walk to an enemy is no dodge
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
While a bow Shade's arrow flies he crosses its line one way, also when he is on his way to an enemy.
## Context
- live112: 20 of 185 arrows hit (0.11; 220 passes at 0.08). In 19 of the 20 he had moved under 60 units across the line, although the rule was active: he stepped across, back, across, back.
- Cause: the planner sets `reflex_movement` on its own ordinary walk to an enemy, only so that no wrapper turns its route. `_cross_bow_lines` (220) and `_splitshot_step` leave every reflex as it is, because it may be a dodge. So the walk to the enemy went first and took him back into the line. In 128 of the 576 decisions of live112 with a live line the flag came from that walk; from real dodges (Chariots, wind-ups, ranged) in about 45.
- Alecto's saw orbit already tells the two apart (`approach_pulse`).
## The change
- `_plain_approach`: the step is the planner's walk (`_following_approach` and `approach_pulse`), with no ranged walk, spawn hold, stall recovery, bank pulse or step round an island.
- `_cross_bow_lines` and `_splitshot_step` no longer give way to such a walk. Real dodges, emergencies, dashes, lava and Brimstone escapes keep priority as before.
## Checks
- Replay of the recorded arrows that hit (`220/replay.py live110 live111 live112`, his moves as recorded): he crosses throughout the flight in 20 of 26 (before 6), for a part in 2 (13), not in 4 (7). Decisions with a crossing: 725 of 4,926 (before 570).
- Decision by decision with his recorded moves (`233/cmp.sh`): live112 192 of 34,162 decisions differ, live111 14 of 23,240, all in Elysium, all but one in the heading only.
- The simulation of 220 has no room map, so the planner does not walk in it: unchanged, it says nothing here.
- Suite in three parts, after the reviews: 1,372 passed; 1,464 passed, 10 skipped, 1 xfailed; 1,412 passed; pyflakes clean. The tests for the planner's walk fail without the change.
- The same change in `_circle_step` (Witches' Circle) gains nothing: 90 paired fights in 193's model, 233 HP lost each way (standard error 9). Left out.
## Live check
As in 220: pass at 0.08 hits an arrow or less over 100 arrows, revert at 0.17.
## Reviews (of `35243902`)
Antigravity and Grok, both: merge after fixes. All taken by the lead, tested, not reviewed again:
- **Grok:** after a crossing that took the place of the planner's walk the flag stayed on, so the Splitter guard after it was off again (reproduced; new test).
- **Both:** when the planned step already crosses the line, the route was not told, and a later stop could count as its stall. It is interrupted now.
- **Antigravity:** an opening cast could root him on the line he crosses; the helper was true for holds and for steps on lava islands.
