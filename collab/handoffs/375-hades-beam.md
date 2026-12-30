# 375: Hades' beams go on turning while he is out of the picture
Status: REVIEWED (Codex and a Claude session: merge after fixes, taken); live check open
Owner: Claude (subagent)
## Goal
He no longer stands still while Hades' beams (`HadesCastBeam360`) turn on to him. It cost 85 HP in 5 hits and a Death Defiance in live136 (`runtime/analysis/readout-136/report.md`, row 4).
## Facts
- **Cause: the policy's beams stood still.** Hades' eighteen beams follow his facing, 20 degrees apart. `styx.py` took that facing only from a look at Hades himself. From about 0.5 s after the launch at 4378.02 he was 603 units off and outside the picture (`lost_sight`), so the axis kept its last value (211 degrees) while the real one went on to 239.5.
- **The stand, look by look** (`trace.py live136 4377.9 4380.2`): 4377.98 dash out, two walks down, then (8285, 8753) from 4378.71. There the zone's clearance is 1.04 at every look until 4380.14, so no dodge was called for (`_evade_ranged` gives None). The fight wanted a walk back to Hades (heading 2); that walk enters the remembered beam, so the check turned it into standing. No way out was refused, because none was looked for. The dash counted as ready from 4378.71. The first burn came 1.58 s after the launch.
- **Pattern** (`stands.py`; live119, live124 and live126 have no beam cast): 20 casts (17 all round, 3 fans) in six fights, 14 hits, 209 HP. Seven hits (119 HP: live125 2, live136 5) fell while Hades was out of sight. He was so for five looks or more in 4 casts (live128 1, live134 1, live136 2); in 3 of these he stood for more than 0.3 s in a beam's way. With Hades in sight that happened once in the other 16 casts, without a hit.
- The other seven hits (live121 4, live125 1, live134 2) came with Hades in sight. This change does not touch them.
- **The turn**: `RotationMultiplier` 0.015 all round and 0.02 for the fan are 22.5 and 30 degrees a second (237). Measured all round: medians of 21.2 to 22.4 in the six fights.
## The change (`agent/policy/styx.py`)
While the beams are out and Hades' facing is not drawn (out of sight, or a look without it), `_turn_beams` turns the remembered axis after the hero at that rate, and no farther than on to him. As soon as he is seen again, his drawn facing counts. No other rule is touched and no number was fitted.
Hard rule 5: it uses the last facing he saw, the hero's own place and the known rate, not Hades' hidden facing. The beams themselves are drawn across the picture. This is the tracking of something seen that the instruction of 2026-12-22 allows (lead's reading).
## Verification (`runtime/analysis/375/`)
- **Axis while out of sight**, mean error in degrees, old to new: live125 3.6 to 0.2, live128 9.4 to 0.9, live134 6.1 to 0.1, live136 20.9 to 0.1 (`compare.py`).
- **Replay on the recorded looks** round all casts: 62 of 1,601 decisions differ (live121 0, live125 7, live128 5, live131 0, live134 11, live136 39), 61 of them with Hades out of sight.
- **What-if** (`whatif.py`): he walks on from the policy's own actions and the beams turn after him; burns of 0.1 s. The old code burns far more often in it than in the game (14 hits), so only the direction counts:

| | Played on from the launch, old to new | From 0.6 s after it, old to new |
|---|---|---|
| live134, live136 (found on) | 25 to 4 | 40 to 2 |
| live121, live125, live128, live131 (checked on) | 93 to 37 | 45 to 36 |

  By cast most of this gain cost no HP in the game: live134's 21 to 0 and live125's 56 to 0 from the launch are casts without a real hit. Only live136's second cast (15 to 0 from 0.6 s, 5 real hits) and live125's at 2720.6 (9 to 0, 2 real hits, Hades unseen in only 1 to 3 looks of a cast) had any. So the measured harm of a long stand with Hades out of sight is **one cast**. The model turns its beams by the same rule as the change, so it compares behaviour and proves no saving.

  No cast got worse, and the presses of attack or cast stay the same (15 and 8). In the checked fights the whole gain is live125's. live136's stand itself shows only from 0.6 s on: 15 burns to 0.
- **Tests**: three new cases in `tests/test_styx_fights.py`, all of all of which fail on the old code, and after the reviews six more: the turn over a long gap, no farther than on to him, looks without a drawn facing, and a hidden row whose place and angle are wrong. The file: 185 passed. Pyflakes clean on both files. The full suite was not run (a game was running).
## Live check (rule changed after the reviews)
`cut.py`, `compact.py`, `run375.py TAG`, `stands.py TAG` with the new session added to their lists. Casts count with Hades out of sight for five looks or more; there were 4 in 9 fights, so a verdict takes long.
- **From the first case on**: the tracked axis against the true one at every unseen look; mean error of 2 degrees or less (live136 had 20.9 before).
- **All** beam hits in those casts count, with Hades in view or not. Base: 5 hits, all in one of the 4 casts.
- Revert: hits in 3 of the next 5 such casts, or a Death Defiance lost after he left a place where the beam did not burn him.
- Told separately: stands in a beam's way (3 in the base, 2 of them unburnt, so not each is a fault), and burns after leaving one. The unseen part of a stand only.
- No pass or saving is claimed from five casts without hits: unchanged code would do that about one time in four.
## Open
- **Cover**: a true beam can lie on him without a burn, for 18 looks in live136's first cast (459 units off) and 21 in live128's second. In live136's first cast and live134's second the same gravestone (`SurfaceGravemarker07`) stands near the line from Hades to him (34 and 3 units by the room map; 187 in the cast that burnt), so cover is likely there, not proven. It does not explain live128's. The policy knows no cover, so it may now leave such a place.
- The beams are remembered for 3.1 s (`_BEAM_FIRES`, from 237), a little longer than their fuse of 3.0 s and the turning of 3.05 s, so a last dash can come up to 0.1 s after they end. Not changed here.
- The way out of eighteen beams close to Hades (live121, live125) is as it was; 316 tried that without success.
- A launch that itself falls out of sight stays as before: the beams then count as aimed at him. It did not occur in these 20 casts.
