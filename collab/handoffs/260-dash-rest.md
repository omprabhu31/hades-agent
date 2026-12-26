# 260: the rest after a dash, and the sword Shades' first swing
Status: IN REVIEW
Owner: Claude (lead)
## Finding
live116 lost 202 HP to sword Shades, 144 of it in the room that ended the first run. Six of the hits were the first swing of a pair, after a wind-up he had seen from its start (`runtime/analysis/260/hits.py`, `tl.py`).
- In all six he dashed on the wind-up at once, to the side. That took him to 200 to 320 units from the Shade, inside the swing's reach of 340.
- In five of the six he then stood for about 0.2 s and walked back towards the Shade before the swing.
- **Why he went back:** the rule that finds walls (`_note_stall`) takes two sights less than 5 units apart for a wall, except in the first two decisions after a dash. He rests longer than that: from the press to his next step 0.47 s in the median (107 dashes, live116; 0.43 s, 58 dashes, live115; `lock2.py`). So the way he had just escaped by counted as walled, and he took the opposite one. The rule serves every dodge, not only this one.
- live112 to live116: 64 wind-ups with a swing (`first.py`). He stood within 300 at 15 of the first swings and 9 of those hit; 1 of 6 from 300 to 340; none of 43 from farther off. 14 second swings hit.
## The change (`agent/policy/heuristic.py`)
- `_dash_rests`: for 0.50 s of game time after a dash that has carried him at least 60 units, standing still is no wall. A dash that has not moved him was stopped by one, so there the old rule stays.
- `_blade_zones` (232) now begins with the wind-up: a circle of 340 round the Shade until the first swing, however many there are; he walks out, and dashes only when he can not walk out in time. The general reflex keeps wind-ups first seen half-way.
## Checks
- **Model** (`260/sim.py`: that of 232 with a rest until 0.42 s after the press; open floor, 30 fights each at 0.10 and 0.13 s a decision; not evidence): first swings that hit, HP a fight, seconds:

| Shades | before | after |
|---|---|---|
| 1 | 0.28 and 0.32; 13 and 16 HP; 9 and 12 s | 0.00; 1 and 0 HP; 9 and 11 s |
| 2 | 0.23 and 0.19; 47 and 54 HP; 28 and 37 s | 0.01; 11 and 3 HP; 21 and 26 s |
| 3 | 0.40 and 0.24; 344 and 425 HP; 35 and 49 s | 0.02; 99 and 95 HP; 31 and 35 s |

- Tests: `tests/test_sword_shades.py`, `tests/test_ranged_stall_memory.py`; seven changes to the rules each fail one. Two older tests staged a wall within 0.5 s of a dash and now wait for it.
## Live check
`260/first.py LIVE`: first swings that hit after a wind-up seen from its start. Base 10 of 64 (live112 to live116). Over 40: pass at 0.05 or less; revert at 0.16 or more, or if fights with them get longer by a quarter.
