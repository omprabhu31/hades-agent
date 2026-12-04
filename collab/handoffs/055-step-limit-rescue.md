# 055: Finish a step-limited room with the heuristic instead of ending the run
Status: DONE (merged 703742d; Grok and Antigravity signed off after one fix round)
Owner: Codex

## Goal
A learned-policy run (PPO training or evaluation) must not end because one combat room hit its step limit. The scored episode still ends at the limit (recorded honestly as `step_limit`, PPO bootstraps as now), then the heuristic finishes the room unscored and the run carries on.

## Context
- PPO run `ppo-v12b-c1` (session 053) stopped after 27 of 70 planned episodes: episode 27 in A_Combat11 hit 1,800 steps (`outcome: step_limit`, 4 kills, hp 49/150). The hero was wedged against a wall beside an urn, enemies still alive.
- `scripts/run_agent.py` `_loop`, around "episode truncated; stopping so the scene can be checked": any outcome other than cleared, dead or interrupted breaks the run. `_loop` is shared by `scripts/run_agent.py` (heuristic), `scripts/eval_policy.py` and `scripts/train_ppo.py` (via `agent/learn/live.py`).
- The heuristic combat policy is `UnstickPolicy(HeuristicPolicy(cfg), UnstickConfig())` (`scripts/run_agent.py` around line 219), which already has its own unstick behaviour.
- `agent/learn/ppo.py` `collect_episode` bootstraps the value on `step_limit` truncation; keep that.
- `agent/env/combat.py` `step_limit()`: 1,800 steps, 6,000 for boss rooms.
- Task 054 (interruption pause) just landed in the same loop; do not regress it (`tests/test_interruption_pause.py`).

## Hard rules (repeat)
- Policies see visible information only. Hidden values are for rewards and logging only.
- Do not touch `mod/`, saves, or the game. Do not launch Hades or send input to it.
- Milestone evaluations run at speed 1.0 (no change needed here).
- Results must stay honest: a rescued room counts as not cleared for the learned policy.

## Scope
May edit: `scripts/run_agent.py`, `agent/learn/live.py`, `scripts/eval_policy.py`, `scripts/train_ppo.py`, `agent/runs.py`, `scripts/compare_cycles.py`, `agent/env/combat.py` (episode record fields only), new tests under `tests/`.
Must not touch: `mod/`, `agent/policy/` (other than importing), `agent/macro/planner.py`, `agent/learn/ppo.py` maths, saves, the running game.

## Design (adjust with evidence)
1. After a learned-policy episode ends with `step_limit` and the room is still in combat, record and hand the episode to `on_episode_end` as now, then run the heuristic (`UnstickPolicy(HeuristicPolicy)`) in the same room until it clears, the hero dies, or a rescue cap (say the room's step limit again) is reached. Log a `rescue` event with its outcome and steps. The rescue is not a PPO episode and is not scored.
2. Record on the episode `rescued: true` and the rescue outcome. The run summary and `compare_cycles` report a `rescued` count; the episode stays in the scored metrics as not cleared.
3. If the rescue also fails (its own step limit, or input lost), stop the run as today.
4. A heuristic run (`scripts/run_agent.py` without a learned policy) keeps today's behaviour: stop on truncation.
5. A death during the rescue ends the run the same way a death does today.
6. Optional, only with evidence from existing logs (`runs/*/episodes.jsonl`, `inputs.jsonl`): an earlier "no progress" truncation (for example no hero movement and no damage dealt for N steps) so a wedged policy does not waste the full 1,800 steps. If you add it, give the threshold and the log evidence, and keep it off for the heuristic.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (about 14 skips are expected in a worktree without runtime/).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- New tests with fake env/bridge cover: step_limit then rescue clears and the run continues to the next room; the episode is marked `rescued` and counted not cleared; PPO's `on_episode_end` gets the truncated episode exactly once and nothing from the rescue; a failed rescue stops the run; heuristic-only runs still stop on truncation; an interruption during the rescue pauses and resumes (054).
- Commit on branch `fix/055-step-limit-rescue` only.

## Report
- `scripts/run_agent.py` records the learned step-limit episode and runs its existing callback before handing the same room to the heuristic with unstick. The rescue uses the room's step limit as a cumulative cap across pauses, retains the room-visit clip, and sends only a cleared or dead outcome back to the normal post-combat flow. Heuristic-only runs still stop on truncation.
- `agent/runs.py` adds the rescue outcome to the original episode row and counts rescue attempts in the run summary. The runner logs steps and outcome in `rescues.jsonl`. `scripts/compare_cycles.py` counts attempts while scoring the original outcome.
- `tests/test_step_limit_rescue.py` exercises the macro loop, callback ordering, recording, clear rate, next-room continuation, failure, death and pause/resume with fakes.
- Verification commands and results
  - `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,026 passed and 14 skipped.
  - `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` passed.
  - `git diff --check` passed.
- Live verification and independent review remain open. The optional early stagnation threshold was left out. All checks were offline.
