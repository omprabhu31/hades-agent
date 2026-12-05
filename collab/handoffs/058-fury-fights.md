# 058: Survive the Fury fights, Alecto first
Status: OPEN
Owner: Codex

## Goal
Raise the win rate in the end-of-Tartarus Fury fights, above all Alecto (A_Boss02), using visible information only. Find from the logs what actually kills the agent there, and change the heuristic's boss behaviour so those hits are avoided.

## Evidence (runs 2026-12-03 to 2026-12-05, all policies)
Boss-room outcomes (`runs/2026120[3-5]*/episodes.jsonl`):
- A_Boss01 (Megaera): 6 cleared, 9 dead.
- A_Boss02 (Alecto): 1 cleared, 7 dead. Deaths come fast (18 to 44 game seconds; damage taken 44 to 260).
- A_Boss03 (Tisiphone): 4 cleared, 4 dead.
- Mini-bosses are mostly fine (A_MiniBoss01 22/23, A_MiniBoss04 23/28 with 3 step limits; B_MiniBoss01 0/2).
Heuristic-only Alecto fights: heuristic-live052g (room_0045), heuristic-live053 (room_0037), both deaths with 240 to 260 damage taken in about 42 s. Learned-policy Alecto fights: ppo-v12b-c2 (rooms 0003, 0089, 0117), ppo-v12b-c3 (0007, the one win), ppo-v12b-c3b (0033), eval-ppo-v12b-c3b (0048).

Raw bridge observations (every frame: hero, enemies with names/positions/angles/health fraction as displayed, projectiles, drawn telegraph cues, traps) are in the main checkout's git-ignored `runtime/logs/*.jsonl` (live052*, live053, session055, session056, session056b; each line is a log prefix then JSON with `k` and `d.obs`). Episode `time` fields and clip names in `runs/*/episodes.jsonl` and `runs/*/clips.jsonl` locate each fight; clips are in `runs/<run>/clips/`. The lead gives the main checkout's absolute path in your task message.

## Context
- `agent/policy/heuristic.py` already has Megaera-specific dodges (FuryBeamCharge beam, FuryLungeCharge lunge, whip whirl) and per-cue danger radii (`Fury2LungeCharge`, `Fury3LungeCharge` appear in the radius table). Alecto and Tisiphone mostly fall through to the generic logic.
- Task 041 (`collab/handoffs/041-meg.md`) was the Meg work; read it for what was learned.
- The learned policies are trained from this heuristic (behaviour cloning relabels logs with the current HeuristicPolicy as teacher), so heuristic improvements feed the next BC/PPO cycle. Do not change `agent/learn/`.

## Hard rules (repeat)
- Visible information only (AGENTS.md rule 5): positions, drawn telegraphs and projectiles, displayed health bars. Never hidden values such as AI timers, rage meters the UI does not show, or unrevealed state. Game scripts may be read to learn what a visible cue means and its timing, quoted only as short cited excerpts.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input.
- No absolute home paths in committed files.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/env/` (observation encoding only if a visible cue is already exported but unused; say so), tests under `tests/`.
Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `scripts/run_agent.py`, saves, the game.

## Task
1. For every Alecto fight above (and the Megaera deaths if time allows), reconstruct from the observations what preceded each large health drop: which enemy, which drawn cue or projectile, where the hero was, what it was doing. Summarise the top causes with counts and frame evidence.
2. Implement targeted, visible-information responses for the top causes (for example a dodge or spacing rule for a specific telegraph), following the existing Meg patterns.
3. Offline tests built from recorded frames that show the new behaviour reacts to each cue as intended and that Meg and generic behaviour are unchanged where they should be.
4. State honestly what cannot be verified offline.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (skips expected without runtime/; run any runtime-backed tests with the main checkout's runtime too and report).
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/058-fury-fights` only. Fill in the Report below, including the cause table.

## Report
(owner fills in: cause table with evidence, changes, verification, open issues)
