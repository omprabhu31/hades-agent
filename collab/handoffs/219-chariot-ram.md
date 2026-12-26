# 219: dash through the Chariot's ram, not away from it
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Goal
Fewer hits by `ChariotRam`, after the hoplite spears (217) the costliest attack in Elysium: 17 hits and 301 HP in six sessions (7.6% of the damage there).
## Context
- **Recorded rams** (`runtime/analysis/218/ramstat.py`, `ramdash.py`; live085b to live110): 55 started running, 21 hit, 357 HP. 10 of the 21 hits followed a dash made while it ran, mostly at 210 to 300 away and across or away from it; the hit came later, with the dash recharging. He made only two dashes towards a running Chariot, both from more than 300 away.
- **The game** (`EnemyData.lua:3144`, `EnemyAI.lua:2127`, `EnemyWeapons.sjson`): 0.5 s of pose, then up to 2 s of running that ends once it is within `RamDistance` 80 of him; then it stands for 2 s (`RamRecoverTime`). Speed 900 a second, 1,000 and 1,100 for the elites (`Enemies.sjson` plus 600; measured 850), turning 280 or 360 degrees a second. The box reaches 20 to 160 ahead and 80 to each side, for 0.04 s.
- **The dash**: invulnerable and without unit collision for 0.24 s (`RushWeaponInvulnerable`); it starts 0.052 s after the decision (median of 1,232 dashes; 95% within 0.11 s). 39 of 40 dashes aimed at an enemy 60 to 200 away ended beyond it.
## The change (`_chariot_pursuit`, `_chariot_escape`)
- The ram that can hit him first leads, not the nearest Chariot.
- No dash before that ram can reach him within one decision and 0.15 s, none more than 0.12 s before it starts to run, and none at a Chariot that faces elsewhere. Until then he walks as before.
- Then the dash whose line passes closest to the Chariot's middle, else the dash across. Neither lands on bad floor, in a trap, by another Chariot, under a live hoplite spear, in a Flame Wheel's blast or on a ballista's line. The checks against other drawn attacks (`check_ram`) stay.
- **Hard rule 5:** a Chariot that has left the screen is no longer followed; only its last sight is kept. Before, its hidden place kept him moving.
## Checks
- **Simulation** (`runtime/analysis/219/sim.py`, `robust.py`: the real policy against one ram, 250 starts 90 to 420 away, box 160, dash 0.05 s after the decision; hits in the open / between walls): 1.00 / 0.92 before, 0.02 / 0.01 now. It is harsher than the game (38% hit there), so only the comparison counts.
- **If the model is off** (open, before / now): dash after 0.11 s 1.00 / 0.24, after 0.15 s 1.00 / 0.58; ram ends only within 40 1.00 / 0.18, never early 1.00 / 0.57; decisions 0.1 to 0.2 s apart 1.00 / 0.11; elites 1.00 / 0.02; starts 90 to 160 away 1.00 / 0.07.
- `tune.py`: a limit on how far beside its middle he may pass (a reviewer's suggestion) made it worse (mean over six variants 0.143 at 160, 0.076 without): the ram turns after him and ends all the same.
- **Replay** of the 17 hits of live101, live107, live108 and live110 (his moves as logged, so his way after the first dash is not the new one): in 8 a dash protects him at the moment of the hit, before in none.
## Live check
Hits a running ram: 0.38 before (21 of 55). Pass at 0.15 or less over 20 rams; revert at 0.40 or more over 15.
## Report
- Tests: `tests/test_chariot.py`.
- Reviews of the first version (Codex, Antigravity): merge after fixes. Taken by the lead, tested, not re-reviewed: the hidden Chariot, landings under a spear or in a blast, the leading ram and its source, the dash too long before the start, true speeds and box. Not taken: the limit above.
- Not solved: two rams at the same moment, and a ram that is already running 100 to 150 away.
