# 191: The Witches' Circle's Cone and Radial shots reach the policy
Status: IN REVIEW
Owner: Claude (lead)
Branch: `feat/191-circle-shot-rows`

## Goal
Fewer HP lost in `B_MiniBoss02`, the room where he dies most: 17 visits in live084 to live104, 178 HP lost on average, 10 deaths.

## Why rows, and why now
- 148, 151 and 176 changed the fight without knowing the shots, and none of them helped.
- Another door is seldom the way out: at 12 of 17 entries every door he could take was marked.
- 175 found that Cone and Radial can be calculated, on one visit only. The user's rule is that a weapon's shots reach the policy only if they pass the live check. Sessions since then allow it.

## The live check (`scripts/shot_probe_report.py`)
The models are those of 175, fitted on live098 and unchanged. Limits: median 40, p90 80, ghosts 5%. Never fitted on:

| | Launches | Median error, by session | p90, by session | Result |
| --- | ---: | ---: | ---: | --- |
| Cone, live099, 100, 102, 104 | 240 | 7.4 to 10.1 | 11.9 to 14.2 | pass (live102 alone, 5 launches, is too few) |
| Radial, the same | 110 | 7.7 to 10.2 | 12.0 to 13.1, live102 60.4 (6 launches) | pass |
| Cross, the same | 429 | 62 to 124 | 196 to 344 | **fail: no rows** |

**Part C, the clip check** (after the first review; five clips of live099, 100 and 104, their clocks set by the health number in the HUD, not by the shots):

| | Cone | Radial |
| --- | ---: | ---: |
| Positions shown in play | 16,987 | 13,065 |
| A drawn shot within about 35 units, by clip | 82% to 92% | 90% to 93% |
| The same 130 units to a random side | 26% to 34% | 18% to 27% |

- The match peaks at the expected video frame or the one after it (then 88% to 98%), and is at the control's level three frames away.
- By eye, 30 launches (the report's candidates, ring of 100 units): a shot in the ring for 15 of 15 Radials and 14 of 15 Cones. With so many shots about, that says less than the table. The 15th is live099's launch at 1911.6, where nothing is drawn; `ShotView` gave no row there either. Why is not known.

## The change (`agent/env/shot_view.py`)
- `CIRCLE` joins the allow-list. The projectile is the Spreader's own (`SpreadShotWeapon`), so the row kind is `bolt`, and 188's timed dodge uses it in every `B_` room. No policy code changes.
- The pellets leave 0.075 s apart. Until one leaves it has no row and no other sign, and gate 2's 0.1 s starts afterwards. One whose caster is stopped first never has a row.
- **Gate 4, found on the way.** When a caster dies up to 70 pellets end at once, but the bridge sends 32 deaths a snapshot, so rows outlived their shots by up to 0.5 s (275 rows in five sessions). Now nothing is shown while a snapshot's list of deaths is full. 0 such rows left, no warning lost.
- The wall gate is unchanged, though it drops shots at low tombs they fly over (175).

## What it gives
**Replay** of live098, 099, 100, 102 and 104 (`scripts/shot_rows_replay.py --circle`): 160 of 184 Cone and Radial hits had a row at least 0.3 s before (114 of 127, 46 of 57).

**Closed loop** (188's simulator, adapted: 104 windows of 4 s, 9 visits; the real policy moves the hero, the recorded casters fire at him; the Cross hurts him but has no rows; shots fly over what does not stop them):

| Hits | Without rows | With | 95% of the change, over visits | Visits better, worse |
| --- | ---: | ---: | --- | --- |
| Seed 0 | 590 | 309 | -399 to -173 | 9, 0 |
| Seed 1 | 567 | 283 | -400 to -179 | 9, 0 |
| 0.05 s delay before each action | 628 | 339 | -384 to -198 | 9, 0 |

- Cone and Radial 398 to 111, Cross 192 to 198 (seed 0).
- **The cost:** swings 321 to 234 (-27%), and in sword reach 42% of decisions instead of 58%. The simulator does not make the fight longer for it. If the fight grew in proportion, about 28% fewer hits would be left of the 48%.
- **How far to trust it:** on his recorded path it finds 427 hits for 260 recorded (1.6 times too many). Only the comparison counts. No live saving is claimed.
- Tried and dropped, no effect: letting a swing go before a dodge that saves less than 0.45, 0.8 or 1.5 hits; keeping an approach step that is as safe as standing.
- A decision with ten or more rows takes 1.1 ms (median), 99% under 41 ms (live100; main 50).

## Live check
Cone and Radial hits a launch. Base, live098 to live104: 184 of 511 (0.36); the Cross 86 of 562 (0.15).
- **Judge at 150 launches or more over at least 5 visits:** pass at half the base or less.
- Revert if at 100 launches or more the hits a launch are above the base, or if the median fight is over 40% longer than the base (combat seconds over nine visits, median 56).
- Report as well: HP lost a visit (base 178), deaths, Cross hits a launch, swings a second.

## Tests
`tests/test_shot_view.py`: models equal to the scored ones, no sign before a pellet leaves, a stopped pellet never shown, the full range of the last one, nothing shown while deaths may be waiting, the limit equal to the bridge's. `tests/test_wave_rows.py`: the allow-list. Five mutants, all caught. Full suite: 3,374 passed, 10 skipped, 1 xfailed; pyflakes clean.

## Reviews (of c4645fb)
Antigravity: approve with changes. Reproduced the live check, 160 of 184, 275 to 0 rows after a death, and live102 of the closed loop; 14 of its 14 mutants are caught. It confirms from the bridge's code that hiding on a full death list is enough.
- Taken: part C was missing (above); the median fight is 56 s, not 60.
- Noted: the full death list also hides shots elsewhere (22 of 91 such snapshots, in four other rooms); no warning was lost.
- Not a fault: `_circle_cone_threats` was said to add its guessed lanes to the timed dodge. Its only caller is `_circle_step`, which nudges idle steps.

Scripts and data: `runtime/analysis/191` (git-ignored).
