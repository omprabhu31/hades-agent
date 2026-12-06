# 086: Tisiphone lunge side beams (084 proposal 4)
Status: DONE (merged bfe4186). Open P3s: 40052-40056 style holds remain where every heading within two sectors is map-blocked (40054, 40056); the fallback is Tisiphone-only (the same hold can occur with other ranged threats); the replay's count rule can undercount launches that never share a snapshot. Needs a live check.
Owner: Claude subagent (rounds 1-3, 82ed9ac/67db0b0/751d5cb) and the lead (rounds 4-8). Grok's competing 356d884 was not chosen. Signed off by Codex and Grok.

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

### Round 2
Claude subagent (Opus 5.5), 2026-12-06. Branch `fix/086-round2` from 82ed9ac. Fixes for the Codex review (Grok had approved). No game launch, no input sent; the policy still reads only her visible position, facing, `Fury3LungeCharge` age and bridge-frame game time.

Changes in `agent/policy/heuristic.py`: the single strip is replaced by `_SideBeamWalls`, the walls tick by tick.
- Tick i fires at release + 0.025 i from between `low[i]` and 101 i along her line. Its band (padded by 55) threatens a point only until its beams have passed that point's distance from her line (one frame of clock pad). Points outside every band still to pass score above 1, as before.
- `low` comes from sightings of her after the release: a sighting d along her line at time t puts ticks fired after t at d or beyond, and earlier ticks no nearer than d less what she could cover since (4444 a second, her lunge speed plus a tenth). Before she is seen, `low` is 0: every band reaches back to her start, as the old strip did. With the real sightings, the 40392 lunge (stopped short) gives ticks 5 to 7 at 220 along, matching the compressed origins in the ledger.
- Inside the walls, clearance ranks the escape by time to spare: for each way out (back past her start, on past the last band) the slack is the earliest, over the bands in the way, of the beams' first contact minus the time to walk out of that band at 540 a second; the better way wins. Deeper but safer can now beat shallower, so the far end wins late in the charge, when its beams fire up to 0.175 s later than those at her start.

P2, late escape into a beam (Codex case: she is at (0, 0) facing +X, hero at (350, 0), age 0.55). Reproduced on 82ed9ac in the test model: dash to (82, -134), walk west, contacts at 0.28 to 0.30 s after the release (0.43 s after the dash). Now: dash to (618, -134), walk east, no contact. Same for (350, 60) at age 0.6 (82ed9ac: contacts 0.19 to 0.20 s after the release, 0.29 s after the dash).

P2, idle hold after the nearby beams pass. Both reviewers were partly right. At 40962 on 82ed9ac the strip held the hero (91 along, 583 to the side, clearance 0.643) although only the last ticks, 600 to 700 along, were still to pass. The only shallower headings were 3, 4 and 5 (mapped walls, `terrain_step_clear` false) and 2 (in `_failed_moves`), so he idled. At 40948 to 40952 the threat was real (beam 0 still to reach him; hit at 40953) and every improving heading was walled. Now 40948 dashes (heading 6, gaining time to the side) and 40950 to 40962 all walk: no idle in 40944 to 40966. Side-beam windows, idle decisions (live070b, 58 decisions): main 1, 82ed9ac 9, round 2 4 (40042, 40202, 40652, 40654). Probed: in each, every heading that improves clearance is walled or a failed move, and the clear headings worsen it (the walled-in case from round 1). live070d (8 decisions): main 0, 82ed9ac 3, round 2 2.

P3, replay pairing. `tests/offline_tisiphone_replay.py` now pairs each side-beam hit (once per frame) with its own charge, the latest drawn before the hit, and counts only the window decisions from that charge's first sample. It also reports whether each step meets a beam rebuilt at its unblocked origin in the next 0.1 s (the test model: walk evenly, dash lands at once, invulnerability ignored).

New tests in `tests/test_tisiphone_side_beams.py` (6 cases, all fail on 82ed9ac):
- `test_late_escape_takes_the_way_out_it_reaches_before_the_beams` (2 cases, above): first action a dash towards the far end, no contact.
- `test_walls_no_longer_steer_once_the_near_beams_have_passed` (3 cases: (91, 583), (91, -583), (150, 600) at 1.0 s after the release, her lunge seen): decision equals that of a policy that saw the same frames without the pose. On 82ed9ac the strip changed it (heading 5 instead of 2 or 8).
- `test_a_lunge_stopped_short_keeps_the_late_beams_near_her_start`: seen stopped at 200, the hero 150 along and 250 to the side at 0.6 s is still exposed (the late ticks fired near 200); seen unblocked, he is not. The first half passes on 82ed9ac (its strip covers everything), the second fails.
- `test_walls_are_kept_after_the_release` changed: it asserted "out of the strip from 0.2 to 0.9 s"; the hero now dashes outwards first (gaining time) and is inside the strip at 0.19 to 0.29 s while the nearest beam is 800 units off. It now asserts out of the strip while the walls are within 55 of him (from the first tick's beam to the last's), plus no contact. Passes on 82ed9ac and round 2.
- `test_rebuilt_walls_cover_the_recorded_hits` unchanged; also checked in the replay with real sightings: all 7 hit frames (8 hits) are inside the round-2 walls (clearance 0.13 to 0.24).

Mutations (each alone, restored after; `tests/test_tisiphone_side_beams.py` and `tests/test_tisiphone.py`, 31 cases):
- Exit ranked by depth only, as 82ed9ac: 3 fail (both late-escape, kept-after-release).
- Only the back way out: 2 fail (both late-escape).
- No per-tick passing (every band until the last tick passes): 4 fail (3 near-beams-passed, stopped-short).
- Sightings ignored (`low` 0): 4 fail (same).
- Origins always unblocked (`low` ignored the other way): 2 fail (stopped-short, kept-after-release).
- Not load-bearing: the bound for ticks fired before a sighting (d less her reach since). Replacing it by d would be unsound for a lunge stopped short; no test separates them.

Replay (`tests/offline_tisiphone_replay.py` against main's `heuristic.py`), with the fixed pairing: round 2 against main, and 82ed9ac against main for comparison.
- live070b side-beam windows, 58 decisions (69 before the pairing fix): step ends shallower in the strip 35 (82ed9ac 45), deeper 14 (8), outside it 3 (4, main 0); steps meeting a rebuilt beam: main 4, 82ed9ac 3, round 2 3. Deeper is no longer worse: the strip depth ignores timing.
- live070b, old measure (move away or hold fire): side-beam windows 19 of 70 changed (82ed9ac 10), lunge body 2 of 10 (0), lasso 4 of 70 (4), ring and combos 0. Whole fight: 177 decisions differ (124), attacks 32 to 31.
- live070d: side-beam 8 decisions, shallower 6, deeper 2, no rebuilt-beam contact for any policy; old measure 2 of 10 changed (1); whole fight 22 differ (11), attacks 15 and 15.
- Megaera and Alecto: A_Boss01 live070b 556, live070c 237, 339, 711, A_Boss02 live070b 351: 0 differing decisions each.

Verification:
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1346 passed, 16 skipped (1340 + 6 new cases).
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

Open:
- Still open loop plus a simple closed-loop model without room walls. The walled-in holds remain (4 and 2 decisions above).
- The walls now persist (scored per point) until the slowest beam is out of range, so they also guard steps into bands still to pass when the hero is outside; that is part of why more whole-fight decisions differ.
- The escape slack assumes a straight walk along her line from the step's end; diagonal and dash exits are only compared through their end points.

### Round 3
Claude subagent (Opus 5.5), 2026-12-06. On `fix/086-round2`, on top of 67db0b0. Fixes for the second Codex review (Grok had approved 67db0b0). No game launch or input; policy input unchanged (visible position, facing, pose age, frame time).

P2, expired nearby beams still trigger a hold. Reproduced at live070b 40224: the walls zone was registered with infinite clearance at the hero and on all eight walks, the route's heading was in `_failed_moves`, and the ranged guard's preferred-action branch fell through to its hold.
- `_SideBeamWalls.reaches(position, reach)`: the walls join the ranged threats only while a band still to pass lies within reach of a candidate step (reach = max(dash 300 x 1.4, the walk guard for the decision's length), passing judged at the farthest distance from her line in reach, range at the nearest, overlap along her line).
- At 40224 that alone was not enough: the last ticks' beams are still within a dash outwards (front about 550 against the hero at 300 plus 420), so the zone is rightly scored for dashes. So, in `_evade_ranged`'s preferred-action branch, when the route's walk heading is a failed move (not a threat), the walls are among the threats and terrain is known, the nearest heading (plus or minus 1, then 2 sectors) that `walk_clear` verifies is taken instead of holding. Limited to the side-beam walls so that the other rooms are unchanged (applied generically it changed 3 to 10 decisions in each Megaera and Alecto fight).
- Codex's 26: in live070b, 36 decisions where 82ed9ac moved and 67db0b0 held; 26 of them had the walls registered with the hero outside every live band (40052-40056, 40222-40248, 40436-40438, 40676-40688, 40766-40770), which is Codex's count. The other 10 had no walls zone at all (state diverged). After the fix: 4 of the 36 remain holds (40052, 40054, 40056, 40652); of Codex's 26, 3 remain (40052-40056). There a band is within a dash of the hero, the route's heading (main walked 6) is not a failed move, and the guard rejects it on the mapped-terrain check at the 105-unit guard (headings 4 to 8 all fail it; 2 and 3 pass, but 3 is a failed move and 2 is not within two sectors of 6). 40652 is inside a live band (clearance 0.24), walled in. live070d: 3 such holds on 67db0b0 (15738-15742), 1 now (15738).
- 40948-40962 still walk (40948 dashes); 40222-40226 now walk heading 1 (towards her).

P3, replay contact proxy. `tests/offline_tisiphone_replay.py` now reports steps meeting a beam against the rebuilt unblocked origins (contact 34, as before) and against the recorded origins in the shot ledger (offline only: each `HarpyBeamTisiphone` row is one tick, origin and fire time from its first sighting), in the side-beam windows and over the whole fight. At contact 34 the recorded origins also miss main's 40390 step: the hero at the 40392 hit was 41 units along from the nearest recorded origin (the 40386 lunge compressed ticks 2 to 7 into about 100 units), and the ledger lags a frame. So the recorded measure uses the policy's margin, 55; then main's 40390 counts and no later version's does.

New tests in `tests/test_tisiphone_side_beams.py` (3 cases, all fail on 67db0b0):
- `test_a_failed_route_heading_takes_a_verified_one_outside_the_walls` (2 cases, the 40224 shape: 485 along, 300 either side, 0.9 s after the release, walls scored but the hero outside, the route's heading marked failed): the policy walks a different heading, clear of the walls and towards her. 67db0b0 holds.
- `test_walls_out_of_reach_are_not_scored` (1.5 s after the release, 300 along, 200 to the side, state still live): no walls zone in the ranged threats, and the decision equals that of a policy that never saw the pose.
- `lunge_then` gained a `prepare` hook to set state before the last decision.

Mutations (each alone, restored after; side-beam and Tisiphone tests, 34 cases): no reach gate, 1 fails (out-of-reach); no failed-heading fallback, 2 fail (both 40224 cases); reach gate judged at the hero's own distance from her line, 2 fail (both 40224 cases: the zone then drops out at 40224 and the shape is gone, so these tests also pin that a dash-reachable band keeps the walls). The round-2 rules are unchanged and their tests pass.

Replay against main (82ed9ac / 67db0b0 / round 3):
- live070b side-beam windows (58 decisions): steps meeting a beam at unblocked origins, main 4, then 3 / 3 / 3; at recorded origins (contact 55), main 9, then 5 / 4 / 4. Whole fight at recorded origins: main 18, then 13 / 11 / 11. Idle in the windows: main 1, then 9 / 4 / 4. Strip measure for round 3: shallower 36, deeper 14, outside 3. Whole-fight decisions differing from main: 124 / 177 / 119; attacks 32 to 31.
- live070d side-beam windows (8): unblocked 0 for all; recorded main 1, then 0 / 0 / 0; whole fight recorded main 3, then 2 / 2 / 2; idle main 0, then 3 / 2 / 2. Whole fight differing: 11 / 22 / 12.
- Megaera and Alecto (A_Boss01 556, 237, 339, 711; A_Boss02 351): 0 differing decisions each.

Verification:
- `HADES_TEST_RUNTIME=<main checkout>/runtime conda run -n hades python -m pytest -q tests`: 1349 passed, 16 skipped.
- `conda run -n hades python -m pyflakes scripts agent`: clean.
- `git diff --check`: clean.

Open:
- Codex reported 8 / 4 / 4 recorded-origin contacts for main / 82ed9ac / 67db0b0; mine in the windows are 9 / 5 / 4 at contact 55 (5 / 3 / 3 at 34). The probe definitions differ (contact distance, window); the ordering agrees.
- The failed-heading fallback applies only with the side-beam walls registered. The same hold can happen with other ranged threats; changing that is outside this task and would change the Megaera and Alecto decisions.
- The three remaining holds at 40052-40056 come from the guard's mapped-terrain check, not the walls.

## Round 4 (lead fixes after the Codex re-check of 751d5cb)

- P2: `_SideBeamWalls.reaches` probed the passing at `lateral + reach`, which could be past the 2,000 range, so `_bands` dropped every tick and a step reaching back inside the range lost a live beam (Codex: hero at (763, 1700) 2.25 s after the release, walk west, contact at 2.30-2.34 s). The probe is now clamped to the range plus the margin. Test: `test_reach_past_the_beam_range_keeps_a_live_beam` (fails on 751d5cb).
- P3: the replay's `recorded_ticks` merged ticks fired from the same rounded origin and facing, so a stopped lunge kept one of several launches. It now keeps each launch at least 0.0125 s apart and merges only repeat sightings. Test: `test_replay_keeps_each_launch_from_a_stopped_lunge` (fails on 751d5cb).
- Verification: 1,351 passed / 16 skipped; pyflakes and diff check clean. Replay against main: decisions unchanged from round 3 (live070b 119 differ, live070d 12; Megaera and Alecto 0). Recorded-origin contacts now count every launch: live070b windows main 16, round 4 6; whole fight 26 and 13; live070d windows 1 and 0, whole fight 3 and 2. Unblocked origins unchanged (4 and 3; 0 and 0).

## Round 5 (lead fix after the Codex re-check of 7f6ca5d)

- Codex approved the reach clamp. P3: the replay's `recorded_ticks` turned repeat sightings into phantom launches, because ages run on the game clock while frame times are estimated at 0.05 s, so one shot's inferred launch drifts (live070b: 2002.12 at frame 40043 to 2002.10 at 40053, five launches for one shot). Shots are now tracked across frames: a sighting continues the nearest recently seen track with the same origin and facing, judged against that track's latest estimate; sightings in one frame stay distinct launches. Test: `test_replay_counts_a_drifting_shot_once` (fails on 7f6ca5d); the stopped-lunge test still passes.
- Verification: 1,352 passed / 16 skipped; pyflakes and diff check clean. Replay decisions unchanged (live070b 119 differ, live070d 12; Megaera and Alecto 0). Recorded-origin contacts, main then new: live070b windows 9 and 4, whole fight 18 and 11; live070d windows 1 and 0, whole fight 3 and 2, matching Codex's single-count figures.

## Round 6 (lead fix after the Codex re-check of ac49211)

- P3 (two): the time-matching tracker still split a shot across missed frames (live070b beam at (6083.9, 4237.6) with frame 40066, or 40058-40059, omitted) and could swap overlapping same-origin launches, creating a phantom. The inferred launch wobbles by about 0.02 s, close to the 0.025 s tick spacing, so matching on time is fragile. `recorded_ticks` now counts instead: each run of sightings of one origin and facing (gaps up to `RECORDED_GAP` = 10 frames) holds as many launches as the most sightings in one of its frames, timed from the first such frame. One lunge's ticks from one origin all leave within 0.175 s and fly 2.5 s, so they are seen together.
- Tests: `test_replay_counts_a_shot_once_across_missed_frames` and `test_replay_does_not_swap_overlapping_launches` (both fail on ac49211); the drift and stopped-lunge tests still pass. On live070b the ledger now gives 56 ticks (7 volleys of 8), and Codex's beam counts once with 40066 or 40058-40059 omitted.
- Verification: 1,354 passed / 16 skipped; pyflakes and diff check clean. Replay unchanged from round 5: live070b recorded-origin contacts 9 -> 4 in the windows, 18 -> 11 over the fight, 119 decisions differ; live070d 1 -> 0, 3 -> 2, 12; Megaera and Alecto 0.

Codex re-check of 13661ae: APPROVE. Known limits of the count rule (P3, offline metric only): launches from one origin that never share a snapshot count once (the ledger keeps shots 2.0 s and caps at 32 entries), and two volleys reusing an origin within 10 frames would merge; in live070b the closest volleys were 3.99 s apart and all seven counted 8. Timing from the first peak frame can move a borderline contact at 55; in both recorded fights no label changed.

## Round 7 (lead fix after the Grok re-check of 751d5cb)

- Grok P2 (reach gate past 2,000 off her line): the same defect as the Codex P2 fixed in round 4; on the round-4 code `reaches((300, 1700), 420)` 1.8 s after the release is true at 1600, 1640 and 1700.
- Grok P2 (40052 holds with headings 4 and 5 clear): the fallback ran only when the route heading was in `_failed_moves`. It now also runs when the walls do not threaten the route heading's guarded walk step, so a heading refused by the map (or any other non-wall check) gives way to the nearest verified heading within two sectors. Still only with the side-beam walls scored. Test: `test_a_map_refused_route_heading_takes_a_verified_one` replays live070b on the room map up to 40052 (skips without the local logs; fails on 13661ae). 40054 and 40056 still hold: every heading within two sectors is map-blocked there, as Grok measured.
- Verification: 1,355 passed / 16 skipped; pyflakes and diff check clean. Against round 6, one decision changes in each Tisiphone fight (live070b 40052 walks heading 5). Replay against main unchanged in its totals: live070b 119 differ, recorded-origin contacts 9 -> 4 and 18 -> 11; live070d 12, 1 -> 0 and 3 -> 2; Megaera and Alecto 0.

## Round 8 (lead fix after the Codex re-check of 0c051d6)

- P2: `_SideBeamWalls.clearance` sampled five points along a step, so a long stride (a 1.0 s decision, or the 105-unit guard) could step over a band between samples. It now samples at most `_SIDE_BEAM_SAMPLE` = 10 units apart, well under a band's width (twice the 55 margin). Test: `test_a_long_step_cannot_cross_a_band_between_samples` (only the last tick's band still to pass; a 1,000-unit step across it; fails on 0c051d6).
- P2: the widened fallback ran without an aligned map (`terrain_unknown` covers only aligned maps), so a candidate could skip the terrain check. It now requires `aligned`. Test: `test_the_fallback_needs_an_aligned_map` (fails on 0c051d6). The round-3 test for the 40224 shape now runs on an aligned map with one distant wall, as the real room is mapped.
- P3: the recorded-fight test now asserts heading 5 with no button at 40052, not any heading.
- Verification: 1,357 passed / 16 skipped; pyflakes and diff check clean. No recorded decision changes against round 7 (live070b and live070d); totals against main unchanged (119 and 12 differ; recorded-origin contacts 9 -> 4, 18 -> 11, 1 -> 0, 3 -> 2; Megaera and Alecto 0).
