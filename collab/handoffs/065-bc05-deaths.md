# 065: Why the heuristic dies in Asphodel's B_Combat05 (diagnosis only)
Status: OPEN
Owner: Codex

## Goal
Establish, from recorded frames, what kills the hero in B_Combat05 now that it no longer stalls (061/062), and propose a fix. Research only: no code changes in this task, because 064 is editing `agent/policy/heuristic.py`; the lead will brief the fix after 064 merges.

## Evidence
- heuristic-live059 (`runs/20261205T095423Z-heuristic-live059/episodes.jsonl`): episode 1, B_Combat05, `dead`, 730 steps, damage taken 92, dealt 2141, kills 7, reflex 508/730; episode 39, B_Combat05, `dead`, 1468 steps, taken 146, dealt 1000, kills 2, reflex 1361/1468 (93%).
- Bridge log `runtime/logs/session059.jsonl` (prefix then JSON with `t`, `k`, `f`, `d.obs`; `d.info` hidden ledger including `heroDamage`), run log `runtime/logs/heuristic-live059.txt`, clips under the run's `clips/` (`clips.jsonl` maps episodes to clips), walk map `runtime/geometry/B_Combat05.json`.
- Note: these visits ran before 062 (timed bank pulses, bounded island search) merged; say which causes 062 would change.
The lead gives the absolute path of the main checkout in the task message.

## Hard rules (repeat)
- Policy input is visible information only; `d.info` is for analysis only.
- Read only: do not edit tracked files except this handoff's Report, do not touch `mod/`, saves or the game, do not launch Hades. No absolute home paths in committed text.

## Task
1. Attribute every damage row in both visits to its source, with the hero's position and action, the visible cue (if any) before it, and whether it was in magma/near lava, mid-crossing, or fighting. Table of causes with counts and raw damage.
2. Explain the 93% reflex in episode 39: which guard or escape held it, and was it necessary.
3. Rank the causes by avoidability and propose concrete changes (functions, rules, tests), noting overlap with 061/062 behaviour and any risk to earlier guards.

## Acceptance criteria
- Report filled in below with the table, frame evidence and proposal. Commit only this handoff on branch `research/065-bc05-deaths`.

## Report
