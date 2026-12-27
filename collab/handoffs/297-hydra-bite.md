# 297: A dash out of the bite of the Hydra's side heads
Status: IN REVIEW
Owner: Claude (lead)
## Goal
Fewer hits by the bite (`HydraSnap`, 5 HP each) of the side heads in B_Boss01: 50 hits, 232 HP in live116 to live120, in fights that cost about 107 HP each.
## Finding (live116 to live120, `runtime/analysis/297/`)
- `HydraBite` (WeaponData.lua) is the pull-back, 0.8 s long, and chains into `HydraSnap`. The fire cue the policy sees is its start; the jaws close 0.78 to 0.81 s later in 56 of 62 cases (at most 0.90).
- `cue.py`: of 62 bites with the hero before the head 0.45 s after the cue, 45 hit. He stood there and swung on.
- The same cue opens darts, spits and summons. What tells a bite is drawn: the head pulls back from him. `pull.py`: 85 of 87 bites within 350 units by more than 30 units after 0.1 s, 5 of 64 other attacks. (184 found the same for the side Slammer and used it only there.)
- From then to the snap the head neither moves nor turns, in all of them.
- live121, not used for any of this: 10 of 10 such bites hit, all 0.79 or 0.80 s after the cue.
## Changes (`agent/policy/heuristic.py`)
- `_HydraHead.cue` and `.snap`: every side head's cue that does not follow a drawn pose or another cue within 1 s is measured 0.08 s later; pulled back by 30 or more, the jaws close at the cue + 0.8 s.
- `_hydra_threats`: from 0.23 s before to 0.1 s after that the ground before the head (50 behind it to 300 ahead, 150 to each side) is a threat, and he may dash. Until then he swings on.
- Only what is drawn is used: the cue, the head's place and its facing.
## Replay (`replay.py live118 live120`, open loop on the recorded path)
- Of 18 bites that hit, 15 get a dash before the snap (none did before); over all 25 bites answered it comes 0.05 to 0.31 s before. A dash protects from 0.05 to 0.29 s after its decision.
- Dashes: 156 before, 177 now. 32 are new, 8 of them answer no bite. 11 old ones go; each came just after a bite had hit him, and the new one is 0.22 to 0.34 s earlier.
## Live check
Hits a bite with him before the head 0.45 s after the cue (`cue.py`): base 45 of 62. After 20 such bites pass at a quarter or less; revert at two thirds or more, or if the Hydra costs more HP a fight than the 107 before.
## Reviews
Open.
