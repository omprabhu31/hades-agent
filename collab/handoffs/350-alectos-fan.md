# 350: where the bolts of Alecto's lunge start

Status: DONE, for review (not merged)
Owner: analysis by a Claude session (349, `runtime/analysis/349/report.md`), change by the lead

## Goal

The hero stands in the real gaps of the beam fan of her enraged lunge.

## Context

- A_Boss02 cost 2,081 HP in 15 visits (live121 to live132), 139 a visit. The homing saws took most of it (1,311 HP), and the analysis found nothing cheap against them. The lunge's fan took 213 HP.
- `_alecto_fan_lanes` started each of the five bolts 150 units out along its own heading. The recorded hits fit one starting point for all five, 150 units ahead of her along her facing: 33 of 42 hits explained against 16, on older sessions 14 of 20 against 3, for the whip's fan of the same shape 30 of 35 against 15.
- In 23 of the 31 last-quarter lunges that hit him he stood clear of every lane drawn.

## Change

`agent/policy/heuristic.py`, `_alecto_fan_lanes`: the three launch points lie 125 units further along her facing (150 in the reviewed version, see below), the lanes start there, and the fan's end is reckoned from there. No new input.

## Verification

- The lanes at the wind-up cover 24 of the 31 places where he was hit (23 with 150), 4 before. Five of the other eight raise no fan at all, since she stands outside the box in which a pose counts as seen.
- Forward model of the analysis: 6.0 HP a visit saved (4.5 to 7.8) with bolts 30 degrees apart, as the game's data and a clip have them; 2.8 (0.8 to 5.1) at 35, which the older lunges fit better. The model uses the same starting point as the fix, so it does not prove it.
- `tests/test_alecto.py`: 82 passed. Ten recorded hits are cases. The three live089 cases asked that he start and stay in a gap; with the one muzzle all three starts lie on a bolt's line (2 to 18 units off), so they now ask that he has walked clear (over 45 units) when the lunge is due. Twelve cases fail with the old code.

## Live check

Lunges in the last quarter of her bar. After 40 lunges: 0.45 fan hits a lunge or fewer (base 0.68, 42 in 62); revert at 0.68 or more, or at 0.35 hits by her body a lunge (base 0.19). The geometry is judged over all lunges, misses included (`runtime/analysis/350/review-claude/`), never by the share of hits it explains: once he keeps out of the lanes, the hits left are those they do not explain.

## Open

- The whip's fan has no lanes (95 HP in 15 visits). Megaera's `HarpyBeam` fan may have the same fault (not checked).

## Review (Claude, 30 December, of the version with 150): merge

Log-likelihood over every 0.1 s after a fan, misses included (higher is better):

| Geometry | lunges, live121 to 132 (90 fans) | live113 to 118 (39) | whip (101) | live089 (36) |
|---|---:|---:|---:|---:|
| old | -122.0 | -45.4 | -109.3 | -50.7 |
| one point, 150 ahead | -88.8 | -32.4 | -62.6 | -40.9 |
| one point, 125 ahead | -72.9 | -25.7 | -47.0 | -33.8 |

- 125 is better by 39.7 over 14 sessions when the distance is chosen on the other sessions, and covers 92 of 97 first-hit places against 85. It is an effective value: it trades off against the bolts' delay and angle. Taken: 125.
- 147 never fitted the starting point, and live089 does not contradict this.
- Closed loop over 91 lunges with the lanes at 150: fan contacts a lunge 0.80 to 0.32 if the true point is at 125, but 0.13 to 0.68 if the old geometry were right; hits by her body 0.52 to 0.40; dashes 0.44 to 0.52 (change -0.04 to 0.20). Not rerun with the lanes at 125.
- Corrected by the lead: 125, the revert rule above, and `tests/offline_alecto_fan_replay.py`, which still scored by the old geometry (not rerun). `tests/test_alecto.py` at 125: 82 passed.
- Open: the live089 test checks only the moment of release, not the flight of the later volleys. Not measured: whether he walks into the saws more often.
