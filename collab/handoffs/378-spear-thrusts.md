# 378: The spear Shades' thrusts
Status: IN PROGRESS
Owner: Claude (subagent)
## Goal
Fewer hits by the thrusts of Elysium's spear Shades (ordinary and elite), without a slower fight.
## Context
- `runtime/analysis/readout-136/report.md`, costliest uncovered number 2: 167 HP in live136 (15 hits), 949 HP since live128. The pose was seen in the second before 14 of 15 hits; a dash had already been sent 0.26 to 0.93 s before 13 of 15; 5 hits were the third thrust.
- 221 (`221-longspears.md`) built a dash through their thrust and leap. Read first what of it is in play and why these hits still come.
- 372 (the sword Shades' overhead wave) is the nearest example of a rule built and checked in this way.
## Wanted
1. The base: launches and hits for each weapon of theirs in live128 to live138, split by first, second and third thrust, ordinary and elite, distance, and whether a dash was ready.
2. The cause, look by look, for ten hits.
3. The smallest rule that helps, or the finding that none does.
4. Evidence: the old and new policy on recorded looks, a fair what-if on sessions the rule was not found on, damage dealt unchanged.
5. A live check with base, pass and revert marks that can be decided in a few sessions.
## Scope
`agent/policy/`, tests, this handoff, `runtime/analysis/378/`.
## Report
(owner fills in)
