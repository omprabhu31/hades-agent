# 086: Tisiphone lunge side beams (084 proposal 4)
Status: OPEN
Owner: Claude subagent

## Goal
The hero stops being hit by the two perpendicular `HarpyBeamTisiphone` side beams that Tisiphone fires with her lunge (`HarpyLungeSurgeBeam`): 7 hits and 28 raw in live070b, including the hit that spent the Death Defiance, and 1 in live070d. They hit even when the agent dashed, and even beyond 900 units.

## Context
- Read the 084 Report (`collab/handoffs/084-tisiphone-deaths.md`, "Side beams" and proposal 4) and the 085 Report and code. 085 added `_tisiphone_threats` in `agent/policy/heuristic.py`. The side beams have no pose of their own. `Fury3LungeCharge` is exported in `obs` and is already a generic dodge out to 1200, but that dodge does not account for the beams fired perpendicular to the lunge line.
- Game data (read only, Steam install): `WeaponData.lua` and `EnemyWeapons.sjson` for `HarpyLungeSurgeBeam`, and `EnemyProjectiles.sjson` for `HarpyBeamTisiphone`. Find the beam angles relative to the lunge, the speed, the range, the width and the timing.
- The hit and shot ledgers in `info` (logging only) and `inputs.jsonl` in the run dirs give the recorded timings: `runs/20261206T140111Z-heuristic-live070b`, `runtime/logs/live070b.jsonl`.

## Scope
- May edit: `agent/policy/heuristic.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/env/`, `agent/macro/`, `scripts/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input. The beams can be rebuilt from Tisiphone's visible position, facing and lunge pose, plus game data. Never use `info.shots`.
- Public repo: no absolute home paths, secrets or personal details in committed files; quote game scripts only as short cited excerpts.
- British English, no em-dashes.

## Acceptance criteria
- Explain the side-beam geometry and timing from the game data, checked against the 8 recorded hits.
- Tests that fail before and pass after: during and for the beam window after `Fury3LungeCharge`, the hero's chosen move or dash does not end on a rebuilt side-beam lane. Each new rule must be load-bearing: mutate it and a test fails.
- Rerun `tests/offline_tisiphone_replay.py`. Side-beam pre-hit windows should now change (0 of 70 and 0 of 10 changed after 085), and Megaera and Alecto decisions must be unchanged.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/086-tisiphone-side-beams` only. Do not push.

## Report
Claude subagent (Opus 5.5), 2026-12-06. Branch `fix/086-tisiphone-side-beams` from main at 9fa37f1. No game launch, no input sent, no `info` field read by the policy. The shot and hit ledgers were used only offline, to fit and check the geometry.

### Geometry and timing (game data, checked against the 8 hits)
- `HarpyLassoLunge` (`Scripts/WeaponData.lua:4884`): drawn `Fury3LungeCharge` for 0.7 s, facing fixed for the charge (`AITrackTargetDuringCharge = false`), then she lunges along that facing (`SelfVelocity` 4000). `DumbFireWeapons = { "HarpyLungeSurgeBeam" }` starts in its own thread at the release (`DumbFireAttack`, `Scripts/EnemyAI.lua`).
- `HarpyLungeSurgeBeam`: `FireTicks = 8`, `FireCooldown = 0.02`, one pass. Each tick fires two `HarpyBeamTisiphone` beams, `ProjectileAngleStartOffset = 90`, `ProjectileAngleOffset = 180` (`Game/Weapons/EnemyWeapons.sjson:3483`): at right angles to her facing, one each side. Speed 800, range 2000, 4 damage, collision points about 28 units across (`HarpyBeam`, `EnemyProjectiles.sjson:6913`).
- Each tick fires from where she is on the lunge. Shot origins in the ledger: 97 to 105 units apart along her facing (one tick each 0.025 s at her lunge speed), the first at her charge position, the eighth about 707 units ahead. So the beams are two walls, between her start and 707 units along her line, moving outwards at 800. A wall outruns a walk (540 a second) or a sideways dash; the ways out are behind her start or past 707 units along, off the lunge line. The 084 sidestep across her line put the hero in a wall every time.
- The 8 hits (7 in live070b, two of them in one frame at 40392, and 1 in live070d): 27 to 382 units along her line, 168 to 410 to the side, 0.22 to 0.50 s after the release. Each is within 40 units of the rebuilt beam front (6 to 38 at the hit frame or the frame before; the ledger lags a frame). The "distance 913 / 1050 / 1131" in the 084 table is to where she ended the lunge, not to the beams.
- Not seen in session 070: when enraged, `HarpySlowBeam360` also fires `HarpyLungeSurgeBeam` (`RageDumbFireWeapons`, `WeaponData.lua:5756`) with her rooted, so all 8 ticks leave one point. Not handled.

### Changes
- `agent/policy/heuristic.py`
  - New `_tisiphone_lunge_threats`, called from `_tisiphone_threats`. Inputs: her visible position, facing and `Fury3LungeCharge` age, and game time from bridge frames. Release time = time of the latest pose sample + (0.7 - its age).
    - Lunge box: `_meg_lunge_zone` (HarpyLunge geometry, as Alecto's) with the front at 1550 (her lunge carried her up to 1381 in session 070), until 0.35 s after the release. `_meg_lunge_zone` gained an optional `along` argument; Meg and Alecto use the default.
    - Wall strip: a lane along her facing from her start to 707 units, padded by 55 (beam half-width 14, hero 20, plus margin; over half the 101 spacing, so no gap to stand in), unbounded to the sides. It stays until the slower wall (last tick, 800 a second, minus one frame of clock) has passed the hero's distance from her line. After that no walk meets a beam, and a dash out through one is inside the dash's 0.24 s of invulnerability (`docs/knowledge/weapons_combat.md`).
    - Both zones are urgent from the first sample, so an escape dash is allowed at once: her facing does not change in the charge, so an early dash is not re-aimed.
    - The state clears once the slower wall is past 2000 units (about 2.7 s after the release), on a new room or a new Tisiphone.
  - `_windup_reflex_rows` skips the generic 1200-reach sidestep for Tisiphone's `Fury3LungeCharge` when her facing is visible, as it already does for Meg's and Alecto's lunges.
  - Per-beam lanes were tried first and dropped: with the strip they changed no test outcome when mutated, for the reason above.
- `tests/test_tisiphone_side_beams.py` (new, 8 tests, 14 cases). A closed-loop helper moves the hero by each chosen step (walk 54, dash 300 per 0.1 s decision) and checks contact with beams rebuilt independently from the numbers above (dash invulnerability ignored, so the check is stricter than the game).
- `tests/offline_tisiphone_replay.py`: a side-beam line. "Moves away from her" is the wrong measure here (the exit is often behind her), so for each side-beam window decision it compares how deep the old and new step ends lie in the strip rebuilt from her visible pose.
- `docs/knowledge/enemies_bosses.md`: side-beam geometry and what 086 does; the old `Fury3LungeCharge` bullet and the open-proposals sentence updated.

### Tests, fail before and mutations
Fail before: with main's `heuristic.py`, 12 of the 14 cases fail. The 7 `test_rebuilt_walls_cover_the_recorded_hits` cases check the beam-front fit (which passes on main) and then the policy's strip, which does not exist on main. `test_late_on_her_line_dashes_off_the_lunge` and `test_early_in_the_charge_dashes_off_her_line_at_once` pass on main (the generic sidestep also dashes there); they guard the urgency rules, see the mutations.
- `test_rebuilt_walls_cover_the_recorded_hits` (7 cases, all 8 hits): hit position within 40 units of the beam front and within the span; the policy's urgent strip holds the hero at the hit, from the pose alone.
- `test_lunge_on_her_line_leaves_the_walls_instead_of_crossing` (live070b 40029, hero 143 ahead on her line): no beam contact; no attack until 0.35 s after the release; behind her start at the release; 0.6 s after the release the decision equals a fresh policy's.
- `test_release_beside_her_line_dashes_out_of_the_wall` (live070b 40042, 62 along and 213 to the side, 0.01 s before release): first action is a dash; no contact. On main: hit.
- `test_walls_are_kept_after_the_release` (300 along, 600 to the side): no contact; out of the strip from 0.2 to 0.9 s after the release. On main: hit.
- `test_far_on_her_line_leaves_the_lunge_box_without_entering_the_walls` (1000 ahead on her line): no contact; at the release off the box and still past the walls.
- `test_late_on_her_line_dashes_off_the_lunge` (1000 ahead, age 0.62): a dash; a walk on that heading stays in the box, the dash leaves it and stays past the walls.
- `test_early_in_the_charge_dashes_off_her_line_at_once` (live070b 40374 geometry, 260 ahead, age 0.14): a dash that moves away from the box's middle and nearer a way out of the walls.
- `test_lunge_state_clears_once_the_walls_are_past_range`: state kept at 2 s, `None` at 3 s, decision then equals a fresh policy's.

Mutations, each applied alone to `heuristic.py`, then restored and `__pycache__` deleted; run on `tests/test_tisiphone_side_beams.py` and `tests/test_tisiphone.py` (25 cases, all pass unmutated):
- Generic sidestep not skipped: 2 fail (on-her-line, kept-after-release).
- No strip: 10 fail (8 hit cases are 7 of them, plus on-her-line, release-beside, kept-after-release).
- Strip only before the release: 10 fail (7 hit cases, on-her-line, release-beside, kept-after-release).
- Strip never dropped when the wall passes: 1 fails (on-her-line, the fresh-policy check).
- No lunge box: 2 fail (far-on-her-line, late-on-her-line).
- Strip never urgent: 9 fail (7 hit cases, release-beside, kept-after-release).
- Box never urgent: 1 fails (late-on-her-line).
- Box and strip urgent only within two decisions of the release (my first version): 1 fails (early-in-the-charge).
- State never expires: 1 fails (state-clears).

### Replay
`PYTHONPATH=.:tests conda run -n hades python tests/offline_tisiphone_replay.py <main heuristic.py> <main checkout>`, open loop on recorded obs:
- live070b A_Boss03: side-beam windows 70 decisions, 10 changed on the old "move away or hold fire" measure (0 after 085). On the strip measure (69 decisions with a pose to rebuild from): the new step ends shallower in the strip than the old in 52, deeper in 8, and outside it in 7 (old 2). Of the deeper and idle cases I traced, two were the hero walled in by mapped room geometry with no move that improves; two were the old policy dashing. Ring, combo1, combo2, combo3 and lunge-body windows unchanged (0). Lasso windows 4 of 70 changed: the 40921 lasso, 8 s after the last lunge, where the sidestep picks the mirror side because the two policies' movement history had diverged; the lunge state had expired. Whole fight: 124 decisions differ, attacks 32 to 31.
- live070d (in `live070c.jsonl`): side-beam window 10 decisions, 1 changed on the old measure (0 after 085); strip measure 7 shallower, 1 deeper of 8. Lightning and other windows unchanged. Whole fight: 11 differ, attacks 15 and 15.
- Megaera and Alecto: A_Boss01 live070b 556, live070c 237, 339, 711, A_Boss02 live070b 351, 0 differing decisions each.

### Verification
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1340 passed, 16 skipped (1326 on main + the 14 new cases; the skips are the same missing local data as 085).
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

### Open issues
- Open loop only shows the decisions change. The closed-loop tests use a simple movement model (no room walls, fixed strides). Whether the hero escapes in the game needs a live fight.
- Walled in, the hero cannot leave the strip and holds still. A dash timed to meet the wall would pass it inside the 0.24 s of invulnerability; not done, since the timing is tighter than the 0.1 s decision.
- The 101-unit spacing and 707-unit span are from unblocked lunges. A lunge stopped by a wall or the hero compresses the origins (live070b 40386: all 8 within 206 units), so the strip is then larger than the real walls: safe, but it can keep the hero off her longer.
- The box front (1550) and the inherited HarpyLunge width are estimates; one body hit in two fights.
- The enraged ring's side beams (all from one point) are not handled; session 070 never reached that stage.
