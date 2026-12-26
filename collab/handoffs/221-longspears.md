# 221: dash through a Longspear Shade's thrust and leap
Status: IN PROGRESS (built; to review)
Owner: Claude (lead)
## Goal
Fewer hits by Elysium's Longspear Shades (`ShadeSpearUnit` and elite). With all their attacks they are the costliest enemy there: 539 of 3,959 HP (14%) in six sessions (live100 to live110).
## Context
- **The game** (`WeaponData.lua:3844`, `EnemyWeapons.sjson`, `EnemyProjectiles.sjson`): the thrust's box flies 450 and is 200 long and 100 wide, so it reaches about 560; the policy took 450 for its reach. The elite thrusts three times. The leap goes straight along the drawn facing, about 485 (365 to 521) by the time of its blast, 350 wide and 210 high. The policy had no rule for the leap (only beside a Chariot).
- **Measured** (`runtime/analysis/221/pose.py`, `geo.py`, `chain.py`, `fire.py`; five sessions): 17 of 69 leaps hit and 31 of 234 thrusts. A leap's blast comes 0.849 to 0.863 s after its pose starts. A thrust goes off 0.50 s after its pose starts and hits at 0.55 s, or, if the pose is held, at about 1.07 s (39 of 51 at 0.97 to 1.18 s). The elite's second and third come 0.95 and 0.85 s after the one before, hit 0.40 and 0.24 s after they are drawn, and do not follow him.
- He dashed when he saw the pose, 0.3 s too early, and stood in the line of the follow-ups.
## The change (`_observe_longspears`, `_dash_through_spears`, `_spear_lines`, only in rooms `C_`)
- First thrust and leap: he fights on, starts no swing from 0.45 s before the hit, and dashes 0.07 to 0.26 s before it (a dash protects from 0.05 to 0.29 s after its decision), across the line. Only if the attack would reach him. While the dash recharges he walks across the line.
- Second and third thrust: he walks across the line, one way from the second to the third (with 220's crossing), and dashes only if he is still in the lane.
- The dash lands on no bad floor, trap, bolt line, shot or touchdown. Emergencies, a Chariot's ram and lava go first; the spear guard and the others after it keep the last word.
- Only drawn poses and facings count; a Shade out of view keeps what was last seen of it, whether or not it still has a row (hard rule 5).
## Checks
- **Simulation** (`sim.py`, `robust.py`: the real policy, one Shade as measured, an enemy beside him; elite, unknown walls, 30 fights of 12 s), hits a thrust / a leap: before 0.68 / 1.00, now 0.06 / 0.00. Swings in a fight 19.9 before, 16.9 now.
- **If the model is off** (now): dash after 0.11 s 0.06 / 0.00, after 0.15 s 0.17 / 0.06; hits 0.04 s later 0.11 / 0.00, earlier 0.07 / 0.00; half the poses held 0.21 to 0.22 / 0.00 (before 0.70 to 0.73 / 1.00).
- **Replay** (live101, live105, live107, live110; his moves and buttons as recorded, fed back to the policy): of the 17 recorded leap hits a dash now protects him at the moment of 13 and he is crossing in 1 (before: none); of the 29 thrust hits 13 and 6 (before: a dash in 5). Dashes 152 in 8,957 decisions, before 249; swings 801, before 817.
## Live check
Hits a leap 0.25 before (17 of 69), a thrust 0.13 (31 of 234). Pass at 0.10 a leap over 30 leaps and 0.07 a thrust over 150; revert if either is no lower than before over those numbers.
## Report
- Changed: `agent/policy/heuristic.py`, `tests/test_longspears.py` (10 tests).
- Open: when a pose is held, the dash made for the first moment has not recharged (0.85 s) by the second; he then only walks. Two Shades at once share one dash.
