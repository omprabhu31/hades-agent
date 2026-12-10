# 089: A rejected pickup ring point must not walk into a mapped pit
Status: DONE (merged bb24b9d, 2026-12-10; needs a live check)
Owner: Codex

## Goal
When the room geometry rejects a blocking-pickup ring point (pit, wall, off the walkable floor), the hero does not walk there by any fallback, and the retry moves on to the next ring point. Also, a failed pickup scan in the mod is never read as "the pickup disappeared".

## Context
- Source: a late Codex review of 070's first draft (1567bb8), received 2026-12-10. Its two P2s were fixed in later 070 rounds (2.6 game-second confirmation, runner continues on any screen; press only when the pickup is nearer than every door). The P1 and P3 below were never addressed and still apply to main (ed902a4).
- P1: `Macro._walk_to_blocking_pickup` (agent/macro/driver.py, around line 1418) walks to ring points with `walk_with_detours`. `_walk_with_detours` (around line 2124) tries `_walk_geometry` first; when that returns False (the planner rejected the goal), it falls through to a direct `walk_to`, then `walk_planned` and `detour_points`. Outside Asphodel these have no mapped pit or wall check. Codex's offline probe: the planner rejected a ring point at x = -100 inside a pit starting at x = -75; the fallback walked to x = -106.7 and pressed interact.
- P3: confirmation could pass with both frame ids missing (check whether 070's later rounds already fixed this; say so with evidence if they did). And `mod/AgentBridge.lua` (around line 529) can emit an empty pickup array when `GetIds` fails, which the driver treats as a confirmed disappearance.
- Read `collab/handoffs/070-*.md` (rounds and what was fixed) and the tests in `tests/test_blocking_pickups.py`.

## Scope
- May edit: `agent/macro/driver.py`, `mod/AgentBridge.lua` (read-only state only; any new global goes in SaveIgnores), new or existing tests under `tests/`, and this handoff's Report section.
- Do not touch: `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.
- Keep the change narrow: the geometry rejection is authoritative only where the geometry is known (a mapped room). Unmapped rooms keep today's fallback. Other callers of `walk_with_detours` (doors, shop, boats) must not change behaviour unless you show they share the bug, and then say so in the report rather than widening the fix silently.

## Hard rules
- Policy and macro input are visible information only (positions, drawn telegraphs, HUD); hidden values only for reward and logging.
- Do not launch the game, touch saves or install the mod.
- The repo is public: no absolute home paths, secrets or personal details in committed files. British English, no em-dashes in docs and comments.
- Commit on branch `fix/089-pickup-ring-pit` only. Stage specific paths.

## Acceptance criteria
- A test reproduces the P1 on main (ring point rejected by the planner inside a mapped pit, hero walks there) and passes after the fix: the hero stays outside the pit and the next ring point is tried.
- A test for an unmapped room shows the fallback still walks.
- A test or evidence for each P3 part (frame ordering; failed scan vs empty scan).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`, `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` all clean.

## Report

Branch `fix/089-pickup-ring-pit` starts at handoff commit `c717472f9a61e6be10738be26af79c76e2f23877`. Implementation commit `6ff438f5e25b09e9750535bb9a4c8ea7fd79d5ad`.

- `agent/macro/driver.py` makes a geometry rejection end the current ring walk. The next pickup pass advances to the next ring point. When the planner has no usable geometry, the ring walk retains the existing fallback. The first close approach and the other callers retain their existing fallback rules.
- Pickup confirmation requires two frame IDs in strictly increasing order within the same visit. The base driver confirmed disappearance with both IDs missing or with the press frame ID missing. The same freshness check also applies to a boon menu or dialogue.
- `mod/AgentBridge.lua` omits the pickup list if `GetIds` raises or returns a non-table. A successful empty scan emits `[]`. The bridge introduces no saved state or gameplay changes.
- `tests/test_blocking_pickups.py` covers the mapped and unmapped walks and partial, stale and older frame evidence. `tests/test_bridge_mod.py` checks the emitted observation for empty and failed scans. `tests/test_preboss_shop.py` supplies frame IDs from its simulated observations.

On main `ed902a47440300af326da05903810594ccebc846`, the focused selection produced 5 failures and 9 passes. The aligned planner rejected the point at approximately (-100, 0), then the fallback moved the simulated hero to (-105.72, 2.72) inside the pit. Two tests confirmed disappearance with missing frame IDs and two Lua tests saw an empty array after a failed scan. On the fix all 14 focused cases passed. The mapped trajectory stayed outside the pit and reached the next ring point within 20 units. The unmapped walk still reached its first ring point within 20 units.

| Check | Result |
| --- | --- |
| Runtime-backed `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime directory | 1,378 passed, 16 skipped |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check` | Exit 0 |

Initial in-progress runs were stopped after the pit fixture was found to need a visible alignment anchor and the shop fixture was found to need frame IDs. The final run includes both fixture fixes. The game, saves and installed mod were untouched. Live verification and independent review remain open.

### Round 2

Implemented in `94490c91e4023e2f0e60cd1b67492e8bbc7a3384` on `fix/089-pickup-ring-pit`, starting from `404ff6e`.

- P2. The ring walk asks the planner to distinguish a missing start entry from a rejected goal or route. It allows the existing walking fallbacks when the first planning pass cannot snap the hero out of the clearance band and the planner still finds a candidate goal. A mapped pit with no candidate goal skips the side even from a wedged start. A mid-route stall ends the current side without a direct fallback.
- P3. A failed consumable scan still exports the visible rows gathered from `LootObjects`, including shop wares, with `pickupsComplete = false`. A fresh incomplete list cannot confirm disappearance. The field is optional for compatibility with older complete observations. The mod change adds no global or gameplay state.
- Optional P3 remains open. A ring side skipped while a live hazard covers it is consumed by the existing retry sequence. Revisiting that side would need a separate retry change.

With the Round 2 tests against `404ff6e`, the focused selection returned 4 failures and 12 passes. The wedged hero could not begin the walk, the Python confirmation accepted an incomplete list, and the Lua error and non-table cases both dropped the visible loot row. The same selection on the fix returned 16 passes. The synthetic nook cases verify that the hero reaches the safe side within 20 units and stays still when that same goal is in a mapped pit.

| Mutation | Focused result |
| --- | --- |
| Treat an unsnappable start as a geometry refusal | 1 failed, 1 passed |
| Allow fallback from an unsnappable start even with no candidate goal | 1 failed, 1 passed |
| Accept disappearance from an incomplete list | 1 failed, 11 passed |
| Drop the loot rows on a failed scan | 2 failed |
| Omit the incomplete-scan flag | 2 failed |

| Check | Result |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime directory | 1,382 passed, 16 skipped |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check main...HEAD` | Exit 0 |

The game, saves and installed mod were untouched. Live verification and independent review remain open.

### Round 3

Implemented in `a07538b05846817c946b0aa929a756465edecff6` on `fix/089-pickup-ring-pit`, starting at `b0d3e26`.

- P1. An unsnapped pickup ring approach searches nearby free cells for a clear escape line. Each confirmed pulse checks the actual controller heading and full estimated reach against mapped polygons and current hazards. Once the observed hero reaches a free cell, the macro checks arrival and replans if needed. A blocked escape or failed correction ends the side.
- P3. A variant with no candidate goal leaves other variants eligible for recovery. A variant with a start entry and candidate goal whose route search fails still prevents recovery. The tests also cover a failed second plan after the hero has already moved.
- Optional shop P3. A missing ware in an incomplete scan leaves the approach active and arrival polling bounded by the existing limit. If the ware is still missing when the check ends, the retry counter is preserved. Complete scans continue to settle absence.

On `b0d3e26` the Round 3 selection had 7 failures and 5 passes. The corridor-mouth regression recorded 55 samples inside the mapped pit. The same 12 cases passed on the fix. The safe corridor fixture also verified that the second plan starts in a free cell.

| Mutation | Focused result |
| --- | --- |
| Restore the legacy fallbacks from an unsnapped start | 2 failed, 1 passed |
| Bypass the actual controller pulse check | 1 failed |
| Skip the second plan after escaping the clearance band | 1 failed, 1 passed |
| Report an unsnapped start whenever any variant is unsnapped and no route is returned | 1 failed |
| Let a variant without a goal veto recovery | 1 failed |
| Return `None` for an unsnapped second plan | 1 failed, 1 passed |
| Return `None` for a rejected second plan | 1 failed, 1 passed |
| End the ware approach on any missing row | 1 failed |
| End arrival polling on any missing row | 1 failed, 1 passed |
| Spend a try when the ware is missing from an incomplete scan | 1 failed |

| Check | Result |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime directory | 1,392 passed, 16 skipped |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check main...HEAD` | Exit 0 |

Validation was offline. Independent review and live validation remain open.

### Round 4

Implemented in `f796d2fc105e766ad17e629acdb05e5938c7e4cb` on `fix/089-pickup-ring-pit`, based on `336952e`.

- P1. The guarded walk projects the actual 2:1 controller diagonal after movement steering. The pickup fixture now uses that direction and samples held movement on 120 Hz game updates.
- P2. The guarded walk uses the capped key-down duration. The reach includes the update phase, the 5 ms release allowance, the fastest walking speed and a 10-unit margin. The sampled bound applies to confirmed pulses from rest. Walks with `step_ok=None` retain their existing timing.
- P2. Recovery tries clear centre lines to nearby free cells in distance order, then considers clearance-band cells as waypoints. It selects the next leg from the observed pose after a block or bend. Each executed pulse checks mapped polygons and current visible hazards. The search uses a fixed 9 by 9 cell window around the starting pose, up to 24 leg attempts and the existing ring-side deadline.
- P3. The plan after recovery gets its own corner correction. Tests cover the release between pulses, reach and overshoot, hazards during candidate selection and pulse execution, and settling after a previous walk with either an unknown or an unchanged heading.

The paired replays use the same geometry, sampled updates, movement rate and observation timing on both revisions. Positions are rounded to one decimal place. The single-wall case exercises recovery directly because normal planning can snap that start. The other cases exercise the specified ring goal. Each passing regression checks the swept segments between consecutive trajectory samples against both walls and gaps.

| Repro | 1x before | 1x after | 3x before | 3x after |
| --- | --- | --- | --- | --- |
| 2:1 diagonal across pit | Arrived with 17 pit samples | Arrived, 0 pit samples | Arrived with 8 pit samples | Arrived, 0 pit samples |
| Capped exit before gap at x=-74 | Stalled at (-136, 60) | Arrived at (-118, 60) | Stalled at (-136, 60) | Arrived at (-111.9, 47.9) |
| Tiny pit across due-east pulse (40-unit corridor) | Stalled at start | Arrived via alternate exit | Stalled at start | Arrived via alternate exit |
| Single wall and pit at x=-70 | Recovery stalled at (-127.5, 60) | Escaped at (-118.5, 60) | Recovery stalled at start | Escaped at (-112.4, 47.9) |
| Corner clip and pit beginning at y=61 | Stalled at start | Arrived via alternate exit | Stalled at start | Arrived via alternate exit |
| Bend around gap at x=-100..-80 | Stalled at start | Arrived via bend | Stalled at start | Arrived via bend |
| Bend around gap at x=-150..-110, y=66..120 | Stalled at start | Arrived via bend | Stalled at start | Arrived via bend |

The tiny-pit fixture used the 40-unit corridor formed by `_NORTH_WALL` and `_SOUTH_WALL`. Claude reran the 20-unit nook and observed safe stalls in the reported case and zero gap entries across 16 configurations.

The 14 paired regression cases failed on `336952e` and passed on Round 4. This fixture reproduced the diagonal entry with 17 samples at 1x, compared with the reviewer's 19. The capped exit stalled at a different position in this fixture. With the pickup at (0, 60) and natural ring ordering, the baseline reached side 4 at 1x and side 3 at 3x, compared with the reviewer's eight failures. Round 4 reached side 1 at both speeds.

| Isolated mutation | Focused result |
| --- | --- |
| Omit confirmed pulses from guarded walk | 1 failed |
| Halve guarded reach | 1 failed |
| Remove visible hazard check from pulse guard | 1 failed |
| Remove hazard check from candidate lines | 1 failed |
| Skip settling when prior heading is unknown | 1 failed, 1 passed |
| Skip settling when prior heading matches | 1 failed, 1 passed |
| Restore 45-degree diagonal | 2 failed |
| Restore the uncapped reach | 1 failed |
| Remove candidate waypoints for bends | 4 failed |
| Spend the onward route's correction on escape | 1 failed |

| Check | Result |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime directory | 1,414 passed, 16 skipped |
| Same runtime and interpreter, `python -m pytest -q tests/test_blocking_pickups.py` | 55 passed |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check main...HEAD` | Exit 0 |

The game, saves and installed mod were untouched. Independent review and live validation remain open. The pre-existing 3x overshoot on ordinary routed legs is a separate issue.

### Round 5

Implemented in `81347f087e1f04dc3be368c861040a6b88b3c00a` on `fix/089-pickup-ring-pit`, starting from `f930fde`.

- The planner runs a breadth-first search from the observed pose to free floor through centres in the original 9 by 9 window. A visited set prevents cycles in each search. Edges check both the centre line and the projected first controller pulse. The driver follows the path and replans from the observed pose after a failed leg or changed hazards, excluding failed directed legs. The 24-attempt limit and the 3 s recovery budget still apply.
- At a bend the hero walks within 9 units of the centre and checks that the next leg can start from the observed pose. The centre of the current cell is eligible when the hero starts off-centre. At speeds above 1x, a blocked normal pulse towards a nearby bend can use a shorter cardinal tap, checked with the same update, release and distance margins. Retries after a missed tap shift the timing by half an update. A fresh settled frame is required between pulses.
- Both review repros use sampled 120 Hz movement and the game's 2:1 diagonals. The four new cases failed on `f930fde` and passed on Round 5. The near-waypoint hold test now places the pit boundary at x=-85.

Positions are the last sampled pose in the full replay, rounded to one decimal place. The single-wall row ends at recovery. All 24 paired trajectories per revision had zero swept intersections with a mapped wall or gap.

| Repro | 1x f930fde | 1x Round 5 | 3x f930fde | 3x Round 5 |
| --- | --- | --- | --- | --- |
| 2:1 diagonal across pit | Arrived at (-67.7, -9.6) | Arrived at (-55.6, -2.2) | Arrived at (-67.7, 17.4) | Arrived at (-54.2, -9.6) |
| Capped exit before gap at x=-74 | Arrived at (-118, 60) | Arrived at (-118, 60) | Arrived at (-111.9, 47.9) | Arrived at (-111.9, 47.9) |
| Tiny pit, 40-unit corridor | Arrived at (116.9, 60) | Arrived at (116.9, 60) | Arrived at (116.9, 60) | Arrived at (116.9, 60) |
| Single wall and pit at x=-70 | Escaped at (-118.5, 60) | Escaped at (-118.5, 60) | Escaped at (-112.4, 47.9) | Escaped at (-112.4, 47.9) |
| Corner clip, pit beginning at y=61 | Arrived at (93.9, 62) | Arrived at (93.9, 62) | Arrived at (114, 61.4) | Arrived at (114, 61.4) |
| Bend around gap at x=-100..-80 | Arrived at (101.7, 73.8) | Arrived at (97.4, 63.6) | Arrived at (102.6, 47.9) | Arrived at (102.6, 47.9) |
| Bend around gap at x=-150..-110, y=66..120 | Arrived at (99.8, 55) | Arrived at (95.6, 69) | Arrived at (92.7, 72.1) | Arrived at (92.7, 58.6) |
| P2-a, two bends | Stalled at (-221.5, 60) | Arrived at (92.2, 62.8) | Stalled at (-230.5, 60) | Arrived at (99.1, 60.3) |
| P2-b, centre past wall corner | Stalled at (-217.5, 60) | Arrived at (90.6, 62.2) | Stalled at (-222, 60) | Arrived at (122.5, 55.7) |
| Tiny pit, 20-unit nook | Stalled safely | Stalled safely | Stalled safely | Stalled safely |
| Pit across corridor mouth | Stalled safely | Stalled safely | Stalled safely | Stalled safely |
| Capped exit with natural ring ordering | Side 1 | Side 1 | Side 1 | Side 1 |

A separate sweep crossed 8/34 ms delivery, 0/5 ms release lag, 0/4 ms starting clock offset and 540/756 units per game second. Each row gives arrivals out of 16 configurations. The 96 configurations per revision produced zero swept wall or gap intersections.

| Repro | 1x f930fde | 1x Round 5 | 3x f930fde | 3x Round 5 |
| --- | ---: | ---: | ---: | ---: |
| P2-a, two bends | 11 | 16 | 1 | 8 |
| P2-b, centre past wall corner | 12 | 16 | 0 | 7 |
| Tiny pit, 20-unit nook | 5 | 0 | 0 | 0 |

| Isolated mutation | Focused result |
| --- | --- |
| Limit the search to two legs | 4 failed |
| Accept entry into a bend cell as arrival | 3 failed, 1 passed |
| Use the uncapped hold to check the pulse | 1 failed |
| Disable short taps | 2 failed, 2 passed |
| Remove the timing shift after a missed tap | 1 failed, 1 passed |

| Check | Result |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime | 1,418 passed, 16 skipped |
| Same runtime and interpreter, `python -m pytest -q tests/test_blocking_pickups.py` | 59 passed |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check main...HEAD` | Exit 0 |

Independent review and live validation are open. The wider sweep still has safe stalls at 3x and fewer 1x arrivals in the tiny-pit nook. The existing 3x overshoot on ordinary routed legs remains a separate issue. Validation was offline.

### Round 6

Implemented in `da8f56c199c7ac6355b93b8a54c4647eb52bec51` on `fix/089-pickup-ring-pit`, starting from `e5a4cc5`.

- Retried paths exclude previously attempted destinations for the rest of the ring side, including after a retreat to another cell. The search tries free cells first and prefers bends that shorten the distance to free floor.
- The bend tolerance allows half the maximum sampled travel of a minimum press, with the existing 9-unit lower bound. A landing must still allow a checked next leg or an alternate path with no more legs remaining.
- Short cardinal taps must make progress even at their maximum sampled travel. They are available at 1x for tight bends too. In one tiny-nook-20 replay a checked east tap moved the hero from (-190, 60) to (-183.7, 60), then the next plan cleared the pit with a checked 2:1 up-right pulse.
- Each pulse still checks mapped polygons and visible hazards from the observed pose. The 3 s and 24-attempt limits still apply.

Each entry counts arrivals out of 16 timings. The same fixture ran 320 trajectories per revision, with zero swept wall or gap intersections during recovery on all three revisions. Run the sweep with `PYTHONPATH=. python tests/test_pickup_clearance_sweep.py`. Point `PYTHONPATH` at a baseline checkout to run the same fixture there.

| Case | 1x f930fde | 1x e5a4cc5 | 1x Round 6 | 3x f930fde | 3x e5a4cc5 | 3x Round 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tiny-nook-20 | 5 | 0 | 8 | 0 | 0 | 0 |
| P2-a, two bends | 11 | 16 | 16 | 1 | 8 | 16 |
| P2-b, centre past wall corner | 12 | 16 | 16 | 0 | 7 | 16 |
| diagonal | 16 | 16 | 16 | 16 | 15 | 16 |
| capped | 16 | 16 | 16 | 14 | 14 | 14 |
| tiny-pit-40 | 16 | 16 | 16 | 16 | 16 | 16 |
| corner | 16 | 16 | 16 | 16 | 16 | 16 |
| bend-east | 16 | 16 | 16 | 16 | 15 | 16 |
| bend-south | 16 | 16 | 16 | 16 | 8 | 16 |
| dead-end-branch | 16 | 8 | 16 | 2 | 8 | 8 |

The separate Claude fuzz harness ran with seed 12 and 650 generated starts. Of 648 eligible starts, 597 escaped, with zero swept gap or wall intersections. Case 80 escaped.

| Isolated mutation | Focused result without runtime fixtures |
| --- | --- |
| Key failed legs by the start cell again | 1 failed, 81 passed, 1 skipped |
| Restore the fixed bend radius | 2 failed, 80 passed, 1 skipped |
| Accept a short tap with no progress | 1 failed, 81 passed, 1 skipped |
| Disable short taps at 1x | 1 failed, 81 passed, 1 skipped |
| Rank all bends by proximity alone | 1 failed, 81 passed, 1 skipped |
| Disable replanning from a nearby landing | 1 failed, 81 passed, 1 skipped |
| Omit the empty-window check | 1 failed, 81 passed, 1 skipped |

| Check | Result |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` with `HADES_TEST_RUNTIME` set to the main checkout's runtime | 1,442 passed, 16 skipped |
| Same runtime and interpreter, `python -m pytest -q tests/test_pickup_clearance_sweep.py tests/test_blocking_pickups.py` | 83 passed |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0 |
| `git diff --check main...HEAD` | Exit 0 |

The tiny-nook-20, capped and dead-end-branch cases still have some safe stalls or failed arrivals. The pre-existing 3x overshoot on ordinary routed legs and live validation remain open. Independent review is pending.

### Lead fixes after round 6 (Claude, lead)

- cd5e842: a failed free-floor exit is excluded only from the cell its leg started in, so a route through a bend can still reach it (Antigravity round 6 P2; test `test_failed_exit_stays_reachable_through_a_bend`).
- f1cc06f: plan first without failed exits; retry a failed exit from a new cell only when no route to an untried exit remains (Codex P2 on cd5e842, 6/16 to 16/16 at 3x; test `test_untried_exit_comes_before_retrying_a_failed_one`).
- Reviews: Claude approved 638c8bc; Codex and Antigravity approved f1cc06f. Suite 1,445 passed / 16 skipped; sweep identical to round 6; 0 gap or wall crossings in every reviewer fuzz.
- Open P3s (follow-up ticket): early give-up after a failed exit when only a retry would succeed (Antigravity seed777 #166 at 3x); `reached()` replans with retry allowed; 3x bend ping-pong resets `stall_t`; pre-existing wall-corner contact at 3x (Codex layout 122); the 3x overshoot on ordinary routed legs.
