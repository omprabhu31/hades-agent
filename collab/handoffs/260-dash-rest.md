# 260: the rest after a dash, and the sword Shades' first swing
Status: DONE
Owner: Claude (lead)
## Finding
live116 lost 202 HP to sword Shades (215 with one that was out of view), 146 of it in the room that ended the first run. Six of the hits were the first swing of a pair, after a wind-up he had seen from its start (`runtime/analysis/260/hits.py`, `tl.py`).
- In five of the six he dashed on the wind-up at once, to the side; in the sixth he pressed it, but no dash came. That took him to 200 to 320 units from the Shade, inside the swing's reach of 340.
- In five of the six he then stood for about 0.2 s and walked back towards the Shade before the swing.
- **Why he went back:** the rule that finds walls (`_note_stall`) takes two sights less than 5 units apart for a wall, except in the first two decisions after a dash. He rests longer than that: from the press to his next step 0.47 s in the median (113 dashes, live116 while it ran, 0.45 s over 143 later; 0.43 s, 118 dashes, live115; `lock2.py`), and a third of the rests are longer than 0.50 s, one in ten longer than about 0.7 s. So the way he had just escaped by counted as walled, and he took the opposite one. The rule serves every dodge, not only this one.
- live112 to live116: 64 wind-ups with a swing (`first.py`). He stood within 300 at 15 of the first swings and 9 of those hit; 1 of 6 from 300 to 340; none of 43 from farther off. 14 second swings hit.
## The change (`agent/policy/heuristic.py`)
- `_dash_rests`: for 0.70 s of game time after a dash that has carried him at least 110 units, standing still is no wall. A dash that has not moved him was stopped by one, so there the old rule stays.
- `_blade_zones` (232) now begins with the wind-up: a circle of 340 round the Shade until the first swing, however many there are; he walks out, and dashes only when he can not walk out in time. The general reflex keeps wind-ups first seen half-way. The dash is timed for the soonest swing (0.42 s; 11 of 64 came at about that), the circle lasts until the latest (0.55 s; the 64 took 0.42 to 0.54 s, 0.53 in the median, 48 of them over 0.52, measured by Grok from the pose's own clock).
- Inside the circle he does not swing during the wind-up: a swing of his own would hold him there for 0.33 s.
- A dash that was never sent, or a change of room, leaves no rest.
## Accepted costs
- A real wall met just after a dash that carried him is learned up to 0.5 s later than before.
- The flame wheel guard's way round a sword Shade's wind-up is mostly bypassed now; the dodge itself picks ways that are not blocked.
## Checks
- **Model with early swings** (`260/sim.py`, `WIND=.42,.45,.48,.52,.52,.52`, 12 fights each, 0.106 s a decision; not evidence). First swings that hit, HP a fight, seconds a fight:

| Shades | before (dcd49fa3) | first version (6aebd68f) | now |
|---|---|---|---|
| 1 | 0.16; 9 HP; 10 s | 0.16; 8 HP; 10 s | 0.00; 0 HP; 11 s |
| 2 | 0.20; 51 HP; 31 s | 0.14; 24 HP; 24 s | 0.01; 4 HP; 29 s |
| 3 | 0.25; 330 HP; 41 s | 0.17; 120 HP; 34 s | 0.01; 86 HP; 53 s |

  With three Shades the fights got longer (53 s against 41 s), so the live check watches their length.
- **After Grok's review** (`WIND=.42,.52,.53,.53,.53,.54`, 12 fights each, a rest of 0.42 s and of 0.60 s after a dash):

| Shades | before (dcd49fa3) | now |
|---|---|---|
| 1 | 0.25 and 0.16; 12 and 12 HP; 10 and 10 s | 0.00; 0 HP; 11 and 12 s |
| 2 | 0.23 and 0.27; 60 and 108 HP; 33 and 34 s | 0.01 and 0.02; 4 and 6 HP; 31 and 33 s |
| 3 | 0.25 and 0.25; 398 and 363 HP; 44 and 44 s | 0.01 and 0.02; 98 and 58 HP; 52 and 54 s |
- **Model of the first version** (`260/sim.py`, every wind-up 0.52 s: that of 232 with a rest until 0.42 s after the press; open floor, 30 fights each at 0.10 and 0.13 s a decision; not evidence): first swings that hit, HP a fight, seconds:

| Shades | before | after |
|---|---|---|
| 1 | 0.28 and 0.32; 13 and 16 HP; 9 and 12 s | 0.00; 1 and 0 HP; 9 and 11 s |
| 2 | 0.23 and 0.19; 47 and 54 HP; 28 and 37 s | 0.01; 11 and 3 HP; 21 and 26 s |
| 3 | 0.40 and 0.24; 344 and 425 HP; 35 and 49 s | 0.02; 99 and 95 HP; 31 and 35 s |

- Tests: `tests/test_sword_shades.py`, `tests/test_ranged_stall_memory.py`; six changes to the rules each fail one. One older test staged a wall within 0.5 s of a dash and now waits for it; another (`test_alecto.py`) clears the dash's time.
## Live check
`260/first.py LIVE`: first swings that hit after a wind-up seen from its start. Base 10 of 64 (live112 to live116). Over 40: pass at 0.05 or less; revert at 0.16 or more, or if fights with them get longer by a quarter.
## Reviews
- Antigravity (on 6aebd68f): merge after fixes. Early swings, his own swing during the wind-up and the dash bookkeeping are fixed; the two costs above are accepted.
- Grok (on d3e9daa4): merge after fixes. Both high findings taken: the wind-up counts until 0.55 s instead of 0.52 (with three Shades he swung in its last hundredths), the rest until 0.70 s instead of 0.50. Known: a dash that was dropped still keeps the old wait of two decisions, as before 260. These fixes are tested, not re-reviewed.
