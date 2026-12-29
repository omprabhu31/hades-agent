# 336: a dropped stone is not the launch of Hades' spin
Status: DONE, for review (not merged)
Owner: Codex (analysis of the seven fights), Claude (lead, change)
## Goal
He keeps the dash for the spin when Hades drops a stone while winding up.
## Analysis
- Codex, all seven fights (`runtime/analysis/336/report.md`): in live130, lost to Hades, the dash went 0.51 and 0.43 s before two spins struck (50 HP). `_follow` had taken `firedAgo` of `HadesAmmoDrop` (a stone he lets fall) for the launch of the spin whose pose had just ended.
- Lead, `runtime/analysis/336/early.py` (the policy replayed over the seven fights, each corrected launch against the weapon in the log): 85 launches of spins he had seen wind up (`HadesBidentSpin`, `HadesBidentArcCombo3`, `HadesMobilityCombo4`; a few of them guesses out of hiding) come at most 0.02 s before they are due; four stones 0.17, 0.37, 0.38 and 0.42 s before (live119, live128, live130 twice).
- Casts, thrusts and the combo's thrust have the same fault (4 of 103, 4 of 85 and 3 of 5 corrections), but there a few real launches come 0.2 to 0.4 s early too, so they stay as they are.
## Change
`agent/policy/styx.py`, `_follow`: a launch more than 0.1 s before a spin of Hades is due is not taken for it; the spin then strikes when due, or at its own launch. Not where he came out of hiding with no pose seen yet (`_Attack.guess`): there the spin is only a guess, and an early launch tells of another blow (3 thrusts, 0.21 to 0.24 s early).
## Checks
- Replay of the seven fights: the four false launches are gone, no other correction changes.
- Closed loop, spins only, 40 seeds of 30 s (`336/stone.py`): a stone in every wind-up 360 to 149 HP (-211, SE 10), swings landed 53.0 to 34.4; in one of ten 151 to 128 HP (-23, SE 4), swings 35.9 to 33.3; without stones the same to the point.
- Tests: `test_a_stone_hades_drops_is_not_the_launch_of_his_spin` fails without the change; `test_out_of_hiding_an_early_launch_still_tells_when_he_struck` guards the exception.
## Reviews (2026-12-29)
- Codex: merge after fixes. A spin already winding up as he reappears was taken for the guess: now a flag of its own, with a test. The tests let a threshold of 0.4 s pass: now three stones (0.17, 0.3, 0.42 s) and a stone's launch that stays listed past the deadline; four deliberate faults are caught. In live130's two windows the dash now comes 0.093 and 0.095 s before the hit, inside its protection by the model; one of the two goes against a wall. Left as it was: once a spin counts as launched on schedule, its real launch a little later no longer corrects time or facing.
- Antigravity: merge after fixes. The same confusion of guess and wind-up (fixed as above); a test added that casts still take an early launch. Known limit, left: if the arc combo before it was not in sight, its closing spin comes 0.25 s before he reckons with it, and that launch is now ignored; the pose alone does not tell the two apart. None of the 13 recorded was like that. Its own ten seeds: 3,600 to 1,600 HP with a stone in every wind-up. The last fixes are tested, not reviewed again.

## Live check
`early.py` on each fight with Hades: the next ten stones that fall in a spin's wind-up; pass if none takes the dash and at most two of those spins hit; revert if the dash is ever late because a real spin came more than 0.1 s early.
