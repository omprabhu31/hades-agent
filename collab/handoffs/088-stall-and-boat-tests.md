# 088: Tests for the 079 stall guards and 082 boat refusals (tests only)
Status: DONE (merged; Grok and Claude APPROVE at e1d2ad8; no defects found). P3 open: tests/test_macro_stall_guards.py imports helpers from other test modules, which needs pytest's default import mode (move shared fakes to a helper module if that changes).
Owner: Codex

## Goal
Close the test gaps the reviewers left open in 079 and 082, without changing behaviour: every observation-stall guard added by 079 (and 081) has a dedicated test that a stall at that call site pauses and resumes without counting a failure, and the 082 boat choice has tests for a refused boat press and a stalled boat walk.

## Context
- Read `collab/handoffs/079-observation-stalls-in-macro-walks.md`, `collab/handoffs/081-house-mirror-stall-guard.md` and `collab/handoffs/082-boat-rotation-by-misses.md` (Status lines name the gaps: "11 guards have no dedicated stall-timing test"; "no boat-specific refusal or stall test").
- Code: `agent/macro/driver.py` (Macro, `pause.check_observations` guards on obs, `_snapshot`, interact, close_screen, click_ui, wake_hud), `agent/macro/house.py`, `agent/macro/mirror.py`, `scripts/run_agent.py` (`_boat_choice`, `_door_walk_failures`). Existing tests to follow: `tests/test_house_mirror_stalls.py`, `tests/test_boat_rotation.py`, and the 079 tests (find them with `git log --stat` on the 079 merge).

## Scope
- May add or edit tests only: new files under `tests/`, or additions to `tests/test_house_mirror_stalls.py` and `tests/test_boat_rotation.py`; and this handoff's Report section.
- Must not change any file under `agent/`, `scripts/`, `mod/`, nor `collab/STATUS.md` or `collab/LOG.md`. If a test reveals a real defect, do not fix it: mark that test `xfail(strict=True)` with the reason, and describe the defect in the Report with a concrete failing scenario.
- No game, no saves, no live input; fake the clock, observations and input as the existing tests do.

## Acceptance criteria
- One test per guarded call site listed in 079 and 081 (state the list in the Report), each failing if that site's guard is removed (check by mutation, then restore the file and delete `__pycache__`).
- Boat tests: a refused boat press rotates to the next boat by misses; a stalled boat walk pauses without counting a miss.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `test/088-stall-boat` only, specific paths staged. No absolute home paths, secrets or personal details in committed files. British English, no em-dashes.

## Report
The test changes are in commit `78ec5b86b1a5f45397006f92f214c01bafd6e68f` on `test/088-stall-boat`.

### Guard coverage and mutation results

Each row records the failure from removing only that guard in a disposable copy of the checkout. The mutated sources were restored and the copies and their bytecode caches were removed.

Tests for 079 are in `tests/test_macro_stall_guards.py` except the existing door-after-press case in `tests/test_interruption_pause.py`. Tests for 081 are in `tests/test_house_mirror_stalls.py`.

| Guard site | Test | Failure when removed |
| --- | --- | --- |
| `Macro.obs` | `test_idle_macro_site_pauses_before_using_stale_frame[obs]` | Returned stale observation without pausing. |
| `Macro._snapshot` | `test_idle_macro_site_pauses_before_using_stale_frame[snapshot]` | Returned stale snapshot without pausing. |
| `Macro.wake_hud` | `test_idle_macro_site_pauses_before_using_stale_frame[wake-hud]` | Sent the wake step without pausing. |
| `Macro.interact` | `test_idle_macro_site_pauses_before_using_stale_frame[interact]` | Sent Interact without pausing. |
| `Macro.close_screen` | `test_idle_macro_site_pauses_before_using_stale_frame[close-screen]` | Sent Cancel without pausing. |
| `Macro.click_ui`, before aim | `test_idle_macro_site_pauses_before_using_stale_frame[click-ui-aim]` | Moved the cursor before the second guard raised. |
| `Macro.click_ui`, after aim | `test_click_ui_pauses_between_aim_and_attack` | Sent Attack after the stream stalled during aim settle. |
| `Macro.walk_to`, first read after releasing movement at timeout | `test_walk_timeout_checks_stream_after_releasing_input[on-release]` | Detected the stale frame a polling interval late. |
| `Macro.walk_to`, polling after release | `test_walk_timeout_checks_stream_after_releasing_input[while-waiting]` | Returned a failed walk after the stale frame eventually cleared. |
| Runner boon-menu close wait | `test_boon_menu_close_wait_pauses_without_picking_again` | Paused only after returning to the outer loop. |
| Runner post-press door wait | `test_blocking_macro_observation_stall[door-after-press]` | Counted a door miss before pausing. |
| House polling via `house._safety` | `test_house_wait_raises_on_a_stall` | Timed out without pausing. |
| Mirror polling via `mirror._safety` | `test_mirror_wait_raises_on_a_stall` | Timed out without pausing. |
| Direct Gift in `house.gift_nectar` | `test_gift_tap_checks_the_stream_first` | Sent Gift before the wait detected the stall. |
| Direct Cancel in `house._close_rack` | `test_rack_cancel_tap_checks_the_stream_first` | Sent Cancel before the wait detected the stall. |
| Direct Cancel in `mirror._close_mirror` | `test_mirror_cancel_tap_checks_the_stream_first` | Sent Cancel before the wait detected the stall. |

### Boat behaviour

- `test_refused_boat_press_rotates_to_the_other_lit_boat` lets fresh observations show the first press doing nothing. The runner records one miss and uses the other lit boat. Forcing the choice to ignore misses repeats the first boat and fails the choice assertion.
- `test_stalled_boat_walk_retries_same_boat_without_a_miss` freezes frames during movement. The runner releases input, waits for fresh frames, and tries the same boat successfully with an empty miss map. Removing the snapshot guard leaves a movement key held at recovery and fails the test.

### Verification

- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` reported 1370 passed, 16 skipped. The skips require local Asphodel extracts, live032 combat geometry, the agent3 bridge log, or A_Story01 data.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. Pyflakes also passed on both changed test files.
- All 16 guard mutations and both additional boat mutation checks failed their targeted tests as expected. The unmodified tests exposed no defects requiring an xfail. Verification was offline.
