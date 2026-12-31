# 403: the saw blades' rows with a boon of Demeter
Status: READY FOR REVIEW (built by the lead)
Owner: Claude (lead)
## Goal
The policy gets the estimated places of the Temple's saw blades (290) also while he holds a boon of Demeter.
## Finding
All 13 hits by saw blades in live142 to live146 came in visits in which he held a boon of hers, so that the blades had no rows (`runtime/analysis/403/chill.py`). Over live124 to live146 (`307/hits`, `403/err`): 5 hits in 232 launches with rows, 21 in 111 without (14 with a boon of hers in 89, 7 with a slowing one in 22). A hit costs up to 20 HP. In most he stood or fought on the blade's line, up to 1,300 units from its launcher. 357 left the saw out for want of shots (8).
## The test of 303
At least 15 shots with a boon of hers, median and 90th percentile no more than 15 units above those without one; sessions after the user's decision of 27 December. Error in units at the logged end, live124 to live146 (`runtime/analysis/403/test303.py LIVE`, `pool.py`):

| | launch times | blades scored | median | 90th percentile | largest | longest flight |
|---|---:|---:|---:|---:|---:|---:|
| without a boon of hers | 232 | 375 | 11 | 17 | 23 | 2.0 s |
| with one that does not slow | 89 | 140 | 9 | 18 | 24 | 2.0 s |
| with a slowing one (stays out) | 22 | 44 | 8 | 15 | 18 | 2.0 s |

By session with a boon: live133 (8 blades: 6, 12), live135 (10: 6, 10), live141 (4: 9, 9), live143 (66: 13, 21), live144 (48: 8, 16), live146 (4: 5, 7). All errors lie along the line. More than one blade can leave at one time, so there are more blades than launch times.
## Change
`SawTrapWeapon` joins `CHECKED_WITH_CHILL` in `agent/env/shot_view.py`. The six gates of 163 and the slowing traits are as they were: the user's decision of 27 December (`AGENTS.md`) covers a weapon that passes this check.
## Live check
`runtime/analysis/403/chill.py LIVE`: hits per launch in visits with a boon of hers that does not slow. Base 14 in 89. After 60 launches pass at 4 or fewer, revert at 10 or more, else go on to 120: there pass at 10 or fewer, else revert. Without a boon of hers it stays near 5 in 232.
