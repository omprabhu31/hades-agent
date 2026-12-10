# 089: A rejected pickup ring point must not walk into a mapped pit
Status: OPEN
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
