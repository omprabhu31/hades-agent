# 077: A refused door press idles the hero for 15 s (live070d A_Combat03)
Status: OPEN
Owner: Codex

## Goal
When a door press does not take the hero out of the room, the agent notices within a couple of seconds and tries again (closer, or with a fresh approach), instead of standing still for the full 15 s wait. A real slow load (LoadScreen seen) must still get its full wait.

## Context
- `scripts/run_agent.py` around 1068-1096: after `macro.take_door` returns a door, the loop waits up to 15 s (or `DOOR_LOAD_WAIT_S` once a LoadScreen is seen) for the room to change, a screen to open or a load to start; otherwise it logs `door press refused in <room>` and counts a failure.
- live070d (run dir `runs/20261206T154755Z-heuristic-live070d`, batch log `runtime/batch_live070d.log` line 103, observation log `runtime/logs/live070c.jsonl` because the bridge session was not restarted): episode 19, A_Combat03, depth 2, cleared 16:02:58 UTC. The hero stood at (8442, 8940), 118 units from the lit door at (8542, 8881), for about 15 s before the retry took the door. Clip: `clips/room_0021.mp4` in that run dir.
- Earlier history of door presses: handoffs 042 (door use), 060 (post-boss stairs), 073 (door retries, `_door_walk_failures`, `DOOR_ATTEMPT_S`). Read 073's Report first. `agent/macro/driver.py` `_take_door` decides where it presses from.

## Scope
- May edit: `scripts/run_agent.py`, `agent/macro/*.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`, `agent/policy/` (handoff 078 may edit it). Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input (positions, doors shown, screens). Hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- From the logs, explain why the press at 118 units was refused (out of interaction range, press sent before the hero stopped, prompt not shown, something else). Give numbers, or say plainly it cannot be determined.
- Fix: an early refusal check (for example, no LoadScreen, no screen, no room change and no hero movement for about 2 s after the press) leads to a fresh attempt sooner, without breaking the slow-load and screen cases. If the cause is the press distance, fix the press distance too.
- Tests that fail before and pass after (the existing door tests in `tests/` show how the loop is faked).
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/077-refused-door-press` only. Do not push.

## Report

### Cause and evidence

- `runtime/batch_live070d.log` lines 102 to 104 show the first Boon door press, the refusal, and the successful retry. In `runtime/logs/live070c.jsonl` lines 18257 to 18559 the hero stayed at (8442.2, 8940.4) with the HUD visible for 15.416 s. The lit door at (8541.7, 8881.1) was 115.8 world units away. The waiting frames in `clips/room_0021.mp4` show the Proceed prompt.
- The `leave_room` event at 16:03:20.516 UTC follows an observation at the same position by 8 ms. The HUD disappeared 42 ms after the event, the first observed movement came 0.726 s after it, and the first LoadScreen observation came 2.378 s after it (observation log lines 18559 to 18601). The exit succeeded from the original position, so the evidence does not support a shorter press range. The first key-down time is absent from the logs. Whether that press landed before the interaction was ready or was missed for another reason remains unknown.

### Changes

- `scripts/run_agent.py` retries via the existing door approach after 2 s of fresh same-room observations with effectively stationary hero coordinates. A hidden HUD, an on-screen transition or movement over 5 world units keeps the longer transition wait. The existing 60 s load budget and menu handling still apply. The wait also checks STOP on each poll.
- `tests/test_macro_walk_detours.py` checks the retry interval and failure budget, plus a shop screen, slow load, pre-load exit movement, a hidden HUD and repeated reads of a single frame.

### Verification

- The focused regression failed against the original loop at 15.6 s between attempts. With the fix, `python -m pytest -q tests/test_macro_walk_detours.py -k 'a_refused_door_press_counts or a_slow_load_or_a_screen_after'` passed all six cases in the `hades` environment.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` reported 1,284 passed and 16 skipped.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` both passed.

### Next live check and open issues

- Confirm a stationary missed press triggers another attempt after about 2 s. Confirm an accepted press that starts an exit animation before LoadScreen and a press that opens a shop both produce no extra door press.
- The change was verified offline. The reason the first key-down failed remains unknown.
