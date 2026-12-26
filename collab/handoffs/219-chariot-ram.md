# 219: dash through the Chariot's ram, not away from it
Status: IN PROGRESS (built; in review)
Owner: Claude (lead)
## Goal
Fewer hits by `ChariotRam`, after the hoplite spears (217) the costliest attack in Elysium: 17 hits and 301 HP in six sessions (7.6% of the damage there).
## Context
- **Recorded rams** (`runtime/analysis/218/ramstat.py`, `ramdash.py`; live085b to live110): 55 started running, 21 hit, 357 HP. 10 of the 21 hits followed a dash made while it ran, mostly at 210 to 300 away and across or away from it; the hit came later, with the dash recharging. He made only two dashes towards a running Chariot, both from more than 300 away.
- **The game** (`EnemyData.lua:3144`, `EnemyAI.lua:2127`, `EnemyWeapons.sjson`): 0.5 s of pose, then up to 2 s of running that ends once it is within `RamDistance` 80 of him; then it stands for 2 s (`RamRecoverTime`). Measured: 850 a second, up to 283 degrees a second. The box reaches 20 to 160 ahead and 80 to each side, for 0.04 s.
- **The dash**: invulnerable and without unit collision for 0.24 s (`RushWeaponInvulnerable`); it starts 0.052 s after the decision (median of 1,232 dashes; 95% within 0.11 s). 39 of 40 dashes aimed at an enemy 60 to 200 away ended beyond it.
## The change (`_chariot_escape`)
- No dash before the ram can reach him within one decision and 0.15 s (from about 320 away), and none at a Chariot that faces elsewhere. Until then he walks as before.
- Then the dash whose line passes closest to the Chariot's middle, if its floor, landing, traps and other Chariots allow it; the dash across as before if not. The checks against other drawn attacks (`check_ram`) stay.
- It uses the drawn pose, its age, places and facings only.
## Checks
- **Simulation** (`runtime/analysis/219/sim.py`: the real policy against one ram with the numbers above, 250 starts, in the open and between walls): hits 1.00 and 0.84 before, 0.02 and 0.02 now. It is harsher than the game (38% hit there), so only the comparison counts.
- **If the model is off** (`robust.py`, before / now, open): dash 0.12 s after the decision 1.00 / 0.37; ram ends only within 40: 1.00 / 0.33; never ends early 1.00 / 0.65; box 160 ahead 1.00 / 0.18; decisions 0.1 to 0.2 s apart 1.00 / 0.10. Never worse than before.
- **Replay** of the 17 hits of live101, live107, live108 and live110 (his moves as logged, so his way after the first dash is not the new one): 16 now have a dash in the second before the hit (10 before).
## Live check
Hits a running ram: 0.38 before (21 of 55). Pass at 0.15 or less over 20 rams; revert at 0.40 or more over 15.
## Report
