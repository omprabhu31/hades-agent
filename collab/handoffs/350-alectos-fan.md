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

`agent/policy/heuristic.py`, `_alecto_fan_lanes`: the three launch points lie 150 units further along her facing, the lanes start there, and the fan's end is reckoned from there. No new input.

## Verification

- The lanes at the wind-up cover 23 of the 31 places where he was hit, 4 before. Five of the other eight raise no fan at all, since she stands outside the box in which a pose counts as seen.
- Forward model of the analysis: 6.0 HP a visit saved (4.5 to 7.8) with bolts 30 degrees apart, as the game's data and a clip have them; 2.8 (0.8 to 5.1) at 35, which the older lunges fit better. The model uses the same starting point as the fix, so it does not prove it.
- `tests/test_alecto.py`: 82 passed. Ten recorded hits are cases. The three live089 cases asked that he start and stay in a gap; with the one muzzle all three starts lie on a bolt's line (2 to 18 units off), so they now ask that he has walked clear (over 45 units) when the lunge is due. Twelve cases fail with the old code.

## Live check

Lunges in the last quarter of her bar. After the first 10 fan hits: at least 7 explained by the new lanes (4 or fewer: revert). After 40 lunges: 0.45 fan hits a lunge or fewer (base 0.68, 42 in 62); revert at 0.68 or more, or at 0.35 hits by her body a lunge (base 0.19).

## Open

- The whip's fan has no lanes (95 HP in 15 visits). Megaera's `HarpyBeam` fan may have the same fault (not checked).
