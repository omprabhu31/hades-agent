# 306: the markers of the armoured Pest's bombs
Status: IN PROGRESS (in review)
Owner: Claude (lead)
## Finding
live123, D_Combat02: nine bombs hit him, 204 HP in one room. 275 answers a bomb only if he sees the Pest throw it, and most of these came from Pests 600 to 940 units above him, one from 1,100 units to the side. The place where a bomb comes down is drawn on the floor from the throw on (a ring of red arrowheads), and the bridge logs it (`info.groundWarnings`, kind `GrenadierWeapon`), but the gate of `agent/env/lightning.py` held it back until someone had checked it against clips.

`runtime/analysis/306/known.py` over live116 to live119, live121 and live123: 69 bombs, 43 with a throw the policy was told of (12 hit), 26 without (7 hit, all but one of them in live123). The marker lay in the picture's box for the whole flight of 68.
## Check of the markers against clips
`runtime/analysis/306/align.py` finds a clip's offset against the log from the camera's motion (phase correlation of frames with `obs.view`); within one clip the offsets agree to 0.05 s.
- **When:** in the strips looked at (live123 at 3740.25 and 3761.33, live116 at 4185.79, live117 at 2102.25) the ring is clear 0.07 s after the throw; in live123 at 3750.03, behind an explosion, at 0.13 s. With 0.07 s for the alignment: 0.20 s.
- **Where:** the logged place was the target of the throw, not the ring. The bomb goes along the line of the launch as far as the target plus the barrel's length (`BarrelLength = 55` in `EnemyWeapons.sjson`), and the line points to where he was 0.2 s before (291). That place is within 14 units of the recorded end of each of the 69 bombs, 3.5 in the median (`ring.py`; the target itself: 55 in the median), and the rings seen in the frames (`overlay.py`) lie off the target the same way. All 20 hits lie inside the damage area (349 by 164) round the bomb's end, not all of them round the target (`pairs.py`). The ring drawn is larger than the damage area, about 410 by 205.
- **How long:** the bridge meant to take the row away at the bomb's end but never did: that event has no volley number and its place is not the target. The row stayed until 2.0 s (Codex's first finding).
## Change
- `mod/AgentBridge.lua`: a row of `GrenadierWeapon` has the ring's place, from the thrower's place and angle at the launch, and goes at the bomb's end (of that thrower's rows within 40 units of it, the one whose time is up), or 0.04 s after the time of the lob should that event be missed (none of the 69 was; the latest bomb came 0.021 s after it). Place, angle and time are taken at the request; no row if the launch notice comes more than 0.06 s later or finds the thrower elsewhere or turned (`pose.py`: from 0.05 s before to 0.05 s after 54 launches none moved more than 0.1 units or turned). Logging only as before (`info.groundWarnings`); nothing in the game is touched.
- `agent/env/lightning.py`: these rows pass from 0.20 s on, if their centre is in the same box as the Furies' circles; only kind, place and age. The mini-boss's volley has no rows.
- `agent/policy/pest_bombs.py`: each ring is one bomb, known again by its place and time. It gives the bomb of a throw he saw its true place and, from that, its time. A ring alone comes down 1.2 to 2.1 s after the throw (26 recorded ones: 1.52 to 2.08 s) or later while it is still drawn. When a ring is gone that would show, the bomb is over. A ring whose place he could not see at the look before has no known time: its age is not used. The estimate for a throw whose ring is not drawn yet has the barrel's 55 units as well.
- Nothing about the Pest that threw a ring he cannot account for is passed or used.
## Recorded sessions (`track.py`: rings as the new bridge gives them, through the gate and the tracker, both phases of the decisions)
69 bombs in live116 to live119, live121 and live123: never one too many or too few, and all 20 hits foreseen half a second before (base: 7 or 8 of them by throws the policy was not told of). The same with 0.2 and 0.3 s between looks (`STEP=4`, `STEP=6`), for the hits that have a look in that time (95 of 120 in the slowest).
## Model (`sim2.py`: 291's with the bombs coming down where they really do; before is `main`; two Pests, 24 fights a row, D_Mini10 36)
| Room | Pests start | HP a fight before | after | bombs that hit before | after | seconds before | after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D_Combat03 | in view | 84.4 | 50.0 | 81 of 389 | 48 of 390 | 18.5 | 18.6 |
| D_Combat03 | out of view | 104.2 | 56.2 | 100 of 365 | 54 of 404 | 18.6 | 19.4 |
| D_Mini10 | in view | 143.1 | 85.4 | 206 of 616 | 123 of 569 | 19.4 | 17.9 |

Before: 387 of 1,370 bombs hit (28%), in the sessions 20 of 69 (29%). Other enemies are not modelled. 99 of 100 decisions under 31 ms, the slowest 75 ms, with three models running at once. Tried with the second version (`9b06eedb`: 60.4, 58.3 and 96.5 HP): he stays on for 0.5 or 0.58 s instead of 0.42 s after a swing (`_WRATH_HOLD`), over 48 fights 78 and 61 HP against 76: not clear, left.

The first version (`aadac8d5`) used the target's place and the row's 2.0 s; its model had both faults as well.
## Checks
Full suite 5,667 passed, 10 skipped, 1 xfailed; pyflakes clean. `tests/test_fury_lightning.py` held the old exclusion of this kind; it now asks for the mini-boss's kind and for the two ends of the time in which a marker passes.
## Live check
`runtime/analysis/306/known.py LIVE` (line LIVE CHECK): bombs that hit him, each damage event once, base 20 of 69. Pass at 3 of 20 or fewer; revert if a row is seen without its ring or stays after the blast (`deaths.py`, line LIVE CHECK: the last row of a ring is no more than 0.1 s after the end of its bomb).
## Reviews
Codex, of `aadac8d5`: merge after fixes. The row outlived the ring and a ring that came into view gave away when it was thrown; two bombs at one place 0.04 s apart became one, and a ring seen before its throw became two; the time did not follow the corrected place; `live` and `strikes` disagreed at the last moment. All answered above. Kept: three bombs about to hit weigh more than a walk that leads into another attack (75 HP; since 275); he looks at every 0.1 s of a ring's time, a shorter crossing of its edge can be missed (the area is 16 by 14 units larger than the damage).

Antigravity, of `aadac8d5`: do not merge, the place was wrong. Found from the clips without the formula; for the eight bombs it named the new place lies within 13 units of the recorded end (`named.py`), also for the one it could not explain (live116 at 4194.14: ring seen about 235 right and 117 up of the target, formula 204 and 130, end 207 and 127).

Antigravity, of `9b06eedb`: merge after fixes. The rings of 12 bombs in the clips lie where the formula puts them; own runs of the model at other seeds: 98 to 47, 73 to 54 and 153 to 99 HP. Answered by the lead (tested, not reviewed again):

- a ring that came into view before its thrower was counted twice: the ring now stands for that throw, with its time left open;
- a ring at the first look in a room was taken as just drawn: its age is no longer used;
- of two rings of one thrower at one place the oldest went at a bomb's end, now the one whose time is up;
- tests for `SOONEST`, `LATEST`, `MARKED` and `KEPT`; eight deliberate faults are each caught. `track.py` as before: 69 bombs, none too many or too few, 20 of 20 hits foreseen.

Codex, of `9b06eedb`: merge after fixes. Answered:

- a spent ring could still be published: 0.04 s instead of 0.1 s after the lob if the end event is missed, and no row when the launch notice is late (they come about one frame after the request: in 12 of 65 a row 0.05 s apart from the next caught one waiting), which also covers an end before the notice and a thrower that has turned;
- a ring's age was used when only the time of the last look, not its place, spoke for it: its place must have been in the picture then as well;
- at 0.2 and 0.3 s between looks one bomb became two (4 and 9 looks): the predicted place was up to 274 units off, so 300 units now; an older ring is no longer taken for a throw whose own ring is not due;
- a ring that is drawn keeps its bomb alive past the expected time; without the bridge's picture no ring counts as gone;
- the live check counts each damage event once (20 of 69) and measures a ring's last row against the end of its bomb.

Both faults that its deliberate changes had left uncaught, and eleven more, each fail a test now.

Codex, of `43d26394`: merge after fixes; the hidden age, the missing picture and the late rings are settled. Answered by the lead (tested, not reviewed again):

- the end of a row counted from the launch notice and its place was taken then: both now from the request (see Change);
- a nearer older ring could take the place of one whose time fits the throw: those that fit go first, and an older ring that stands for a throw always keeps an open time;
- one older ring could hide two throws: it stands for one;
- `known.py` counts damage also after the last Pest and ring are gone, two hits in a frame as two; `deaths.py` judges a ring only if exactly one launch and one end fit it, and prints the rest as not judged. Tried on made-up logs with these cases.

19 deliberate faults in the new rules each fail a test.
