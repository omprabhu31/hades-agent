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
(owner fills in: gate measurements with frames, design, verification with commands and numbers, open issues)
