# 091: Step off drawn Fury lightning (gated by what the clips show is drawn)
Status: DONE (merged 6a5e1f7, 2026-12-10; needs a live check: lag and drawn size at a higher frame rate, step-off behaviour)
Owner: Claude (subagent)

## Goal
The heuristic steps (or, when late, dashes) out of drawn Fury lightning circles before they strike, for Megaera, Alecto (ordinary and enraged chase) and Tisiphone (line and cardinal). It may only act on a warning a human could already see: one whose ring the session 071 clips show drawn by its age, and whose centre is in the camera view. Lightning dealt about 825 of 2,065 boss damage in session 071.

## Context
- Read `collab/handoffs/090-lightning-live-check-071.md` (Report) and the session 071 section of `docs/knowledge/lightning_warnings.md`. Key facts: every one of 94 lightning hits sat inside a logged row's 300 by 150 ellipse (max 0.979); rows retire at age 0.69 to 0.75 (fuse 0.75 s); first sample age 0.01 to 0.06; rings seen in clips about 0.15 s after the first row on Megaera, faint about 0.3 s on Alecto's enraged chase, about 0.3 to 0.5 s on Tisiphone (15 fps clips, so onset is bounded only to a frame); lag and drawn size not measured; some rings cut by the screen edge, no centre shown off camera.
- Lead decision (2026-12-10): do not wait for a higher-fps capture. Gate instead:
  1. **Visibility age gate.** A row is usable only from the age at which the clips show its ring drawn. Measure that per Fury yourself on the session 071 clips (earliest frame where the ring is clearly visible, over several volleys each; record frames and ages). Where it cannot be measured, use a conservative 0.3 s. Name the constants per Fury with a comment citing the measurement.
  2. **Camera gate.** Only rows whose centre lies inside the camera view. If there is no camera rectangle in obs, derive a conservative view around the hero (the camera follows the hero) from the clip geometry, and document how.
  3. No radii are exported. The damage footprint (300 by 150 ellipse, `HarpyLightning` data in the game scripts) is published game data the heuristic may use, as it already does for beams. The row itself carries only kind, centre and age.
- Today the rows are in `info.groundWarnings` (mod `groundWarnings()`, `mod/AgentBridge.lua` around line 196 and 971) and never reach the policy view (`agent/env/combat.py` `_policy_view`, `snapshot.visible`). There is dormant Alecto-only handling in `agent/policy/heuristic.py` around line 1657 (`_ALECTO_LIGHTNING_RADIUS`, `y_scale=0.5`) to build on.
- Data (git-ignored, main checkout, read only): `runtime/logs/live071b.jsonl` and `runs/20261207T041858Z-heuristic-live071/` (episodes.jsonl, clips). Boss episodes: Alecto 8, 20, 43, 131; Megaera 68, 95, 108, 120; Tisiphone 57, 83, 143. Earlier logs (live070b/c, live069) may also help; `tests/offline_tisiphone_replay.py` and `tests/offline_ranged_replay.py` show how to replay recorded fights through the policy.

## Scope
- May edit: `agent/env/` (moving gated rows into the policy view, in Python, from `info`), `agent/policy/heuristic.py`, tests (new files preferred), docs (`docs/knowledge/lightning_warnings.md`, `docs/knowledge/enemies_bosses.md`), and this handoff's Report.
- Must not edit: `mod/AgentBridge.lua`, `agent/macro/driver.py`, `agent/macro/planner.py` (089 is changing them in parallel), `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.
- Do not change the encoded observation vector (BC/PPO layout) in this task; the heuristic reads the policy view dict.

## Hard rules
- Visible information only as policy input (AGENTS.md rule 5). The gates above are what make these rows visible; any row failing them must never reach the policy. Hidden values (`info.shots`, `heroDamage`) only for offline evaluation and tests.
- Do not launch the game, touch saves or install the mod.
- No absolute home paths, secrets or personal details in committed files; British English, no em-dashes.
- Commit on branch `fix/091-lightning-step-off` only, staging specific paths.

## Acceptance criteria
- Unit tests: a gated row (too young, off camera) never reaches the policy view; a usable row makes the hero leave the ellipse along the short axis when there is time, and dash when late, with landings checked against other threats, traps and mapped terrain (reuse the existing guards); overlapping circles handled; the hero still attacks when no circle threatens it.
- Offline replay of the session 071 boss fights (and earlier logs if useful): for each recorded lightning hit, does the new policy's decision in the preceding 0.75 s move the hero out of the ellipse that struck it, versus the old policy. Report counts per Fury, and the number of changed decisions overall (expect changes only around lightning).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, `git diff --check` clean.

## Report

Branch `fix/091-lightning-step-off`. Status left as OPEN for the lead (review pending).

### Gate measurements (session 071 clips)

Clip time was aligned to the log on HUD health changes: the first 15 fps frame showing the new value against the first observation with the new `heroHealth`. Each reading lies between the true offset minus 0.05 s and plus 0.067 s.

- Megaera `room_0127`: offsets 3.58, 3.60, 3.64, 3.69, 3.65 s. They agree on 3.62 to 3.63 s.
- Alecto `room_0024`: 3.14, 3.10, 3.00 s. The offset drifts, so each volley uses its nearest reading (about ±0.07 s).
- Tisiphone `room_0169`: 3.37, 3.38, 3.53 s. Nearest reading, about ±0.08 s.

The ring at the logged centre is clear on the first frame at these ages, and absent or faint one frame earlier:

- Megaera volleys at 44.67, 46.02 and 47.41 s: clear at 0.18, 0.16 and 0.17 s (absent at 0.11, 0.09, 0.10).
- Alecto ordinary chase, 44.59 s: clear at 0.02 s. Enraged chase after Death Defiance, 92.63 s: faint at 0.10, clear at 0.17 s.
- Tisiphone line volleys at 27.19 and 34.34 s: faint at 0.16 and 0.15, clear at 0.23 and 0.21 s.

Other Alecto volleys were unreadable: the hero was behind scenery, or the rage chase's rings sat on top of the previous ring.

Gates (latest clear age plus alignment uncertainty, rounded up to 0.05 s): Megaera 0.20 s, Alecto 0.25 s (both chases, one `kind`), Tisiphone 0.30 s. Full table in `docs/knowledge/lightning_warnings.md`, "Session 071 gate measurements". Note on 090: I could not reproduce its "faint about 0.3 s" on the enraged chase. On the volleys I could read, the ring was clear by 0.17 s. 0.25 s covers both.

Camera gate: there is no camera rectangle in obs. All three Fury rooms use `ZoomFraction = 0.9` (`RoomDataTartarus.lua`, `A_Boss01`, inherited), so the view is about 2133 by 1200 world units. The clips agree: about 0.45 px a unit at 960 px, from Tisiphone's ring spacing. The hero sat within about 90 units of the frame centre on the sampled frames. Gate: centre within 760 units across and 400 down of the hero, about 300 by 200 inside the full view, to allow for camera lag in dashes.

### Design

- `agent/env/lightning.py` (new): `visible_lightning(rows, hero)` keeps only the three Fury kinds with `VISIBLE_AGE[kind] <= age < 0.75` and centre inside the camera rectangle round the visible hero. It returns only `kind`, `x`, `y` and `age`. No hero position means no rows.
- `agent/env/combat.py` `_policy_view`: drops any `groundWarnings` key from obs, then adds the gated rows from `info` (only when there are some). The encoded vector still comes from `snapshot.visible`, so it is unchanged.
- `agent/policy/heuristic.py`: the dormant Alecto-only block is replaced by `_lightning_threats` for all three Furies. Each row becomes a `_RangedZone` (330 radius, `y_scale` 0.5: the 300 by 150 ellipse plus 30 clearance) and goes into the shared `ranged` threat list. `_evade_ranged` therefore does the walking out (ranked by clearance, so the short axis wins) and checks the dash landings against every other zone, traps, fuses, lava and mapped terrain. A dash is allowed (`release_dash`) once the time left, `0.75 - age`, is at most the walk out along the nearer axis at 540 units a second plus two decisions. Inside any circle, ATTACK is suppressed (`_under_lightning`, was `_alecto_under_lightning`).
- `tests/test_alecto.py`: the test that expected an Alecto lightning row to be ignored outside Alecto's room now checks only her pose state. Lightning counts in every room by design.

### Tests and replay

- `tests/test_fury_lightning.py` (new, 17 tests):
  - Young rows are dropped for each Fury. A row at the gate passes, with extra fields stripped.
  - Rows off camera (each side), at the fuse, of another kind, with a missing or bool age, or without a hero are dropped. Obs cannot smuggle rows in, and the vector is unchanged.
  - The hero walks out along the short axis, for each Fury, and dashes out when late, landing clear.
  - A dash avoids the circles above and below (Megaera's cross) and a spike plate.
  - A mapped wall blocks the short way out, and the chosen step clears it.
  - Overlapping Tisiphone circles: the hero walks across the line, and a late dash clears both.
  - The hero still attacks when a drawn circle is away from him, with the same decision as without it.
- `tests/offline_lightning_replay.py` (new): `python tests/offline_lightning_replay.py <pre-091 heuristic.py> <main checkout>`, with the baseline from `git show 7a3a54c:agent/policy/heuristic.py`. It covers all 11 session 071 Fury fights (live071b log, live071 run inputs, runtime geometry).
  - 94 lightning hits, as in 090. 92 matched to a striking row. In the 2 unmatched Alecto hits the hero was at 1.013 and 1.042 ellipse units at the row's last sample.
  - "Projected out": each policy is rerun from the window start with the hero moved by its own decisions. Walls and sliding are not modelled.

  | Fury | Matched hits | Projected out of the striking ellipse at the hit, old / new | Open-loop: a step in the 0.75 s window ends outside, old / new | Outward steps in window, old / new |
  | --- | --- | --- | --- | --- |
  | Megaera | 23 | 0 / 22 | 5 / 22 | 33 / 119 |
  | Alecto | 56 | 4 / 50 | 3 / 40 | 128 / 313 |
  | Tisiphone | 13 | 2 / 13 | 2 / 13 | 10 / 60 |

  - Changed decisions: 679 of 9,605. Fights with no lightning (Megaera 68 and 95, Tisiphone 57) differ in 0 decisions.
  - 29 changes have no gated row in the previous 0.75 s (Alecto 25, Megaera 2, Tisiphone 2). All 29 come 0.8 to 4.9 s after a gated row: mostly the attack/idle cadence shifted by one decision, plus a few route headings. None comes before the first lightning of a fight.
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1387 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean. `git diff --check`: clean.

### Open issues

- The onset gates rest on 15 fps clips and HUD alignment: three volleys for Megaera, two for Tisiphone, two readable ones for Alecto. Cardinal lightning (Tisiphone) and the Alecto/Tisiphone summon variants were not measured separately. They share the projectile, so they share the gate.
- The camera rectangle is derived, not measured per frame. Camera lag during dashes was not quantified. The inset is a judgement.
- The replay projection ignores walls, sliding, dash duration and invulnerability, and it reuses recorded enemy positions. The projected numbers are an upper bound on what live play will show. A live normal-speed session is the real check.
- Megaera's cross volley can make the walk out impossible (overlapping circles above and below). There the policy relies on the dash timing; the replay still projects 22/23 out.
- The drawn ring size was not measured, so the policy uses the published 300 by 150 data, not a drawn radius.

## Report, round 2 (reviews of 375cfac)

Codex and Grok asked for changes. Fixes, by finding:

1. **Megaera gate (Grok, P1).** `VISIBLE_AGE["HarpyLightning"]` is now 0.25 s. Grok re-aligned `room_0127` on two HUD changes (offset 3.58 s). At that offset the first volley shows no ring at 0.15 s and the first clear ring at 0.22 s. The docs table keeps the round 1 reading and adds the round 2 one. The two readings differ only in the offset: round 1's 3.62 to 3.63 s puts the same frames at 0.11 and 0.18 s. *(Superseded: the lead's fc52acb set Megaera to 0.30 s; see round 3.)*
2. **Tisiphone and Alecto gates (Codex, P2).** Tisiphone is now 0.35 s (0.23 + 0.08 = 0.31, rounded up). Alecto stays at 0.25 s. Grok's offsets and frames (3.145 s; enraged ring clear 0.20 s after a blank frame; Tisiphone clear at 0.24 s) are recorded in `docs/knowledge/lightning_warnings.md`. `docs/knowledge/enemies_bosses.md` now says 0.35 s for Tisiphone. *(Superseded: fc52acb set Alecto to 0.30 s, and the 3.145 s offset is corrected in round 3.)*
3. **Camera box and unseen circles (Codex, P2).**
   - The gate is now 910 by 450 half-extents, up from 760 by 400. It is the ZoomFraction half view (about 1066 by 600, which matches Grok's edges of 1010/1121 and 567/629) less a 150-unit lag margin.
   - Lag measurement: I read the clip frames through two Megaera dashes in `room_0127` (log 38.79 s across, 17.71 s up; media = log + 3.58 s). The hero sat up to about 50 px (about 110 units) from the picture centre. These are by-eye readings, good to about 10 px. The 150 margin leaves about 40 units over that.
   - Landing rule: while any circle is drawn, `_evade_ranged`'s `dash_score` rejects a dash whose nominal landings (0.75 and 1.0 of the dash) lie more than 610 across or 300 down from the hero. Beyond that, a circle centred outside the gate could strike (`LANDING_HALF_WIDTH/HEIGHT` in `agent/env/lightning.py`).
   - The cross volley's 408-south circle now passes the gate. The hero dashes clear of all three circles.
4. **Witch wind-up pre-empting the lightning dash (Codex, P2).** A new closure, `lightning_reflex_dash` in `_choose`, runs on both returns of the wind-up branch.
   - It acts only when the reflex walks or holds inside a drawn circle and the walk on that heading leaves the circle only after the strike, with two decisions of reaction (`_lightning_walk_misses`, which uses the exact ray-ellipse exit time).
   - It tries a dash along the reflex heading, then 45 degrees either side. The side headings must point more than 45 degrees off the reflex's source and keep clear of its escape zone, the same rules the reflex check applies to its own alternatives.
   - Each dash must also pass the shared reflex guards (`check_reflex` returns None) and clear every circle holding the hero at all three landing fractions. Otherwise the reflex action stands.
   - Codex's repro (circle centred on the hero at 0.70 s, charging Witch 500 east) now dashes south and lands clear. Without the Witch it also dashes south.
5. **Replay exit count (Codex, P3).** `tests/offline_lightning_replay.py` now counts a step as an exit only if it starts inside the striking ellipse and ends outside it. The old-policy column now reads Megaera 0/23, Tisiphone 0/13 and Alecto 3/56, matching Codex's numbers.

### Tests

`tests/test_fury_lightning.py`, 9 new tests (26 in the file):
- The gate ages.
- The cross volley: its south circle passes the gate, and the dash clears all three circles.
- A circle just beyond the gate is withheld and never landed in.
- The off-screen inset holds for the default dash and for a 400-unit dash.
- Codex's Witch repro.
- The lightning dash never turns towards the Witch.
- The lightning dash is taken only when it clears the circle.

Mutation checks. Each mutation was reverted after its run:

| Mutation | New tests that fail |
| --- | --- |
| Megaera gate back to 0.20 | gate-age test |
| Camera box back to 760 by 400 | 8 tests, including the cross volley, the beyond-the-gate circle and the Witch tests |
| Landing inset disabled | longer-dash test |
| `lightning_reflex_dash` disabled | Witch repro |
| Source-cone check removed | "never turns towards the Witch" |
| Late-circle landing check removed | "taken only when it clears" |
| The whole 375cfac heuristic and `lightning.py` | 7 of the 9 new tests (the other two pass because the old code never dashes in their cases) |

### Replay (`tests/offline_lightning_replay.py`, baseline `git show 7a3a54c:agent/policy/heuristic.py`)

*(Superseded: these numbers are from the 0.25 s Megaera and Alecto gates of round 2. The rerun on fc52acb gives Alecto projected out 53 and Megaera inside-to-outside 22; round 3's numbers are below.)*

| Fury | Matched hits | Projected out at the hit, old / new | A step goes from inside to outside the striking ellipse in the window, old / new | Outward steps, old / new |
| --- | --- | --- | --- | --- |
| Megaera | 23 | 0 / 22 | 0 / 21 | 33 / 112 |
| Alecto | 56 (2 unmatched) | 4 / 50 | 3 / 40 | 128 / 313 |
| Tisiphone | 13 | 2 / 12 | 0 / 13 | 10 / 57 |

- Changed decisions: 667 of 9,605. The fights without lightning (Megaera fights 0 and 1, Tisiphone fight 0) differ in 0. 29 changes have no gated row in the previous 0.75 s (Alecto 25, Megaera 2, Tisiphone 2), as in round 1.
- Tisiphone's projected count fell from 13 to 12 with the later 0.35 s gate.
- `tests/offline_tisiphone_replay.py` against `main`'s heuristic: every "differ" line is 0 (7 lines), so there are no differences outside lightning.

### Commands

- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1396 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check main...HEAD`: clean.

### Open issues

- **Megaera and Alecto gates by the strict method.** On its own, each HUD reading bounds the true offset only to between minus 0.067 s and plus 0.05 s.
  - Megaera: Grok's 3.58 s allows a clear frame as late as about 0.29 s. Only round 1's higher readings rule that out.
  - Alecto: 0.20 s plus round 1's 0.07 s alignment margin rounds to 0.30 s.
  - The 0.25 s values follow the lead's decision. A faster capture would settle them. *(Superseded: fc52acb took the strict method, 0.30 s for both.)*
- **Camera lag** comes from two dashes read by eye. It is not a per-frame camera measurement.
- **The landing inset covers the nominal landings only.** A vertical overshoot to 1.3 of the dash (390 units) could still reach an unseen circle centred 450 to 540 units away. Holding the 1.3 landing to the inset would forbid every vertical dash while circles are drawn.
- **Branches the lightning dash does not cover.** It applies only after the wind-up reflex. The fuse-blast and lava-escape branches still return first, unchanged: they are emergencies with their own landing rules. The main ranged evasion already dashes when the lightning is late.
- **A reflex walk can stand and be struck.** Example: Witch south, walk west. No dash along the reflex heading or 45 degrees either side clears a circle centred on the hero, because the diagonals are still inside it at 0.75 of the dash. The walk then stands and is struck. The test pins that the dash is not wasted on a landing the strike still reaches; it does not claim the hit is avoided.
- **Pre-existing, not changed:** with a charging Witch due south facing west, the wind-up reflex walks south, towards her. The lightning dash then follows that heading, because the reflex's own heading is not held to the source cone.

## Report, round 3 (reviews of fc52acb)

Grok approved (P3 docs only). Codex asked for changes (four P2s). Fixes, by finding:

1. **P2-1, the reflex's own heading.** `lightning_reflex_dash` now applies the source cone (more than 45 degrees off the wind-up's source) and the wind-up escape-zone check to the reflex's own heading too, not only to the alternatives. In Codex's repro (Witch 500 south, lane through the hero) no heading clears both the lane and the circle, so the reflex walk stands instead of dashing south into the lane.
2. **P2-2, a second circle.** Two layers. `lightning_reflex_dash` now requires every landing (0.75, 1.0, 1.3) to clear every drawn circle, not only those holding the hero. And in the shared ranking, while circles are drawn, a reflex dash is refused if any landing sample enters a zone the hero is currently clear of (`dash_score`), even when it improves the worst clearance. Codex's repro now dashes north, clear of both circles.
3. **P2-3, the overshoot and the inset.** While circles are drawn, every dash choice (`escape_dash`, the reflex's candidates and `lightning_reflex_dash`) ranks headings in this order: those whose landings clear every drawn zone; among them, those whose whole range (0.75, 1.0, 1.3) stays inside the inset; then the one whose overshoot lands farthest from the drawn circles (`_lightning_overshoot_key`). A reflex dash the guards accept as it is gives way to a better-ranked candidate (`deferred`). The boundary test now checks the overshoot too and passes: north and south both clear the drawn circles, and north's overshoot lands farther from them.
   - **Disagreement with the lead's wording, and why.** "Prefer full-inset headings" taken literally, above clearance, broke `test_late_circle_is_dashed_out_of`. The diagonals are 2:1 (`combat_direction`), so from a circle's centre every horizontal or diagonal landing at 0.75 of the dash is still in the strike ellipse (strike clearance 0.75 across, about 0.949 on the diagonal). The preference therefore applies only among headings that clear the drawn circles.
   - **Codex's exact repro is not fixed.** Hero at the centre of the only drawn circle, a withheld circle 451 south: north and south are the only clearing headings, they are symmetric on visible information, and the dash still goes south (overshoot strike clearance 0.41). Taking a full-inset heading instead means a certain strike from the drawn circle on a short dash, against a possible strike from an unseen one on an overshoot. The new test `test_dash_prefers_a_landing_range_inside_the_inset` covers the case where a full-inset heading clears (circle 200 east of the hero): fc52acb dashes south into the withheld circle, round 3 dashes south-west, clear.
4. **P2-4, the search.** `lightning_reflex_dash` now tries all eight headings, ordered by turn from the reflex heading, under the same checks, and picks by the inset ranking, then the smallest turn. Codex's repro now dashes south, clear of the circle and the lane.

Grok's P3s: `docs/knowledge/enemies_bosses.md` says 0.30 s. The Alecto offset in `docs/knowledge/lightning_warnings.md` and the `VISIBLE_AGE` comment in `agent/env/lightning.py` now give the nearest HUD offset, 2.997 s, with the ring first drawn at about 0.17 s (up to 0.24 s). The gate stays 0.30 s. The round 2 report's 0.25 s statements and replay table are marked superseded above.

### Tests

`tests/test_fury_lightning.py`: 6 new tests (32 in the file), and the boundary test (`test_dash_never_lands_in_reach_of_a_circle_beyond_the_gate`) now checks the 1.3 landing.
- `test_witch_reflex_dash_holds_its_own_heading_to_the_bolt_lane` (P2-1 repro).
- `test_witch_reflex_dash_never_lands_in_a_second_circle` (P2-2 repro).
- `test_witch_reflex_dash_needs_every_circle_clear_not_just_a_better_worst` (P2-2 with north blocked by a plate, so the inset ranking cannot mask it).
- `test_dash_prefers_a_landing_range_inside_the_inset` (P2-3 with a full-inset escape).
- `test_reflex_dash_keeps_its_overshoot_inside_the_inset_when_it_can` (a Numbskull dodge turns from south to south-west while a circle is drawn).
- `test_witch_reflex_searches_every_heading_before_walking` (P2-4 repro).

Mutation checks (each reverted after its run; `tests/test_fury_lightning.py` and `tests/test_alecto.py`):

| Mutation | Tests that fail |
| --- | --- |
| Source cone and wind-up check only for alternatives again | the P2-1 test |
| No new zone rule off | none (the all-circles check still holds) |
| Circle check on late circles only | none (the no-new-zone rule still holds) |
| Both P2-2 layers off | the plate-blocked P2-2 test |
| Overshoot ranking off | the boundary test, the full-inset test and the Numbskull test |
| Reflex deferral off | the Numbskull test |
| Three headings only | the P2-2 repro and the P2-4 repro |

### Replay (`tests/offline_lightning_replay.py`, baseline `git show 7a3a54c:agent/policy/heuristic.py`)

| Fury | Matched hits | Projected out at the hit, old / new | Inside to outside in the window, old / new | Outward steps, old / new |
| --- | --- | --- | --- | --- |
| Megaera | 23 | 0 / 22 | 0 / 22 | 33 / 104 |
| Alecto | 56 (2 unmatched) | 4 / 53 | 3 / 46 | 128 / 328 |
| Tisiphone | 13 | 2 / 12 | 0 / 13 | 10 / 57 |

- Changed decisions: 622 of 9,605 (Megaera 134, Alecto 424, Tisiphone 64). The fights without lightning (Megaera fights 0 and 1, Tisiphone fight 0) differ in 0. 26 changes have no gated row in the previous 0.75 s (Alecto 21, Megaera 3, Tisiphone 2).
- Against the lead's fc52acb rerun (Alecto projected out 53, Megaera inside-to-outside 22) these are unchanged.
- `tests/offline_tisiphone_replay.py` against `main`'s heuristic: all 7 "differ" lines are 0.

### Commands

- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q -p no:cacheprovider tests`: 1402 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check main...HEAD`: clean.

### Open issues

- Codex's exact P2-3 repro (hero at the drawn circle's centre, withheld circle 451 south) still overshoots into the withheld circle, for the reason above. Only a measured overshoot rate or a smaller vertical overshoot would change the trade.
- P2-1's repro now walks and is struck by the lightning: no dash clears both the lane and the circle. The reflex walking south along the lane, towards the Witch, is the pre-existing behaviour noted in round 2.
- The no-new-zone rule applies only to reflex dashes while circles are drawn. The main evasion's `escape_dash` still ranks by worst clearance. With the new ordering, a heading that clears every zone always wins there, but when none does it can still prefer one that enters a second circle while improving the worst clearance.

### Lead fix after round 3 (Claude, lead)

- 52be011: a wind-up reflex dash that lands in a drawn circle gives way (`deferred` unless `landing_key` clears every drawn zone and keeps the landing range in the inset; Antigravity P2 on 5d4ab22); test `test_windup_reflex_dash_gives_way_when_it_lands_in_the_circle`.
- Reviews: Grok approved 5d4ab22, Antigravity approved 52be011 (0 decision differences from 5d4ab22 across session 071). Main after merge: 1,508 passed / 10 skipped / 1 xfailed.
- Accepted limit: with the hero at the centre of the only drawn circle, a vertical dash may overshoot into a circle hidden by the 150-unit camera lag margin (Codex P2-3 exact repro); visible information cannot tell north from south there.
