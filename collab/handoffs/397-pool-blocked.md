# 397: poisoned, with brutes between him and the cure pool
Status: built by the lead, reviewed by a Claude session (merge after fixes, taken); second review by another Claude session (merge after fixes, taken)
Owner: Claude (lead)
## Goal
Rat brutes' poison takes no more attempts while a full cure pool is near.
## What happened
live145, first attempt, D_Mini14 (depth 46): in with 171 HP, dead 27 s later, all 171 by poison (`RatPoisonShake`, ticks of up to 7 HP). The pool was full and in view, about 590 units off, from the first dose on; he reached it 4.9 s later, 126 HP poorer. `runtime/analysis/397/line.py` gives the visit look by look, `why.py` replays it with the reason at each look (nearly every order is met):

1. **No room for a step, so he fought.** Two brutes stood between him and the pool. `_step_to_pool` found none of its five headings free of their bodies, `_to_cure_pool` returned nothing, and the ordinary fight went on: two swings from inside the puddle, 0.9 s, while further doses took hold.
2. **Then he gave the pool up.** The 1.5 s of patience (`_POOL_PATIENCE`) counted that time, and also the time to make good what a dodge away from the pool had cost him, because progress was measured from the nearest he had ever been. So for one more second he left the only pool alone and swung three times, in the puddles again.

Later in the visit the pool was refilling (3 s) and he was poisoned again on low health; nothing here is about that.
## Change
- `_dash_on_way`: with more than 250 units to the next turn of the way and no room for a step, he dashes towards it (one of three headings), through the brutes. The dash must be ready, its whole way free of walls on a map he knows, and its landing clear of what is drawn (`_pit_step_clear`, as for the dash over a pit). Puddles within 700 units of the pool do not count there, as on the walk: the pool cures him soon after. Like the dash over a pit it is not overruled by the dodges.
- If a Pest's bomb or a Snakestone's beams would catch him where it lands, he walks instead (`_fire_beyond_pit`).
- With a free way he dashes too when it is longer than 400 units (`_POOL_RUSH`), by the nearest heading only.
- When a dodge has taken him back more than 40 units, progress towards the pool counts from there (the seconds without progress go on), but for 4 s at most since the nearest he has ever been.

Everything used is drawn: the pool he has seen, the brutes in the picture, his own places.
## Checks
Closed-loop model of 279 and 335 (`runtime/analysis/397/sim.py`, brutes, puddles and pool of a real room's map; 35% of the shakes without a pose), same seeds with and without, HP a fight:

| Room, brutes | Pairs | Poison before | after | Difference (SE) | Bites (SE) |
|---|---:|---:|---:|---:|---:|
| D_Mini14, 2: dash past brutes and patience | 200 | 86.8 | 65.6 | -21.2 (6.7) | +0.4 (0.9) |
| the same, only the patience | 200 | 86.8 | 75.8 | -11.1 (4.6) | +0.1 (0.8) |
| the same, only the dash past brutes | 200 | 86.8 | 78.0 | -8.9 (4.3) | +0.6 (0.6) |
| D_Combat02, 3: both | 120 | 146.7 | 122.0 | -24.8 (7.0) | +1.0 (0.9) |
| D_Mini14, 2: the dash on a free way on top, fresh seeds | 260 | 73.1 | 57.5 | -15.6 (6.1) | +0.5 (1.0) |
| D_Combat02, 3: the same | 140 | 139.5 | 114.6 | -24.9 (12.9) | -2.1 (2.0) |
| D_Mini14, 2: as first committed, fresh seeds | 200 | 82.8 | 52.9 | -29.9 (8.4) | -0.8 (1.6) |
| D_Mini14, 2: after the first review, the same seeds | 200 | 82.8 | 54.4 | -28.4 (8.0) | -1.4 (1.6) |
| D_Combat02, 3: after the first review, fresh seeds | 220 | 169.8 | 138.1 | -31.7 (10.4) | -1.0 (1.8) |

The dash on a free way was first seen in data (-11.1 (7.1) and -10.0 (8.1)) and then had to hold on fresh seeds: poison and bites together -19.3 (6.2) over the 400 pairs. Fights not over after the model's 45 s: 44 without it, 53 with it, in those 400; 42 and 42 in the 220 pairs of the last row. (60 pairs of D_Combat02 as first committed gave -14.4 (21.3), after the review -18.5 (18.0).) The first six rows come from `var.py`, which patched the code before it was committed and no longer fits it. A first run of 24 pairs of the two parts gave +15.4 (16.2), a second of 60 -26.2 (14.2). The first model of D_Mini14 had the pool on the wrong side (the visit's map was mirrored) and showed nothing; it was thrown away.

The model has no other enemies (Snakestones, Pests, Satyrs), a dash of 300 units, and brutes that do not block him.

Replay along the recorded way: in the fatal visit he dashes for the pool on the first poisoned look and does not give it up. Changed orders among the poisoned looks: 1 of 115 (live139 D_Combat02), none of 40 (live142 D_Mini08), 5 of 83 (live145 D_Combat03), about 13 of 178 (live131 D_Combat03).

New tests in `tests/test_puddles.py`; the first version's three failed without the change.
## First review (a Claude session): merge after fixes
Taken, tested by the lead: the bombs and beams (above); the cap on the patience; one heading on a free way; a new way after each dash; no dash where the walls are not known; the text on the puddles; a test that had become too loose. Known and left: a dash on a free way can be missing for a dodge within its recharge (no cost in bites in the model; beams, bombs and darts are not in it); with two pools near he may still turn from one to the other, as before.
## Second review
By another Claude session (merge after fixes, taken by the lead): the walk kept for a refused dash is kept only if nothing drawn lies on it; after a refused dash he offers none for 0.3 s, so that he fights rather than stand idle; a dash whose button a later guard takes back becomes that walk; a spent pool ends the count of the way to it. Open: the wall check may refuse leaps over the pits of D_Mini08 and D_Mini10; no way to a pool looks at the saws of D_Combat03.
After these changes the model of D_Mini14, two brutes, on other seeds: 12, 60 and 60 pairs gave 48.7 (SE 42.8), 16.2 (SE 13.3) and 14.6 (SE 11.9) HP less poison, 18.4 over all 132, less than the 28.4 above but within the noise; bites as before, 11 fights not cleared before and 9 after in the two sets of 60.
## Live check
`runtime/analysis/324/check_live.py LIVE` for HP a spell of poison; its own verdict line has 324's marks and is to be ignored here. Base 24.4 in live145's 13 spells (standard deviation about 34), 27.8 in the 26 before 324. After 30 spells: pass at 15 or less a spell; at 30 or more look at the costliest spells and revert if the dash made them worse. Look at every such dash from the first on: a hit within 0.6 s after it (a bite, a beam, a bomb) in more than one of four, of at least eight, is a reason to take the dash on a free way back.
