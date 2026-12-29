# 338: Two mistakes while Theseus is out of sight
Status: DONE, for review (not merged)
Owner: Claude (lead); found by Antigravity (`runtime/analysis/337/report.md`)
## Goal
With Theseus out of the picture the hero neither flees a Wrath that is not there nor stands in the spear's way back.
## Changes
1. `agent/policy/wrath.py`: two equal losses of health out of his sight count as his Wrath only once his health bar was
   seen at 0.55 or less in this fight. All 17 recorded poses came at 0.48 to 0.50. In live131 two of Asterius' blows at
   0.94 and 0.91 set it off, and the walk out of marks that were not there led him down the spear's line (20 HP).
2. `agent/policy/heuristic.py`, `_watch_the_aim`: the lane of the way back reaches from the place Theseus was last seen at
   as far as the hero, not only 1,200 units. With that place 1,319 (live131) and 1,337 (live118) units off he stood still in
   it (20 HP each).
## Evidence
Two new tests fail without the changes. Nothing new is read: his row's health bar while he is in view.
## Live check
No spell taken for begun before a pose or a bar at 0.55 (replay of C_Boss01); hits by the way back (5 of 439 since 270).
