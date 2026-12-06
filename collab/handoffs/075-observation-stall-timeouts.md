# 075: Combat timeouts and observation stalls (permission dialog, live070d)
Status: OPEN
Owner: Codex

## Goal
1. When observations stop arriving while Hades is still the frontmost app (for example a macOS permission dialog freezes the game), the batch pauses like any other interruption and resumes the same episode when frames flow again. It must not count two "timeout" truncations and end the batch. A `runtime/STOP` file still ends it at once; the game quitting still ends it.
2. Explain the other combat timeouts in live070d, and fix them if the cause is ours.

## Context
- Combat `timeout` = no decision snapshot arrived within `step_timeout` (`agent/env/combat.py` around 541-557); `scripts/run_agent.py` retries the room once and stops after "two consecutive truncations in this room visit".
- live070c (run dir `runs/20261206T154054Z-heuristic-live070c`, obs log `runtime/logs/live070c.jsonl`, batch log `runtime/batch_live070c.log`): in A_Boss01 a dialog "Allow T3 Code (Beta) to access your microphone?" froze the game. The last observation was frame 1047 at 15:41:44 UTC; NSWorkspace still reported Hades frontmost. Episodes 1 and 2 were `timeout` (237 steps, then 1 step) and the batch stopped. Screenshot of the dialog: `runtime/analysis/075/dialog.png`.
- live070d (run dir `runs/20261206T154755Z-heuristic-live070d`, batch log `runtime/batch_live070d.log`, obs log `runtime/logs/live070c.jsonl` because the bridge session was not restarted):
  - B_Combat03 `timeout` at 15:50:18 (324 steps, 53.15 game s, hero 88 HP), recovered on retry (cleared, but the hero ended on 39 HP). The lead's full pytest run overlapped it (about 15:49 to 15:50), so CPU contention is a candidate.
  - B_Combat06 `timeout` at 16:24:20 (380 steps, 88.85 game s, hero 88 HP), recovered on retry. Nothing else heavy was running.
  - B_Combat05 death at 15:51:45: 62 decisions in 36.35 game s (about 0.6 s per decision, against about 0.19 s when it cleared in live070b), 0 damage dealt. Check whether decisions were slow (search cost from 072, contention) and whether that is a timeout-like stall.
- Handoff 054 (interruption pause) and 072 (GameWindowNotFound pauses) describe the existing pause path: `InterruptionPause` in `scripts/run_agent.py`.

## Scope
- May edit: `agent/env/combat.py`, `agent/input/*.py`, `agent/bridge/*.py` (Python only), `scripts/run_agent.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- For each live070d timeout and the slow B_Combat05 visit, state the cause with evidence from the logs (frame gaps, decision timings from inputs.jsonl, observation timestamps), or say plainly that it cannot be determined.
- A test: an observation stall with the game still running and frontmost pauses and resumes the same episode; a STOP file during the stall ends the batch; the game exiting during the stall ends it. Fails before, passes after.
- Any fix for a found cause comes with a test that fails before and passes after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/075-observation-stalls` only. Do not push.

## Report
(owner fills in: causes, changes, verification, what the next live session must check, open issues)
