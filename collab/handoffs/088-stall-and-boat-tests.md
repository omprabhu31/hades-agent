# 088: Tests for the 079 stall guards and 082 boat refusals (tests only)
Status: OPEN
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
(owner fills in: list of guarded sites and their tests, mutation results, any xfail defects, verification outputs)
