# 334: the rats' poison after 324
Status: IN PROGRESS
Owner: Codex (gpt-6.2-sol, medium)
## Goal
The Rat Thugs' poison no longer decides attempts in the Temple of Styx.
## Context
- live130, first attempt: into D_Combat02 (depth 50) with 91 of 325 HP; the poison alone took all 91 in 4.8 s (game time 2499.76 to 2504.55, 1 up to 4 HP a tick of 0.13 s). In the two rooms before it: D_Mini05 56 HP in 2.2 s (from 2446.20, up to 5 a tick), D_Mini06 55 HP in 7.0 s (from 2469.76, 1 a tick: one dose left to run out). All six spells of live130: 235 HP, 39.2 a spell, against 27.8 before 324; 324's revert bar is 40 (over spells with a ready pool seen).
- `collab/handoffs/324-*.md` (game data, causes, what was built, live bars), `agent/policy/puddles.py`, `agent/policy/heuristic.py`; scripts in `runtime/analysis/324/` and `322/poison.py`; frames in `runtime/logs/live130.jsonl` (about 1 GB, bridge rows), decisions in `runs/*live130/inputs.jsonl`.
## Questions
1. For the three big spells, decision by decision: where he was, which puddles were drawn and known to the policy, how the first and each further stack came about, which rule chose the move, whether a cure pool was drawn or remembered and why he did not use it (cure pools per map: is there one in D_Combat02, D_Mini05, D_Mini06?). Was a rule of 324 the cause (dash over a pit to a pool, the wait on its bank)?
2. The same in brief for the spells of live127 and live128 (before 324's first session, live129, which did not reach the Styx), to see what is common.
3. Is there a small change that the counts support? For example: entering low on health, a swing or cast is not worth a second stack; a pool in reach goes before the fight; leave the puddle by a dash at the first dose.
## Scope
Worktree `hades-334` only (branch `fix/334-poison-again`): `agent/policy/puddles.py`, `agent/policy/heuristic.py`, tests, this file. New scripts in `runtime/analysis/334/`.
## Acceptance criteria
- Answers with counts. A change only for a cause the counts support, small, with tests that fail without it and a check in paired made-up fights or by replay. "Nothing pays" or "take 324 back" are good results too.
- Hard rule 5: only what is on screen.
- Focused tests and pyflakes clean; no slower a decision by more than 2 ms at the 99th percentile.
- A live check with base, pass and revert bars.
## Report
