# 165: Shot probe report verdicts
Status: DONE
Owner: Grok (implementation sub-agent)
Branch: `fix/165-final`

## Goal
`scripts/shot_probe_report.py` gives a verdict per weapon that can be trusted, on the rows the merged mod logs in one live session.

## Context
- Read `AGENTS.md` hard rules 5 and 9, `collab/handoffs/163-visible-shots.md`, `collab/handoffs/164-shot-probe.md`, and the final reviews of `ba592b6`.
- No game has been run with the probe yet.
- The mod was not changed.

## Scope
May edit: `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file, and `docs/knowledge/camera_view.md` for the clamp formula only.
Must not: edit the mod, launch or touch the game, install the mod, touch saves, edit `AGENTS.md`, `collab/STATUS.md` or `collab/LOG.md`.

## Acceptance criteria
- The 14 final review points accepted by the lead.
- `pytest -q tests` and `pyflakes scripts agent tests/test_shot_probe.py` clean.
- A realistic 120,000-row log finishes in under 60 s.

## Rules as they now stand

Verdict order, per weapon:
1. Too few scored deaths (50 / 20 not on the hero / 20 long flights): `not enough evidence`.
2. Any position limit broken: `fail`, whatever was lost, ambiguous or sparse.
3. Median along-track and cross-track error per second, extrapolated to `min(fuse, range/speed)`, must each stay under 100 units. This does not catch random spread. The long-flight p90 is printed next to it.
4. Ghost rates counted in launches. Ambiguous deaths reduce missing pellets only when every candidate launch is in the group being scored. If candidates span groups, nothing is subtracted and a pass is capped at `positions fit, ghost rate undecided`. Unjoined deaths are divided by pellets per launch. A one-sided 95% Wilson lower bound (`z = 1.645`) above 5% is `fail`, or `inconclusive` if that session's own `lost*` counters or sparse log could explain the excess.
5. Observed rate above 5% but the bound is not: `positions fit, ghost rate undecided`.
6. Homing turn check at 0.5 and 1.5 times the turn rate.
7. Otherwise `log limits met, part C unchecked`. If the weapon has Frenzy launches that did not pass on their own, the pass reads `log limits met for non-Frenzy launches only, part C unchecked`. Those Frenzy launches must not reach the policy.

Other rules:
- Death scoring flies with range and fuse caps off. Part C and expected ends keep the caps.
- `FreezeShotSpread` chooses the fan by death Angle. `undecided fan` when the two Angle medians differ by less than 2 degrees. Deflected deaths are not used in that choice.
- Slow motion and a changed game speed stay in the main set. Only Frenzy is scored apart.
- Clamp centre, from a static reading of `Camera::ApplyClamp` at `0x10035bbb0`: if the hero is outside and SoftClamp > 0, `centre = hero + SoftClamp * (P - hero)`; if SoftClamp <= 0, `centre = P`. Two or fewer points give the rectangle with half view `floor(size / zoom) * 0.5`. Three or more points use the listed order, even-odd containment, and the nearest edge point. No convex hull.
- On live090 to live095, 5,647 of 132,525 clamp samples with three or more points are not the convex-hull vertex set. Those samples are in `A_Shop01` and `DeathArea`. The report follows the listed order.
- Placeholders never join, never count as a received pellet, and never act as a dedupe key.
- Per-weapon deaths include ambiguous deaths: deaths = joined + ambiguous + unmatched.
- A session with deaths and no path rows still contributes those deaths.
- Frame gaps use every obs row. A frame step of 0 is not `--obs-every`.
- About two duplicate rows are expected, because each row is sent three times.

## Report

### Final points
1. Done. Scoring uses uncapped flight. A 0.8-speed Witch that dies at its range end fails.
2. Done. Ambiguous subtraction is group-local. Cross-group candidates cap a pass at ghost-rate undecided.
3. Done. A main pass with unpassed Frenzy launches is labelled non-Frenzy only. Frenzy launches of that weapon must not reach the policy.
4. Done. Growth to the longest flight must stay under 100 units. Random spread is not caught by this check.
5. Done. Lost and sparse softening is per session.
6. Done. Clamp formula and polygon order follow the static reading. `camera_view.md` is updated.
7. Done.
8. Done. `_account_weapon` checks the printed counts and warns when one is dropped.
9. Done.
10. Done.
11. Done.
12. Done. Distinct clamp records are interned. The 120,000-row log peaked at 138,526,720 bytes.
13. Done. Tests cover the new rules and the listed mutants.
14. Done. Rate table below.

### Rate table
Weaving and dashing hero. Walls at x=500 when marked. 40 sessions for correct models, 20 for wrong models. Four processes, `nice -n 19`, 4.1 s plus a HydraDart rerun after correcting that generator's constants.

| Cell | Limits met | Ghost undecided | Fail |
| --- | ---: | ---: | ---: |
| Witch, 0 loss | 40 | 0 | 0 |
| Witch, 2% loss | 40 | 0 | 0 |
| Spreader, 0 loss | 40 | 0 | 0 |
| Spreader, 2% loss | 40 | 0 | 0 |
| Dracon, 0 loss | 40 | 0 | 0 |
| Dracon, 2% loss | 40 | 0 | 0 |
| HydraDart, 0 loss | 40 | 0 | 0 |
| HydraDart, 2% loss | 39 | 1 | 0 |
| Witch speed 0.8, no wall / wall | 0 / 0 | 0 / 0 | 20 / 20 |
| Witch speed 0.9, no wall / wall | 0 / 0 | 0 / 0 | 20 / 20 |
| Witch speed 0.95, no wall / wall | 20 / 20 | 0 / 0 | 0 / 0 |

Speed 0.95 met the limits in 20 of 20 sessions, with and without the wall. The target was no pass for speed 0.9 or lower.

| Cell | Limits met | Fail |
| --- | ---: | ---: |
| Dracon turn 0.5 | 0 | 20 |
| Dracon turn 1.5 | 0 | 20 |
| Witch 20% missing | 0 | 20 |

Correct-model false fail was 0 in these cells.

### Mutants
| Mutant | Result |
| --- | --- |
| ambiguous subtraction doubled | caught |
| missing pellets not divided | caught |
| missing pellets divided twice | caught |
| unjoined deaths divided twice | caught |
| undecided ghost rate dropped | caught |
| fan threshold 0 | caught |
| fan threshold 20 | caught |
| deflected deaths used in the homing fan choice | caught |
| hero interpolation off | caught |
| sparse log ignored | caught |
| scoring still caps range | caught |

### Verification
- Probe tests: 82 passed.
- Split non-probe suite under `nice -n 19`: 2175 passed, 110 skipped, 104 deselected.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 2329 passed, 142 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests/test_shot_probe.py`: clean.
- live095, read-only: 2.08 s real, peak RSS 51,265,536 bytes. Two sessions, 44,758 obs rows, no probe rows.
- 120,000 obs rows with a repeated clamp record: 1.49 s real, peak RSS 138,526,720 bytes.

### Still unverified
Live join rates, fan order, barrel scale, OffsetZ clip pixels, clamp centre against a real clip, whether wall and range ends raise `OnProjectileDeath`, FreezeTimeDashTrait when the tray is hidden, and whether one session reaches 50 scored deaths for the rarer weapons.

### Open
Lead installs the mod and runs the live session with `--obs-every 1`, then scores that session's jsonl.

## Lead check of the homing cells

The earlier table's correct homing models ended as "can't tell the turn rate" because its hero hardly turned. The lead's own simulation (240 Hz, 120 launches, 12 sessions per cell, no row loss, half the shots stopped by a wall):

| Weapon, turn rate of the simulated shot | Hero weaves and dashes | Hero drifts |
| --- | --- | --- |
| Dracon and `HydraDart`, correct | limits met 24/24 | not enough evidence 24/24 |
| Dracon and `HydraDart`, 0.5 times | fail 24/24 | not enough evidence 24/24 |
| Dracon and `HydraDart`, 1.5 times | fail 24/24 | not enough evidence 24/24 |

With a drifting hero nearly every shot hits, so fewer than 20 scored deaths are off the hero.
