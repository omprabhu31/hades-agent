# 403: the saw blades' rows with a boon of Demeter
Status: DONE (built by the lead, two reviews: merge, and merge after fixes to this text); live check open
Owner: Claude (lead)
## Goal
The policy gets the estimated places of the Temple's saw blades (290) also while he holds a boon of Demeter.
## Finding
All 13 hits by saw blades in live142 to live146 came in visits in which he held a boon of hers, so that the blades had no rows (`runtime/analysis/403/chill.py`). Over live124 to live146 (`307/hits`, `403/err`): 5 hits in 232 launches with rows, 21 in 111 without (14 with a boon of hers in 89, 7 with a slowing one in 22). A hit costs up to 20 HP. In most he stood or fought on the blade's line, up to 1,300 units from its launcher. 357 left the saw out for want of shots (8).

This is an association: few visits, with other rooms and builds on each side. For the cause: replayed with the boon gates off, the blade nearest him had a row in all 13 hits, for at least 0.3 s in 10 of them (Claude's review, `runtime/analysis/403/review-claude/`); in D_Combat03 alone 9 hits in 39 launch times without rows (live143, live144) and none in 53 with them (live145); and 290's closed loop gave 54 hits without rows and 15 with them for the same blades.
## The test of 303
At least 15 shots with a boon of hers, median and 90th percentile no more than 15 units above those without one; sessions after the user's decision of 27 December. Error in units at the logged end, live124 to live146 (`runtime/analysis/403/test303.py LIVE`, `pool.py`):

| | launch times | blades scored | median | 90th percentile | largest | longest flight |
|---|---:|---:|---:|---:|---:|---:|
| without a boon of hers | 232 | 375 | 11 | 17 | 23 | 2.0 s |
| with one that does not slow | 89 | 140 | 9 | 18 | 24 | 2.0 s |
| with a slowing one (stays out) | 22 | 44 | 8 | 15 | 18 | 2.0 s |

By session with a boon: live133 (8 blades: 6, 12), live135 (10: 6, 10), live141 (4: 9, 9), live143 (66: 13, 21), live144 (48: 8, 16), live146 (4: 5, 7). All errors lie along the line. More than one blade can leave at one time, so there are more blades than launch times. The blades are not independent tests: they come from a few launchers on fixed lines, and 114 of the 140 are from live143 and live144. Without the model, launch to end gives 688 to 711 units a second with a boon of hers and 689 to 712 without (live143 to live145, flights over 0.5 s). In live143 four of 70 were not scored, all lost at a deflection by him; live146 scored 4 of its 6 launch times, not looked into.
## Change
`SawTrapWeapon` joins `CHECKED_WITH_CHILL` in `agent/env/shot_view.py`. The six gates of 163 and the slowing traits are as they were: the user's decision of 27 December (`AGENTS.md`) covers a weapon that passes this check.
## Live check
`runtime/analysis/403/chill.py LIVE`: hits per launch in visits with a boon of hers that does not slow. Base 14 in 89. After 60 launches pass at 4 or fewer, revert at 10 or more, else go on to 120: there pass at 10 or fewer, else revert. The base is by launch and lumpy (nine of the 14 hits in two visits to D_Combat03): list hits by visit, and before a revert see whether the blades that hit had rows. Without a boon of hers it stays near 5 in 232.
## Open question for the user (31 December, after live153)
With `MaximumChillBonusSlow` on the tray the blades still have no rows: "the two traits that do slow shots stay out" (user, 27 December). In live153 that cost 160 HP in one visit to D_Combat03 (8 hits in 38 launches there and in two small rooms). The same test, now with live153: with a slowing trait 61 launch times, 101 blades scored, median 9, 90th percentile 13, largest 18 units; without a boon of hers 11, 17 and 23. So the trait did not slow the blades in any scored flight. Question: may the saw blade, alone, have its rows with that trait too? Until the user has answered, nothing changes.
