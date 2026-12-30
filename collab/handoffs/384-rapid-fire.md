# 384: Elite Bow Shades' rapid fire
Status: OPEN
Owner: Codex
## Goal
The rapid fire of elite Bow Shades (`ShadeBowRangedRapidFire`, `ShadeBowUnitElite`) hits him clearly less often.
## Context
- Damage by session (`hittop.py`): live131 50 HP in 5 hits, live132 166 in 17, live136 60 in 6, live138 37 in 4, live139 138 in 15, live140 120 in 12, none of note in live133, 134 and 135. Most of it in C_MiniBoss02, the Soul Catcher's room, where he lost 375 HP in live139 and 432 in live140.
- `agent/policy/heuristic.py`: `_BOW_POSE`, `_BOW_SHADES` (pose length, shots); `collab/handoffs/220-bow-shades.md` made the present dodge.
- Logs `runtime/logs/liveNNN.jsonl` (bridge, 1 to 2 GB each), decisions `runs/*liveNNN/inputs.jsonl` (joined by `frame`). Field order inside a log line varies from session to session: parse the JSON, don't rely on patterns.
## Wanted
First the cause of each hit: which shot of the volley, what was drawn (pose, aim line, the Shade in the picture or not), what the policy knew and ordered, was the dash free, was there a safe move. Then the smallest change that saves most of them, if there is one. A report that no good change exists is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`. An unseen Shade's present place must not be used. Estimated shots stay behind their gates; no gate may change.
## Scope
`agent/policy/heuristic.py` and tests. Not the mod, the environment, or other handoffs.
## Acceptance
Unit tests that fail without the change; a replay of the recorded decisions (which change, how many outside these fights); a what-if with its assumptions stated; live marks (base rate per volley, pass, revert).
## Report
