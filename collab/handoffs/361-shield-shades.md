# 361: Two limits for the elite shield Shades
Status: DONE (merged; live check open)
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
- `_SHIELD_PUNCH_REACH` = 560 for the elite ones, unless a spin close by or a blow that needs the dash (a sword
  Shade's) comes first. The ordinary
  ones keep 420: a longer reach would only spend a dash on them.
- `_SHIELD_DASH_END` 0.28 to 0.23.
- The two blows come 0.10 s apart, so one dash covers both only if it is ordered in a window of 0.07 s, and
  decisions are about 0.11 s apart. Where neither a walk nor a landing gets him out and no later decision covers the
  first blow, he now dashes for that one alone.

Only the drawn pose, the place on screen and his own dash are used.

## Check
- 778 tests in the files that name shield or sword Shades pass; eight mutations of the change are each caught.
- Toy closed loop (the reviewer's, 88 runs a scene, `runtime/analysis/361/closed_k.py`; a direction, not HP), hits
  before and now: open floor 16 and 0, wall behind 24 and 8, pocket 32 and 16. No run takes both blows.
- Replay (359, for a reach of 560 for all): 1.4% and 1.24% of the decisions change, 17 and 28 attacks or casts
  become retreats. Its savings (26 and 15 HP a session) are upper bounds.
- `test_with_a_wall_in_the_way_out_he_dashes_through_the_blow` relied on the cover that the data disprove. It
  now runs at ten offsets of his decisions and asks for a dash that covers the first blow at each.

## Live check
Punches by elites whose pose was drawn for 0.3 s or more (the spin's pose has the same name), and their spins:
- **Punch**, him 420 to 560 away at the last sight of the pose: base 18 hits of 49. 30 of them: pass at 5 or fewer,
  revert at 15; between them on to 60, then pass at 14 or fewer, else the lead decides. Guard, at any distance (base 50
  of 130): revert at 30 hits in 60.
- **Spin**, with or without a dash: base 37 hits in 122 spins. 60 spins: pass at 10 or fewer, revert at 26; between them
  on to 120, then pass at 25 or fewer, else the lead decides.

## Reviews
1. A Claude session (`runtime/analysis/361/review-claude/`): merge after fixes. It found that the first version
   often did not dash at all when cornered, that ordinary Shades gained nothing, that a far punch could override the
   dodge of a near spin, and that the live check's base mixed punches with spins. All four worked in.
2. A second Claude session (`runtime/analysis/361/review-claude-2/`): merge after fixes. A far punch took the dash
   from a sword Shade's swing close by (now it does not: 120 of 120 due dashes are given again, 25 and 30 before),
   any spin however far off switched the longer reach off (now only one near him), the live check could fail a
   change that works (rewritten), and a step that gets him out had no test (added). These fixes are tested, not
   re-reviewed.

## Open
- Two elites spinning 0.1 to 0.2 s apart around a cornered hero: slightly more hits in the reviewer's toy loop
  (28 to 34 and 51 to 60 in 36 runs). 2 of 130 recorded punches overlapped so; left as it is.
- The same loss of the dash to a sword Shade exists when the elite is within 420 (0 of 120 given at 350). Older than
  this change.
