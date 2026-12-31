# 390: Elite Bow Shades' rapid fire outside the Soul Catcher's room
Status: IN PROGRESS
Owner: Codex
## Goal
The elite Bow Shades' rapid fire (`ShadeBowRangedRapidFire`, `ShadeBowUnitElite`) hits him clearly less often in the ordinary Elysium rooms.
## Context
- live143: 15 hits, 150 HP, none in C_MiniBoss02: C_Combat11 100, C_Combat08 40, C_Combat14 10.
- 384 (`collab/handoffs/384-rapid-fire.md`, `runtime/analysis/384/`) found the causes in C_MiniBoss02 and added a dash across a seen arrow's line there. In all other rooms that dash is off, on purpose: the reviews had no cases there.
- `agent/policy/heuristic.py` (the bow guard and 384's dash), `collab/handoffs/220-bow-shades.md`.
- Logs `runtime/logs/liveNNN.jsonl` (live110 and later; older ones and some others are `.zst`), decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Parse the JSON; the field order varies.
## Wanted
1. The cause of each of live143's 15 hits, as in 384's table. Add the ordinary-room hits of at least three earlier sessions with such hits (live131, live132, live136 and live138 have some; check the rooms), so that nothing is fitted to one fight.
2. Whether 384's dash, allowed in the ordinary rooms, would have saved some, and what it would have cost: extra dashes, dashes into other shots, a dash missing for a worse blow soon after. Then the smallest change that is worth it, if there is one. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen Shade's present place. Estimated shots stay behind their gates; no gate may change.
## Scope
`agent/policy/heuristic.py`, tests, this handoff. Not the mod, the environment or other handoffs.
## Acceptance
Tests that fail without the change; a replay of recorded decisions, with the count of changes outside such fights; a what-if with its assumptions stated; live marks (base rate per volley in ordinary rooms, pass, revert).
## Report
