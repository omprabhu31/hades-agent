# 351: the fan of Alecto's enraged whip

Status: PARKED, not merged, 30 December 2026 (code on `fix/351-alectos-whip-fan`): no gain left once her saws are counted, see the second review
Owner: analysis and patch by a Claude session (349, `runtime/analysis/349/report2.md`), put in by the lead

## Goal

The hero leaves the lines of the beam fan that follows her enraged whip.

## Context

- The enraged whip (`Fury2BeamCharge`) fires one volley of five bolts, 0.07 s after the whip, from the point 350 found: 125 ahead of her. The policy knew only the whip's circle of 400: he dashes out of it and is hit farther off.
- All 22 recorded last-quarter whip fans that hit him (live113 to live132) struck on a lane laid at the first sight of the pose, 19 of them outside the circle. Last-quarter whips and their fans cost 87 HP in 15 visits.

## Change

`agent/policy/heuristic.py`:

- `_alecto_fan_lanes` takes the number of volleys; the whip's pose calls it with one. The limit to the last quarter of her bar, where she is always enraged, is the lunge's.
- A pending fan lives on only under the pose that raised it (same start). Without this a cancelled lunge's fan would stay under a whip that follows.
- No new input: her drawn pose, place, facing and bar.

Above a quarter `obs` does not show her rage, so calm whips would get lanes too: not done (about 0.7 HP a visit for 1.9 swings).

## Verification

- Closed loop over 67 whips in 14 sessions, 2 seeds, a whip: fan hits 0.60 to 0.17 (change -0.54 to -0.33), the whip's own hits 0.13 to 0.19, dashes 1.18 to 1.04, swings 0.32 to 0.21. Scaled to the record: 2.3 HP a visit (1.1 to 3.4). It takes the fitted point as true and has no saws.
- `tests/test_alecto.py`: 106 passed, with the 22 recorded cases, no fan above a quarter, and the whip after a cancelled lunge (fails without the rule for the same start).

## Live check

After 30 enraged last-quarter whips (about 10 visits): pass at 0.20 fan hits a whip or fewer (base 0.38, 18 in 47); revert at 0.38 or more, or at 0.20 hits by the whip itself (base 0.06); between them go on to 60.

## Not done

Megaera's `HarpyBeam` also leaves one point (60 to 75 ahead of her), and its spread is wider than the code's 2.5 degrees. Correcting this shows no clear gain in the model, and the beam cost only 41 HP in the 8 visits since live124. If it becomes dear again, try the wider spread first (`report2.md`, section 2).

## Review (Antigravity, 30 December): merge after fixes

- All numbers above reproduced from the saved data; inputs on screen; from the 22 recorded poses no way out blocked by a wall or through her body.
- Fixed by the lead: a pending fan was kept by its start alone, so an attack of the other kind begun within 0.3 s that lays no fan (no facing told) kept it. It must now be of the same kind too. New tests for this, and for 0.26, 0.25 and no bar. `tests/test_alecto.py`: 111 passed.
- Left: the whip's lanes stay about 0.2 s longer than its one volley needs, on the safe side. The revert bar of 0.38 means 12 fan hits in 30 whips.

## Second review (Claude, 30 December) and the lead's decision

No fault in the code's state or in hard rule 5. But the model above leaves out her homing saws. The reviewer's closed loop with the recorded saws (61 enraged last-quarter whips, 10 sessions, 5 seeds; 95% intervals over sessions), change a whip from old to new:

- fan hits 0.56 to 0.20, the whip's own hits 0.16 to 0.21, **saw hits 0.31 to 0.45** (+0.05 to +0.23);
- HP without the saws -1.08 (-1.85 to -0.31), **with them -0.09 (-1.10 to +0.87)**.
- Leaving the lanes out until the whip has struck while he is within 400 of her: HP without the saws -1.54, saw hits +0.18; with the saws not clearly better than the change as it stands.
- The saw figure is weak evidence: on his recorded paths the scorer gives 35 saw hits against 15 recorded.

Decision (lead): not merged. To take it up again, the way out of the fan has to heed the saws, and the live check has to count saw hits (base 15 in 62 whips) and all HP a whip. Tests are also missing for the rule of the same start and for the whip's release and start by the pose's age.
