# 054: Pause and resume on interruptions instead of ending the run
Status: DONE (merged; verified live 2026-12-04)
Owner: Codex

## Goal
A call or pop-up (for example an incoming WhatsApp call, which ended eval-bc-v12b on 2026-12-04) must not end a run. When a person moves the mouse or another app takes focus, the agent releases every input, slows the game, waits until the Mac has had no real human input for a while, brings Hades back to the front and carries on. A STOP file still ends the run at once.

## Context
- `agent/input/controller.py` `_check_safety`: any cursor drift beyond `_override_threshold` raises `InputStopped("Mouse override: ...")`, which ends the whole run (`scripts/run_agent.py` `_loop`, shared by `scripts/eval_policy.py` and `scripts/train_ppo.py`).
- `agent/input/watchdog.py` `CombatInputWatchdog` (task 049) already recovers from lost key focus by refocusing (`_refocus` in run_agent.py, `focus_game(force=True)` in `agent/input/quartz.py`).
- macOS reports the seconds since the last real hardware input with `CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateHIDSystemState, kCGAnyInputEventType)`. Events the agent posts itself should not reset it. Verify this claim offline with a small script before relying on it (post a synthetic key or mouse move via the existing backend, then read the counter), and report what you find.
- The mod's existing `speed` command accepts 0.1 to 10 (`mod/AgentBridge.lua`, `Commands.speed`). Use speed 0.1 while paused, and restore the run's own speed on resume. Do not change the mod.
- Hard rules: visible information only for the policy; game speed may change, but milestone evaluations run at 1.0. A pause is not play, so mark any episode that contained a pause (for example `interrupted: true` and the paused seconds in the episode record) so results stay honest.

## Scope
May edit: `agent/input/controller.py`, `agent/input/watchdog.py`, `agent/input/quartz.py`, `scripts/run_agent.py`, `agent/env/combat.py` (episode record fields only), new tests under `tests/`.
Must not touch: `mod/`, `agent/policy/`, `agent/macro/planner.py`, saves, the running game. Do not launch Hades or send input to it: the lead is running a live session.

## Design (adjust with evidence if needed)
1. A distinct exception or state for a human override (cursor drift, or Hades not frontmost), separate from the STOP file and SIGINT, which must still stop the run.
2. On an override: release all held inputs, send speed 0.1 through the bridge, log an `interrupted` event, then wait. Resume when the HID idle time has been at least `--resume-idle-s` (default 20 s) and Hades can be refocused. Then reset the controller's expected cursor and the watchdog window, restore the speed, log `resumed` with the paused duration, and continue the same room. A STOP file seen while waiting ends the run as now.
3. Repeated interruptions must not loop forever. Cap the total paused time per run (`--max-pause-minutes`, default 30), then stop cleanly as today.
4. Applies to combat steps and to macro (non-combat) actions, in run_agent, eval_policy and train_ppo alike, because they share `_loop`. PPO must not learn from paused steps: exclude or truncate them, and say which you chose.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes. About 14 skips are expected in a worktree without runtime/.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- New tests with a fake backend and fake idle clock cover:
  - drift, then wait, then resume in the same episode;
  - a STOP file during the pause ends the run;
  - the pause cap stops the run;
  - speed 0.1 is sent and restored;
  - the episode is marked interrupted;
  - no input is sent while paused.
- The report gives the result of the HID-idle check script.

## Report

- Implemented on `fix/054-interruption-pause` in `caee4af`. The shared runner releases inputs, requests speed 0.1, waits for HID idleness, refocuses Hades and requires the original speed acknowledgement before resuming. The two pause flags are available in the heuristic, evaluation and PPO CLIs.
- Round 1 fixes distinguish a transient focus failure from a missing window or a terminal stop. Process checks detect a game exit during a pause. New HID activity cancels an activation attempt and the runner waits again. The normal loop exit explicitly releases all inputs without a focus or cursor check.
- Macro play replans from the latest observation. Combat keeps its episode and clip and starts from a fresh observation when the room is still active. PPO discards the whole interrupted episode. The run and cycle summaries count interruptions and exclude them from scored metrics.
- Offline regression tests cover process exit, terminal and retryable refocus errors, HID activity during and immediately after refocus, macro replanning, a fight ending during a pause, and the recorded summary and cycle metrics.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` reported 1,019 passed and 14 skipped in 15.21 seconds. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` exited cleanly.
- HID-idle probe **not run (game running)**. Synthetic HID idle behaviour and live recovery remain unverified. After Hades closes, run `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/probe_hid_idle.py`. The script checks that `Game.macOS` is absent before posting either cursor move.
- Lead live verification (2026-12-04, session 053): pause-test-053 (interruption between rooms) logged `interrupted` then `resumed` after 22.1 s; bridge acked speed 0.1 then 1 (50 frames, about 2.5 game seconds, passed during the pause). pause-test-053c (mid-fight in A_Combat24) resumed after 21.8 s in the same room, which cleared; the episode is `interrupted: true` and summary.json shows interrupted 1, excluded from cleared/clear_rate. HID probe with the game closed: "HID idle did not reset" (3.520 s -> 3.632 s across a synthetic 1-pixel move).
