# 049: Detect and recover lost game input during a run
Status: OPEN
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
When the agent sends input but the game shows no response for a few seconds, the run notices. It recovers if it can (re-sync key state, re-focus the window); otherwise it stops cleanly and reports, instead of losing a room or standing idle for minutes.

## Context
- **live033b, A_Combat04 at depth 2 (2026-11-29 ~19:06 UTC):** from frame 4461 until death, the hero's position and facing stayed exactly (4263.8, 3293.4, 90°) for 1,299 observations. `heroFires` shows no SwordWeapon or RushWeapon, only Death Defiance. Meanwhile:
  - enemies moved and damage landed;
  - the game ran at speed 1, with no screens open;
  - the hero was not petrified or poisoned.

  The policy kept requesting moves, attacks and dashes (offline projection). Earlier in that same visit (RoomOpening) input worked: 7 sword, 2 dash and 1 cast fires.
- **The same session had two more episodes that may share the cause:**
  - **House freeze:** in the House after a death, movement keys did nothing while Escape opened the pause menu (`hero.dead` stayed True). A quit to the main menu and reload fixed it.
  - **Hammer card:** a hammer menu where every click on one card was refused although it highlighted.
- **Clip evidence:** the run clip shows a macOS dialog over the game, "T3 Code (Beta) would like to access files on a network volume". It was visible during RoomOpening too, while input worked, so it is not proven to be the cause.
- **Controller behaviour:** `agent/input/controller.py` presses a key only when it is not already marked held. A lost key-down is never re-sent while the policy keeps wanting that key.
- **What the bridge offers:** it logs observations (hero position and facing, `info.heroFires`, HUD) but not the inputs actually sent; see agent/input/ and scripts/run_agent.py.

## Scope
- **May edit:** agent/input/ (controller, quartz backend), scripts/run_agent.py (the run loop and watchdogs), agent/env/combat.py (if the detection lives there), tests/.
- **Must not touch:** mod/, agent/policy/ (a parallel task is editing heuristic.py and navigation.py), collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch.
  - Never commit runtime/, runs/ or backups/.
  - No home paths in committed files.
  - Rule 8: stop the game only through its menus; the watchdog may stop the agent run, never kill the game.

## Acceptance criteria
- **Input telemetry:** each decision's sent action (movement, buttons, aim) is logged to the run directory, with the frame, so a future freeze can be diagnosed from logs.
- **Detection:** if movement or attack inputs are sent for N seconds (justify N, about 2-3 s of game time) and the observations show no change in hero position, no change in facing, and no new hero fire events, while the game clock advances (enemies move), declare input loss. Rule out legitimate cases: wall-blocked walking still changes facing, and attacking produces fire events; check these against the logs.
- **Recovery, in order:**
  1. release every held key and mouse button, then re-press the current action (re-sync the controller's held set);
  2. re-focus the game window (`focus_game`);
  3. if still unresponsive after M more seconds, stop the run cleanly with a clear message and leave the game as it is.

  Log each step.
- **Tests:** unit tests with a fake bridge and controller (unresponsive, then responsive after a re-sync; and permanently unresponsive leading to a clean stop), failing on the parent.
- **Offline replay:** of live033 A_Combat04 showing that detection would have fired, and at which frame.
- **Checks:** pytest and pyflakes are clean.

## Report

- Implemented on `049-input-watchdog`. The runner writes the decoded combat actions after navigation adjustment to `inputs.jsonl`, with their decision frame, movement, buttons and aim. The same log records re-sync, refocus, recovery and stop events.
- The watchdog requires 50 advancing bridge frames (2.5 game seconds) of movement or combat requests with no hero position, facing or input-driven fire response. It requires a second requested heading or a new combat-button press to distinguish the stall from holding a single direction against a wall. Enemy movement or visible HUD damage confirms the scene is active. Menus, petrification, idle decisions and gaps in observations reset the evidence. The 2.5 s window gives ordinary animation and brief interruptions time to clear.
- The watchdog releases held inputs and replays the current action, then refocuses after another 40 qualifying frames (2 game seconds). It releases inputs before refocus and resumes through the environment's normal scene check. If the next 40 qualifying frames still show no response, the runner releases inputs, records the interrupted episode and returns status 5. The game remains open. A failed refocus also stops the agent.
- Offline projection used the branch's heuristic, Unstick and Navigator at the default two-frame decision cadence. In live033 A_Combat04 at depth 2 the hero's fixed pose begins at frame 4461. The last projected neutral decision before detection was frame 4555. Re-sync fired at **4607**, after 50 frames of qualifying input from 4557. Refocus followed at **4647** and simulated stop at **4687**. The earlier RoomOpening visit did not trigger. Its frame 4132 shows a facing change from 153.4° to 333.4° at the same coordinates, and frame 4153 records a SwordWeapon fire without translation. The A_Combat04 revive fire at 4886 is `LastStandMetaUpgradeShield` and is excluded from evidence of input response.
- Verification on this branch used `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` (728 passed, 14 skipped) and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` (clean). `git diff --check` was clean. On a worktree-local archive of parent `2ffcd2e`, the eight watchdog cases failed with the watchdog module absent (`python -m pytest -q tests/test_env_combat.py -k watchdog`).
- Replay command from the repo root was `PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python tests/offline_input_watchdog_replay.py runtime/live033-excerpt.jsonl --first 4117 --last 5782`. The excerpt is lines 4140–5805 of the main checkout's bridge log. The historical log has no sent-action telemetry, so the trigger and recovery frames are projected. Live Quartz recovery, House movement and Hammer clicks remain unverified. No game interaction was performed.
