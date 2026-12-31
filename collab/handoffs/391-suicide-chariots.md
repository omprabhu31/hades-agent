# 391: The suicide Chariots' ram
Status: IN PROGRESS
Owner: Codex
## Goal
The small Chariots that ram and burst (`ChariotRamDeathWeapon`, `ChariotSuicide`) hit him clearly less often.
## Context
- 287 HP in 29 hits over live139 to live143; in live143 110 HP in 11 hits (C_Combat03 50, C_Combat14 50, C_Combat13 10).
- `agent/policy/heuristic.py` has guards for Chariots. Look for earlier work on them in `collab/handoffs/` (search for `Chariot`) and `collab/STATUS.md`, and don't repeat what was tried and dropped.
- Logs `runtime/logs/liveNNN.jsonl`, decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Parse the JSON; the field order varies.
- The game's scripts: `EnemyData.lua`, `WeaponDataEnemies.lua` and the like in the installed game (read only; quote short cited excerpts only).
## Wanted
1. The cause of each hit in live139 to live143: what was drawn (wind-up, run, the Chariot in the picture or not), what the policy knew and ordered, whether the dash was free, whether there was a safe move or a kill in time.
2. Then the smallest change that saves most of them, if there is one. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen enemy's present place. No gate for estimated shots may change.
## Scope
`agent/policy/heuristic.py`, tests, this handoff. Not the mod, the environment or other handoffs.
## Acceptance
Tests that fail without the change; a replay of recorded decisions, with the count of changes outside such fights; a what-if with its assumptions stated; live marks (base rate per ram, pass, revert).
## Report
