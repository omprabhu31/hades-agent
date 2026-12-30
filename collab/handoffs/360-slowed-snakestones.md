# 360: a Snakestone's beams that burn on under Demeter's Chill
Status: IN REVIEW
Owner: Claude (lead)
## Goal
He leaves a fan of beams that burns longer than usual, instead of standing in it.
## Finding
In live133 (D_Mini05, 6134.24 to 6134.92) beams burnt him 2.64 to 3.31 s after their launch and took his last 13 HP and a Death Defiance, with the dash ready. The policy forgets a fan after 2.5 s, the beams' usual time (found by the read-out of live133's checks).
- `runtime/analysis/fork_late.py`, forked beams' burns with every known launch more than 2.55 s old: 9 of 194 with a boon of Demeter (live130, live133), 0 of 547 without (live124, live126 to live128, live131, live132, live130 and live133 aside).
- Those of D_Mini05 come 0.13 s apart instead of 0.10 and end at 3.32 s: both are 1.33 times the usual. The Chill slows the crystal and its beams alike. At most ten stacks of 4% (`DemeterSlow`): 2.5 / 0.6 = 4.17 s.
## Change
- How much a crystal is slowed is not known, so nothing changes while no harm is done. If he loses health where a fan he saw fired lay after its usual time, and he holds a boon of Demeter, that fan counts as still burning, up to 4.17 s after its launch (`Fans.lingers`). The rules of `_feel_fan` for what may be a beam hold as they do for a pierced wall (poison, size of the loss).
- `_out_of_fans` looks as far ahead as each fan's own time.
- On screen: the beam is drawn and he feels it. The launch is one he saw, the boon is in the tray.
## Check
- `tests/test_snakestones.py`: 63 passed, 5 of them new.
- Replay with the recorded inputs (`runtime/analysis/360_replay.py`): live133 18 of 2,123 decisions in the Styx change, live130 20 of 5,472, live132 (no such boon) 0 of 1,340. In D_Mini05 he dashes out at 6134.28, after the first burn.
- Four fans are taken up again in live130 and live133. Three are real. In the fourth (D_Mini06, 2468.36) another crystal's fresh beam is the likelier cause; the old one was 3.7 s old. That costs needless steps for under a second.
## Live check
With a boon of Demeter, in the Styx: burns after a fan's usual time (`fork_late.py`): base 9 in two sessions, seven of them in one stand. Pass: no such stand of more than two burns in three sessions with her boons in the Styx. Revert: a hit by something else within 0.5 s of a move out of a fan that was over.
## Open
- The time before a slowed beam burns, its turning and the crystal's rhythm are slowed too and still reckoned as usual.
- Brimstones' beams (`brimstones.py`) have the same fixed 2.5 s. Not looked into.
