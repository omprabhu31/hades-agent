# 253: a Satyr that holds its pose
Status: IN REVIEW
Owner: Claude (lead)
## Finding
live114, D_Combat02: 11 volleys of elite Satyrs. Wherever he dashed at the shot, it missed. Two walked into him and began the two doses of poison that killed him:
- One from 669 units, in the middle of the room's axes. With 250 the policy walks out of its line on the same rows (his recorded places, so no proof).
- One whose pose had been drawn for 3.3 s. The rule (237) expects the launch 0.6 s after the pose begins, dropped the attack 0.75 s after that, and did not know the launch when it came. Two of the 11 poses lasted longer than 1.5 s. In both the Satyr stood still and went on turning after him; why it holds the pose is not known (perhaps the wind-up is begun anew, as in 241).
## The change (`agent/policy/styx.py`, `_follow`)
A dart whose pose is drawn 0.15 s past its time stays known without a date. Its launch (`firedAgo` starts anew) then dates it, and the darts still have to fly (2,000 units a second), so there is time for a dash from about 250 units on.
## Checks
- `tests/test_styx_fights.py`, `test_a_satyr_that_holds_its_pose_is_dodged_from_its_launch`: the model of the three darts with poses of 1.5, 2.3 and 3.3 s, 60 volleys each: hit in 12, 17 and 17; before, in all 60. The rest are launches first seen 0.05 s late or more from about 200 units. The ordinary volley is as before (8 of 120 at most).
## Live check
Volleys of Satyrs with `runtime/analysis/249/satyr.py LIVE`: 30 volleys, pass at 0.10 that poison him or less, revert at 0.30 (live114: 4 of 11 were followed by poison within 0.3 s, two of them while he was poisoned already).
