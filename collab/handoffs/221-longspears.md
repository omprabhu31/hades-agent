# 221: dash through a Longspear Shade's thrust and leap
Status: DONE (merged after two review rounds)
Owner: Claude (lead)
## Goal
Fewer hits by Elysium's Longspear Shades (`ShadeSpearUnit` and elite). With all their attacks they are the costliest enemy there: 539 of 3,959 HP (14%) in six sessions (live100 to live110).
## Context
- **The game** (`WeaponData.lua:3844`, `EnemyWeapons.sjson`, `EnemyProjectiles.sjson`): the thrust's box flies 450 and is 200 long and 100 wide, so it reaches about 560; the policy took 450 for its reach. The elite thrusts three times. The leap goes straight along the drawn facing, about 485 (365 to 521) by the time of its blast, 350 wide and 210 high. The policy had no rule for the leap (only beside a Chariot).
- **Measured** (`runtime/analysis/221/pose.py`, `geo.py`, `chain.py`, `fire.py`; five sessions): 17 of 69 leaps hit and 31 of 234 thrusts. A leap's blast comes 0.849 to 0.863 s after its pose starts. A thrust goes off 0.50 s after its pose starts and hits at 0.55 s, or, if the pose is held, at about 1.07 s (39 of 51 at 0.97 to 1.18 s). The elite's second and third come 0.95 and 0.85 s after the one before, hit 0.40 and 0.24 s after they are drawn, and do not follow him.
- He dashed when he saw the pose, 0.3 s too early, and stood in the line of the follow-ups.
## The change (`_observe_longspears`, `_dash_through_spears`, `_spear_lines`, only in rooms `C_`)
- First thrust and leap: he fights on, starts no swing from 0.45 s before the hit, and dashes 0.07 to 0.24 s before it (a dash protects from 0.05 to 0.29 s after its decision), across the line. Only if the attack would reach him. While the dash recharges, or none lands safely, he walks across the line.
- Second and third thrust: he walks across the line, one way from the second to the third (with 220's crossing), and dashes only if he is still in the lane.
- The dash lands on no bad floor, trap, bolt line, shot or touchdown. Emergencies, a Chariot's ram and lava go first; the spear guard and the others after it keep the last word.
- Out of a leap he dashes to the side that leaves its blast, if there is one; not back into an arrow he is crossing, nor into a Splitter's burst.
- Only drawn poses and facings count. A Shade no longer drawn has fallen if he last saw it more than 160 inside the picture (further than it gets between two looks), else it left and he remembers what he saw. Whether it still has a row is not asked (hard rule 5). **The bow rule (220, merged) asked it for a Shade that crosses the edge by itself; it now uses the same test.**
- A thrust without a facing, or one that came into view half-way, has no time of its own and is left to the general wind-up reflex, as before.
## Checks
- **Simulation** (`sim.py`, `robust.py`: the real policy, one Shade as measured, an enemy beside him; elite, unknown walls, 30 fights of 12 s), hits a thrust / a leap: before 0.68 / 1.00, now 0.06 / 0.00. Swings in a fight 19.9 before, 16.9 now.
- **If the model is off** (now, 40 fights): dash after 0.11 s 0.12 / 0.00, after 0.15 s 0.19 / 0.06; hits 0.04 s later 0.04 a thrust, earlier 0.05; half the poses held 0.21 to 0.23 a thrust (before 0.70 to 0.73 / 1.00).
- **Replay** (live101, live105, live107, live110; his moves and buttons as recorded, fed back to the policy): of the 17 recorded leap hits a dash now protects him at the moment of 14 (before: none); of the 29 thrust hits 13 and 6 (before: a dash in 5). Dashes 150 in 8,957 decisions, before 249; swings 798, before 817.
## Live check
Hits a leap 0.25 before (17 of 69), a thrust 0.13 (31 of 234). Pass at 0.10 a leap over 30 leaps and 0.07 a thrust over 150; revert if either is no lower than before over those numbers.
## Report
- Changed: `agent/policy/heuristic.py`, `tests/test_longspears.py`, `tests/test_bow_shades.py` (56 tests together). Suite in four parts: 3,903 passed, 10 skipped, 1 xfailed; pyflakes clean.
- **First reviews** of `c7e0c4ea` (Codex: do not merge; Antigravity: merge after fixes). Taken, with a test each: whether an unseen Shade has a row (also in 220's code); thrusts without a facing or first seen half-way; no safe dash; a hit too near hid the next; a thrust broken off counted as the first of three, and a second thrust seen without the first counted as broken off; the leap's ellipse; the side out of the leap; far leaps; a room without a name; the dash along an arrow's line or into a burst.
- **Second review** (Codex, of `11a40564`: do not merge). Taken, with tests: the dash never goes along an arrow's line, and orbs seen in the same decision count for it; an unsure thrust is classed by how long its pose was seen; the near way out of a leap. These last fixes were tested by the lead, not reviewed again. Not taken: `CueView` gives an enemy whose row was missing at the last look the true age of its pose (162, meant for spawns); a living enemy always has a row, so it does not come up.
- Not taken: a dash here can leave none for a Chariot 0.35 s later (Codex; no hit shown). While a leap's pose is held he starts no swing, up to 1 s (Codex): its end can come at any moment. A dash may replace another reflex's step (Antigravity): it protects him, and emergencies go first.
- Open: when a pose is held, the dash made for the first moment has not recharged (0.85 s) by the second; he then only walks. Two Shades at once share one dash.
