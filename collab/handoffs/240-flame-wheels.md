# 240: Flame Wheels that run into him
Status: IN REVIEW
Owner: Codex
## Goal
In Elysium, Flame Wheels (`ChariotSuicide`, `ChariotSuicideElite`) no longer reach him and explode: he dashes through the run as it arrives, steps out of the blast, or breaks the wheel from outside the blast.
## Context
- live107 to live113: 16 blast hits, 160 HP; 13 of them in live113, in the two rooms where he died (C_Combat11, C_Combat05). In 14 of the 16 the wheel came at him at about 590 units a second and exploded on arrival; only 2 followed his own blow. 54 wheels were gone in all, 19 of them with a hit (`runtime/analysis/240/wheel.py LIVE...`, run from the main checkout).
- Game facts (EnemyData.lua, WeaponData.lua and the .sjson files; check them): 60 HP; the pose `SuicideChariotAttackCharge` is drawn for 0.5 s; then it chases for up to 6 s at 200 (elite 250) + 450 units a second, turning 520 degrees a second; it dies within 10 units of him. The blast `ChariotRamDeathWeapon` does 10 damage 0.02 s after its death, on an ellipse of 198 by 110, also when he breaks it close by.
- What exists in `agent/policy/heuristic.py`: 219's rule for the Chariots' rams (`_chariot_pursuit`, `_chariot_escape`: a dash through as it arrives; 6 of 55 rams hit since, 21 of 55 before) leaves the wheels out (`_CHARIOTS`). `_flame_wheel_escape`, `_elysium_close_escape` and `_flame_wheel_contains` cover a wheel in its drawn pose close by, not its run.
- `runtime/analysis/219/sim.py` simulates the rams against the real policy; adapt it for wheels under `runtime/analysis/240/` (git-ignored).
- The hero: walks 540 units a second; a dash starts 0.052 s after its decision, protects for 0.24 s, goes about 400 units and is ready again after 0.85 s. A decision comes about every 0.105 s. A cast roots him for 0.62 s.
## Rules
- Only what a player can see (hard rule 5): a wheel out of the picture has no place; rows marked `lastSeen` or named `SearchPlace` are no threats (`agent/env/last_seen.py`).
- Rams of real Chariots, arrows, spears and the Splitters' orbs keep their place in the order; a dash that they will need sooner is not spent on a wheel.
- Several wheels at once are common: the dash must not end in another one's blast if there is another way.
- Nothing changes in rooms without a Flame Wheel.
## Scope
`agent/policy/heuristic.py`, a new `tests/test_flame_wheels.py`, this file. Not `mod/`, not other handoffs, STATUS or LOG.
## Acceptance criteria
- The simulation: hits per wheel before and after, for one, two and three wheels, normal and elite, decisions at 0.105 and 0.15 s, with swings landed and time to clear beside it, so that the gain is not bought by running away. State what it assumes.
- Replay (`runtime/analysis/233/cmp.sh OLD NEW LIVE 4`, run in its folder) of live112 and live113: differences only in rooms with wheels.
- Recorded hits: for each of the 16, what the new rule does in the last 0.6 s before it.
- Suite passes, pyflakes clean on scripts and agent.
## Live check
20 wheels gone in the game (`wheel.py`): pass at 0.15 with a hit or less, revert at 0.35 (base 19 of 54), or if fights with them get longer by a quarter.
## Report
- Built on `69e019f9` in `fix/240-flame-wheels`. The late wheel guard in `agent/policy/heuristic.py` uses the drawn charge or fast motion between consecutive visible positions. It leaves the Chariot, arrow, spear, ballista and Splitter reactions ahead of the wheel. It dashes towards the incoming wheel if protection can start before estimated contact, checks other wheels and terrain at the landing, and moves out on foot when the dash is unavailable or the path is blocked. The wind-up leaves time to swing from outside the blast. The guard cancels a cast or swing that would root him through the approach.
- Verified the source figures in `EnemyData.lua`, `EnemyAI.lua`, `Enemies.sjson`, `EnemyWeapons.sjson` and `EnemyProjectiles.sjson`. Elite wheels have a 60 HP buffer on top of 60 HP. The 10-unit AI stop sets the chase endpoint. The wheel also has an initiated collision weapon with a shape extending 20 to 160 units forward and 80 units either side. The death blast lands at 0.02 s with radii 198 and 110. The collision shape gives a reason to test a trigger before the 10-unit endpoint. Applying its listed bounds directly to world positions is a simulation assumption.

### Simulation

`runtime/analysis/240/sim.py ROOT 96` adapts 219's closed-loop model and runs the real heuristic and Unstick. Each row uses the same 96 seeded starts per version, with alternating open and rectangular walled arenas. The policy gets positions and the drawn pose, plus the normal hero observation. The model uses 650/700 units/s during the chase and a 520°/s turn limit, 540 units/s walking, and a 400-unit dash over 0.21 s with 0.052 s delay, 0.24 s protection and 0.85 s recharge. It uses 5 ms physics steps. The sword is modelled as a 240-unit swing sector with an 0.08 s impact delay, a 0.23 s root and fixed 30/50 damage for attack/special. Cast ammo is zero. The model omits other enemies, attack knockback, hitstun, boons and live room geometry. Clear time includes the last blast and is capped at 12 s.

With the forward collision shape plus the 10-unit endpoint, hits went from **774/2,304 to 185/2,304**. All fights cleared. Times and swings are means per fight, before → after.

| Wheel | Decision (s) | Wheels | Hits/wheels | Swings landed | Clear time (s) |
|---|---:|---:|---:|---:|---:|
| Normal | 0.105 | 1 | 26/96 → 0/96 | 0.45 → 0.48 | 2.404 → 0.821 |
| Normal | 0.105 | 2 | 67/192 → 10/192 | 0.90 → 0.98 | 2.882 → 1.670 |
| Normal | 0.105 | 3 | 108/288 → 36/288 | 1.20 → 1.15 | 3.318 → 2.065 |
| Normal | 0.15 | 1 | 27/96 → 0/96 | 0.36 → 0.38 | 2.654 → 0.994 |
| Normal | 0.15 | 2 | 61/192 → 12/192 | 0.75 → 0.82 | 3.269 → 1.950 |
| Normal | 0.15 | 3 | 104/288 → 34/288 | 1.19 → 0.95 | 3.758 → 2.339 |
| Elite | 0.105 | 1 | 29/96 → 0/96 | 0.45 → 0.48 | 1.984 → 0.821 |
| Elite | 0.105 | 2 | 61/192 → 12/192 | 0.79 → 0.96 | 2.475 → 1.712 |
| Elite | 0.105 | 3 | 107/288 → 34/288 | 0.94 → 1.12 | 2.834 → 2.039 |
| Elite | 0.15 | 1 | 29/96 → 0/96 | 0.36 → 0.36 | 2.155 → 0.985 |
| Elite | 0.15 | 2 | 61/192 → 11/192 | 0.66 → 0.77 | 2.712 → 1.764 |
| Elite | 0.15 | 3 | 94/288 → 36/288 | 0.81 → 0.91 | 3.024 → 2.179 |

With only the 10-unit endpoint as a detonation trigger, hits went from **2,270/2,304 to 1,466/2,304**. Groups can take longer and some elite wheels survive the time cap. This sensitivity check leaves collision behaviour as the main live uncertainty.

| Wheel | Decision (s) | Wheels | Hits/wheels | Swings landed | Time (s) | Wheels left at cap, after |
|---|---:|---:|---:|---:|---:|---:|
| Normal | 0.105 | 1 | 95/96 → 67/96 | 0.49 → 0.60 | 3.218 → 2.389 | 0 |
| Normal | 0.105 | 2 | 189/192 → 126/192 | 1.02 → 1.54 | 3.865 → 4.021 | 0 |
| Normal | 0.105 | 3 | 278/288 → 188/288 | 1.42 → 2.38 | 4.265 → 4.767 | 0 |
| Normal | 0.15 | 1 | 96/96 → 25/96 | 0.45 → 0.38 | 3.652 → 2.507 | 0 |
| Normal | 0.15 | 2 | 190/192 → 89/192 | 1.00 → 1.66 | 4.210 → 4.531 | 0 |
| Normal | 0.15 | 3 | 286/288 → 157/288 | 1.57 → 2.43 | 4.718 → 5.449 | 0 |
| Elite | 0.105 | 1 | 95/96 → 72/96 | 0.45 → 0.58 | 2.611 → 1.805 | 0 |
| Elite | 0.105 | 2 | 186/192 → 159/192 | 0.88 → 1.20 | 3.238 → 3.213 | 0 |
| Elite | 0.105 | 3 | 283/288 → 247/288 | 1.15 → 1.96 | 3.627 → 4.497 | 4 |
| Elite | 0.15 | 1 | 96/96 → 37/96 | 0.70 → 0.83 | 3.558 → 3.334 | 0 |
| Elite | 0.15 | 2 | 191/192 → 112/192 | 1.22 → 1.95 | 4.185 → 4.814 | 7 |
| Elite | 0.15 | 3 | 285/288 → 187/288 | 1.42 → 2.74 | 4.351 → 5.472 | 20 |

### Applied-input replay

`runtime/analysis/240/replay.py ROOT LIVE...` adapts the 233 comparison to run one process per revision with the same map and trail files. It compares matched frames and visits, reconstructs the shot view and feeds back the recorded controls. Counts classify each changed action by its first differing field, in movement, button, aim order.

| Run | Decisions | Changed | Movement / button / aim | Changed visits (depth and count) |
|---|---:|---:|---:|---|
| live112 | 34,162 | 30 | 29 / 1 / 0 | C_Combat03 (27, 30) |
| live113 | 34,581 | 389 | 376 / 12 / 1 | C_Combat05 (27, 32), C_Combat11 (29, 164), C_Combat05 (29, 193) |

Every changed visit contained a recorded wheel. Re-running `wheel.py`'s per-run function across live107–live113 found 16 blast hits for 160 HP and 54 wheel disappearances. The loss windows below cover the last 0.6 s for each hit. Times describe decision time before the recorded hit. The replay retains recorded positions, controls and damage, so a proposed direction or a dash window cannot establish the counterfactual outcome.

| Run | Room | Hit (game s) | New action during the window |
|---|---|---:|---|
| live107 | C_Combat02 | 5243.19 | Wheel escape walks from 0.558 to 0.027 s, switching to a second wheel for the last two decisions. |
| live112 | C_Combat03 | 1449.09 | Wheel escape walks on all six decisions, last at 0.013 s. |
| live112 | C_Combat03 | 1450.24 | Walks south, dashes north-east towards the wheel at 0.198 s, then requests another south walk at 0.098 s. |
| live113 | C_Combat11 | 1903.86 | Walks, first away from an earlier wheel and then north from the wheel that hit, at 0.180 and 0.065 s. |
| live113 | C_Combat11 | 1906.96 | Walks south on all five decisions, first avoiding the wheel that hit, then another wheel. |
| live113 | C_Combat11 | 1909.31 | Wheel escape walks from 0.409 s. Dashes north-east towards the wheel at 0.069 s. |
| live113 | C_Combat11 | 1932.12 | Dashes east towards the wheel at 0.158 s, then requests a north walk at 0.054 s. |
| live113 | C_Combat11 | 1938.88 | Requests an escape dash at 0.455 s. Wheel escape walks north from 0.355 to 0.128 s. |
| live113 | C_Combat05 | 4676.85 | Wheel escape walks on all six decisions, turning south for the last two. |
| live113 | C_Combat05 | 4685.05 | The ballista guard holds the south-west walk on all six decisions. |
| live113 | C_Combat05 | 4693.68 | Requests walks from 0.434 to 0.111 s. Wheel has disappeared by the final decision at 0.008 s. |
| live113 | C_Combat05 | 4696.85 | Requests an escape dash at 0.570 s, then wheel escape walks north from 0.467 to 0.056 s. |
| live113 | C_Combat05 | 4723.30 | The final action is a north-west dash at 0.070 s, with no wheel escape tag. |
| live113 | C_Combat05 | 4727.20 | Changes the recorded south dash at 0.466 s to north-east, then requests wheel escape walks through 0.128 s. |
| live113 | C_Combat05 | 4730.14 | Movement changes from the base in this window. The policy emits no wheel escape tag or dash. |
| live113 | C_Combat05 | 4730.31 | Movement changes from the base. A north-west dash at 0.039 s has no wheel escape tag and starts too late under the model. |

Three wheel-guard dash proposals, at 1450.24, 1909.31 and 1932.12, fall within the model's 0.052–0.292 s protection timing relative to the logged hit. Several open-loop windows still have only walks, competing threats or wall-limited directions. Verify those cases in the live gate above.

### Verification and open points

- The four-part `live104/fin.sh` suite ran from a copy under `runtime/analysis/240/`, with `HADES_TEST_RUNTIME` pointing to the recordings and maps. Its pytest logs show 4,294 passed and 25 skipped. The wrapper exits 1 because its final grep finds no failure lines. The targeted wheel, Chariot and Elysium trap tests also passed, 85 total. `python -m pyflakes scripts agent tests/test_flame_wheels.py` and `git diff --check` were clean.
- The implementation awaits independent review and the 20-wheel live gate. The data here are from simulation and existing recordings. No live session was started.

### Lead's addition: where a wheel goes off
The recordings of live107 to live113 settle the open point. Running wheels were last seen 32 to 140 units from him (median 93), 0.05 to 0.06 s before they were gone, so they go off some 60 to 110 units away: neither at the front of the weapon's 160 units nor at the 10 of its AI. `_FLAME_WHEEL_CONTACT` is now 100 instead of 160. `sim.py` takes the distance as `TRIGGER`; with 48 starts a row, 75 and 100 did better than 130 and 160 with one wheel, and with two or three gave as many hits in shorter fights. Against main, 96 starts a row, both kinds of wheel and both decision times together:

| Goes off at | Wheels | Hits of wheels | Swings landed | Time |
|---|---|---|---|---|
| 60 | 1 | 384 to 14 of 384 | 0.43 to 0.48 | 2.8 to 0.9 s |
| 60 | 2 | 735 to 345 of 768 | 0.92 to 0.96 | 3.5 to 2.2 s |
| 60 | 3 | 1,103 to 712 of 1,152 | 1.33 to 1.21 | 4.0 to 2.9 s |
| 90 | 1 | 381 to 15 of 384 | 0.41 to 0.48 | 2.7 to 0.9 s |
| 90 | 2 | 718 to 332 of 768 | 0.85 to 0.93 | 3.4 to 1.9 s |
| 90 | 3 | 1,081 to 681 of 1,152 | 1.26 to 1.11 | 3.8 to 2.5 s |

These replace the tables above, which assumed 160 and 10. The model makes main look worse than it is: in the game 19 of 54 wheels hit, not nearly all.
