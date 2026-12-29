# 303: estimated shots also with a boon of Demeter
Status: IN PROGRESS (the test passed for three weapons in live124; in review)
Owner: Claude (lead)
## Goal
With any boon of Demeter the policy got no estimated enemy shots for the whole run (gate 5 of 168). 282 shows why that is not needed and what it costs. The user allowed the rows on 2026-12-27, test first (`AGENTS.md`).
## Change
`agent/env/shot_view.py`: her god no longer counts as slowing the shots of the weapons in `CHECKED_WITH_CHILL`, those that passed the test below; all others give no rows while he holds any boon of hers, as before. The traits listed by name in `SLOWING_TRAITS` do, as before, hers among them (`DemeterRetaliateTrait`, `InstantChillKill` and three more), as none of them was checked. All other gates are unchanged.
## Test before the merge
The bridge logs every launch and end, whatever the policy gets, so main can play the test session. Then `PYTHONPATH=. python runtime/analysis/282/slowed.py LIVE` (run from main, where the gate stands): a weapon passes with at least 15 shots logged while he holds a boon of hers and neither the median nor the 90th percentile of the error more than 15 units above its figure without one. A weapon that has too few stays out with her boon until it has them. If nothing passes in live124 for want of a boon, the next session counts.
So far, before the user's decision (not counted): live119 and live120 as in 282; live123, 27 ballista bolts, 9 and 14.
**live124** (28 December; the first session after the user's decision; all of the shots with a boon came while he held `DemeterSecondaryTrait` and `DemeterShoutTrait`), error in units, median and 90th percentile, with her boon and without: Spreader 6 and 10 (66 shots), 5 and 8 (249); Witch 9 and 10 (22), 7 and 10 (66); Dracon 6 and 13 (16), 27 and 141 (10). These three pass. Elite Wave-Makers' waves had 5 and 3 shots: too few, they stay out, as do the ballista, the elite Dracon, the saws and the Hydra's darts, of which none was logged with a boon.
## Live check after the merge
Hits a launch as in 282 (`runtime/analysis/282/cost.py`) with her boon: elite Dracon 1.00, ballista 0.21, Witch 0.50, Spreader 0.33, elite Wave-Makers 0.45 before.
## Reviews
- **Codex** (on `03c7bfaa`): merge after fixes. **Antigravity** (on the same): merge after fixes. The fixes are the lead's, tested, not re-reviewed.
- Both: `MaximumChillBonusSlow` puts a second slowdown on all enemies and was let through: now in `SLOWING_TRAITS`.
- Codex: some of her boons show no god or another one in the tray (Rare Crop, her duos): now known by name (`CHILLING_TRAITS`).
- Codex: the Dracons' comparison is lenient, as the ten shots without a boon hold two outliers (70 and 141 units). Taken by themselves the 16 with a boon were all within 13.3 units of where they ended (Antigravity: ages 0.14 to 1.91 s, all in B_Combat07), so they stay in. The check compares ends, not the whole flight; positions during the flight are not in the log.
- Antigravity: which boons he held was wrong in this file: corrected above.
- Both: gaps in the tests (weapons that may join, each slowing boon, a boon taken or lost in flight): closed.
