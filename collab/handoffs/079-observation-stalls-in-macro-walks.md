# 079: Observation stalls inside blocking macro walks (075 follow-up)
Status: OPEN
Owner: Codex

## Goal
When observations stop arriving (for example a macOS dialog freezes the game) while a blocking macro is running, such as `walk_to`, a door walk, a shop or boon-menu macro or `talk_to`, the batch pauses and later resumes, as it does in combat since 075. It must not keep sending movement into a frozen game, give up on the macro, or count a failure for a door, pickup or story approach. `runtime/STOP` still ends the run at once, and the game exiting still ends it.

## Context
- 075 (merged 76f694d): `InterruptionPause.check_observations` in `scripts/run_agent.py` (about lines 349-420) raises `ObservationStalled` (an `InputOverride`) when the newest frame is too old: 1.5 s at 1x, plus a 3.5 s grace for zero-HP Death Defiance frames. Combat calls it. Read `collab/handoffs/075-observation-stall-timeouts.md`, including its Open note.
- The out-of-combat loop in `scripts/run_agent.py` catches `InputOverride` and calls `pause_for_override`, which shifts `deadline`, `stall_since` and, since 077, `first_door_refusal`. Macros in `agent/macro/driver.py` block for up to tens of seconds (`walk_to`, `_take_door`, `_walk_geometry`, `talk_to`, shop and boon helpers). They check focus and other input overrides, but not observation age.
- 077 (merged 7009a48) changed door retries and refusal counting in both files. Read its handoff.

## Scope
- May edit: `agent/macro/*.py`, `agent/input/*.py`, `agent/bridge/*.py` (Python only), `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/policy/` and `agent/env/navigation.py` (handoff 078 is changing those). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Tests (fail before, pass after): an observation stall during a blocking `walk_to` (and during a door walk) releases held keys, pauses, and resumes the room without counting a door failure; a STOP file during that stall ends the run; the game exiting during it ends it. Legitimate gaps must not pause: a LoadScreen after a door press, and the Death Defiance grace if it can occur mid-walk.
- Held input is released at the start of the pause (no stuck WASD into a frozen game).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean. Note: worktrees lack `runtime/geometry/B_*.json`, which drops about 24 tests compared with the main checkout.
- Commit on branch `fix/079-macro-observation-stalls` only. Do not push.

## Report
(owner fills in: changes, verification, what the next live session must check, open issues)
