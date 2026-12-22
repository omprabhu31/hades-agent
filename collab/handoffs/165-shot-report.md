# 165: Shot probe report verdicts
Status: DONE
Owner: Grok (implementation sub-agent)
Branch: `fix/165-shot-report`

## Goal
`scripts/shot_probe_report.py` gives a verdict per weapon that can be trusted, on the rows the merged mod logs in one live session.

## Context
- Read `AGENTS.md` hard rules 5 and 9, `collab/handoffs/163-visible-shots.md`, `collab/handoffs/164-shot-probe.md`, and the two reviews of `0e88b83`.
- No game has been run with the probe yet.
- The mod was not changed.

## Scope
May edit: `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file.
Must not: edit the mod, launch or touch the game, install the mod, touch saves, edit `AGENTS.md`, `collab/STATUS.md` or `collab/LOG.md`.

## Acceptance criteria
- The 15 review points accepted by the lead.
- `pytest -q tests` and `pyflakes scripts agent tests/test_shot_probe.py` clean.
- A 120,000-snapshot synthetic log finishes in under 60 s.

## Rules as they now stand

Verdict order, per weapon:
1. Too few scored deaths (50 / 20 not on the hero / 20 long flights): `not enough evidence`.
2. Any position limit broken: `fail`, whatever was lost, ambiguous or sparse.
3. Ghost rates counted in launches. `n` is ended launches. `k` is missing pellets divided by pellets per launch, after each ambiguous ownerless death accounts for one missing pellet (minimum 0). Unjoined deaths are divided the same way. A one-sided 95% Wilson lower bound (`z = 1.645`) above 5% is `fail`, or `inconclusive` if `lost*` counters or a sparse log could explain the excess. Overflow counters are printed and are not treated as loss.
4. Observed rate above 5% but the bound is not: `positions fit, ghost rate undecided`.
5. Homing turn check at 0.5 and 1.5 times the turn rate. If either wrong model still meets the position limits: `limits met, but the data can't tell the turn rate`.
6. Otherwise `log limits met, part C unchecked`.

Other rules:
- Ambiguous deaths are never scored for position. The old "more than 5% held means inconclusive" rule is gone.
- `FreezeShotSpread` chooses the fan by death Angle against the heading after homing. Both position scores are printed. `undecided fan` only when the two Angle medians differ by less than 2 degrees.
- Slow motion and a changed game speed are counted and scored in the main set, because `t` is game time (`Main.lua:614`). Only Frenzy is scored apart, and only when there are at least 20 Frenzy launches. Unmatched deaths cannot be assigned to either set. If every launch is Frenzy, the main score has 0 launches.
- `cutoff_death` uses the visit that contains the death.
- An elite launch whose death reports the base weapon name is scored under the launch weapon.
- `FreezeTimeDashTrait` is read from `obs.hero.traits` when the tray is logged. If it is present, the report prints a note. If the tray was hidden, the trait may still have been held.
- Part C applies the clamp model `P + (1 - SoftClamp) * (hero - P)` from `camera_view.md`. `ClearCameraClamp` is not a clamp. Missing points or SoftClamp skip the launch and the skip reason is counted.
- Gap warning uses frame number `f`. A step other than 1 shows `--obs-every N`. Loads and room None are ignored. A sparse session affects only its own rows' ghost counts.
- `"<table>"` and other placeholders never join. Non-dict lines, truncated lines and non-numeric counters are counted and do not crash.

## Report

### Lead points
1. Done. Verdict order as above. Loss uses `lost*`, not `overflow*`.
2. Done. Ambiguous deaths reduce the missing-pellet count and are not scored.
3. Done. Homing fan chosen by Angle after homing. Threshold 2 degrees. Both position scores printed. Turn check uses the chosen order.
4. Done. Frenzy scored apart with its own missing pellets. Slow motion and game speed stay in the main set.
5. Done. Room revisits use visit segments.
6. Done. Elite/base names join and score under the launch weapon.
7. Done. Traits are in `obs.hero.traits` while the HUD is up (`AgentBridge.lua` around the trait export). The report notes `FreezeTimeDashTrait` when it is present.
8. Done. Clamp model applied. Tested on a square hull: hero at x=140, P at x=100, SoftClamp 0.75, centre x=110. `camera_view.md` states Tartarus hull movement error median/90% about 16-22 / 74-80 units.
9. Done. Missing target y skips rather than crashing. Each frame prints `f`, matched worldT and dt, zoom, centre, room, visit, and the clip-time rule.
10. Done. Visit segments, volley index, bisect, and slim path rows. The 120,000-snapshot log finished in 1.31 s.
11. Done.
12. Done.
13. Done. Every mod counter is printed, with per-weapon accounting and a warning when deaths do not add up.
14. Done. Homing tests move the hero. The listed mutants were caught.
15. Done. Rate table below. Walls are still not modelled; the generator moves the hero.

### Rate table
Own generator, moving hero, 8% deflects, 100 sessions per correct-model cell, four processes, `nice -n 19`, 25.2 s. Single-pellet weapons: 120 launches, 40 not on the hero. Fans: 40 launches. Speed 0.9 used a 1.0 s flight, because a 0.7 s Witch flight puts that error at 39.9 units, just inside the 40-unit median.

| Cell | Limits met | Turn unknown | Ghost undecided | Fail | False fail |
| --- | ---: | ---: | ---: | ---: | ---: |
| Witch, 0 loss, 0 ownerless, unique | 100 | 0 | 0 | 0 | 0% |
| Witch, 2% loss, 5% ownerless, unique | 95 | 0 | 5 | 0 | 0% |
| Witch, 2% loss, 10% ownerless, per-shooter | 95 | 0 | 5 | 0 | 0% |
| Spreader engine, 0 / 0, unique | 100 | 0 | 0 | 0 | 0% |
| Spreader engine, 2% / 5%, unique | 85 | 0 | 14 | 1 | 1% |
| Spreader engine, 2% / 10%, per-shooter | 85 | 0 | 14 | 1 | 1% |
| Dracon, 0 / 0, unique | 0 | 100 | 0 | 0 | 0% |
| Dracon, 2% / 5%, unique | 0 | 95 | 5 | 0 | 0% |
| Dracon, 2% / 10%, per-shooter | 0 | 95 | 5 | 0 | 0% |
| HydraDart, 0 / 0, unique | 0 | 100 | 0 | 0 | 0% |
| HydraDart, 2% / 5%, unique | 0 | 95 | 5 | 0 | 0% |
| HydraDart, 2% / 10%, per-shooter | 0 | 95 | 5 | 0 | 0% |
| Megagorgon engine, 0 / 0 | 0 | 100 | 0 | 0 | 0% |
| Megagorgon engine, 2% / 5% | 0 | 89 | 11 | 0 | 0% |
| Megagorgon engine, 2% / 10%, per-shooter | 0 | 89 | 11 | 0 | 0% |
| Megagorgon symmetric, 0 / 0 | 0 | 100 | 0 | 0 | 0% |
| Megagorgon symmetric, 2% / 5% | 0 | 89 | 11 | 0 | 0% |
| Megagorgon symmetric, 2% / 10%, per-shooter | 0 | 89 | 11 | 0 | 0% |

Wrong models, 40 sessions each: Witch speed 0.9, 40 fail, 0 limits met. Dracon turn 0.5, 40 turn unknown, 0 limits met. Witch 10% missing, 32 fail and 8 ghost undecided, 0 limits met. Witch 20% missing, 40 fail, 0 limits met.

Correct-model false fail stayed under 2%. Homing weapons with a slowly moving hero usually cannot tell the turn rate; that is not a pass.

### Mutants
| Mutant | Result |
| --- | --- |
| hero frozen at the first position | caught |
| any lossy failure made inconclusive | caught |
| fuse end ignored | caught |
| 1.5 turn scale removed | caught |
| turn verdict needing both wrong scales | caught |
| room revisit cutoff | caught |
| session-end launch cutoff off | caught |
| weapon mismatch | caught |
| Gorgon turn rate halved | caught |
| Megagorgon fuse halved | caught |
| Wilson bound off | caught |
| altered set ghosts always 0 | caught |
| placeholder join allowed | caught |
| clamp still rejected | caught |
| ClearCameraClamp treated as clamp | caught |
| gap uses game time | caught |
| slow motion scored apart | caught |
| ambiguous deaths still ghosts | caught |

The earlier 27 mutants from the first 165 pass remain covered by the same test file.

### Verification
- Split suite, three `nice -n 19` processes: 819+649+847 passed, 31+46+65 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 2315 passed, 142 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests/test_shot_probe.py`: clean.
- Existing live log, read-only, `nice -n 19`: 1.64 s real, peak RSS 46,792,704 bytes. Two sessions, 44,758 obs rows, no probe rows.
- 120,000 snapshots, 3,000 launches, 6,000 deaths: 1.31 s real, peak RSS 148,717,568 bytes.

### Still unverified
Live join rates, fan order, barrel scale, OffsetZ clip pixels, clamp centre against a real clip, whether wall and range ends raise `OnProjectileDeath`, FreezeTimeDashTrait when the tray is hidden, and whether one session reaches 50 scored deaths for the rarer weapons.

### Open
Lead installs the mod and runs the live session with `--obs-every 1`, then scores that session's jsonl.

## Lead check of the homing cells

The table's correct homing models all end as "can't tell the turn rate" because its hero hardly turns. The lead's own simulation (240 Hz, 120 launches, 12 sessions per cell, no row loss, half the shots stopped by a wall):

| Weapon, turn rate of the simulated shot | Hero weaves and dashes | Hero drifts |
| --- | --- | --- |
| Dracon and `HydraDart`, correct | limits met 24/24 | not enough evidence 24/24 |
| Dracon and `HydraDart`, 0.5 times | fail 24/24 | not enough evidence 24/24 |
| Dracon and `HydraDart`, 1.5 times | fail 24/24 | not enough evidence 24/24 |

With a drifting hero nearly every shot hits, so fewer than 20 scored deaths are off the hero.
