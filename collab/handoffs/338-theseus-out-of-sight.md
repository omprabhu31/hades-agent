# 338: Two mistakes while Theseus is out of sight
Status: DONE, for review (not merged)
Owner: Claude (lead); found by Antigravity (`runtime/analysis/337/report.md`)
## Goal
With Theseus out of the picture the hero neither flees a Wrath that is not there nor stands in the spear's way back.
## Changes
1. `agent/policy/wrath.py`: two equal losses of health out of his sight count as his Wrath only once his health bar,
   which is drawn all the time, stands at 0.55 or less. All 18 recorded poses came at 0.48 to 0.50. In live131 two of Asterius' blows at
   0.94 and 0.91 set it off, and the walk out of marks that were not there led him down the spear's line (20 HP).
2. `agent/policy/heuristic.py`, `_watch_the_aim`: the lane of the way back reaches from the place Theseus was last seen at
   to 350 units behind the hero, not only 1,200 units. That place can be old: it was 1,319 (live131; 1,261 at the throw) and
   1,337 units off (live118) with Theseus really 993 and 1,040 off, and he stood still in the lane (20 HP each).
## Evidence
Two new tests fail without the changes. Replay of 21 fights with the first version (Antigravity): 154 of 36,565 decisions
changed, no real Wrath lost. The second review (Claude) had the bar read from the HUD instead of his row in view, the lane
made longer, and three older tests repaired that no longer tested anything.
## Live check
No spell taken for begun before a pose or a bar at 0.55 (replay of C_Boss01); hits by the way back (5 of 439 since 270).
