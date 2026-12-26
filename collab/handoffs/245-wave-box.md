# 245: a wider box for the Wave-Makers' waves
Status: DONE (live check open)
Owner: Claude (lead)
## Why
Gate 1 of 163 gives the policy a drawn shot only within 810 by 350 of the picture's centre. The Wave-Makers' waves are fast (985 units a second where most come in), so of 436 hits in 14 sessions 133 had a row 0.3 s before. The user allowed a wider box for these waves, up to near the picture's edge and never outside it, once checked against recorded waves (2026-12-26).
## Measured (`runtime/analysis/245/wavebox.py ROOT LIVE`, `wbsum.py`, from the main checkout)
live096 to live113, 1,600 waves; at each of 936 recorded deaths of a wave the filter still followed, its calculated place against the real one:

| Box | Waves that ended in it | Of these really outside the picture | Nearest to its edge | Hits with a row 0.3 s before (of 436) | Their HP (of 2,987) |
|---|---|---|---|---|---|
| 810 by 350 | 459 | 0 | - | 133 | 915 |
| 860 by 400 | 523 | 0 | 184 inside | 176 | 1,213 |
| **910 by 450** | 570 | 0 | 133 inside | 252 | 1,734 |
| 960 by 500 | 632 | 0 | 11 inside | 321 | 2,208 |

- Error along the path 22 (median), 43 (99%), 55 at most; across it 0, 5 (90%), 155 (99%), 463 at most, all deaths, most of them late in the flight.
- While they had a row in the ring between the two boxes (1,222 waves, traced back from the recorded end by Antigravity): none outside the picture, the nearest 33 units inside its edge; 7 were for a moment behind the boon icons or the health bar. Each had been in the picture for 0.1 s at least. The nearest one and 12 of the 15 with an error of 100 or more across the path were second waves of an elite's pair (`Elite2`).
- No row came after a recorded death, with any box. 91 waves that a boon deflected were dropped by gate 4 before they ended.
With the second waves of a pair kept in the small box, as merged: 243 of the 436 hits, 1,671 HP.
## The change (`agent/env/shot_view.py`)
`Weapon.box`: gate 1 by weapon. The plain wave and the first of an elite's pair get `WAVE_BOX`, 910 by 450, the inset of `cue_box`: attack cues count as seen in it and, to the right and below, a little beyond it. It also keeps to the picture's margins and off the boons at its left. The second of a pair and every other weapon keep 810 by 350. The other five gates are untouched. 960 by 500 would warn of more hits but comes within 11 units of the edge.
## Checks
- Replay of 412 recorded hits with today's policy (`why.py`, `whysum.py`; his recorded way, so no proof of a dodge): a dodge ordered at least 0.3 s before the hit in 124 (main 75), later in 122 (117), none in 166 (220).
- Model (`sim.py`, `sims.sh`; one Wave-Maker over six recorded rooms, the real filter and policy; not evidence of play), 143 paired fights of up to 60 s: 3.83 to 3.40 hits (-0.43, 95% -0.76 to -0.10), time +0.5 s (-0.6 to +1.5).
- Replay against main: 247 of 32,255 decisions of live108 and 77 of 23,240 of live111 differ, all in Asphodel.
- `tests/test_wave_rows.py`: the gate's test now sweeps the edge (the old one passed with either box). Whole suite: 1,091; 1,320; 1,131; 1,119 passed (10 skipped, 1 xfailed), pyflakes clean.
## Not in this change
A wave first seen without its release counts as 985 units a second until the second row, the median in the old box. In the new one it is about 90 slower (Grok). The guess makes him dodge a little early, never late, for one decision; 800 instead changed nothing clear in the model (-0.12 hits, 95% -0.31 to +0.07, 60 fights).
## Live check
1,000 waves in Asphodel (`wavebox.py`, `wbsum.py`; base live104 to live113: 249 hits from 1,067 waves, 0.23, by session 0.08 to 0.39): pass at 0.16 hits a wave or less, revert at 0.31, or if lava entries a minute rise by half.
## Reviews
Antigravity on `d4ee9542`: merge after fixes. Taken: `Elite2` back in the small box, the margin while a row is shown instead of at the end only, 1,000 waves instead of 400 (rooms and sessions differ so much that 400 give a wrong verdict in about 30% of cases), two test gaps.
Grok on `d4ee9542`: merge; wording and the note on the first speed taken. The lead's fixes are tested, not re-reviewed.
