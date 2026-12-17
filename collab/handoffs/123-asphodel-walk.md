# 123: Walk at full speed in Asphodel unless the lava edge is close
Status: OPEN
Owner: Codex
## Goal
In Asphodel the hero moves at normal walking speed wherever a normal step is safe, and uses short bank pulses only for the last stretch before lava.
## Context
- The user pointed this out from the live game: the hero creeps. live081, B_Combat07, frames 16388 to 16583: 444 units in 10.1 s (44 units/s), moving in 38 of 195 bridge frames, on open ground with every input a pulse "up".
- Path speed over a 2 s window, all Asphodel combat observations with an enemy present: live080 5% still (<5 units/s), 66% creeping (<120), 17% at 120-300, 12% above; live081 so far 3, 60, 14 and 23%. This includes fighting on the spot, so find out how much of it is pulses.
- Cause found by reading: at the end of `CombatApproach.move` (`agent/env/navigation.py`) every step of an island route sets `short_bank_pulse`, whatever the distance to lava. `_island_reposition` in the policy does the same. A pulse moves a median 18 units and takes about 0.35 s with settling; an ordinary step moves about 53 units in 0.1 s.
- Handoff 108 built the fix once (`1becf13`, "promoted held walk") and backed it out in `2650f0c`, because frozen-enemy simulations reached both targets from four of seven cold starts against five. Those runs counted decisions, not seconds, which hides a roughly tenfold speed difference. Read 108 in full, including why routes were lost.
- This branches from `fix/122-spawner`, which keeps a spawner as the goal across lava; the two changes must work together. Its limits are in decisions (400 stall, 150 and 48 pauses), so say whether they still fit once a decision covers more ground.
## Scope
May edit: `agent/env/navigation.py`, `agent/env/combat.py` if needed, `agent/policy/`, tests, this handoff's Report. Not `mod/`, AGENTS.md, STATUS, LOG or README.
## Acceptance criteria
- An ordinary step is used only when the whole guard segment, including the overshoot of a held walk, is clear of mapped lava, pits and hazards, and is rechecked at input time. Lava contact must not become more likely: show it.
- Simulation results in seconds (0.35 s per pulse, 0.1 s per ordinary step, or better measured values), old against new, from the 108 starts, the 122 poses (71200, 72400, 74800, 78000) and live081 B_Combat07 poses around 12893, 13302, 15188 and 16388. Any start that worked before and fails now must be explained, and fixed if it is a real loss.
- Replay of live080 and live081 Asphodel visits: share of movement decisions that are pulses, old and new. Tartarus and Fury decisions unchanged.
- Tests that fail without the change. Relevant test files and pyflakes clean.
- Commit on `fix/123-asphodel-walk` only. Live behaviour is untested until a live run: say so.
## Report
(owner fills in)
