# 247: out of a Grenadier's three bombs
Status: IN REVIEW (2026-12-26)
Owner: Claude (lead)

## Goal
He is no longer hit by the burst of three bombs (`BloodlessGrenadierCluster`) that a Grenadier throws round itself.

## Why
live107 to live113 log 340 throws of Grenadiers and 240 of Pitchers with their hits (`runtime/analysis/247/throws.py`):

| Attack | Throws | Hits | Hits a throw |
|---|---|---|---|
| three bombs | 45 | 26 | 0.58 |
| Pitcher, curve ball | 121 | 32 | 0.26 |
| Pitcher, fast ball | 119 | 21 | 0.18 |
| single lob | 295 | 24 | 0.08 |

In live109 to live113 the burst cost 244 HP in 21 hits.

## What the burst does
- The bombs fly out at 0, -120 and +120 degrees from the facing. The log has the end of each: 135 bombs of 45 bursts (`bombends.py`) came down 217 units out on a circle flattened to 0.75 (the data's `ProjectileAngleOffsetScaleY`), 6 units off at the median, 17 at 90%, at 0.755, 0.827 and 0.898 s after the shot (medians). Each blast is the game's 280 by 162.
- The facing that counts is the one drawn before the shot, still for the last 0.6 s. As it fires, the Grenadier turns to leap away, by up to 113 degrees within 0.15 s; the launch log has a facing from within that turn, 9 degrees off at the median.
- The first version (`42645a01`) used a fit to hits alone: 190 units, not flattened (`fit2.py`).

## What was wrong
- One circle round the thrower (280 in Tartarus, 465 in Asphodel) in place of three blasts: he left it and stood where a bomb fell, or walked back in.
- The dash went at the shot, 0.7 s before the first blast.
- Recognition: 23 of the 33 bursts of live111 to live113, with 8 false ones. Bursts of the ordinary Grenadier were left out (4 of 4 hit).

## Change
- `agent/policy/bomb_bursts.py`: `Burst` (the three blasts and their times), `caught`, `ways_out` (for each heading, the shortest walk that is clear of each blast when it goes off).
- `agent/policy/heuristic.py`:
  - **Recognition** in `_ranged_threats`: a shot with no lob's charge drawn for 1.3 s, no other shot for 0.9 s, in view for 0.5 s, the thrower standing still. A leap aside resets the same clock; the thrower then moves, and the burst is dropped. A lob's charge was drawn until 0.29 s or less before each of 295 lobs, and not for 1.42 s or more before each of 45 bursts. The lob's memory is 0.6 s now (1.0 before).
  - **Dodge** (`burst_dodge` in `_evade_ranged`): the shortest walk that is clear in time, past all other hazards. If he is still on a blast when it is due, he dashes, so that the 0.24 s of protection cover it. Until then the dash is kept. If no dash gets him past all three, one that misses the first two will do. No swing with a bomb due within 0.45 s.
  - The bombs stay after the thrower has leapt out of the picture or died.

## Rule 5
Input is the Grenadier in the picture: place, facing, drawn charge, `firedAgo`. The launch log is used for the analysis only. The bombs are calculated from a throw he saw, as in the lanes of Louts, Thugs and Pitchers.

## Checks
- **Recognition**, recorded sessions through the policy (`found.py`, `checkfound.py`): 42 of 45, 2 false; place within 0.1 units, launch within 0.01 s.
- **Real starts** (`onreal.py`): from the 45 recorded bursts, with the room's map and everything else as recorded, his path chosen by the policy for 1 s, against the logged landing places. Main: hit in 27 (recorded: 24 of these 45 with a hit). This change: 3. One was not recognised, one has no decision for 0.74 s, in one he is cornered by lava and misses two bombs of three. Other enemies' shots at the new path are not counted.
- **Model** of whole fights (`sim.py`, open floor, 40 fights each; not evidence of play). Bombs that hit a burst, main to this change: one Grenadier, Tartarus, 0.105 s: 0.95 to 0.00; two, Tartarus, 0.15 s: 0.67 to 0.00; two, Asphodel: 0.38 to 0.00 (0.105 s), 0.29 to 0.00 (0.15 s). Fight times 11.8 to 12.0, 31.6 to 32.4, 24.7 to 24.8, 32.3 to 32.5 s. Hits by single lobs about the same.
- **Replay** against main: 88 of 34,162 decisions differ in live112, 91 of 34,581 in live113, in Tartarus and Asphodel only.
- `tests/test_bomb_bursts.py`; four older tests of the single circle removed, two rewritten. Suite 1,029; 1,359; 1,230; 1,109 passed (10 skipped, 1 xfailed); pyflakes clean.

## Live check
30 bursts (`runtime/analysis/247/throws.py LIVE`, `clusters.py`; base 26 hits in 45): pass at 0.15 bombs a burst or less, revert at 0.40, or if fights with Grenadiers get longer by a quarter.

## Not in this change
The Pitchers' throws, the bomb a dying Grenadier drops (8 hits), single lobs.
