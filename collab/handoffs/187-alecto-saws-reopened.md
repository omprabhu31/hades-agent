# 187: Alecto's thrown saws, reopened with real saw ends
Status: OPEN
Owner: unassigned

## Goal
Fewer hits from Alecto's thrown saws (`HarpyWhipShot`, `HarpyWhipShotRage`), her costliest attack: 133 of 211 HP and 271 of 358 HP in live102's two fights.

## Context
- 154 was closed because its path model did not reproduce the recorded saws. Condition for reopening: the model must first recover the recorded hits on the recorded hero path.
- Since live096 the probe logs each saw's launch and end (position, heading, time). Offline only; the policy never sees them. 37 saws with both ends (lead, 2026-12-23) show:
  - 400 units/s and a turn of 35 degrees/s are right: a 0.6 s saw ends within 1 unit and 1 degree.
  - Saws fly over the two pillars. Only the four outer walls turn them.
  - They do not turn straight back at a wall, as 154 assumed. They leave roughly along the wall's normal (blend 0.85 from "straight back" to the normal) and home again after about 0.25 s.
  - They turn when their own body (90 by 45) reaches the wall, scaled by about 1.25.
- Settings were chosen on those 37 saws, frozen, then scored once on 154's 35 older fights (live071 to live094, 468 saw hits), on the recorded hero path with the logged launch:

| Model | Hits explained | Precision |
| --- | ---: | ---: |
| 154 | 0.55 | 0.37 |
| new | 0.72 | 0.44 |
| new, hits shifted by 2 or 3 s (control) | 0.17 | 0.09 |

  On live084 to live094 alone (153 hits): 0.52 to 0.73, precision 0.41 to 0.46.
- Limits: after two bounces the end is still often 150 units off or more; two neighbouring settings do as well as the frozen one; explaining hits on a known path is not a forecast, and no saving in HP is claimed.

## Proposed change
Put the new flight into 154's `SawCloud` (branch `fix/154-alecto-saws`), which steers by expected hits from throws seen on screen. First repeat 154's forecast test (0.3 and 0.6 s ahead) and its simulation with saws that follow the new physics. Both reviews' open faults (view certificate at camera clamps, missed releases) still need an answer.

## Scope
`agent/policy/alecto_saws.py`, Alecto's saw code in `heuristic.py`, `tests/`, this file. Visible throws only; no probe data in the policy.

## Acceptance criteria
- Forecast at 0.3 and 0.6 s clearly better than 154's (interval over fights clear of zero).
- Closed-loop saw HP a fight down, interval clear of zero, also with noisier saws than the policy assumes.
- Full suite and pyflakes clean; two reviews.

## Report
