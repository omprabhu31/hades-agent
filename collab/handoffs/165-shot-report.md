# 165: Shot probe report verdicts
Status: DONE
Owner: Grok (implementation sub-agent)
Branch: `fix/165-shot-report`

## Goal
`scripts/shot_probe_report.py` gives a verdict per weapon that can be trusted, on the rows the merged mod logs in one live session.

## Context
- Read `AGENTS.md` hard rules 5 and 9 and the last two user instructions, `collab/handoffs/163-visible-shots.md`, `collab/handoffs/164-shot-probe.md` ("Known faults of the report"), `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, and the probe 163 block in `mod/AgentBridge.lua`.
- No game has been run with the probe yet, so real rows do not exist.
- Base: `origin/main` at `7045081`.

## Scope
May edit: `scripts/shot_probe_report.py`, `tests/test_shot_probe.py`, this file.
Must not: edit the mod, launch or touch the game, install the mod, touch saves, edit `AGENTS.md`, `collab/STATUS.md` or `collab/LOG.md`.

## Acceptance criteria
- The nine fix points in the 165 brief.
- Tests that fail when each listed rule is broken, including the 27 named mutants.
- One end-to-end test: Lua rows through the bridge encoder and `parse_line` into the report.
- `pytest -q tests` and `pyflakes scripts agent tests/test_shot_probe.py` clean.

## Report

### Changes
- `scripts/shot_probe_report.py`: ambiguous ownerless launches are held out of the ended-pellet count; `FreezeShotSpread` scores both fan orders; homing weapons get a turn-rate sensitivity check and a death-Angle comparison; minima use scored deaths; part C prints inferred `OffsetZ` clip points and adds HydraDart and both Gorgon weapons; slow motion, game speed and Frenzy are counted and scored apart; snapshot gaps over 0.15 s make the verdict inconclusive; `heroOwned` deaths are counted separately.
- `tests/test_shot_probe.py`: a test for each verdict, join, flight and part C rule, the 27 mutants, Lua logging checks, and the encoder path.
- The mod was not changed. The logged rows already carry the fields the report needs.

### Lead points
1. Done. An ownerless death that fits more than one launch is ambiguous. The launches it could belong to are left out of the ended-pellet count and printed. If they are more than 5% of that weapon's launches and treating them as ghosts would change the verdict, the verdict is `inconclusive`.
2. Done. `FreezeShotSpread` is scored with the symmetric fan and the engine fan. Both verdicts are printed. If they differ, the verdict is `undecided fan`. The order is never chosen by position error.
3. Done. Homing weapons that meet the limits are rescored at 0.5 and 1.5 times the turn rate. If a wrong model also meets the limits, the verdict is `limits met, but the data can't tell the turn rate`, with the largest mid-flight distance between those paths. Death Angle versus predicted heading is printed as a second measure. Part C candidates now include `HydraDart`, `FreezeShotWeapon` and `FreezeShotSpread`.
4. Done. The minima of 50, 20 not on the hero, and 20 long flights count scored deaths only.
5. Done. Part C prints `OffsetZ` and the clip point with and without it, labelled inferred. Values from `EnemyProjectiles.sjson`: Witch and Spreader 50 (`:2691`, Spreader inherits `LightRangedWeapon`); Dracon 70 (`:1917`); HydraDart 80 (`:1561`); Gorgon 70 (`:2909`); Megagorgon shot `FreezeShotNonHoming` 70 (`:2954`). The mapping subtracts `OffsetZ` from world Y because world Y grows downwards. That mapping is inferred, not a live measurement.
6. Done. The report prints launches under slow motion, changed game speed and Frenzy, and scores the altered set separately when there are at least 20. If consecutive snapshots are more than 0.15 s apart in game time in more than 5% of cases outside loads, the report warns that the session may have run without `--obs-every 1` and the verdict is `inconclusive`.
7. Done. `heroOwned` deaths are counted in the header and per weapon, and they are not scored.
8. Done. Each listed mutant was applied to a scratch copy. All 27 were caught. Table below.
9. Done. `test_end_to_end_lua_encoder_parse_line_and_report` fires and kills a Witch shot in the Lua harness, encodes with `AgentBridge.Emit`, parses with `parse_line`, and scores the jsonl. The expected death x is the hand value 55 + 570 * 0.7 = 454.

### False pass and false fail
Synthetic Witch sessions, seed 165, 20 trials each, 120 launches, 40 not on the hero, 2% independent loss of launch rows and of death rows, 8% deflects. Known-good deaths sit on the hand-computed straight path. Known-bad deaths are 100 units further along +X. False fail means a known-good session whose verdict is `fail`. False pass means a known-bad session whose verdict is `log limits met, part C unchecked`. Measuring script finished in 1.8 s.

| Truth | Volleys | Ownerless | Limits met | Fail | Inconclusive | False fail | False pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| good | unique | 5% | 16 | 4 | 0 | 20% |  |
| good | unique | 10% | 17 | 3 | 0 | 15% |  |
| good | per-shooter | 5% | 4 | 1 | 15 | 5% |  |
| good | per-shooter | 10% | 0 | 2 | 18 | 10% |  |
| bad | unique | 5% | 0 | 20 | 0 |  | 0% |
| bad | unique | 10% | 0 | 20 | 0 |  | 0% |
| bad | per-shooter | 5% | 0 | 20 | 0 |  | 0% |
| bad | per-shooter | 10% | 0 | 20 | 0 |  | 0% |

The unique-volley false fails were ghost rates of 5.1% to 6.1%, from the 2% row loss, not from a wrong path. Per-shooter ownerless deaths often made the verdict `inconclusive` rather than a false fail, which is the intended 165 rule. No known-bad session passed.

### Mutants
| Mutant | Result |
| --- | --- |
| deflected scored | caught |
| KilledVictim scored | caught |
| long-flight threshold 0.1 | caught |
| long minimum 0 | caught |
| not-on-hero minimum 0 | caught |
| long median ignored | caught |
| long p90 ignored | caught |
| unjoined-death limit off | caught |
| inconclusive off | caught |
| missing FireIndex passes | caught |
| ownerless ambiguity off | caught |
| slot reuse | caught |
| earliest launch chosen | caught |
| room cutoff off | caught |
| range ignored | caught |
| clip offset | caught |
| clamp | caught |
| snapshot slack | caught |
| three per room | caught |
| late ranking | caught |
| deflected always false | caught |
| death x and y swapped | caught |
| death angle nil | caught |
| launch angle nil | caught |
| SEND_N 1 | caught |
| uncounted prune loss | caught |
| Frenzy off | caught |

### Verification
- Split suite, three `nice -n 19` processes: 802+649+847 passed, 31+46+65 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 2298 passed, 142 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests/test_shot_probe.py`: clean.
- One existing live log, read-only, `nice -n 19`: 1.55 s real, peak RSS 45,301,760 bytes. Two sessions, 44,758 obs rows, no `probe163` rows. Output not committed.

### Still unverified
Live join rates, fan order, barrel scale, OffsetZ clip pixels, whether wall and range ends raise `OnProjectileDeath`, and whether a real session reaches 50 scored deaths for the rarer weapons.

### Open
Lead installs the mod and runs the live session with `--obs-every 1`, then scores that session's jsonl.
