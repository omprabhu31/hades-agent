# 228: Theseus' spear
Status: IN PROGRESS (reviewed, reworked; third round with 229)
Owner: Claude (lead)
## Goal
Fewer hits by the spear, which cost 143 of the 530 HP lost in the last Elysium fight of live112.
## Context
- **Measured** (`runtime/analysis/227/spear.py`, four fights): 13 of 38 throws hit, and 5 on their way back. When he moved over 60 units across the line while the spear flew, 0 of 11 hit; otherwise 13 of 27.
- In the recorded moves he steps to and fro while Theseus aims: the lane of 140 turned with him, so no step was better than another.
- **The cue** (`marker.py`, live101, 107, 112): the game draws an aim marker on the hero for every throw, also when Theseus is out of the picture (17 of 31 for part of the time or all of it). It ends with the launch, 1.31 to 1.78 s after the pose starts at the last frame seen; launches came 1.36 to 1.81 s after it.
## The change (`agent/policy/heuristic.py`)
- `_theseus_lines`: from 1.30 s after the aim starts until the spear has passed, he keeps walking one way across the line, through the bow Shades' `_cross_bow_lines` (220). Swings, specials and casts that would still hold him then are refused. If he has not seen Theseus he keeps moving one way.
- The lane during the aim is gone; the lanes in flight and on the way back stay.
- Hard rule 5: the marker (`hero.targeted`, drawn on the hero), the pose and the place only while in view, then the last seen place. Nothing asks whether a Theseus out of view has a row.
- Emergencies and dodges (Asterius' swings and leaps) go first, as with 220.
## Checks
- **Model** (`sim.py` with THES=1; not evidence): throws that hit 0.48 to 0.10 with Theseus alone, 0.42 to 0.19 with Asterius fighting too; returns 0.26 to 0.12.
- **Replay**: he moves steadily across in the last 0.25 s before 21 of 38 recorded throws, before in 5. Most of the others fall into a dodge of Asterius.
- Not solved: a throw from under about 300 units arrives before a walk clears it.
- Tests: `tests/test_theseus_spear.py`.
## Review (Codex: not as it is; Antigravity: merge after fixes)
- Taken: the lane of the flying spear was looked at only while Theseus had a row, in view or not (hard rule 5; older than 228): it runs on by itself now. In flight the lane asks only for a dash; the walk across goes on, because the lane's own way out could be back. An aim that starts at time 0 is kept.
## Live check (`227/bull.py LIVE`, then `spear.py`)
Base: 13 of 38 throws. Over 30 throws: pass at 0.15 or less, revert above 0.34.
