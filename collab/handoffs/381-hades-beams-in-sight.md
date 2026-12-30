# 381: Hades' turning beams with him in sight
Status: IN PROGRESS
Owner: Claude (a session: analysis, patch), Claude lead
## Goal
Hades' turning beams hit him clearly less often while Hades is in the picture.
## Context
- live138 and live139: nine beam hits, 150 HP, in five casts, all with Hades in sight, 0.84 to 2.85 s after the launch (`runtime/analysis/readout-139/report.md` section 4, `beamhits.py`, `spokes.py`). The dash at the launch worked each time; the turning beams caught him afterwards.
- Five hits: he stood, had just begun to move or walked straight outwards, his bearing from Hades changing by 3 degrees or less in the last 0.3 s, while the nearest beam closed the last 5 to 10 degrees. The other four: 154 to 405 units from Hades, crossing several beams where the gaps are narrow.
- No dash protected him at any hit; eight came 0.27 to 0.87 s after his last dash order.
- `agent/policy/styx.py`: `_turn_beams` (375) keeps the beams turning while Hades is not drawn. 329's guard counts beam hits: 5 and 4 in these two fights.
- Unknown: why the policy chose those moves. Replay the decisions first (`runtime/analysis/375/` has cuts and scripts).
## Wanted
He walks round with the beams, in the middle of a gap wide enough for him, or dashes through a beam in time; also when a swing, a cast or another dodge would have him stand or walk outwards. No change to fights without a cast of beams.
## Acceptance
Cause of each of the nine hits; the smallest change; unit tests; a replay over the recorded fights with Hades (which decisions change); a what-if with its assumptions; a live check with pass and revert marks. Only `obs`, never `info`.
## Report
