# 123: Walk at full speed in Asphodel unless the lava edge is close
Status: DONE (merged; live check in live082)
Owner: Claude (lead; Codex ran out of usage before starting)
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
### Change
`LavaView.open_walk` accepts an ordinary step only if the whole 105-unit guard segment is clear of walls, pits, lava (with the walking clearance) and hazard zones. `CombatApproach.move` and `_island_reposition` use a pulse only when it refuses. The navigator checks it again against the scene at input time and stops for one decision if it fails. This is 108's `1becf13` with a looser turn rule (a waypoint more than 50 units away, not 105) and the reposition case added.

### Simulated time to a close swing
Frozen enemies, 18 units and 0.35 s per pulse, 53 units and 0.1 s per step, 120 s limit (`runtime/analysis/123/sim.py`, git-ignored). Old is fix/122-spawner 5dabe60.

| Pose | Old | New |
| --- | ---: | ---: |
| live080 B_Combat02 71200 | not in 120 s | 78.9 s |
| live080 B_Combat02 72400 | not in 120 s | not in 120 s |
| live080 B_Combat02 74800 | 76.1 s | 61.5 s |
| live080 B_Combat02 78000 | not in 120 s | not in 120 s |
| live081 B_Combat07 12893 | 24.2 s | 17.1 s |
| live081 B_Combat07 13302 | 59.4 s | 22.6 s |
| live081 B_Combat07 15188 | 32.1 s | 12.4 s |
| live081 B_Combat07 16388 | 29.2 s | 9.6 s |
| live076 B_Combat03 98365 | 20.4 s | 7.4 s |
| live076 B_Combat03 99090 | 9.4 s | 8.8 s |
| live076 B_Combat03 99716 | 56.2 s | 6.8 s |
| live076 B_Combat03 101346 | 14.5 s | 7.5 s |
| live076 B_Combat03 102886 | 52.7 s | 11.2 s |
| live076 B_Combat03 104437 | 3.7 s | 3.7 s |
| live076 B_Combat03 106000 | 1.6 s | 1.6 s |

No start that worked before fails now. The two that fail failed before too. No simulated step ended in lava on either version; the simulation has no overshoot or knockback, so that is weak evidence, and the guard segment is the real protection.

### Replay
Recorded movement fed back, Asphodel moves without a dash. live080 to frame 75000: pulses 1,414 of 2,573 (55%) before, 204 of 2,573 (8%) after. live081 to frame 17000: 461 of 887 (52%) before, 164 of 888 (18%) after. All 23,001 Tartarus and Fury decisions are identical.

### Open
- Not run live. Watch lava contacts per Asphodel room and the creeping share.
- 122's limits count decisions, which now pass faster on open ground: 400 without progress is nearer 40 s than 140 s. The simulated crossings still finish.
- Poses 72400 and 78000 still fail.

### Claude review of 2b63d86: approve, safe to run live
- Measured in live080 and live081: a held step travels a median 65 to 71 units before the next input takes hold, p99 up to 92, inside the 105-unit guard. 3 of 1,331 went past it (116, 176, 192 units), all after slow decisions of 0.17 to 0.35 s.
- Its simulation with motion error: 0 lava entries at normal decision timing for old and new; with 10% slow decisions (about 50 times the live rate) 1 for old and 8 for new. So slow decisions are the remaining risk.
- Its finding that the input-time recheck had no working test is fixed: the test now fails with the recheck disabled.
- Open: release the key when a decision overruns; count 122's limits in game time.

### Grok review of 2b63d86: request changes, taken
- Finding: a held step stays down through the next decision, so a slow one carries the hero past the 105 units that were checked. The Claude reviewer measured the same thing (3 of 1,331 steps, up to 192 units) and called it acceptable; the disagreement is settled by removing the cause.
- Tried first: 160 or 200 dry units ahead. Safer, but it lost the crossing from 74800 and made several others slower, so it was dropped.
- Now an island walk is a timed press: the key goes up after 0.1 s of game time whatever the next decision takes. `timed_pulse_reach(0.1, 1)` is 98.7 units at the fastest walk, inside the 105-unit check. Unlike a bank pulse it does not wait for the hero to settle, so the next step can follow at once.
- Cost: the key is up while the next decision is made (usually a few ms), so steps may be a little shorter than the 53 units simulated. To measure live.
- `run_baseline.py` now passes the two flags this needs.
