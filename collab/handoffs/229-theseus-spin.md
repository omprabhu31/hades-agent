# 229: Theseus' spin
Status: IN PROGRESS (reviewed, reworked)
Owner: Claude (lead)
## Goal
Fewer hits by Theseus' spin: 8 hits and 123 HP in the four fights so far, and it will matter more once he is left alone.
## Context
- **Measured** (`runtime/analysis/229/spin.py`, `lunge.py`; live086, live101): five spins, all of them hit. The hero dashed out in time, then walked back in, because the wind-up is drawn for 0.6 s only and the blows come after it.
- The launch comes 0.6 s after the wind-up starts. Theseus turns to the hero, lunges 295 to 395 units in 0.3 s (170 in the spin he started beside the hero) and strikes 0.2 and 0.4 s after the launch. In the game's data each blow reaches 440 across and 280 up and down around him; the recorded hits and misses agree.
## The change (`agent/policy/heuristic.py`)
- `_spin_zones`: during the wind-up he walks out of an ellipse of 640 by 480 around Theseus. From the launch on, the ellipses of both blows (with 30 for the hero) lie where the lunge will have taken him: from the place where he was last seen, or where he stopped. The dash is kept for a blow that would still hit, from 0.15 s before it (earlier with slow decisions) to 0.05 s after.
- The visible launch sets the clock. A wind-up gone within 0.45 s with no launch was broken off.
- The general wind-up reflex no longer takes this pose in his room; `_bull_dash` serves both bosses.
- Hard rule 5: pose, place and facing only while in view. Out of view he expects the lunge along the line to where the hero stood at the launch.
## Checks
- **Model** (`229/sim.py`, not evidence; 60 fights of 80 s, far more spins than in the game): with Theseus alone the two blows hit 0.02 and 0.00 of the time (before 0.99 and 0.99); with Asterius too 0.22 and 0.25 (before 0.82 and 0.90). HP lost in a fight to all of it: 148, before 254; with slow decisions 172, before 270.
- In the first version, dashing out at the start was worse than saving the dash (0.05 and 0.19 against 0.02 and 0.00 with Theseus alone).
- **Replay** (`229/rep.py`): in all five recorded spins every step from the launch to the second blow leads away from it or is a dash; before, in four of five a step led back in or he stood still.
- Tests: `tests/test_theseus_spin.py` (seven single faults put in on purpose, in this and in 227 and 228, each fail a test).
## Review (Codex: do not merge; Antigravity: merge after fixes)
- Taken: a wind-up first seen half-way, and one broken off; a lunge that ends early; a hit during the wind-up no longer spends the dash; slow decisions; the shared scorer of dodges took its aim and its way out from the nearest boss, in view or not (hard rule 5, older than 229): in these two rooms it asks only for those in view. For 227: the combo counts as known again once a launch has told the pair. For 228: with no dash ready the lane of the flying spear no longer steers the walk. The tests have their own numbers now.
- Not taken: allowing for two lunges out of the picture in the fall check of 227. The picture is about 600 high to each side, so no fall would be seen as one.
- Open: the same scorer in all other rooms. There the filter breaks two tuned dodges in the tests, because "in view" is the narrower box for cues.
## Live check (`229/spin.py LIVE`)
Base: 5 of 5 spins hit, 8 of 10 blows. Over 10 spins: pass at 0.3 hits a spin or less, revert above 1.0.
