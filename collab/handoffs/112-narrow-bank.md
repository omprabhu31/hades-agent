# 112: Leave a dry strip narrower than the pulse check
Status: DONE (merged; live check pending)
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
After 240 decisions (`NARROW_BANK_IDLE_DECISIONS`) without an enemy hurt or 105 units of route progress, the policy checks bank pulses at 30 units and starts its route search afresh. Hurting an enemy, leaving the room or a retry restores 48. It repeats every 240 decisions while still stuck, never while the hero is on lava. (96 was tried first: it pre-empted the existing recovery and broke five tests.) The env applies the smaller of its own and the policy's reach (`bank_guard_limit`), so the navigator rechecks with the same value.
## Scope
`agent/env/navigation.py`, `agent/env/combat.py`, `agent/policy/`, `scripts/run_agent.py`, `scripts/run_baseline.py`, `tests/test_narrow_bank.py`.
## Report
- Closed loop from the live078 stall pose on the real map (static enemies): the hero leaves the strip and reaches an enemy at 18 and 23 units per pulse, no lava contact.
- Replay against main: live078 changes only B_Combat02; live076 changes only B_Combat03 (the 400 s stall) and 18 decisions in one B_Combat07 visit. Nothing changes before the fallback starts.
- Recorded live059 B_Combat03 test: 18 holds and 31 idle of 1,800 decisions (main 8 and 21). Its harness now passes the policy's own reach to the navigator, as the env does.
- Codex review of 5a19a4e: request changes, all four taken. The restart also waits while the mapped footprint says lava; armour and shield loss count as hurting an enemy and a progress decision no longer counts as stuck; the runner clears the env's limit after an episode; tests cover the env path and no longer cap a simulated pulse at the check.
- Accepted risk: a pulse that overshoots (about 1% above 54 units) can touch lava where 48 units would have refused it. Only after the long stall.
- Grok review of 372999e: request changes, taken. An armour bar or last shield that disappears now counts as hurting an enemy; the rest approved.
- Full suite on 89610a0: 1,777 passed, 10 skipped, 1 xfailed; pyflakes clean. Neither reviewer re-read the last round.
