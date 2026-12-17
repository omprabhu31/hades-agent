# 125: finish the crossing to a spawner
Status: IN PROGRESS
Owner: Claude (lead)
## Goal
The hero reaches and kills a skull spawner across lava instead of being turned back by its skulls and by its own lava escape.
## Context
live082b, B_Combat09 (depth 17, log live082): dead after 320 s; 189 HP to elite skulls (3 each) and 172 to lava. With only the spawner left, the timed simulator reaches it in 4 to 7 s from nine recorded positions. In the fight, 453 of 1,387 decisions dodged a wind-up and 377 were lava escapes. The burn vignette lingers for about 1.4 s after a touch, and the unmapped-lava escape ran for as long as it was drawn, about 500 units across the bank and back, sometimes into lava again. The burns came from the geysers' magma pools, which the observations do not include (handoff 126), not from a wrong map.
## Scope
`agent/policy/heuristic.py` (`_windup_reflex_rows`, the unmapped-lava branch of `_choose`), `tests/test_spawner_approach.py`, `tests/test_policy_heuristic.py`. Based on 124.
## Decisions
- A pursuit of a spawner ignores the skulls' lunge wind-up only (`EnemyWretchSwarmerAttackCharge`), and only within 80 decisions of its last progress.
- The unmapped-lava escape ends 150 units from where the burn started; once ended it stays ended, unless a further HP loss looks like a burn (nobody within 250 units has just attacked, or it follows another loss within 0.45 s).
## Acceptance criteria
- Other wind-ups, fuses, traps and ranged lanes are still dodged during a pursuit. Skulls are dodged as before without one.
- Live: time to kill a spawner across lava; lava damage per Asphodel room.
## Report
Open-loop replay of 70 to 341 s: route decisions 395 -> 863, wind-up dodges 453 -> 171, lava escapes 377 -> 143 (before the review fixes 959, 38 and 166). Grok blocked the first version on two points, both changed with tests. Not yet run live; a fresh Claude session then approved them, and its suggestion to refresh the contact guard on each new burn is in. It warns that the hero may take more lava ticks than before while reaching more spawners (its simulator: 111 against 91 with a full pool).
