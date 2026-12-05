# 067: Avoid Bloodless dives and Spread Shot fans at Asphodel's magma banks
Status: OPEN
Owner: Codex

## Goal
Cut the damage the heuristic takes in B_Combat05 (and other Asphodel magma rooms with these enemies), using task 065's diagnosis: Bloodless dives (10 hits, 140 raw in live059 episode 39) and Spread Shot fans (16 hits, 80 raw in episode 1), taken mostly while holding at or walking along a magma bank.

## Evidence
- `collab/handoffs/065-bc05-deaths.md` on branch `research/065-bc05-deaths` (commit e9e9b46): `git show e9e9b46:collab/handoffs/065-bc05-deaths.md`. All 30 damage rows with hero position, last input, preceding visible cue and terrain; reflex breakdown for episode 39 (744 guarded approaches incl. 708 holds, 566 lava-guard replacements, 47 wind-up); ranked proposal.
- Main checkout runtime: `runtime/logs/session059.jsonl`, `runtime/logs/heuristic-live059.txt`, `runs/20261205T095423Z-heuristic-live059/` (episodes 1, 39; clips), `runtime/geometry/B_Combat05.json`.
- These visits ran before 062 (bounded island search, timed bank pulses) merged; replay against current main.
The lead gives the absolute path of the main checkout in the task message.

## Context
- 061/062 (island search, bank pulses, lava walk clearance 10, landing 20) and 064 (Alecto) are merged in `agent/policy/heuristic.py` and `agent/env/navigation.py`; keep their behaviour and tests.
- 065's proposal: (1) a Bloodless dive escape that checks the visible charge and dry exits together; (2) track the Spread Shot fan from visible charge through release and time bank movement around it; (3) keep visible death-lob hazards active after the enemy disappears; (4) verify the temporary magma footprint seen in the clip before feeding it to the lava guard. Implement 1-3; for 4, only if the footprint is visible and measurable from the logs, otherwise report.

## Hard rules (repeat)
- Policy input is visible information only (drawn poses, projectiles, decals, positions, displayed health). `d.info` ledgers are for analysis and offline scoring only.
- Do not touch `mod/` (066 is editing it), saves or the game. Do not launch Hades or send input. No absolute home paths in committed files.
- Keep every earlier reviewed lava, pit, trap, fuse, Doomstone, Meg, Alecto and 059-064 behaviour and test. Any escape must pass the existing lava (10-unit walk, 20-unit landing), terrain and trap checks.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/env/navigation.py` (only if needed), tests under `tests/`, `docs/knowledge/enemies_bosses.md` (Bloodless and Spread Shot notes). Must not touch: `mod/`, `agent/learn/`, `agent/macro/`, `agent/env/combat.py`, `agent/input/`, `scripts/`, saves, the game, `runtime/`, `runs/`.

## Task
1. Implement the responses above from visible cues, with timings from game data (cite short excerpts).
2. Recorded-frame tests for each cue (skip cleanly without runtime/) plus synthetic tests, and a replay of both visits reporting damage-exposed decisions, holds and attack presses before and after (a fixed-position replay does not model hits; say so).
3. Re-run the 062 B_Combat03 and B_Combat05 projections and the recorded replays; they must still meet their bounds.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes, also with `HADES_TEST_RUNTIME` set; `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` clean.
- Commit on branch `fix/067-bc05-dive-and-fan` only. Fill in the Report below.

## Report
