# 394: The assassin mini-boss of Tartarus
Status: IN PROGRESS
Owner: Codex
## Goal
The assassin mini-boss (`WretchAssassinMiniboss`, room `A_MiniBoss03`) costs him clearly less health, without a slower or lost fight.
## Context
- 18 visits in the sessions from live120 to live144, all won, 16 to 125 HP lost each (mean about 63 of 150 to 200). In live144 three visits cost 52, 52 and 92 HP: 124 HP by 31 darts (`WretchAssassinRanged`, 4 HP each) and 72 by 9 stabs (`WretchAssassinStab`, 8 each).
- The agent has no rule for this enemy: no file under `agent/` names it. Look at how the policy treats it now (chasing, swinging, dashing).
- From the game's scripts (`EnemyData.lua:466-535`, `WeaponData.lua:13953-14054`, `EnemyWeapons.sjson:197-250`, `EnemyProjectiles.sjson:293-410`, `CharacterAnim_Enemies_WretchAssassin.sjson`): he fades out (0.45 s) and comes back at another spot. Darts: he teleports to a spawn point 400 to 1,000 units from the hero, wind-up 0.2 s and at least 0.2 s more (`EnemyWretchAssassinRange_Start`), then three darts 0.2 s apart, each starting 0.1 s after its shot, speed 3,000, half-width 24, he keeps facing the hero while firing, 0.6 s afterwards. Stab: he appears behind the hero (100 units), wind-up 0.1 and at least 0.1 s more, then a blade reaching 200 units for 0.18 s, 1.75 s afterwards standing still. At least two other attacks lie between two stabs. Check these readings.
- He walks 540 units/s; the policy decides about every 0.106 s; a dash protects from about 0.05 s after the press for roughly 0.3 s. See how other rules work with these (for example `agent/policy/theseus_spin.py`, `agent/policy/bull_sweep.py` and their handoffs 326 and 353).
- Logs `runtime/logs/liveNNN.jsonl` (parse the JSON; field order varies), older ones as `.jsonl.zst`; decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`.
## Wanted
1. What happened at each dart volley and stab in live139 to live144: what `obs` showed and from when (pose, place, facing), whether he was in the picture, what the policy ordered, whether the dash was free, hit or missed and why. Hits per volley and per stab, by what he did (stood, walked across, walked along, dashed).
2. How well his long pause after a stab is used, and how long the fights are.
3. Then the smallest rule that saves most of it, if there is one: for example a walk or dash across the line on the visible wind-up, a dash timed on the stab, more swings in the pause. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; while he is faded out his place is not known, and no unseen enemy's present place may be used. No gate for estimated shots may change. Precision or foresight well beyond a person's is not allowed.
## Scope
`agent/policy/` (a new file if it helps, and `heuristic.py`), tests, this handoff. Not the mod, the environment or other handoffs. Analysis scripts and cuts in `runtime/analysis/394/`.
## Acceptance
Tests that fail without the change; a replay of recorded decisions with the count of changed decisions inside such fights and outside them (must be none outside); a what-if with its assumptions stated; live marks (base rate per volley and per stab, fight time, pass, revert).
## Report
