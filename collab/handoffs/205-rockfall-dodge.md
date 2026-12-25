# 205: out of the rings of the Hydra's falling rocks
Status: IN REVIEW (builds on 204)
Owner: Claude (lead)

## Goal
He walks out of a ring drawn by a falling rock before it lands.

## Rule 5
The ring (`BlastWarningDecal`) is drawn on the ground, still, from the rock's spawn to its landing 0.75 s later. The policy gets kind, centre and age, only from an age of 0.35 s and only inside the view box, by the gates of handoff 091.

The mod's rows (204) have not been live yet. The landing points, however, are in the older logs (projectile deaths of probe 163), so the rings of past fights can be rebuilt: spawn is death less 0.75 s.
- **Clip check:** live107, `room_0024` and `room_0089`, 133 rocks on screen with no other near, crops of 24 looked at (`runtime/analysis/204/clip.py`). Where nothing covers the spot, the red ring with its cross is at the logged point, clear by an age of 0.07 to 0.13 s, in a few by 0.27 s. With 0.07 s of alignment uncertainty, rounded up, that gives 0.35 s (the method of 091).
- **Log check:** all 20 rock hits of live107 (161 HP, two fights, 893 rocks) had his centre inside the 180 by 90 ellipse of a rebuilt rock, at 0.99 of it at most.

## Change
- `agent/env/lightning.py`: `HydraSlamRockFall` at 0.35 s in `VISIBLE_AGE`.
- `agent/policy/heuristic.py`, `_lightning_threats`: a zone of 210 by 105 for rocks (30 of clearance). Everything else is the lightning dodge as it is: walk out, dash only when the walk is too late, no landing in another zone. The landing inset for circles just off the screen stays with the Furies (`_lightning_drawn`).

## Evidence
- **Open-loop replay** of live107's Hydra fights with rebuilt rings: 307 of 3,802 decisions change; attacks 517 to 511. An order that clears the ring is given in time before 2 of 20 hits without the rings, before 20 of 20 with them. On 13 of 82 decisions inside a shown ring he stands still, as the old version does there: a slam has just fired.
- **Closed-loop model** (`runtime/analysis/204/sim.py`, open floor, only rocks hurt, 20 seeds of 60 s): 5.1 to 0 hits a minute at 0.12 s decisions, 2.7 to 0 at 0.25 s; swings 84.0 to 83.0 and 48.0 to 44.9. A model, not live play.

## Live check
Fights with a Slammer main head. First from 204: the share of rocks with a row, and each row against the logged landing of the same rock (within 10 units). Then hits: 20 in 893 rocks before (2.2 a 100). At 400 rocks pass at 1.0 a 100 or less, revert at 2.2 or more, or if swings a minute at such heads fall by a quarter, or at more lava entries. If a row is off its landing by more than 60 units in more than 1 of 50, switch it off (take the kind out of `VISIBLE_AGE`).

Full suite: 3,620 passed, 10 skipped, 1 xfailed; pyflakes clean. `tests/test_fury_lightning.py` now runs over the Fury kinds only.
