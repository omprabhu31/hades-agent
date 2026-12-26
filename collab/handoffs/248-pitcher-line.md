# 248: off the line of a Pitcher's balls
Status: IN REVIEW (2026-12-26)
Owner: Claude (lead). Based on `fix/247-three-bombs` (`417ec648`), which must be merged first.

## Goal
He is hit less often by a Pitcher's two balls (`BloodlessPitch`, fast and straight; `BloodlessPitchCurve`, slower, follows him).

## Why
240 throws in live107 to live113 hit him 53 times (0.22): curve ball 32 in 121, fast ball 21 in 119 (`runtime/analysis/247/throws.py`). In live109 to live113 Pitchers cost 399 HP.

## What the balls do (`runtime/analysis/247/ends.py`, `headings.py`, `curvefit.py`)
- Either ball leaves along the facing drawn during the charge. That facing was fixed for at least the last 0.48 s before all 240 throws. The throw comes about 0.51 s after the pose starts.
- As it throws, the Pitcher turns, so its facing after the shot is not the line.
- The fast ball ended within 12 units of that line at the median. The curve ball turns towards him, at a rate that grows by about 75 degrees a second each second.

## What was wrong
- During the charge the lane ran from the Pitcher to where he is now, so it moved with him and he never got off it.
- After the shot it took the facing of the turned Pitcher.
- 65 units wide for both balls, and held for 0.9 s, whether the ball was past or not. He dashed at the line, not at the ball.

## Change (`agent/policy/heuristic.py`)
- The line is the drawn facing from the charge, kept after the throw.
- `_add_pitch`: he cannot see beforehand which ball comes, so the line holds for both. It is as wide as the curve ball can bend by the time it reaches his distance, and its near end moves on with the slower ball, so ground behind the ball is free again.
- He walks off; the dash is for a ball that would meet him before he can.

## Rule 5
Input is the Pitcher in the picture: place, drawn facing, drawn charge, `firedAgo`. The launch log is for the analysis only. The near end of the line is a time since a throw he saw, as in the Spreader's rays; no ball's place is given to the policy.

## Checks
- **Real starts** (`runtime/analysis/248/onreal.py`, `realsum.py`): from 0.45 s before each of 220 recorded throws, with the room's map and everything else as recorded, his path chosen by the policy, against a model of the two balls. Hit by the model's ball: 69 with 247 alone, 31 with this (47 only before, 9 only after; sign test p = 3e-7). Dashes 127 to 59, swings 187 to 233. The model overcounts: on the recorded paths it gives 68 hits where 51 were real (49 in both). Other enemies' shots at the new path are not counted.
- **Replay** against 247: 315 of 34,162 decisions differ in live112, 421 of 34,581 in live113, all in Asphodel, nearly all of them moves.
- `tests/test_pitcher_line.py` (11). One older test expected a dash where he now has time to walk; changed. Suite 1,031; 1,376; 1,195; 1,149 passed (10 skipped, 1 xfailed); pyflakes clean.

## Live check
60 throws (`runtime/analysis/247/throws.py LIVE`; base 53 hits in 240): pass at 0.12 hits a throw or less, revert at 0.25 or more, or if fights with Pitchers get longer by a quarter.

## Not in this change
Tracking the curve ball itself: that would need the gates of 163.
