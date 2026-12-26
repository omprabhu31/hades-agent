# 245: a wider box for the Wave-Makers' waves
Status: IN REVIEW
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
- No row came after a recorded death, with any box. 91 waves that a boon deflected were dropped by gate 4 before they ended.
## The change (`agent/env/shot_view.py`)
`Weapon.box`: gate 1 by weapon. The three wave names get `WAVE_BOX`, 910 by 450, the inset in which attack cues already count as seen (`cue_box`, which also keeps to the picture's margins and the boons at its left). Every other weapon keeps 810 by 350. The other five gates are untouched. 960 by 500 would warn of more hits but comes within 11 units of the edge.
## Checks
- Replay of 412 recorded hits with today's policy (`why.py`, `whysum.py`; his recorded way, so no proof of a dodge): a dodge ordered at least 0.3 s before the hit in 128 (main 75), later in 127 (117), none in 157 (220).
- Model (`sim.py`, `sims.sh`; one Wave-Maker over six recorded rooms, the real filter and policy; not evidence of play), 143 paired fights of up to 60 s: 3.83 to 3.40 hits (-0.43, 95% -0.76 to -0.10), time +0.5 s (-0.6 to +1.5).
- Replay against main: 250 of 32,255 decisions of live108 and 116 of 23,240 of live111 differ, all in Asphodel.
- `tests/test_wave_rows.py`: the gate's test now sweeps the edge (the old one passed with either box). Whole suite: 1,091; 1,271; 1,179; 1,119 passed (10 skipped, 1 xfailed), pyflakes clean.
## Live check
400 waves in Asphodel (`wavebox.py`, `wbsum.py`; base live104 to live113: 249 hits from 1,067 waves, 0.23): pass at 0.16 hits a wave or less, revert at 0.30, or if lava entries a minute rise by half.
## Reviews
