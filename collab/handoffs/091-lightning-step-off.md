# 091: Step off drawn Fury lightning (gated by what the clips show is drawn)
Status: OPEN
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
