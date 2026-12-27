# 303: estimated shots also with a boon of Demeter
Status: BLOCKED (ready; merged only after a live session with her boon has shown the estimates to be right)
Owner: Claude (lead)
## Goal
With any boon of Demeter the policy got no estimated enemy shots for the whole run (gate 5 of 168). 282 shows why that is not needed and what it costs. The user allowed the rows on 2026-12-27, test first (`AGENTS.md`).
## Change
`agent/env/shot_view.py`: her god no longer counts as slowing the shots. The traits listed by name in `SLOWING_TRAITS` do, as before, hers among them (`DemeterRetaliateTrait`, `InstantChillKill` and three more), as none of them was checked. All other gates are unchanged.
## Test before the merge
The bridge logs every launch and end, whatever the policy gets, so main can play the test session. Then `PYTHONPATH=. python runtime/analysis/282/slowed.py LIVE` (run from main, where the gate stands): a weapon passes with at least 15 shots logged while he holds a boon of hers and neither the median nor the 90th percentile of the error more than 15 units above its figure without one. A weapon that has too few stays out with her boon until it has them. If nothing passes in live124 for want of a boon, the next session counts.
So far, before the user's decision (not counted): live119 and live120 as in 282; live123, 27 ballista bolts, 9 and 14.
## Live check after the merge
Hits a launch as in 282 (`runtime/analysis/282/cost.py`) with her boon: elite Dracon 1.00, ballista 0.21, Witch 0.50, Spreader 0.33, elite Wave-Makers 0.45 before.
## Reviews
