# 426: the elite Dracon's darts with a boon of Demeter
Status: IN REVIEW
Owner: Claude (lead)
## Goal
The policy gets the estimated places of `RangedBurrowerWeaponElite` also while he holds a boon of Demeter, as it does those of the ordinary Dracon (303).
## Decision
The user, 27 December 2026 (`AGENTS.md`): such shots may reach the policy with a boon of hers, all other gates unchanged, only after live sessions have logged them with such a boon and they match the real shots. This is that check for one more weapon; no gate changes. The traits that slow shots or enemies by an unchecked amount still hide them, `MaximumChillBonusSlow` included (423 is for the saw blade alone).
## Measured
Test as in 303: at least 15 shots with a boon of hers, and neither the median nor the 90th percentile of the error at the logged end more than 15 units above those without. `runtime/analysis/426/elite.py RangedBurrowerWeaponElite LIVE`, error in units:
| Session | Boon of hers | Hits | Launches | Scored | Median | p90 | Max |
|---|---|---|---|---|---|---|---|
| live144 | yes | 29 | 62 | 58 | 8 | 17 | 116 |
| live146 | yes | 19 | 33 | 21 | 11 | 20 | 48 |
| live150 | yes | 7 | 12 | 11 | 6 | 8 | 9 |
| live154 | yes | 5 | 27 | 22 | 6 | 13 | 115 |
| live159 | yes | 9 | 36 | 35 | 8 | 20 | 44 |
| live145, 148, 150, 151, 153, 154, 156, 160 | no | 83 | 451 | 111 | 5 to 84 | 35 to 181 | up to 181 |

Passed: 147 shots with such a boon, in every session closer than without. (Without one he dodges more of them, so more of those scored had flown past him and turned.) Hits for each launch: 69 in 170 with a boon of hers and no rows, 83 in 451 without one and with rows. Other things differ between those rooms, so not all of that gap need be the rows.
## Change
`agent/env/shot_view.py`: the weapon joins `CHECKED_WITH_CHILL`.
## Live check
`426/elite.py`, visits with a boon of hers and no slowing trait: hits for each launch. After 60 launches pass at 15 or fewer, revert at 24 or more (base 69 in 170); otherwise go on to 120, pass at 36 or fewer.
