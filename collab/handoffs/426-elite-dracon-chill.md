# 426: the elite Dracon's darts with a boon of Demeter
Status: REVIEWED, write-up corrected
Owner: Claude (lead)
## Goal
The policy gets the estimated places of `RangedBurrowerWeaponElite` also while he holds a boon of Demeter, as it does those of the ordinary Dracon (303).
## Decision
The user, 27 December 2026 (`AGENTS.md`): such shots may reach the policy with a boon of hers, all other gates unchanged, only after live sessions have logged them with such a boon and they match the real shots. This is that check for one more weapon; no gate changes. The traits that slow shots or enemies by an unchecked amount still hide them, `MaximumChillBonusSlow` included (423 is for the saw blade alone).
## Measured
Test as in 303: at least 15 shots with a boon of hers, and neither the median nor the 90th percentile of the error at the logged end more than 15 units above those without. `runtime/analysis/426/elite.py RangedBurrowerWeaponElite LIVE`, error in units:
| Session | Boon of hers | Hits | Launches | Scored | Median | p90 | Max | Ended within 150 of him: scored, median, p90 |
|---|---|---|---|---|---|---|---|---|
| live144 | `DemeterWeaponTrait` | 29 | 66 | 58 | 8 | 17 | 116 | 36, 7, 14 |
| live146 | `DemeterWeaponTrait` | 19 | 33 | 21 | 11 | 20 | 48 | 19, 11, 20 |
| live150 | `DemeterWeaponTrait` | 7 | 12 | 11 | 6 | 8 | 9 | 7, 6, 6 |
| live154 | `DemeterShoutTrait` | 5 | 27 | 22 | 6 | 13 | 115 | 16, 7, 14 |
| live159 | `DemeterRushTrait`, `CastNovaTrait` | 9 | 36 | 35 | 8 | 20 | 44 | 20, 6, 21 |
| live145, 148, 150, 151, 153, 154, 156, 160 | none | 83 | 456 | 111 | 5 to 84 | 35 to 181 | 181 | 54, 4 to 30, 13 to 181 |

live147, 152, 155 and 158 also have launches without a boon (48 launches, 4 hits, 8 scored, by the review).
- Passed: 147 shots with a boon of hers, 90th percentile 8 to 20. In the two sessions with both, median and p90 are 6 and 8 against 5 and 82 (live150), 6 and 13 against 7 and 137 (live154).
- The comparison flatters her boons a little: with rows he dodges more, so more of the darts scored without a boon had flown past him and turned. The errors themselves carry the result.
- Near him four of 98 were more than 40 units off with a boon, eight of 54 without.
- Not explained: three darts in a row of one Dracon in live144 (B_Combat10) were 100 to 106 units behind the estimate at 1.2 to 1.5 s. Such a lag could be a slowdown; the other darts show none. Look again if it comes back.
- Not among the boons tested: her cast and `DemeterSecondaryTrait` (303 passed the other darts with the latter).
- Hits for each launch with a boon and no rows: 0.44, 0.58, 0.58, 0.19, 0.25 by session, 69 in 174 in all; without a boon and with rows 83 in 456. The rooms and boons differ, so this does not show what the rows are worth.
## Change
`agent/env/shot_view.py`: the weapon joins `CHECKED_WITH_CHILL`.
## Live check
`426/elite.py`, sessions with a boon of hers and no slowing trait, listed one by one beside the spread above. Judge after at least five sessions and 120 launches: no sign of harm at 48 hits or fewer, revert above that. The errors of such darts go on being scored: revert at a median over 25.
## Reviews
Codex: merge after fixes. Claude: merge the code, fix the write-up first (the first live check could have passed without the change, sessions missing, a claim too strong, launches at the same moment counted once). Corrected by the lead, not reviewed again; the code is as reviewed.
