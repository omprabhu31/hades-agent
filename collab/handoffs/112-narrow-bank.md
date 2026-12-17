# 112: Leave a dry strip narrower than the pulse check
Status: IN REVIEW
Owner: Claude (lead)
## Goal
The hero must not stand still for good on a narrow dry strip while enemies wait across the lava.
## Context
- live078, B_Combat02: two step limits (420 s) ended the batch. From frame 50683 the hero stood at (4995, 7269) and sent no movement, with two BloodlessNaked idle on another island about 1,300 units away.
- A dry walking route existed throughout (unbudgeted `combat_search`, all 12 enemy and reach cases at six sampled frames).
- Every heading there fails `terrain_clear` or `walk_clear` at the 48-unit pulse reach. At 36 units headings 3 and 7 pass, at 30 units 3, 4, 6 and 7. Heading 7 is the route.
- Single bank pulses travel a median 18.2 units, 95% under 22.6, about 1% above 54 (981 pulses in live076, 270 in live078; knockback not excluded).
- Failed approaches are remembered for the room visit, so nothing ever reopened the search.
## Change
After 96 decisions (`NARROW_BANK_IDLE_DECISIONS`) without an enemy hurt or 105 units of route progress, the policy checks bank pulses at 30 units and starts its route search afresh. Hurting an enemy, leaving the room or a retry restores 48. It repeats every 96 decisions while still stuck. The env applies the smaller of its own and the policy's reach (`bank_guard_limit`), so the navigator rechecks with the same value.
## Scope
`agent/env/navigation.py`, `agent/env/combat.py`, `agent/policy/`, `scripts/run_agent.py`, `scripts/run_baseline.py`, `tests/test_narrow_bank.py`.
## Report
