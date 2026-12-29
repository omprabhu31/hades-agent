# 337: Room for Theseus' spear
Status: DONE, for review (not merged)
Owner: Claude (lead); analysis by Antigravity (`runtime/analysis/337/report.md`)
## Goal
Alone with Theseus, the hero has walked far enough off when the spear is let go for a walk to clear it.
## Context
- Sword fights since 228 (live114 to live131): 46 of 370 plain throws hit (0.124). With Theseus alone 38 of 203
  (0.187): he aims 0.31 s shorter then (median 1.17 s against 1.48 s; `EnragedWaitMultiplier` 0.8).
- 34 of the 71 direct hits came while `_round_the_shield` had the walk, all with the dash ready. It backed out only
  to 500 units, on a slant, and stopped backing out 1.0 s into the aim. The median distance at the launch was 439.
- A walk clears the spear from about 480 units on: with 60 or more units across the line in flight 2 of 283 hit.
## Change (`agent/policy/heuristic.py`, `_round_the_shield`)
- While he aims, the walk leads to 650 units instead of 500, for the whole aim (no cut at 1.0 s).
- Nearer than 480 units it goes straight away from him first; with that way blocked, the slanted ways as before.
- Nothing new is read: his place, his angle and his drawn pose, while he is in view.
## Evidence
- Model of the 203 recorded throws (`sim_q3_cal.py`): 38.5 hits before, 0 after; with a slower hero, a wider spear and
  more delay 156.5 before, 1 after. The model has him stand still and leaves out Wrath, spins and the way back in, so
  the real saving will be smaller.
- Cost by the same model: 115 units farther off at the launch, about 0.21 s of a 9.25 s cycle.
- Seven new test cases fail without the change.
## Live check (`runtime/analysis/337/audit_all.py`)
At least 60 throws of Theseus alone; base 39 of 214 (0.182). Pass: at most 6 in 60, median distance at the launch 520
or more, damage a second to Theseus alone not over 10% lower. Revert: 11 or more in 60, or over 15% lower.
## Not in it
Two other faults the analysis found, each on its own: `wrath.py` takes two equal losses for Wrath in his first phase,
and `_spear_back` sees no danger when his last known place is over 1,200 units off.
