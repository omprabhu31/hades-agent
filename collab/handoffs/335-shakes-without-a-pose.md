# 335: puddles thrown without a pose
Status: DONE, merged 30 December 2026
Owner: Claude (lead); finding by the Claude reviewer of 334
## Goal
He leaves a puddle at the first dose also when the rat threw it without its wind-up pose.
## Context
- live130 D_Combat02 (depth 50, fatal, 91 HP): he stood through the first two doses. Three brutes had thrown puddles without the shake's pose, which is the only sign `agent/policy/puddles.py` goes by. By the game's scripts a brute that cannot attack fires `RatPoisonShake` directly (`AttackFailWeapon`); that it was stunned is inferred.
- Shakes without a pose: 16 of 33 (live127), 3 of 7 (live128), 20 of 35 (live130 without D_Mini04). `runtime/analysis/334/review-claude/classify.txt`.
- On screen: the lobs are drawn, and the rat's row carries `firedAgo` for a launch in view.
## Change
`Puddles._launched`: a new launch of a brute in sight, at most 0.4 s old, counts as a shake, unless it comes 0.45 s or more after the start of a bite's pose last seen within 0.35 s of it.
## Checks so far
- `runtime/analysis/335/check.py` on the recorded frames of live127, live128 and live130: of 265 launches told, 21 of 21 bites are taken for bites, 228 of 244 shakes for shakes; first doses marked at once 18 of 18 (17 before).
- Replay on the recorded path (`335/rp.py`): 26 of 116 decisions change in the fatal room, the first at 2498.95 (a dash instead of standing), 1 of 132, 2 of 239, 0 of 168 and 0 of 264 in four other rooms.
- Closed-loop model of 279 with 55% of the shakes without a pose (`335/sim.py`), 24 seeds in D_Combat02: poison 136 to 166 HP, +29.9 (SE 24.2). Too few to tell.
- The full run, 320 paired seeds a room, same model: D_Combat02 poison 164.6 to 146.2 HP (-18.4, SE 9.6), bites +1.6 (1.5), +0.6 s (0.4); D_Combat03 310.5 to 256.8 HP (-53.7, SE 9.9), bites +2.0 (1.8), +0.9 s (0.3). The narrower variant `b` (such a shake adds no ground to keep off) gains less: -10.5 (8.6) and -25.7 (7.8). So the change stays as built.
- Review by Antigravity (merge after fixes): over live127, 128, 130 and 131 53 of 107 shakes had no pose, but 16 of those follow a bite's pose and are still missed, so 37 of 107 (0.35) are told by this change and the model's 0.55 is too kind. No other launch of theirs is taken for a shake; two more real first doses are marked (live130, live131). A bite begun out of the picture counted as a shake: corrected.
- Second review by Codex (merge after fixes; done): no launch counts before the bridge's first picture of a visit; a bite that has only just come into view does not explain an earlier launch; a row without a place does not use the launch up.
- At the realistic share (0.35), 320 paired seeds a room: D_Combat02 -0.4 HP (SE 7.4), D_Combat03 291.3 HP, -26.6 (10.1), bites +3.4 (1.4). Merged for the second room.
## Live check
`runtime/analysis/334/view_stats.py`, `324/check_live.py`: HP a spell together with 324 and 334 (base 27.8, revert bar 40), and the seconds he stands in a puddle before the first dodge.
