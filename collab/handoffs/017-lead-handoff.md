# 017: Lead handoff (Claude to Grok if Claude runs out of usage)
Status: STANDBY (updated 2026-11-28: live session 027 ended, game quit, mod uninstalled; review 028 done, all fixes signed off by two reviewers)
Owner: Grok (fallback lead)

## Goal
If Claude stops mid-task, finish task 025 and start training without breaking the hard rules, then leave the machine clean: game quit through its menus, mod uninstalled, no scripts running, status files current.

## Context
- Read `AGENTS.md` (hard rules 1-9), `collab/STATUS.md` (task board; "Decisions" has the user's 2026-11-27 night authorisation to implement and train, including live sessions), the last entries of `collab/LOG.md`, then `git log --oneline -15`.
- The plan is `docs/knowledge/synthesis.md`, signed off by four reviewers (`collab/handoffs/024-synthesis-review.md`). Its section 3E is the order of work.
- Task 025 (`collab/handoffs/025-implement-synthesis.md`) has the shared observation schema. Three Codex children (GPT-6.2 Sol, high) build parts M (mod), P (macro) and L (heuristic, encoder, rewards), each in its own worktree and branch. Their reports name the branch and commit.
- Subagent models are fixed by the user (AGENTS.md, "User instructions").

## Steps to resume
Current state (2026-11-28 08:14 UTC): live session 029 ended cleanly (game quit, mod uninstalled); the 30-room baseline is done (runs/*heuristic-baseline-live029*, logs runtime/logs/live029.jsonl). Next: BC retrain on live029 logs, then PPO cycle 2 (`scripts.train_ppo`, speed 3 for training, evaluation at 1.0). For a new live session: install the mod, launch with `subprocess.Popen([... 'scripts.run_game', '--session', NAME, '--obs-every', '1'], start_new_session=True)` (a thread stop killed a nohup'd game once), load slot 2 (menu_click 0.089 0.481, then 0.437 0.45), run `scripts.run_agent` the same way for a >=30-room baseline of HEAD; then BC (`scripts.train_bc` on the session logs) and PPO cycle 2. Rebuild maps after a session: `python -m scripts.build_door_routes runtime/logs/live*.jsonl`. At hand-back: `python -m scripts.quit_game`, `mod/uninstall.sh`.

1. Merge the three branches into `main` (disjoint files), run `pytest` and `pyflakes`.
2. Cross-provider review of the merged diff (E3), at least two reviewers not on Codex; fix findings; re-check until sign-off.
3. Live session (E4): back up `~/Library/Application Support/Supergiant Games/Hades/` to `backups/`; `pgrep -x Game.macOS` must be empty; `mod/install.sh`; launch through `scripts/run_game.py`; Profile2 only. Verify each new obs field and the two mod fixes (Trial door gods, invisible Hades), measure the open timings in synthesis section 4, then run the new heuristic for at least 30 combat rooms at speed 1.0 with clips (`scripts/run_agent.py`).
4. Training (E5): fresh demonstrations on the new layout, BC from scratch, evaluation at speed 1.0 (at least 30 rooms), then PPO from BC with and without the D2 cost terms. Every run in its own `runs/<stamp>-<name>/`.
5. Hand-back: `python -m scripts.quit_game`, `mod/uninstall.sh`, `grep -c AgentBridge <game>/Scripts/RoomManager.lua` prints 0, update `collab/STATUS.md` and `collab/LOG.md` from logged outputs only.

## Scope
- May run `scripts/`, edit code for fixes found in review or live, and edit `collab/STATUS.md`, `collab/LOG.md`, `docs/plan.md`, `README.md` (status only).
- Must not touch `Profile1*`, must not launch a second Hades, must not hard-kill the game during play.

## Report
(Grok fills in if used.)
