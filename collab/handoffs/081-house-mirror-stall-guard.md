# 081: Observation stalls in House and Mirror macros (079 follow-up)
Status: DONE (merged; Antigravity and Grok APPROVE at 7a8dc6a). P3 open: the runner's own Esc tap for a used rack or Mirror (scripts/run_agent.py) relies on the loop-top freshness check. Needs live confirmation.
Owner: Claude subagent (Codex out of usage until 20:24 GMT)

## Goal
House and Mirror macros pause and resume on an observation stall, as the room macros do since 079. A freeze must not mark a House step (gift, rack, other House route steps) or a Mirror step done or failed for the visit, and it must not send a tap into a frozen game.

## Context
- 079 (merged 3d87618): `Macro` takes `pause.check_observations`; `obs()`, `_snapshot()`, `interact`, `close_screen`, `click_ui` and `wake_hud` check it before acting. Read `collab/handoffs/079-observation-stalls-in-macro-walks.md` (Report and status line) and 075.
- Reviewers found (079 P3): `agent/macro/house.py` `_wait` (about lines 77-96) and `agent/macro/mirror.py` `_wait_for` (about lines 66-77) poll `bridge.policy_obs()` directly; `macro.c.tap("gift")` and the direct Esc taps (house.py about 169 and 199, mirror.py about 109) skip the guard. A freeze after the gift tap can sit until the 25 s gift timeout, return "unconfirmed", and `house_route.rack_done` / `gift_done` latch the step as done for the visit.

## Scope
- May edit: `agent/macro/house.py`, `agent/macro/mirror.py`, `agent/macro/house_route.py` (only if a latch needs it), `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/macro/driver.py` (handoff 082 is changing it), `scripts/run_agent.py`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Tests (fail before, pass after): a stall during a House `_wait` after the gift tap pauses (the guard raises `ObservationStalled`) and the gift step is not latched; a stall during Mirror `_wait_for` raises; the gift and Esc taps check the guard first. Normal House and Mirror flows (existing tests) still pass.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean. Worktrees lack `runtime/geometry/B_*.json` (about 24 fewer tests than the main checkout).
- Commit on branch `fix/081-house-mirror-stalls` only. Do not push.

## Report

### Changes
- `agent/macro/house.py` and `agent/macro/mirror.py`: new `_guard(macro)` calls the Macro's `_guard_observations` (handoff 079) when the macro has one, so a frozen stream raises the runner's `ObservationStalled`. `_safety(macro)` now returns a check that runs the controller's `ensure_safe` (STOP and mouse override, as before) and then `_guard`. Every House `_wait` and Mirror `_wait_for` call already passed `safe=_safety(macro)`, so all polling waits (prompt, talk, gift settle, rack menu, rack close, Mirror open, purchase, close) now pause on a stall instead of timing out. The direct taps check the guard first: the Gift tap, the rack's Cancel tap in `_close_rack` and the Mirror's Cancel tap in `_close_mirror`. All other inputs already went through guarded Macro methods (`walk_to`, `interact`, `click_ui`).
- `agent/macro/house_route.py`: unchanged. The runner's loop body catches `InputOverride` (`scripts/run_agent.py`, the outer `except InputOverride` that calls `pause_for_override`), so when a House macro raises, `visits.record` is never reached: the step is neither done nor counted as an attempt, and it is retried after the pause.
- `tests/test_house_mirror_stalls.py` (new, 6 tests, real `Macro` with a guard the test can freeze).

### Retry after a stall (inference from the game scripts, not tested live)
- Gift: if the Gift press landed before the freeze, the retry cannot spend Nectar twice. `CanReceiveGift` refuses a second gift to the same NPC in a run (`not CurrentRun.GiftRecord[name]`, GiftScripts.lua:153-164), so the prompt is absent and the retry returns `nectar_prompt_unavailable` (retryable, capped by `MAX_ATTEMPTS`). The House log then has no "gifted" entry for that gift.
- Mirror: a rank bought during the freeze is not in that call's `purchases` list (so not in the House log), but the retry reads the refreshed menu and buys only what the plan and Darkness allow.
- Rack: an open AwardMenu after the pause is resumed by the runner's open-menu branch.

### Verification
- Before the fix (new tests on 560b6c3's macros): `pytest -q tests/test_house_mirror_stalls.py` 6 failed, all "DID NOT RAISE ObservationStalled": `test_stall_after_gift_tap_pauses_and_does_not_latch_the_gift`, `test_gift_tap_checks_the_stream_first`, `test_rack_cancel_tap_checks_the_stream_first`, `test_house_wait_raises_on_a_stall`, `test_mirror_wait_raises_on_a_stall`, `test_stall_after_mirror_purchase_click_sends_no_cancel`. After: 6 passed.
- Mutation: with only the three tap guards removed, `test_gift_tap_checks_the_stream_first`, `test_rack_cancel_tap_checks_the_stream_first` and `test_stall_after_mirror_purchase_click_sends_no_cancel` fail (3 failed, 3 passed).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`: 1311 passed, 16 skipped. `pyflakes scripts agent` clean. `git diff --check` clean. Existing `tests/test_house.py`, `tests/test_mirror.py` and `tests/test_house_route.py` pass unchanged (their `Mock` macros make the guard a no-op).

### Open
- The initial `bridge.policy_obs()` reads at the top of `gift_nectar`, `equip_keepsake`, `spend_darkness`, `_close_rack` and `_close_mirror` are not guarded themselves; each is followed by a guarded walk, wait or tap before any input, so a stale first frame cannot send input, only choose a branch.
- The runner's own House Esc tap (`c.tap("escape")` for an already-used rack or Mirror, in `scripts/run_agent.py`) is outside this scope and unguarded.
- No live check yet: a freeze during a House gift or Mirror purchase should log `interrupted` and the step should run again after the pause.
