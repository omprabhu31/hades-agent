# 335: puddles thrown without a pose
Status: IN PROGRESS (built, model check to come, not reviewed)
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
- Closed-loop model of 279 with 55% of the shakes without a pose (`335/sim.py`), 24 seeds in D_Combat02: poison 136 to 166 HP, +29.9 (SE 24.2). No gain shown; the full run (`335/pairs.sh`, with a narrower variant `b`, in which such a shake does not add ground to keep off) decides.
