# 306: the markers of the armoured Pest's bombs
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Finding
live123, D_Combat02: nine bombs hit him, 204 HP in one room. 275 answers a bomb only if he sees the Pest throw it, and most of these came from Pests 600 to 940 units above him, one from 1,100 units to the side. The place where a bomb comes down is drawn on the floor from the throw on (a ring of red arrowheads), and the bridge logs it (`info.groundWarnings`, kind `GrenadierWeapon`), but the gate of `agent/env/lightning.py` held it back until someone had checked it against clips.

`runtime/analysis/306/known.py` over live116 to live119, live121 and live123: 69 bombs, 43 with a throw the policy was told of (12 hit), 26 without (7 hit, all but one of them in live123). The marker lay in the picture's box for the whole flight of 68.
## Check of the markers against clips
`runtime/analysis/306/align.py` finds a clip's offset against the log from the camera's motion (phase correlation of frames with `obs.view`); within one clip the offsets agree to 0.05 s.
- **When:** in the strips looked at (live123 at 3740.25 and 3761.33, live116 at 4185.79, live117 at 2102.25) the ring is clear 0.07 s after the throw; in live123 at 3750.03, behind an explosion, at 0.13 s. With 0.07 s for the alignment: 0.20 s.
- **Where:** `overlay.py` draws the logged place over the frames of five bombs. Where the ring can be read its centre is within about 60 units of the logged place, inside the error of the picture's centre (up to 85 units, handoff 166). The ring drawn is larger (about 410 by 205 or a little more) than the damage area (349 by 164).
## Change
- `agent/env/lightning.py`: rows of `GrenadierWeapon` pass from 0.20 s to 2.0 s after the throw (when the bridge drops them), if their centre is in the same box as the Furies' circles; only kind, place and age. The mini-boss's volley has no rows.
- `agent/policy/pest_bombs.py`: a marker puts the bomb of a throw he saw in its true place. A marker alone is a bomb that comes down at some time from 1.2 to 2.1 s after the throw (26 recorded ones: 1.52 to 2.08 s): he has to be out of it for all of that. A bomb is remembered for 2.5 s, since the row often outlives the marker.
- Nothing about the Pest that threw it is passed or used.
## Model (`runtime/analysis/306/sim.py`: 291's, with the markers; two Pests, 24 fights a row, D_Mini10 36)
| Room | Pests start | HP a fight before | after | bombs that hit before | after | seconds before | after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D_Combat03 | in view | 52.1 | 18.7 | 50 of 389 | 18 of 463 | 18.6 | 21.0 |
| D_Combat03 | out of view | 54.2 | 35.4 | 52 of 364 | 34 of 480 | 18.2 | 22.6 |
| D_Mini10 | in view | 52.8 | 59.7 | 76 of 588 | 86 of 653 | 18.6 | 20.5 |

In the narrow D_Mini10 the share of bombs that hit is the same: they are ones he knew of and could not leave in time. The fights take 10 to 24% longer. Other enemies are not modelled. Slowest decision 37 ms (29 before).
## Checks
Full suite 5,638 passed, 10 skipped, 1 xfailed; pyflakes clean. `tests/test_fury_lightning.py` held the old exclusion of this kind; it now asks for the mini-boss's kind and for the two ends of the time in which a marker passes.
## Live check
`runtime/analysis/306/known.py LIVE`: bombs without a throw he was told of that hit him (base 7 of 26). Pass at 2 of 20 or fewer; look at the seconds a room with Pests takes.
## Reviews
