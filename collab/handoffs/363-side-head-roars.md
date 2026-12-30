# 363: the Hydra's side heads' Roars before they leave, and the way a volley's waves fly
Status: DONE (merged; live check open)
Owner: Claude (implementer); analysis 348 (`runtime/analysis/348/report.md`)
## Goal
Fewer hits by the Hydra's Roars, without fewer swings at the heads.
## Finding
1. **Side heads, close by.** The waves of a `HydraHeadWavemaker` reach a hero beside it 0.07 to 0.09 s after they leave, too soon to answer the fire cue. For the main head he dashes as the drawn pose ends (197); for the side heads he did not. Over live121 to live133, 14 of 44 of their Roars that left within 200 units of him hit (live130 to live133: 6 of 18). 348 had 12 of 37 up to live132.
2. **The main head's volleys.** The policy took a wave's direction from the head's facing at the decision after the launch. By then the head has often turned on. In five fights (live124, live126 twice, live130, live131) that facing was over 10 degrees off for 93 of 225 waves of `HydraRoarVolleyLeft` and `Right`.
## Change (`agent/policy/heuristic.py`)
- `_hydra_due_roars` also takes side Wavemakers, with their fan of three waves (10 degrees each way) and their slower start. The conditions are those of the main head: pose in view and not seen late, at most 1.25 s old, and the waves on him before a dash would be over.
- `_hydra_main_roar` uses the facing of the decision before if that one was closer in time to the launch.

Only the drawn pose, the facing and the places on screen are used.
## Check
Open-loop replay on the present code: recorded sights and inputs, `ShotView` as in the live game, the policy asked at each decision. Without the change 90 to 99% of its decisions are those sent live. "Crossed" means that a dash was asked for 0.08 to 0.30 s before the recorded hit. Scripts in `runtime/analysis/363/`.

| | Side heads: live130 to live133, 7 fights | Main head: live130 and live131, 2 fights | Main head: live124 and live126, 3 fights |
| --- | ---: | ---: | ---: |
| Hits by their Roars (HP) | 19 (190) | 22 (232) | 23 (241) |
| crossed before (HP) | 5 (45) | 0 | 4 (41) |
| crossed after (HP) | 10 (91) | 5 (55) | 8 (85) |
| Dashes | 247 to 248 | 56 to 59 | 95 to 96 |
| Dashes asked for at new decisions | 11 | 6 | 6 |
| of these not clear of lava | 0 | 0 | 0 |
| Swings | 1,110 to 1,108 | 314 to 313 | 962 to 956 |
| Decisions that differ | 28 of 9,760 | 63 of 2,742 | 109 of 4,043 |

- **Side heads:** 16 Roars were due and 14 left. The other two heads died in the wind-up, at 2 and 4% health; one of them drew a dash that was not needed. Of the 6 due Roars that hit, 5 now have the dash. In the sixth (live132, 1058.83) the dash was ready but none was asked for; 348 puts it down to there being no safe landing.
- **Main head:** waves of the Left and Right volleys over 10 degrees off: 93 of 225 before, 17 after. Over all its Roars 103 of 271 before, 22 after.
- live133, which 348 had not seen: 2 more of its 6 side Roar hits crossed.
- `tests/test_hydra_roar.py`: 62 passed; two of the new tests fail on the old code, one for each change, and the others guard the limits. Six deliberate faults in the new lines are each caught. The helper `main_roar` there now lets the head face its first shot's way during the pose too, and the case that no side head's Roar is due now names a Dartmaker.
- The ten test files on the Hydra, its darts and its rocks: 237 passed, 1 failed. The failure is there without this change too (see Open). pyflakes is clean.
## Live check
The first row from the log (`denom.py`), the others from a replay (`replay.py`, then `score.py` and `facing.py`). Between pass and revert: count on.

| | Base | Pass | Revert |
| --- | --- | --- | --- |
| Side heads' Roars with him within 200 units at the last sight 0.25 to 0.40 s before they leave (a dash takes him away after that): share that hits, after at least 30 | 12 of 40 (30%); live130 to live133 4 of 14 | at most 15% | 30% or more |
| Dashes for a side head's due Roar on to lava | 0 | 0 | any |
| Waves of `HydraRoarVolleyLeft` and `Right` over 10 degrees off what the policy took, after at least 100 (`facing.py`) | 93 of 225; in the replay 17 | at most 15% | 30% or more |
| Due side Roars he dashes for that never leave although the head lives, after at least 15 | 0 of 14 | at most 5% | more than 20% |

Hits by the volleys are for information only: 28 of 398 launched, but 12 of 244 in live124 and live126 and 16 of 154 in live130 and live131, too uneven to judge by. The main Wavemaker came in 5 of 28 fights, so its check will take many sessions. Swings a minute in the Hydra's room are for information only: with the sword they range from 31 to 61 a visit without any change. Hits by the volleys are for information only: 28 of 398 launched, but 12 of 244 in live124 and live126 and 16 of 154 in live130 and live131, too uneven to judge by. The main Wavemaker came in 5 of 28 fights, so its check will take many sessions. Swings a minute differ much between fights and weapons (live121 to live129: 64.1 and 100.4), so compare fights with the sword only and do not judge by one or two.
## Open
- Two of the five side-head hits newly crossed have their dash only 0.10 s before the hit; the delay of an input may undo them.
- The Hydra's darts are not among what a dash out of a Roar looks at. Older than this change; none came near the 11 new dashes.
- The first shot of a volley (all three kinds) is still often wrong: 9 of 20 over 10 degrees off (13 before); the later ones 9 of 211 (83 before).
- The replay keeps his recorded path. It can't show whether a dash ends in another attack, so the figures are upper bounds.
- A head slowed by Demeter's Chill may hold its pose for longer than 1.1 s; the dash would then come too early. Not measured.
- A volley's direction from a straight line between the two facings leaves 6 of 225 waves over 10 degrees off, against 17, but is 1.3 degrees off in the median, against 0. Not built.
## Reviews
1. A Claude session (`runtime/analysis/363/review-claude/`): merge after fixes. No fault in the code. The live check left out the Roars he avoids, and its mark for the main head had been met without the change; both rewritten. A test for an old facing added.
2. Antigravity: merge after fixes. No fault in the code; the live check's scripts, its gap between pass and revert, the noise of swings a minute and the missing guard against dashes for a Roar that never comes. All worked in.
