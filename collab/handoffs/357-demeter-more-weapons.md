# 357: three more weapons' shots with a boon of Demeter
Status: DONE, merged 30 December 2026
Owner: Claude (lead)
## Goal
The policy gets the estimated shots of every weapon that passes the test of 303 with a boon of Demeter.
## Finding
17 hits by Elysium's ballistas in live128 and live130 to live133, 20 HP each. In most he walked onto the bolt's line in the last half second. For 6 of them the policy had no row because he held a boon of Demeter and the ballista was not in `CHECKED_WITH_CHILL`. (Three more came under `SlowProjectileTrait`, which stays out; four at an outline in C_Combat14, see 358.)
## Change
`CHECKED_WITH_CHILL` in `agent/env/shot_view.py` takes in the ballista, the Hydra's dart and her side heads' Roar.
## The test of 303
At least 15 shots with a boon of hers, median and 90th percentile no more than 15 units above those without one; sessions after the user's decision of 27 December. Error in units, median and 90th percentile, live130 to live133 (Antigravity's recount, `runtime/analysis/357/review-antigravity/`; the lead's own is `chill_all.py`):

| weapon | with a boon | without |
|---|---|---|
| ballista | 69 shots: 9, 28 | 391: 11, 28 |
| Hydra's dart | 29: 11, 60 | 67: 21, 230 |
| side heads' Roar | 62: 14, 25 | 126: 14, 25 |

- **Ballista:** live133's 19 shots by themselves (22, 35) would not pass against its own without (9, 13). All were in C_Combat13, whose statues give the same without a boon.
- **Dart:** the comparison is lenient, as those without a boon hold large outliers. By itself: 60 at the 90th percentile and 88 at most, within 163's general limits of 40 and 80. None flew longer than 1.5 s. 23 of the 29 came with `CastNovaTrait`.
- **Roar:** 61 of 62 within 28 units. One in live130 was 623 off (22 degrees): he stood 115 units from the head as it took aim.
- Still out, too few with a boon: the Wave-Makers' three waves (5 or 6 each), the saw (8), the elite Dracon (0). `MaximumChillBonusSlow` and the other slowing traits stay out.
## Warning, not hits avoided
Hits by all weapons with rows whose shot had a row at least 0.3 s before (`warn.py`): live130 6 to 22 of 63, live133 20 to 25 of 48. No row after a shot's end.
## Tests
`tests/test_shot_view.py`: 185 passed.
## Live check
- **Ballista:** hits per visit to a room with ballistas that fire: base 17 in 25. After 20 visits pass at 7 or fewer, revert at 17 or more. List visits with a boon of hers apart.
- **Hydra with a boon of hers:** hits by dart and Roar a fight, against fights without one. Look at Roars launched with him within 150 units of the head.
- **Guard:** rows after a shot's end stay at 0.
## Reviews
Both saw `f9a708d1`, which also held the change that is now 358.
- **Claude** (code, effect on the policy): merge. In four replayed fights 169 of 6,294 decisions changed, swings 637 to 636, dashes 109 to 132, decision times within noise.
- **Antigravity** (evidence, the rule): merge after fixes. It found that the other change needs the user, so it is taken out. The table, the outlier and the caveats above are its own. The branch without that change was tested, not re-reviewed.

## The test again with live134 and live135 (30 December, lead)
Error in units, median and 90th percentile, with a boon of hers and without (`runtime/analysis/357/pool135/`):

| weapon | live130 to live135 | live134 and live135 alone |
|---|---|---|
| ballista | 133 shots: 10, 36; 454: 11, 28 | 64: 12, 41; 63: 10, 19 |
| Hydra's dart | 68: 11, 74; 112: 19, 168 | 39: 10, 111; 45: 15, 155 |
| side heads' Roar | 122: 16, 27; 136: 15, 25 | 60: 17, 31; 10: 19, 34 |

By 303's rule over all sessions since the decision all three still pass. On the two new sessions alone the ballista does not (22 above, 15 allowed): most of its large errors come after five seconds of flight and more (60 shots, 90th percentile 41, at most 53), two early ones are 159 and 79. Look again after the next session with ballistas and a boon of hers: if the pooled figure fails, the weapon comes out of `CHECKED_WITH_CHILL`.
