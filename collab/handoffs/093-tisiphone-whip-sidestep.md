# 093: Tisiphone whip combo, step off her facing
Status: DONE (merged 2026-12-11; needs a live check at speed 1.0)
Owner: Claude subagent (implementation; Codex out of usage until 01:54)

## Goal
Cut the whip combo damage against Tisiphone (519 raw on 55 hits in sessions 070 and 071) by moving the hero off her lunge line during `Fury3BeamCharge`, without walking into the orb ring that the same pose can start.

## Context
- Read AGENTS.md and the 092 Report (`collab/handoffs/092-tisiphone-whip-combo.md`), which is the analysis this implements. Knowledge: `docs/knowledge/enemies_bosses.md`, Tisiphone section (whip lunge, ring geometry, what the heuristic does after 085 and 086).
- Mechanics (092): combo1 and combo2 are an attached trapezoid, 460 forward and 210 to either side at the far end, that lunges 410 to 610 units along her facing in the 0.4 s after the charge. She does not move or turn during the long charge (0.65 s). Combo2 re-aims at the hero on a one-to-two-frame `Fury3BeamCharge`, then lunges again. Combo3 is a 450-radius burst about 0.55 s after the short charge, on the same facing. The slash corridor is about 230 units either side of her line and about 1100 long.
- Current behaviour (085): while `Fury3BeamCharge` is drawn the hero keeps 520 units from her and holds fire, ignoring her facing; a charge last sampled between 0.35 and 0.52 s starts the reconstructed orb ring (460-unit core plus orb paths). Backing straight out keeps the hero on her line.
- Lead decisions:
  1. Long charge: bias the heading sideways off her facing (about 220 units of side clearance by the end of the charge) while it keeps gaining distance from her, from the first sample. Do not spend the dash for this. Until the charge is old enough to rule out the ring, the heading must still keep the existing outward bias and must not end a decision inside the 460 ring core (replaced in round 2, lead decision: from inside the core every step gains distance from her; from outside it no step ends in it); 092 found that a pure sideways walk finished inside the core on 11 of 21 ring-length charges.
  2. Short charge (combo2): dash off the new facing if the dash is available, then keep walking off that line for about 0.55 s so combo3's 450 burst misses. If the dash is on cooldown, walk.
  3. Only visible inputs: her position, facing and the `Fury3BeamCharge` pose age, all already in `obs`. No mod change.
- Offline tools: `tests/offline_tisiphone_replay.py` (decision replay against main on sessions 070 and 071; see its usage). 092's counterfactuals moved the hero and left her recorded path alone; a similar check on the recorded charges is the main evidence here.

## Scope
- May edit: `agent/policy/heuristic.py`, tests (new `tests/test_tisiphone_whip.py` or the existing Tisiphone tests), `tests/offline_tisiphone_replay.py` if a whip metric is needed, `docs/knowledge/enemies_bosses.md` (the "what the heuristic does" note), and this handoff's Report.
- Must not touch: the mod, `agent/env`, `collab/STATUS.md`, `collab/LOG.md`, AGENTS.md, other handoffs. Do not launch the game, touch saves or install the mod.
- Branch `fix/093-tisiphone-whip` from main. Commit only there, staging specific paths. No absolute home paths or personal details in committed files; British English, no em-dashes.

## Acceptance criteria
- Unit tests for: the long-charge heading gains side and distance from the first sample; no decision ends inside the 460 core before the ring can be ruled out; the short charge dashes off the new facing when the dash is free, walks otherwise, and keeps walking off the line through the combo3 window; Megaera and Alecto unaffected.
- A counterfactual over every recorded whip hit (55) and every ring-length `Fury3BeamCharge` (21) in sessions 070 and 071, using the new decisions against her recorded path: hits that would be cleared, and any decision that ends inside the ring core or an orb path. Report both tables.
- `tests/offline_tisiphone_replay.py` against main: decisions that differ, only inside `Fury3BeamCharge` windows and the hold after them; 0 differences in Megaera and Alecto fights.
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q -p no:cacheprovider tests`, `pyflakes scripts agent`, `git diff --check main...HEAD` clean. Mutation-check the new tests.

## Report

Claude subagent (Opus 5.5), 2026-12-11, taking over from Codex. Branch `fix/093-tisiphone-whip` from main at 7c5027a. No game launch, no saves, no mod change.

### Changes

- `agent/policy/heuristic.py`
  - New `_UnionZone`: a union of discs and rectangles. Inside it, clearance is 1 minus the distance to the nearest point outside every shape, over the margin; outside it, 1 plus the distance to the union. A union of one disc scores exactly as the old 520 disc. Union corners are worked out once per zone, and a step is sampled every 10 units.
  - Long `Fury3BeamCharge` (and any charge not identified as combo2): the zone is the 520 disc plus the slash corridor along the facing she shows (230 to either side, -40 to 1100 along). The nearest way out is then off her line and outside the disc, so the walk gains side and distance together. Of two equally deep points, the one farther from her ranks higher (weight 0.2), because the next tie-break leans towards the target. The zone is not urgent, so it never releases the dash.
  - Ring guard: while the charge age is at most 0.52 s, the zone has a floor at `min(hero distance, 460.7)`. Any point nearer her than that scores -1, so no step ends nearer her than the hero already is, or inside the core from outside it.
  - After a charge last sampled at 0.50 s or later, the corridor is kept for 0.5 s (her lunge), then the old disc. The 1.6 s hold is no longer urgent, which keeps the dash for combo2. A charge last sampled between 0.35 and 0.52 s drops the corridor; the ring logic is unchanged.
  - Combo2: a `Fury3BeamCharge` aged under 0.35 s and within 1.3 s of the end of a long charge. Its zone adds the 470 burst along a 610 lunge on the new facing (two end discs and a rectangle). It is urgent, so `escape_dash` takes the dash landing deepest out of the union, which is off the new line, if the dash is ready. Otherwise the hero walks. The zone is kept through the 0.8 s hold, so he keeps walking off the line until combo3.
  - The state is reset with the room or the Tisiphone id, and dropped when another pose is drawn.
- `tests/test_tisiphone_whip.py` (new, 29 tests): the union's scoring (equal to the disc for one disc; the exit at the disc and corridor corner; crossing caught along a step). The long charge walks off her line and gains distance from the first sample, at ages 0.03 and 0.3, without dashing (5 facings). The ring-core rule at ages 0.03 to 0.5 from 7 distances by 3 sides, and from 461, 465 and 480 at -60 to 60 degrees off 5 facings, including the lead's 461 units, 10 degrees off 45. A late long charge walks. The corridor is left without closing in once the ring is ruled out, and is kept through her lunge. The short charge dashes off the new facing, or walks while the dash recharges. The combo3 window keeps the hero leaving the lunge line, ending more than 470 from it. A charge 1.6 s after combo1 is not combo2. Megaera and Alecto are unaffected.
- `tests/test_tisiphone.py`: removed `test_whip_charge_dashes_when_a_walk_stays_in_the_disc`. It asserted a dash at age 0.55, which this brief withdraws; `test_long_charge_late_walks_to_keep_the_dash` replaces it.
- `tests/offline_tisiphone_replay.py`: adds session 071 (`live071b`, run `20261207T041858Z-heuristic-live071`). The whole-fight line now also counts the differing decisions that fall within a `Fury3BeamCharge` or the 1.6 s after it.
- `docs/knowledge/enemies_bosses.md`: a "What the heuristic does (093)" note after the 092 paragraph.

### Counterfactual method

A scratch script outside the repo, using the frames and matched decisions of the five A_Boss03 fights in `live070b`, `live070c` and `live071b`. For each recorded whip hit (from the first decision of its long charge to the hit frame) and each ring-length charge (from its first decision to 4 s after it), the policy is first warmed on recorded obs. It then runs closed loop: each obs gets the simulated hero position, and the hero moves by the policy's own decision (walk 540 a second, dash 300 over 0.2 s). Walls are not simulated. The policy still refuses mapped walls and headings that its stall inference marks as failed. Tisiphone keeps her recorded path. For combo2 and combo3, her recorded path and facing after the short charge are rotated about her position by the change in the hero's bearing 2 frames before that charge, because combo2 re-aims at him. A hit is cleared if the hero (padded by 20) is outside the `HarpyWhipCombo1` trapezoid (`EnemyProjectiles.sjson`: -10 to 460 along, half-width 60 to 210) on her recorded position, on every frame from the end of the charge to the hit, or more than 470 from her for combo3. As a check of the box model, 50 of the 55 recorded hero positions fall inside it (4 combo1 and 1 combo2 do not). "Old" is main at 7c5027a run in the same loop.

### Table 1: whip hits cleared (55 hits, 519 raw)

| Stage | Hits | Raw | Recorded hero in modelled box | Old sim: hits (raw) cleared | New sim: hits (raw) cleared | Early-dash variant: hits (raw) cleared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Combo1 | 22 | 211 | 18 | 6 (60) | 4 (40) | 12 (117) |
| Combo2 | 25 | 229 | 24 | 5 (50) | 12 (114) | 13 (121) |
| Combo3 | 8 | 79 | 8 | 1 (11) | 3 (33) | 3 (33) |
| All | 55 | 519 | 50 | 12 (121) | 19 (187) | 28 (271) |

| Fight | Hits | Old cleared | New cleared |
| --- | ---: | ---: | ---: |
| 070b ep40 | 7 | 6 | 6 |
| 070d ep17 | 7 | 3 | 5 |
| 071 ep57 | 12 | 1 | 2 |
| 071 ep83 | 13 | 2 | 4 |
| 071 ep143 | 16 | 0 | 2 |

The early-dash variant is an earlier draft and is not what is committed. A non-combo2 charge could spend the dash while `age + 8 decisions` was at most 1.05 s, so the dash would be ready again before combo2. The lead's review sent it back (see Disagreements).

Why combo1 barely improves: in the traced cases (071 ep57 10.65 s, 071 ep83 8.2 s and 92.1 s) the hero stood between her and a wall or obstacle. Up to five of the eight headings were mapped as walled or marked failed by the recorded stalls, so the hero zig-zagged or held. Where he is free, an eight-heading walk off her line gains only about 24 units of side a decision on the diagonal, and 54 on a pure sideways heading, which the depth score takes only once the corner is near. That is 150 to 300 units by the end of the charge, against 230 needed.

### Table 2: ring-length charges (21)

"Core-rule breaches" counts decisions, while the charge age is at most 0.52 s, that end inside the 460.7 core from outside it, or nearer her from inside it. The nearest rebuilt orb is the hero's minimum distance to any orb rebuilt from the charge pose (as the heuristic rebuilds them) up to 4 s after the charge; contact is under 40. The recorded-orb contact uses the logging-only shot ledger, offline only.

| Fight | Charge s | Start dist | Old: dist at ring start | Old dashed | Old nearest rebuilt orb | New: dist at ring start | New core-rule breaches | New nearest rebuilt orb | Recorded-orb contact old/new |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 070b ep40 | 6.45 | 560 | 560 | no | 44 | 521 | 0 | 28 | 0/0 |
| 070b ep40 | 27.65 | 195 | 492 | yes | 50 | 402 | 0 | 43 | 0/1 |
| 070b ep40 | 64.4 | 504 | 600 | yes | 49 | 621 | 0 | 34 | 1/0 |
| 071 ep57 | 13.35 | 155 | 493 | yes | 46 | 352 | 0 | 50 | 0/0 |
| 071 ep57 | 26.9 | 95 | 407 | yes | 46 | 303 | 0 | 42 | 0/0 |
| 071 ep57 | 48.55 | 118 | 452 | yes | 56 | 337 | 0 | 45 | 0/0 |
| 071 ep57 | 57.35 | 551 | 551 | no | 36 | 511 | 0 | 49 | 0/0 |
| 071 ep57 | 83.65 | 92 | 286 | yes | 43 | 116 | 0 | 46 | 0/0 |
| 071 ep57 | 92.3 | 118 | 417 | yes | 39 | 322 | 0 | 45 | 0/0 |
| 071 ep57 | 101.3 | 702 | 557 | no | 48 | 806 | 0 | 48 | 0/0 |
| 071 ep57 | 110.1 | 348 | 549 | yes | 43 | 452 | 0 | 49 | 0/0 |
| 071 ep83 | 10.85 | 464 | 557 | yes | 51 | 522 | 0 | 48 | 0/0 |
| 071 ep83 | 19.5 | 438 | 563 | yes | 44 | 548 | 0 | 38 | 0/0 |
| 071 ep83 | 33.25 | 388 | 538 | yes | 49 | 535 | 0 | 44 | 0/0 |
| 071 ep83 | 60.0 | 106 | 408 | yes | 47 | 313 | 0 | 47 | 0/0 |
| 071 ep83 | 85.6 | 99 | 436 | yes | 53 | 325 | 0 | 58 | 0/0 |
| 071 ep83 | 95.15 | 828 | 618 | no | 41 | 622 | 0 | 33 | 0/0 |
| 071 ep83 | 105.6 | 642 | 544 | no | 46 | 569 | 0 | 52 | 0/0 |
| 071 ep143 | 89.8 | 136 | 445 | yes | 46 | 349 | 0 | 29 | 0/0 |
| 071 ep143 | 105.8 | 457 | 540 | yes | 18 | 605 | 0 | 37 | 0/0 |
| 071 ep143 | 135.9 | 213 | 545 | yes | 45 | 434 | 0 | 47 | 0/0 |

Totals: core-rule breaches, old 1 (071 ep57 83.65 s), new 0. In the core at the ring's start: old 7, new 11 (the early-dash variant: 7). Rebuilt-orb contact: old 3, new 6 (variant 4). Recorded-orb contact: old 1, new 1 (variant 0). The 085 policy dashed during 16 of the 21 ring-length charges, which is how it left the core; the brief's no-dash rule gives that up. In the one case traced after the charge (071 ep143 135.9 s in the variant), the hero dashed back to 383 units 1.8 s after the charge. That was the existing ring-lane dodge, which this change does not touch.

### Replay against main (`tests/offline_tisiphone_replay.py`, baseline main at 7c5027a)

| Fight | Decisions | Differ | Within a charge or its 1.6 s hold | Outside |
| --- | ---: | ---: | ---: | ---: |
| live070b A_Boss03 | 616 | 56 | 55 | 1 |
| live070c A_Boss03 | 226 | 30 | 30 | 0 |
| live071b A_Boss03 fight 0 | 1126 | 130 | 116 | 14 |
| live071b A_Boss03 fight 1 | 1115 | 123 | 123 | 0 |
| live071b A_Boss03 fight 2 | 1445 | 106 | 102 | 4 |
| A_Boss01 and A_Boss02 (13 fights, 8113 decisions) | | 0 | | |

On every one of the 19 decisions outside, the two policies carry a different dash cooldown (17) or a different set of stall-inferred failed headings (15), and on none is neither different. Both come from a decision inside a window. Most of the 14 in 071 fight 0 fall during the orb flight of the ring charged at 57.35 s, 2 to 4 s after it. Attacks are unchanged in every fight (31, 15, 25, 28, 69 for both).

### Commands

- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -B -m pytest -q -p no:cacheprovider tests`: 1507 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean (also on the two test files).
- `git diff --check main...HEAD`: clean.
- `conda run -n hades python -B tests/offline_tisiphone_replay.py <main heuristic.py> <main checkout>`: the table above.
- Mutation check: 13 mutations of `heuristic.py`, each run against `tests/test_tisiphone_whip.py` and `tests/test_tisiphone.py`. All 13 were caught: corridor removed, burst removed, combo2 not urgent, long charge urgent, floor removed, floor at the core only, tie-break weight 0, combo2 at any time, no room reset, no union corners, step endpoints only, hold urgent, and no corridor through her lunge. `__pycache__` was deleted afterwards.

### Open issues

- Combo1 is the weak part: 4 of 22 cleared in the simulation, against 6 for main. The walk alone cannot get 230 off her line in the cramped parts of A_Boss03. Options: let the long charge dash early (the variant, 12 of 22, ready again before combo2), or score the heading with the terrain in view.
- The ring core at the ring's start: 11 against 7, for the same reason (no early dash).
- The simulation ignores walls for the hero's own motion, does not re-simulate her AI beyond the combo2 re-aim rotation, and its box model contains 50 of the 55 recorded hit positions. Its numbers are evidence for comparing the policies, not predictions.
- The combo2 short pose was on a decision frame for 31 of the 33 combo2 and combo3 hits. When it is missed, the long-charge hold (disc only, not urgent) applies and the dash is not used.
- A live check at speed 1.0 is needed before this counts.

### Disagreements with the brief

- My first draft let any non-combo2 charge dash while the dash would be ready again by 1.05 s after the charge started, which is the earliest combo2 charge. That version cleared 28 hits (271 raw) against 19 (187 raw) for the committed one, with the ring core at the start 7 against 11. The lead's review held to decision 1 (no dash on the long charge), and the committed code follows it. I recommend the lead reconsiders it with these numbers.
- The brief's "no decision ends inside the 460 core" cannot hold for a hero who starts inside it. The rule implemented and tested: inside the core, every step gains distance; from outside it, no step ends in it; until the age is past 0.52 s.

### Round 2 (lead decision: restore the early long-charge dash)

Claude subagent, 2026-12-11, on top of 9bf40f3.

Changes (`agent/policy/heuristic.py`):
- `_TISIPHONE_COMBO2_DASH_BY = 1.0`: in the five fights, the first combo2 pose sample came 1.00 to 1.60 s after the long charge's first sample (31 chains, measured from the frames with a scratch script). A charge that is not combo2 may dash while `age + dash_cooldown_steps x decision interval <= 1.0`, which is an age of 0.2 s at the usual 0.1 s decision. Later in the charge, and in the hold after a long one, the zone is not urgent and the hero walks, as in 9bf40f3. The combo2 dash and walk-on are unchanged.
- Ring guard on the landings: `escape_dash` scores every landing (0.75, 1.0 and 1.3 of the dash), and the zone's floor scores any point nearer her than `min(hero distance, 460.7)` as -1. So a landing that breaks the rule ranks below the start and is never chosen. The rule, which replaces "no decision ends inside the core": while the age is at most 0.52 s, from inside the core every step and every landing gains distance from her; from outside it, none ends in it.
- Slash corridor on the landings: during the early window, `_dash_landing_preference` keeps only the dash headings whose three landings are all outside the corridor (230 either side, -40 to 1100 along her facing), if any heading's are. It is reset every decision and only `escape_dash` reads it.

Tests: `tests/test_tisiphone_whip.py` now has 15 test functions (42 cases).
- The walk test is at age 0.3 s only.
- New: the early dash at 0.03 s (5 facings by 3 sides) dashes, every landing gains distance from her, and all landings leave the corridor whenever some heading's do.
- New: the cutoff test walks at 0.21 and 0.25 s and dashes at 0.19 s.
- New: combo2 still dashes at 0.15 s decisions, where the early window is closed.
- The ring-core test checks all three landings of any dash, and also runs sequences that start at 0.3 s with no earlier dash.

`tests/test_tisiphone.py::test_whip_charge_leaves_instead_of_attacking` now accepts a dash whose three landings are all farther from her. From 27 units with her facing at 290.6 degrees, the early dash goes left across her line, so its heading is 112 degrees from straight away (corrected in round 3; Grok review). The walk check is unchanged.

Simulator fix: the round 1 tables are superseded. My counterfactual cut every dash off at the next decision, 2 frames (150 units) in, and that understated every policy's dashes, main's included. A dash now runs its full 4 frames (300 units over 0.2 s) whatever comes next. The core-rule count judges a dash at its landing and skips decisions taken mid-dash, which have no effect. Before this fix, round 2 showed 4 breaches. Each was a dash from about 100 units that passes beside her (61 units at the closest in 071 ep83 60.0 s) and lands at 247, read at its midpoint. All three policies were rerun in the fixed simulator.

#### Table 1 (rerun): whip hits cleared

| Stage | Hits | Raw | Main: hits (raw) cleared | 9bf40f3: hits (raw) cleared | Round 2: hits (raw) cleared |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combo1 | 22 | 211 | 7 (70) | 4 (40) | 16 (154) |
| Combo2 | 25 | 229 | 10 (94) | 12 (114) | 16 (148) |
| Combo3 | 8 | 79 | 3 (33) | 4 (44) | 5 (55) |
| All | 55 | 519 | 20 (197) | 20 (198) | 37 (357) |

| Fight | Hits | Main | 9bf40f3 | Round 2 |
| --- | ---: | ---: | ---: | ---: |
| 070b ep40 | 7 | 7 | 6 | 7 |
| 070d ep17 | 7 | 5 | 5 | 7 |
| 071 ep57 | 12 | 2 | 2 | 8 |
| 071 ep83 | 13 | 4 | 4 | 7 |
| 071 ep143 | 16 | 2 | 3 | 8 |

#### Table 2 (rerun): ring-length charges (21)

| Fight | Charge s | Start dist | Dist at ring start (main / 9bf40f3 / r2) | Dashed in charge (main / 9bf40f3 / r2) | Core-rule breaches (main / 9bf40f3 / r2) | Nearest rebuilt orb (main / 9bf40f3 / r2) | Recorded-orb contact (main / 9bf40f3 / r2) |
| --- | ---: | ---: | --- | --- | --- | --- | --- |
| 070b ep40 | 6.45 | 560 | 560 / 521 / 802 | n / n / y | 0 / 0 / 0 | 49 / 28 / 29 | 0 / 0 / 0 |
| 070b ep40 | 27.65 | 195 | 533 / 402 / 585 | y / n / y | 0 / 0 / 0 | 46 / 53 / 45 | 0 / 0 / 0 |
| 070b ep40 | 64.4 | 504 | 669 / 621 / 592 | y / n / y | 0 / 0 / 0 | 47 / 54 / 45 | 0 / 0 / 0 |
| 071 ep57 | 13.35 | 155 | 559 / 352 / 527 | y / n / y | 0 / 0 / 0 | 43 / 46 / 57 | 0 / 0 / 0 |
| 071 ep57 | 26.9 | 95 | 503 / 303 / 327 | y / n / y | 0 / 0 / 0 | 54 / 43 / 42 | 0 / 0 / 0 |
| 071 ep57 | 48.55 | 118 | 524 / 337 / 437 | y / n / y | 0 / 0 / 0 | 53 / 52 / 48 | 0 / 0 / 0 |
| 071 ep57 | 57.35 | 551 | 551 / 511 / 537 | n / n / y | 0 / 0 / 0 | 25 / 48 / 54 | 0 / 0 / 0 |
| 071 ep57 | 83.65 | 92 | 371 / 116 / 371 | y / n / y | 0 / 0 / 0 | 43 / 43 / 43 | 0 / 0 / 0 |
| 071 ep57 | 92.3 | 118 | 504 / 322 / 504 | y / n / y | 0 / 0 / 0 | 34 / 42 / 34 | 0 / 0 / 0 |
| 071 ep57 | 101.3 | 702 | 557 / 806 / 753 | n / n / y | 0 / 0 / 0 | 48 / 63 / 50 | 0 / 0 / 0 |
| 071 ep57 | 110.1 | 348 | 590 / 452 / 688 | y / n / y | 0 / 0 / 0 | 56 / 49 / 46 | 0 / 0 / 0 |
| 071 ep83 | 10.85 | 464 | 621 / 522 / 612 | y / n / y | 0 / 0 / 0 | 49 / 61 / 56 | 0 / 0 / 0 |
| 071 ep83 | 19.5 | 438 | 630 / 548 / 577 | y / n / y | 0 / 0 / 0 | 41 / 45 / 54 | 0 / 0 / 0 |
| 071 ep83 | 33.25 | 388 | 688 / 535 / 552 | y / n / y | 0 / 0 / 0 | 65 / 54 / 45 | 0 / 0 / 0 |
| 071 ep83 | 60.0 | 106 | 503 / 313 / 327 | y / n / y | 0 / 0 / 0 | 46 / 42 / 48 | 0 / 0 / 0 |
| 071 ep83 | 85.6 | 99 | 523 / 325 / 367 | y / n / y | 0 / 0 / 0 | 42 / 47 / 46 | 0 / 0 / 0 |
| 071 ep83 | 95.15 | 828 | 618 / 622 / 624 | n / n / y | 0 / 0 / 0 | 41 / 42 / 43 | 0 / 0 / 0 |
| 071 ep83 | 105.6 | 642 | 544 / 569 / 783 | n / n / y | 0 / 0 / 0 | 47 / 49 / 51 | 0 / 0 / 0 |
| 071 ep143 | 89.8 | 136 | 518 / 349 / 518 | y / n / y | 0 / 0 / 0 | 53 / 51 / 46 | 0 / 0 / 0 |
| 071 ep143 | 105.8 | 457 | 595 / 605 / 648 | y / n / y | 0 / 0 / 0 | 6 / 37 / 6 | 0 / 1 / 0 |
| 071 ep143 | 135.9 | 213 | 562 / 434 / 522 | y / n / y | 0 / 0 / 0 | 44 / 49 / 43 | 0 / 0 / 0 |

Totals for Table 2:

| | Main | 9bf40f3 | Round 2 |
| --- | ---: | ---: | ---: |
| Core-rule breaches | 0 | 0 | 0 |
| In the core at the ring's start | 1 | 11 | 5 |
| Rebuilt-orb contact (under 40) | 3 | 2 | 3 |
| Recorded-orb contact | 0 | 1 | 0 |
| Charges with a dash | 16 | 0 | 21 |

Round 2 clears 37 of 55 hits (357 of 519 raw), against 20 (197) for main and 20 (198) for 9bf40f3. On the ring, it ends inside the core at the ring's start more often than main (5 against 1). Main's early dash went straight out, while round 2's dash goes off her line, and from about 100 units a 300 sideways dash does not reach 460. Orb contacts are the same as main's.

#### Replay against main (round 2)

| Fight | Decisions | Differ | Within a charge or its 1.6 s hold | Outside |
| --- | ---: | ---: | ---: | ---: |
| live070b A_Boss03 | 616 | 34 | 34 | 0 |
| live070c A_Boss03 | 226 | 26 | 26 | 0 |
| live071b A_Boss03 fight 0 | 1126 | 105 | 99 | 6 |
| live071b A_Boss03 fight 1 | 1115 | 117 | 117 | 0 |
| live071b A_Boss03 fight 2 | 1445 | 92 | 92 | 0 |
| A_Boss01 and A_Boss02 (13 fights, 8113 decisions) | | 0 | | |

All 6 outside differ in carried state from inside a window: the set of stall-inferred failed headings differs on all 6, and the dash cooldown on 4. Attacks are unchanged in every fight.

#### Commands (round 2)

- Full suite: 1520 passed, 16 skipped.
- `pyflakes scripts agent`: clean (also on the two test files).
- `git diff --check main...HEAD`: clean.
- Mutation check, 13 mutations, all caught. New dash rule: cutoff always open, cutoff never open, cooldown not converted (recharge 0), no corridor preference, preference inverted, combo2 dash dropped (caught only by the 0.15 s decision test, since at 0.1 s a combo2 sample is also inside the early window). Ring floor: removed, and at the core only. Earlier rules: corridor removed, burst removed, hold urgent, tie-break 0, no corridor through her lunge. `__pycache__` was deleted afterwards.

#### Open issues (round 2)

- From about 100 units the early dash can pass beside her (61 units at the closest in one traced case) before landing farther out. This assumes the dash is not blocked by her body; that is unverified offline.
- Being in the core at the ring's start: 5 against main's 1. Weighting the dash heading further outwards would trade corridor clearance for this. I have not tried it.
- The simulator still does not stop the hero at walls, and its box model contains 50 of the 55 recorded hit positions. A live check at speed 1.0 is still needed.

### Round 3 (reviews of 82fb163: Grok approve, Antigravity changes requested)

Claude subagent, 2026-12-11, on top of 82fb163.

Changes (`agent/policy/heuristic.py`):
- P1, corridor preference against other hazards. In `escape_dash` the preference is no longer a filter applied after the ranking. It is part of the key, below the landing key, below whether the dash clears every zone (`rank[0] >= 1`), and below a new flag: whether every landing clears every zone other than the Tisiphone zone the preference belongs to. `_dash_landing_preference` is now `(owner zone, predicate)`. The extra flag was needed because the narrower fix (only the landing key and `rank[0] >= 1` ahead of the preference) does not change Antigravity's repro. Both dashes there stay inside her 520 disc, so they tie on both, and lightning does not count as "drawn" in `landing_key`. With the flag, the repro dashes up-right, landings 428.6, 486.5 and 505.3 from the nearest centre, as without the preference.
- P2, terrain-unknown fallback: `_keep_floor` drops moves whose worst clearance is below 0 (a floor breach scores -1) while any move keeps the floor. This is a no-op with today's zones: rank tuples are sorted worst first and only the floor scores below 0, so `max()` already prefers any non-breaching move. What does happen is the case where every remaining move breaches. With an aligned map whose mapped walls block every heading and pits leaving only inward headings, the hero at 223.6 units (200 along, 100 off her facing) walks to 177.0. The rule as specified ("when any non-breaching move exists") leaves that unchanged. Holding instead is a behaviour change for the lead to decide; I did not make it.
- P3, floor tolerance: the floor is now `(centre, radius, start)`. From inside the core (start set), a point other than the start must be more than 1e-6 farther than the hero's distance, so a step to the same distance, or one lost to rounding (1.6e-7), scores -1. From outside (start None), a point counts as in the core only if it is more than 1e-6 inside the 460.7 rim, so a point on the rim, to rounding, is allowed.
- P3, overlap and combo2 ages: a comment at `_TISIPHONE_WHIP_FROM` documents the intended overlap. A charge last sampled at 0.50 to 0.52 s starts both the ring and the whip hold. New `_TISIPHONE_COMBO2_MAX_AGE = 0.14`: combo2's charge was last sampled at 0.01 to 0.09 s in all 31 chains, so 0.09 s plus a bridge frame. A charge within 1.3 s of a long one is combo2 only up to that age, where it was 0.35 s before. In those chains no ring-length charge came within 1.3 s of a long one, so recorded behaviour is unchanged (tables below).
- P3, Grok: the round 2 note on the relaxed 085 test now says 112 degrees (`acos(-10 / 26.9)`; move 5 from (10, 25) off her).

Tests (`tests/test_tisiphone_whip.py`, now 19 test functions):
- Antigravity's lightning repro: a dash, with all three landings clear of both 330 by 165 circles.
- `_keep_floor` on synthetic ranks.
- The floor's strict gain: the isosceles point, the point 1.6e-7 short, a real gain, the start, and the rim from outside.
- A charge first seen at 0.2 s, 0.6 s after a long one, is not combo2.

Mutation check: 10 mutations, 9 caught.
- P1: the old filter order, no "others" flag, no preference. All caught.
- P2: `_keep_floor` disabled, caught. Removing its call in the fallback survived. That is the equivalent mutant explained under P2.
- P3: the old floor tolerance, combo2 age cap 0.35, cap 0.03. All caught.
- Round 2 rules: cutoff always open, floor removed. Both caught.

`__pycache__` deleted afterwards.

Counterfactual (same simulator as round 2, full-length dashes). Round 3 matches 82fb163 on every recorded case: none has lightning or another hazard competing with the corridor during an early dash, and no combo2 charge is older than 0.09 s.

#### Table 1 (round 3): whip hits cleared

| Stage | Hits | Raw | Main: hits (raw) cleared | 82fb163: hits (raw) cleared | Round 3: hits (raw) cleared |
| --- | ---: | ---: | ---: | ---: | ---: |
| Combo1 | 22 | 211 | 7 (70) | 16 (154) | 16 (154) |
| Combo2 | 25 | 229 | 10 (94) | 16 (148) | 16 (148) |
| Combo3 | 8 | 79 | 3 (33) | 5 (55) | 5 (55) |
| All | 55 | 519 | 20 (197) | 37 (357) | 37 (357) |

| Fight | Hits | Main | 82fb163 | Round 3 |
| --- | ---: | ---: | ---: | ---: |
| 070b ep40 | 7 | 7 | 7 | 7 |
| 070d ep17 | 7 | 5 | 7 | 7 |
| 071 ep57 | 12 | 2 | 8 | 8 |
| 071 ep83 | 13 | 4 | 7 | 7 |
| 071 ep143 | 16 | 2 | 8 | 8 |

#### Table 2 (round 3): ring-length charges (21)

| Fight | Charge s | Start dist | Dist at ring start (main / 82fb163 / r3) | Dashed in charge (main / 82fb163 / r3) | Core-rule breaches (main / 82fb163 / r3) | Nearest rebuilt orb (main / 82fb163 / r3) | Recorded-orb contact (main / 82fb163 / r3) |
| --- | ---: | ---: | --- | --- | --- | --- | --- |
| 070b ep40 | 6.45 | 560 | 560 / 802 / 802 | n / y / y | 0 / 0 / 0 | 49 / 29 / 29 | 0 / 0 / 0 |
| 070b ep40 | 27.65 | 195 | 533 / 585 / 585 | y / y / y | 0 / 0 / 0 | 46 / 45 / 45 | 0 / 0 / 0 |
| 070b ep40 | 64.4 | 504 | 669 / 592 / 592 | y / y / y | 0 / 0 / 0 | 47 / 45 / 45 | 0 / 0 / 0 |
| 071 ep57 | 13.35 | 155 | 559 / 527 / 527 | y / y / y | 0 / 0 / 0 | 43 / 57 / 57 | 0 / 0 / 0 |
| 071 ep57 | 26.9 | 95 | 503 / 327 / 327 | y / y / y | 0 / 0 / 0 | 54 / 42 / 42 | 0 / 0 / 0 |
| 071 ep57 | 48.55 | 118 | 524 / 437 / 437 | y / y / y | 0 / 0 / 0 | 53 / 48 / 48 | 0 / 0 / 0 |
| 071 ep57 | 57.35 | 551 | 551 / 537 / 537 | n / y / y | 0 / 0 / 0 | 25 / 54 / 54 | 0 / 0 / 0 |
| 071 ep57 | 83.65 | 92 | 371 / 371 / 371 | y / y / y | 0 / 0 / 0 | 43 / 43 / 43 | 0 / 0 / 0 |
| 071 ep57 | 92.3 | 118 | 504 / 504 / 504 | y / y / y | 0 / 0 / 0 | 34 / 34 / 34 | 0 / 0 / 0 |
| 071 ep57 | 101.3 | 702 | 557 / 753 / 753 | n / y / y | 0 / 0 / 0 | 48 / 50 / 50 | 0 / 0 / 0 |
| 071 ep57 | 110.1 | 348 | 590 / 688 / 688 | y / y / y | 0 / 0 / 0 | 56 / 46 / 46 | 0 / 0 / 0 |
| 071 ep83 | 10.85 | 464 | 621 / 612 / 612 | y / y / y | 0 / 0 / 0 | 49 / 56 / 56 | 0 / 0 / 0 |
| 071 ep83 | 19.5 | 438 | 630 / 577 / 577 | y / y / y | 0 / 0 / 0 | 41 / 54 / 54 | 0 / 0 / 0 |
| 071 ep83 | 33.25 | 388 | 688 / 552 / 552 | y / y / y | 0 / 0 / 0 | 65 / 45 / 45 | 0 / 0 / 0 |
| 071 ep83 | 60.0 | 106 | 503 / 327 / 327 | y / y / y | 0 / 0 / 0 | 46 / 48 / 48 | 0 / 0 / 0 |
| 071 ep83 | 85.6 | 99 | 523 / 367 / 367 | y / y / y | 0 / 0 / 0 | 42 / 46 / 46 | 0 / 0 / 0 |
| 071 ep83 | 95.15 | 828 | 618 / 624 / 624 | n / y / y | 0 / 0 / 0 | 41 / 43 / 43 | 0 / 0 / 0 |
| 071 ep83 | 105.6 | 642 | 544 / 783 / 783 | n / y / y | 0 / 0 / 0 | 47 / 51 / 51 | 0 / 0 / 0 |
| 071 ep143 | 89.8 | 136 | 518 / 518 / 518 | y / y / y | 0 / 0 / 0 | 53 / 46 / 46 | 0 / 0 / 0 |
| 071 ep143 | 105.8 | 457 | 595 / 648 / 648 | y / y / y | 0 / 0 / 0 | 6 / 6 / 6 | 0 / 0 / 0 |
| 071 ep143 | 135.9 | 213 | 562 / 522 / 522 | y / y / y | 0 / 0 / 0 | 44 / 43 / 43 | 0 / 0 / 0 |

Totals for Table 2: in the core at the ring's start, main 1, 82fb163 5, round 3 5. Core-rule breaches 0, 0 and 0. Rebuilt-orb contact (under 40) 3, 3 and 3. Recorded-orb contact 0, 0 and 0. Charges with a dash 16, 21 and 21.

Replay against main: the same as round 2. 374 decisions differ, 368 of them inside a `Fury3BeamCharge` window or its hold; the other 6 (071 fight 0) carry a different set of stall-inferred failed headings (6) or a different dash cooldown (4) from inside a window. 0 differences in the 13 Megaera and Alecto fights. Attacks are unchanged.

Commands: full suite 1524 passed, 16 skipped. `pyflakes scripts agent` clean (also on the two test files). `git diff --check main...HEAD` clean.

Open (round 3): whether the fallback should hold rather than walk when every move breaches the ring floor (see P2), for the lead.

### Lead decision after round 3 (Claude, lead)

- `_keep_floor` removed: with today's zones it never changes a choice (`max()` already prefers a move that keeps the floor), so it was dead code. No hold rule is added for the case where every remaining move breaches the floor (all headings blocked by mapped walls, pits leaving only inward ones): it needs a terrain-unknown pose that Antigravity found nowhere in the open A_Boss03 arena, and holding changes behaviour without evidence. Open issue for a live check.
