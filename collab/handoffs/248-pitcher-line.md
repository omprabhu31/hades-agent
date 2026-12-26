# 248: off the line of a Pitcher's balls
Status: DONE (2026-12-26), reviewed by Antigravity and Grok; live check open
Owner: Claude (lead)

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
- In 44 of 249 recorded poses the picture shows one pose for over 0.7 s (6.1 s at most) while the charge begins anew. The throw is then due 0.48 s after its last turn at the earliest, and a pose that has outlasted both times costs no dash.
- He walks off; the dash is for a ball that would meet him before he can.

## Rule 5
Input is the Pitcher in the picture: place, drawn facing, drawn charge, `firedAgo`. The launch log is for the analysis only. The near end of the line is a time since a throw he saw, as in the Spreader's rays; no ball's place is given to the policy.

## Checks
- **Real starts** (`runtime/analysis/248/onreal.py`, `realsum.py`): from 0.45 s before 220 of the 240 recorded throws (the other 20 fall within an earlier one's 1.4 s), with the room's map and everything else as recorded, his path chosen by the policy, against a model of the two balls. Hit by the model's ball: 69 with 247 alone, 30 with this (47 only before, 8 only after; sign test p = 8e-8). On the 199 throws where the model is right about the recorded path: 63 to 27. Dashes 128 to 59, swings 188 to 234. The model overcounts: on the recorded paths it gives 68 hits where 51 were real (49 in both). Other enemies' shots at the new path are not counted. The model and the policy share the line and the speeds, so the live check decides.
- **Replay** against 247: 315 of 34,162 decisions differ in live112, 421 of 34,581 in live113, all in Asphodel, nearly all of them moves.
- `tests/test_pitcher_line.py` (20). One older test expected a dash where he now has time to walk; changed. Suite 1,053; 1,300; 1,227; 1,187 passed (10 skipped, 1 xfailed); pyflakes clean.

## Reviews
Antigravity and Grok on `1cca2f32`: both "merge after fixes". The checks above are from after the fixes, which were tested but not reviewed again. Antigravity confirmed the fixed facing (0 of 240 moved in the last 0.50 s) and the fast ball's path on all sessions and on live112 and live113 alone.
- Antigravity: a new charge in the same look took over the line of the throw before it. Fixed; so is a second Pitcher with the same id.
- Both: a long gap lost the line of the charge. It holds for 0.45 s now (0.25 before).
- Both: a long pose counted as a throw due at once. Fixed, see above.
- Both: tests for these, for two Pitchers, a Pitcher's death, a room change and one outside the picture. Added.
- Antigravity: the curve ball bends past the cap of 220 (59 of 121; 2 of its 33 hits). Kept: with 260 or 300, or with the near end farther back, the model gives 29 or 30 hits instead of 30.
- Both: the near end lies half a width farther back than the ball. Kept, because the curve ball falls back on its bend; the docstring says so.

## Live check
60 throws (`runtime/analysis/247/throws.py LIVE`; base 53 hits in 240): pass at 0.12 hits a throw or less, revert at 0.25 or more, or if fights with Pitchers get longer by a quarter.

## Not in this change
Tracking the curve ball itself: that would need the gates of 163.
