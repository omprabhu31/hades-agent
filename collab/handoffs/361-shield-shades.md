# 361: Two limits for the elite shield Shades
Status: IN REVIEW
Owner: Claude (lead); analysis 359 by Antigravity (`runtime/analysis/359/report.md`)

## Goal
Fewer hits by the punch and the spin of the shield Shades in Elysium. In live128 and live130 to live133
they cost 674 HP (70 hits), of which the elite ones 629.

## What was wrong
1. **He turned back too early.** `_LUNGE_REACH["ShadeShield_AttackCharge"]` was 420: from that distance on he
   stopped walking away from the drawn punch and went back towards it. Over live121 to live133, 18 of 64 punches
   hit him that were drawn with him 420 to 500 away, and none of 36 from over 500.
2. **He trusted the dash for too long.** `_SHIELD_DASH_END` was 0.28 s. Of 71 blows of the spin that came 0.06 to
   0.24 s after a dash was ordered none hit; of 19 after 0.24 to 0.28 s 12 hit. The lead's own count over
   2,701 dashes against all attacks puts the end of the protection at about 0.24 s too.

## Change (`agent/policy/heuristic.py`)
- `_LUNGE_REACH["ShadeShield_AttackCharge"]` 420 to 560.
- `_SHIELD_DASH_END` 0.28 to 0.23. A dash that would have to cover a blow further off now has to land outside the
  spin, or waits for the next decision.

Only the drawn pose, the place on screen and his own dash are used. The spin (2) belongs to the elite ones
only; the reach (1) holds for the ordinary ones as well.

## Costs
- Replay (359, not a closed loop): 1 changes 1.4% of the decisions in the discovery visits and 1.24% in the
  held-out ones. 17 attacks or casts became retreats and 6 the other way in the first set, 28 and 0 in the second.
  2 changes 0.13% and 0.20%, no swing lost.
- Before an ordinary shield Shade he already dashed sideways at the start of the pose when closer than 420; on
  open floor in a test he now does so up to 560 as well. In the replay the number of dashes changed by 5 in 11,993
  decisions and by 0 in 7,366.
- The savings in 359 (26 and 15 HP a session) are upper bounds: a replay cannot show what would have come next.

## Test changed
`test_with_a_wall_in_the_way_out_he_dashes_through_the_blow` expected a dash 0.15 and 0.25 s before the two
blows, i.e. relied on the cover that the data disprove. Its clock is shifted by 0.03 s, so that they are 0.12 and
0.22 s off; the dash through them is still required.

## Live check
- **Reach:** the next 60 drawn punches with him 420 or more away at the start of the pose: pass at 10% hits or fewer
  (base 18 of 100 from 420 on, 18 of 64 in 420 to 500); revert at 16% or more, or if rooms with
  shield Shades take over 25% longer.
- **Dash:** the next 20 blows of the spin with a dash ordered 0.06 to 0.30 s before: pass 1 hit or fewer, revert at 3.

## Report
Verification and reviews: see below.
