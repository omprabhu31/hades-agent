# 017: Lead handoff (Claude to Grok if Claude runs out of usage)
Status: offline batch. 069 merged (080c6ca), 070 merged (2318aee). 068 at 8602993 (fix/068-test-cutoff) under review (Grok, Antigravity). 071 round 3 (Codex) on fix/071-spawn-telegraphs after Antigravity and Grok asked for changes at adbaae1. Game closed. Nothing pushed since 541a853; push and live runs need the user's go-ahead.
Owner: Grok (fallback lead)

## Goal
If Claude stops mid-task, finish task 025 and start training without breaking the hard rules, then leave the machine clean: game quit through its menus, mod uninstalled, no scripts running, status files current.

## Context
- Read `AGENTS.md` (hard rules 1-9), `collab/STATUS.md` (task board; "Decisions" has the user's 2026-11-27 night authorisation to implement and train, including live sessions), the last entries of `collab/LOG.md`, then `git log --oneline -15`.
- The plan is `docs/knowledge/synthesis.md`, signed off by four reviewers (`collab/handoffs/024-synthesis-review.md`). Its section 3E is the order of work.
- Task 025 (`collab/handoffs/025-implement-synthesis.md`) has the shared observation schema. Three Codex children (GPT-6.2 Sol, high) build parts M (mod), P (macro) and L (heuristic, encoder, rewards), each in its own worktree and branch. Their reports name the branch and commit.
- Subagent models are fixed by the user (AGENTS.md, "User instructions").

## Steps to resume
Current state (2026-12-03): 039, 040, 041, 043, 044, 045, 046, 047, 048, 049, 050 and 051 are merged on main: 965 passed, 10 skipped, 1 xfailed; pyflakes clean. The game is closed and the mod uninstalled (the live session installs the new bridge with 050 and 051). No task is in progress. Next: the user's go-ahead for a live session (checks listed in STATUS: 044, 047, 048, 049, 050 lightning rows, 051 viewport and shop timing and the deadline gate, 045 pre-boss purchases, 041 Meg and seconds per frame, 046 lob hits, kill time and Bother reticle rows, Asphodel); then a BC/PPO retrain. Reviewers: Codex, Grok and Antigravity are all available again; fixes need two of them.

Current state (2026-11-29): live session 032 running (game in slot 2, mod installed, saves backed up to backups/saves-*-live032). Door fixes signed off (Grok + Antigravity). 039 merged 43aecd0, maps rebuilt; live run heuristic-039-live032g in progress. 040 (ranged killers) with Codex in a worktree. Grok (balance) and Antigravity (quota, ~108 h) are out of usage: reviews are a fresh Codex session + a Claude session (AGENTS.md, user 2026-11-29); Grok cannot act as fallback lead until topped up. BC/PPO retrain waits for 039/040. Meg reached 5 times this session, best bar 0.34. Earlier (2026-11-28 late): clips/budgets signed off (Codex+Grok, 098e188). 038 walk planner merged (ddbf182, signed off by Grok and Antigravity). 037 combat merged (a239ad2, signed off by Grok and Antigravity at ce34375): Brimstone firing-cue sidestep, ranged closing, opt-in Nova, 105-unit guard; drawn-ray avoidance deferred. Offline work from the user's 2026-11-28 feedback is complete (geometry-leg stall fix 9afbde8 signed off by Grok and Antigravity). Before the next live session: planner maps were rebuilt in the main checkout on 2026-11-28 (`python -m scripts.validate_walk_planner runtime/logs/live029.jsonl runtime/logs/live030.jsonl`, writes runtime/geometry/; numbers matched the reviewed branch), rerun only if the parser changes, reinstall the mod (new beamFiredAgo cue), record fresh demonstrations (obs layout v4 rejects old checkpoints). Earlier: the user's feedback round (STATUS task 029) is being worked. Done and signed off: accurate waits while keys are held (df26695, 512ed11, 13cf78f, ead5535, 3f68404; Codex + Antigravity), Bloodstones skipped, walk_to constants measured live (live031). In review: room clips d2ba31c+24f6bd4 (Grok; Codex reviewed d2ba31c earlier), room geometry 34b3db9+ee203e9 (Antigravity signed off; Grok pending). Next live session: `python -m scripts.measure_pulses --diagonal` (task 036), then re-baseline the heuristic and PPO (task 035: every earlier live run had ~100 ms input lag). Offline next: a walk planner on the room geometry (030), Brimstone beam (031), heavy attack (032), combat guard step at speed boons (033). Live session procedure: back up the save folder to backups/, `mod/install.sh`, launch `nohup ... python -m scripts.run_game --session NAME --obs-every 1 ... & disown`, load slot 2 (menu_click 0.089 0.481, then 0.437 0.45), ask the user first (they lose the keyboard); at the end `python -m scripts.quit_game`, `mod/uninstall.sh`.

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
