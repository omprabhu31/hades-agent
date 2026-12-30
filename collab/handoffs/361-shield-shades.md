# 361: Two limits for the elite shield Shades
Status: IN REVIEW
Owner: Claude (lead); analysis 359 by Antigravity (`runtime/analysis/359/report.md`)

## Goal
Fewer hits by the punch and the spin of the shield Shades in Elysium. In live128 and live130 to live133
they cost 674 HP (70 hits), of which the elite ones 629.

## What was wrong
1. **He turned back too early.** From 420 units on he stopped walking away from the drawn punch and went back
   towards it. Over live121 to live133, 18 of 40 punches by elites hit him that had him 420 to 500 away at the
   last sight of the pose, none from over 500; all 18 after an order back towards the Shade. Ordinary ones hit
   with 0 of 11 at that distance. (359 counted 18 of 64; its launches include those of the spin.)
2. **He trusted the dash for too long.** `_SHIELD_DASH_END` was 0.28 s. Of 71 blows of the spin that came 0.06 to
   0.24 s after a dash was ordered none hit; of 19 after 0.24 to 0.28 s 12 hit (the reviewer: 0 of 73, 11 of 19).
   The lead's own count over 2,701 dashes against all attacks puts the end at about 0.24 s too.

## Change (`agent/policy/heuristic.py`)
- `_SHIELD_PUNCH_REACH` = 560 for the elite ones, unless a spin already runs, which then comes first. The ordinary
  ones keep 420: a longer reach would only spend a dash on them.
- `_SHIELD_DASH_END` 0.28 to 0.23.
- The two blows come 0.10 s apart, so one dash covers both only if it is ordered in a window of 0.07 s, and
  decisions are about 0.11 s apart. Where neither a walk nor a landing gets him out and no later decision covers the
  first blow, he now dashes for that one alone.

Only the drawn pose, the place on screen and his own dash are used.

## Check
- 411 tests in the files that name shield Shades pass; five mutations of the change are each caught.
- Toy closed loop (the reviewer's, 88 runs a scene, `runtime/analysis/361/closed_k.py`; a direction, not HP), hits
  before and now: open floor 16 and 0, wall behind 24 and 8, pocket 32 and 16. No run takes both blows.
- Replay (359, for a reach of 560 for all): 1.4% and 1.24% of the decisions change, 17 and 28 attacks or casts
  become retreats. Its savings (26 and 15 HP a session) are upper bounds.
- `test_with_a_wall_in_the_way_out_he_dashes_through_the_blow` relied on the cover that the data disprove. It
  now runs at ten offsets of his decisions and asks for a dash that covers the first blow at each.

## Live check
Punches by elites whose pose was drawn for 0.3 s or more (the spin's pose has the same name), and their spins:
- **Punch:** 60 of them, at any distance. Base 50 hits of 130 (38%). Pass at 15 or fewer, revert at 27.
- **Spin:** 60 spins, with or without a dash. Base 37 hits in 122. Pass at 10 or fewer, revert at 22.

## Reviews
1. A Claude session (`runtime/analysis/361/review-claude/`): merge after fixes. It found that the first version
   often did not dash at all when cornered, that ordinary Shades gained nothing, that a far punch could override the
   dodge of a near spin, and that the live check's base mixed punches with spins. All four worked in.
