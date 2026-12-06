# 081: Observation stalls in House and Mirror macros (079 follow-up)
Status: OPEN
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
(owner fills in)
