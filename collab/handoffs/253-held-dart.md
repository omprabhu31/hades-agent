# 253: a Satyr that holds its pose
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Finding
live114, D_Combat02: 11 volleys of elite Satyrs. Wherever he dashed at the shot, it missed. Two walked into him and began the two doses of poison that killed him:
- One from 669 units, in the middle of the room's axes. With 250 the policy walks out of its line on the same rows (his recorded places, so no proof).
- One whose pose had been drawn for 3.3 s. The rule (237) expects the launch 0.6 s after the pose begins, dropped the attack 0.75 s after that, and did not know the launch when it came. Two of the 11 poses lasted longer than 1.5 s. In both the Satyr stood still and went on turning after him; why it holds the pose is not known (perhaps the wind-up is begun anew, as in 241).
## The change (`agent/policy/styx.py`, `_follow`)
A dart whose pose is drawn 0.15 s past its time is marked as held: no dodge is due for it, and it is forgotten 0.75 s after the pose ends without a launch (the miniboss' after 1.5 s), or when he loses sight of the Satyr. Its launch (`firedAgo` starts anew) then dates it, and the darts still have to fly (2,000 units a second), so there is time for a dash from about 250 units on.
## Checks
- `tests/test_styx_fights.py`, `test_a_satyr_that_holds_its_pose_is_dodged_from_its_launch`: the model of the three darts with poses of 1.5, 2.3 and 3.3 s, 60 volleys each: hit in 12, 17 and 17; before, in all 60. The rest are launches first seen 0.05 s late or more from about 200 units. The ordinary volley is as before (8 of 120 at most).
- `test_a_held_pose_that_ends_without_a_launch_is_forgotten`: 18 cases (three kinds, decisions of 0.1, 0.5 and 0.7 s, he stays or goes out of sight).
## Reviews
Antigravity: merge after fixes. Its two faults (the first version gave a held pose a date one second ahead, which became a dash at nothing after a slow decision or when the Satyr went out of sight near the edge) are fixed by the mark. Known and left: near him the dash still goes at the time a normal pose would launch, so a launch 0.7 s later finds it spent (poses of 1.3 s: 14 of 60 hit, 4 before; of 1.4 s: 23, 31 before; measured on the first version).
Grok: merge after fixes. It found the same second fault, and that live114 has a frame with neither pose nor launch between the two, at which a held attack was dropped; it now stays known over that (`test_a_frame_between_the_held_pose_and_the_launch_loses_nothing`). The last fixes of both reviews are tested, not re-reviewed.
## Live check
Volleys of Satyrs with `runtime/analysis/249/satyr.py LIVE`: 30 volleys, pass at 0.10 that poison him or less, revert at 0.30 (live114: 4 of 11 were followed by poison within 0.3 s, two of them while he was poisoned already).
