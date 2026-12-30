# 385: The elite Shield Shade's spin when the dash is spent
Status: OPEN
Owner: Codex
## Goal
The spin that follows an elite Shield Shade's punch (`ShadeShieldSpin`, `ShadeShieldUnitElite`) hits him clearly less often.
## Context
- 258 and 284 made the present dodge (`_ShieldSpin`, `_ShieldSpinZone`, `_shield_spin_zones` in `agent/policy/heuristic.py`; both handoffs hold timings and models).
- `runtime/analysis/258/spins.py LIVE`: 31 of 166 spins hit in live120 to live139, 13 of 39 in live140 (280 HP, 198 of it in C_Combat11, where that attempt was as good as lost).
- `runtime/analysis/383/shield140.txt` (from `383/shield.py`): his place, the Shade's pose and launches, and each order around the 13 spins. A first look, not a finding: in several the dash went on the punch, so none was left for the blows 0.35 and 0.45 s after it; in others he walked back towards the Shade between punch and blow; twice two Shades struck at once; some Shades lunged about 450 units instead of 265.
## Wanted
First the cause of each hit (what he saw, what he ordered, dash free or not, was there a safe move). Then the smallest change that saves most of them, for example keeping the dash for the spin when a walk avoids the punch, or not walking back into the circle. A report that no good change exists is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`.
## Scope
`agent/policy/heuristic.py` and tests. Not the mod, the environment, or other handoffs.
## Acceptance
Unit tests that fail without the change; a replay of the recorded decisions (which change); a what-if with its assumptions stated (`runtime/analysis/258/sim_258.py` may be reused) that also counts the punch's hits; live marks (base, pass, revert).
## Report
