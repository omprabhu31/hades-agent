# 395: What still hits him in the fight with Hades
Status: IN PROGRESS
Owner: Codex
## Goal
The fight with Hades costs clearly less health. It decides a run: 12 wins in 17 fights, one of them (live144, first attempt) with 2 of 300 HP left.
## Context
- HP lost in the latest eight fights (`episodes.jsonl`, `D_Boss01`): live138 362, live139 230, live141 754 (lost), live142 402, live143 334, live144 298 and 522; live136 325 before them, in two parts.
- By weapon over live130 to live144 (`hittop.py`): the stones' rings `HadesAmmoWeapon` 832 HP in 42 hits, the turning beams `HadesCastBeam360` 657 in 36, his own cast `HadesCast` 531 in 24, `HadesBidentSpin` 432 in 11, the urns' hands `HadesGraspingHands` 204 in 7, `HadesBidentArcCombo2` 114 in 5.
- `agent/policy/styx.py` (with `wrath.py`, `fetch_stones.py`) has the rules. Read these handoffs before anything else and do not repeat what they tried and dropped: 281, 285, 301, 311, 316, 328, 329, 336, 338, 375, 381. Chasing stones is settled (dropped).
- First live sessions: 311 and 316 live127, 328 and 329 live129, 336 and 338 live132, 375 live139, 381 live140. So hits before these say little about the present code.
- Logs `runtime/logs/liveNNN.jsonl` (parse the JSON; field order varies), older ones `.jsonl.zst`; decisions `runs/*liveNNN/inputs.jsonl`, joined by `frame`. Earlier cuts: `runtime/analysis/316/`, `328/`, `381/`. Offline model: `tests/offline_hades_fight.py`.
## Wanted
1. Every hit of 10 HP or more in the fights of live141, live142, live143 and live144 (five fights), with its cause: what `obs` showed and from when, what the policy knew and ordered, which rule had the last word, whether the dash was free, what had spent it, a safe move or none. For each weapon also the attacks that missed him, so that a rate can be given.
2. The faults in the policy that explain several hits, ranked by HP. Say how much of the loss is timing (stalls, a dash spent on something lesser) and how much is a wrong way or a missing rule.
3. Then the smallest change for the one or two best of them, if the evidence carries it. "No good change" is a valid result.
## Rules
Visible information only: the policy reads `obs`, never `info`; no unseen enemy's present place. No gate for estimated shots may change. Nothing outside `D_Boss01` may change.
## Scope
`agent/policy/styx.py`, `heuristic.py` only where it calls it, tests, this handoff. Not the mod, the environment or other handoffs. Scripts and cuts in `runtime/analysis/395/`.
## Acceptance
Tests that fail without the change; a replay over recorded fights kept aside (live131 to live139) as well as the ones worked on, with the count of changed decisions; a what-if with its assumptions; damage a second to Hades not lower; time per decision; live marks (base, pass, revert).
## Report
