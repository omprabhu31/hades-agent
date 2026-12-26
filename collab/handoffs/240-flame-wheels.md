# 240: Flame Wheels that run into him
Status: DONE (live check open)
Owner: Codex
## Goal
In Elysium, Flame Wheels (`ChariotSuicide`, `ChariotSuicideElite`) no longer reach him and explode: he dashes through the run as it arrives, steps out of the blast, or breaks the wheel from outside the blast.
## Context
- live107 to live113: 16 blast hits, 160 HP; 13 of them in live113, in the two rooms where he died (C_Combat11, C_Combat05). In 14 of the 16 the wheel ran into him and exploded on arrival; only 2 followed his own blow. 54 wheels were gone in all, 19 of them with a hit (`runtime/analysis/240/wheel.py LIVE...`, run from the main checkout).
- Game facts (EnemyData.lua, WeaponData.lua and the .sjson files; check them): 60 HP; the pose `SuicideChariotAttackCharge` is drawn for 0.5 s; then it chases for up to 6 s at 200 (elite 250) + 450 units a second, turning 520 degrees a second; the AI stops the chase within 10 units, and the armed collision weapon can detonate farther out. The blast `ChariotRamDeathWeapon` does 10 damage 0.02 s after its death, on an ellipse of 198 by 110, also when he breaks it close by.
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
The branch includes origin/main through `deb75ea4`, merged in `fdbda284`. The wheel guard treats a late pose or visible sprint as an active chase, and allows a swing from outside the blast if consecutive sights show a posed wheel held at a wall. Generic stall recovery gives way to it. Real Chariot rams, ballista walks and the arrow, spear and orb guards keep priority. Dash candidates check bolt and hoplite lines at every landing fraction, prefer a landing clear of the next Longspear attack, and consider sideways and outward headings when the forward dash is blocked. If no dash fits, the guard looks for a walk that improves clearance or ends outside the blast. A blocked escape inside the blast releases a rooting attack.

The lead's measurements across live107–live113 give median running speeds of 592 units/s for normal wheels and 639 units/s for elites. For the 14 blasts without a finishing blow from the hero, the last visible separation was 32–140 units, median 81. A head-on wheel covers about 20 units in the last 0.035 s. The policy uses the measured running speeds and retains the lead's 100-unit contact estimate. The 10-unit AI stop and the 160-unit forward extent of the armed weapon's collision shape bound two different game mechanisms.

### Simulation

`runtime/analysis/240/sim.py ROOT 96` with `TRIGGER=35`, `60` and `90` compared main at `deb75ea4`, the pre-review fixes baseline at `fdbda284` with a 100-unit policy estimate, and this revision. Entries read **main / pre-fix / revised**. Each row uses 96 matched seeded starts with alternating open and boxed arenas and the real heuristic and Unstick. The simulator assumes a radial collision trigger, nominal 650/700 units/s chase speed, 520°/s turning, 540 units/s walking, and a 400-unit dash over 0.21 s with a 0.052 s delay, 0.24 s protection and 0.85 s recharge. It uses a 5 ms physics step, a 0.02 s blast delay and a 12 s time cap. Sword impacts have a fixed cone, damage and root. Cast ammo is zero. The model omits hitstun, knockback, boons, competing attacks and live geometry.

#### Trigger distance 35

| Wheel | Decision (s) | Wheels | Hits per wheels | Mean swings landed | Mean time (s) |
|---|---:|---:|---|---|---|
| Normal | 0.105 | 1 | 96/96 / 22/96 / 21/96 | 0.49 / 0.54 / 0.54 | 3.063 / 1.062 / 1.052 |
| Normal | 0.105 | 2 | 189/192 / 95/192 / 97/192 | 1.03 / 1.08 / 1.08 | 3.671 / 1.977 / 2.044 |
| Normal | 0.105 | 3 | 280/288 / 196/288 / 189/288 | 1.40 / 1.27 / 1.25 | 4.081 / 2.874 / 2.861 |
| Normal | 0.15 | 1 | 96/96 / 9/96 / 9/96 | 0.41 / 0.42 / 0.42 | 3.426 / 1.663 / 1.676 |
| Normal | 0.15 | 2 | 188/192 / 77/192 / 73/192 | 1.02 / 0.96 / 0.90 | 4.104 / 3.205 / 3.074 |
| Normal | 0.15 | 3 | 281/288 / 155/288 / 163/288 | 1.58 / 1.65 / 1.65 | 4.549 / 4.344 / 4.550 |
| Elite | 0.105 | 1 | 96/96 / 22/96 / 23/96 | 0.45 / 0.53 / 0.54 | 2.462 / 1.045 / 1.058 |
| Elite | 0.105 | 2 | 189/192 / 119/192 / 125/192 | 0.88 / 1.06 / 1.08 | 3.158 / 2.065 / 2.070 |
| Elite | 0.105 | 3 | 284/288 / 223/288 / 222/288 | 1.23 / 1.22 / 1.23 | 3.561 / 2.763 / 2.765 |
| Elite | 0.15 | 1 | 96/96 / 25/96 / 26/96 | 0.36 / 0.42 / 0.42 | 2.701 / 1.337 / 1.349 |
| Elite | 0.15 | 2 | 187/192 / 115/192 / 105/192 | 0.81 / 0.98 / 0.99 | 3.399 / 3.191 / 2.981 |
| Elite | 0.15 | 3 | 282/288 / 186/288 / 181/288 | 1.14 / 1.33 / 1.39 | 3.748 / 3.975 / 3.938 |

#### Trigger distance 60

| Wheel | Decision (s) | Wheels | Hits per wheels | Mean swings landed | Mean time (s) |
|---|---:|---:|---|---|---|
| Normal | 0.105 | 1 | 96/96 / 4/96 / 3/96 | 0.49 / 0.54 / 0.54 | 2.967 / 0.897 / 0.887 |
| Normal | 0.105 | 2 | 187/192 / 79/192 / 76/192 | 1.03 / 1.08 / 1.08 | 3.641 / 1.801 / 1.835 |
| Normal | 0.105 | 3 | 276/288 / 180/288 / 171/288 | 1.45 / 1.27 / 1.25 | 4.083 / 2.616 / 2.546 |
| Normal | 0.15 | 1 | 96/96 / 2/96 / 2/96 | 0.41 / 0.42 / 0.42 | 3.290 / 0.973 / 1.032 |
| Normal | 0.15 | 2 | 182/192 / 73/192 / 67/192 | 1.07 / 0.88 / 0.80 | 4.087 / 2.561 / 2.386 |
| Normal | 0.15 | 3 | 273/288 / 154/288 / 164/288 | 1.51 / 1.34 / 1.07 | 4.459 / 3.533 / 3.281 |
| Elite | 0.105 | 1 | 96/96 / 4/96 / 5/96 | 0.45 / 0.53 / 0.54 | 2.383 / 0.897 / 0.909 |
| Elite | 0.105 | 2 | 185/192 / 97/192 / 100/192 | 0.83 / 1.06 / 1.08 | 3.128 / 1.914 / 1.923 |
| Elite | 0.105 | 3 | 280/288 / 206/288 / 201/288 | 1.23 / 1.22 / 1.23 | 3.500 / 2.463 / 2.458 |
| Elite | 0.15 | 1 | 96/96 / 4/96 / 5/96 | 0.36 / 0.42 / 0.42 | 2.597 / 1.011 / 1.021 |
| Elite | 0.15 | 2 | 181/192 / 96/192 / 90/192 | 0.73 / 0.82 / 0.83 | 3.319 / 2.522 / 2.352 |
| Elite | 0.15 | 3 | 274/288 / 172/288 / 161/288 | 1.14 / 1.00 / 0.93 | 3.756 / 3.056 / 2.877 |

#### Trigger distance 90

| Wheel | Decision (s) | Wheels | Hits per wheels | Mean swings landed | Mean time (s) |
|---|---:|---:|---|---|---|
| Normal | 0.105 | 1 | 96/96 / 4/96 / 3/96 | 0.47 / 0.54 / 0.54 | 2.792 / 0.884 / 0.875 |
| Normal | 0.105 | 2 | 187/192 / 76/192 / 75/192 | 0.99 / 1.08 / 1.08 | 3.507 / 1.714 / 1.754 |
| Normal | 0.105 | 3 | 273/288 / 173/288 / 166/288 | 1.45 / 1.27 / 1.25 | 4.074 / 2.363 / 2.286 |
| Normal | 0.15 | 1 | 95/96 / 1/96 / 3/96 | 0.36 / 0.42 / 0.42 | 3.102 / 0.934 / 0.925 |
| Normal | 0.15 | 2 | 174/192 / 77/192 / 70/192 | 0.94 / 0.80 / 0.80 | 3.866 / 1.989 / 1.940 |
| Normal | 0.15 | 3 | 265/288 / 139/288 / 139/288 | 1.40 / 1.02 / 0.95 | 4.297 / 2.708 / 2.527 |
| Elite | 0.105 | 1 | 96/96 / 4/96 / 5/96 | 0.45 / 0.53 / 0.54 | 2.260 / 0.879 / 0.889 |
| Elite | 0.105 | 2 | 181/192 / 95/192 / 96/192 | 0.83 / 1.06 / 1.08 | 2.955 / 1.811 / 1.824 |
| Elite | 0.105 | 3 | 275/288 / 200/288 / 192/288 | 1.15 / 1.22 / 1.23 | 3.430 / 2.322 / 2.251 |
| Elite | 0.15 | 1 | 94/96 / 6/96 / 6/96 | 0.36 / 0.42 / 0.42 | 2.457 / 0.938 / 0.941 |
| Elite | 0.15 | 2 | 176/192 / 84/192 / 85/192 | 0.66 / 0.78 / 0.79 | 3.112 / 1.990 / 1.913 |
| Elite | 0.15 | 3 | 268/288 / 169/288 / 165/288 | 1.04 / 0.92 / 0.93 | 3.558 / 2.506 / 2.414 |

At triggers 60 and 90, all simulated wheels were cleared. At trigger 35, the revised policy left one elite wheel alive at the cap in a three-wheel fight at 0.15 s cadence. The review fixes reduced hits in every two- and three-wheel group pooled across kind and cadence. The revised single-wheel groups took one extra hit at 35 and 60 and two more at 90. The baseline main rates exceed the live rate of 19 wheel disappearances associated with a hit out of 54. The multi-wheel rates make the live check material.

### Re-check and end (lead)

Codex ran out of usage before it could commit; the lead checked and committed its tree (`981b777e`). The Claude reviewer re-checked it: merge after fixes. The lead made these three, each with a test, not re-reviewed:

- Around a leap no forward heading is often clear at every length of the dash; the dash now takes the one with the fewest landings under it (in the reviewer's 300 scenes, landings under the leap at 400 units fall from 150 to 28).
- A wheel that his own blow throws back is fast too, but goes away from him: no sprint.
- In the first moment of a run the last sight is still of the wind-up: not a wheel that is held up.

Accepted as it is: a wheel held up close by that then breaks loose can catch him in the swing that the rule allows (reviewer's worst case, every wheel breaking loose: 139 hits against 107 in 200 fights). Watch for it live.

- The tables above show the final revision. Suite in four parts: 1,013; 1,261; 1,144; 1,146 passed (10 skipped, 1 xfailed). Pyflakes clean on `scripts` and `agent`.
- Replay of `981b777e` against main at `deb75ea4`: 30 of 34,162 decisions differ in live112 and 402 of 34,581 in live113, all in Elysium.

### Mapped replay of the merged policy

`runtime/analysis/240/replay.py ROOT LIVE...` uses the 233 applied-input replay method with the same maps and trails for main at `deb75ea4` and the integrated wheel policy at `c00d1219`. It reconstructs the shot view and feeds back the recorded controls. The live107 pass covers Elysium only. Changes are classified by the first differing field.

| Run | Decisions | Changed | Movement / button / aim | Changes outside wheel visits | Changed visits (depth, count) |
|---|---:|---:|---:|---:|---|
| live107 | 3,489 | 125 | 122 / 3 / 0 | 0 | C_Combat01 (28, 25), C_Combat02 (30, 100) |
| live112 | 34,162 | 30 | 30 / 0 / 0 | 0 | C_Combat03 (27, 30) |
| live113 | 34,581 | 402 | 386 / 15 / 1 | 0 | C_Combat05 (27, 32), C_Combat05 (29, 201), C_Combat11 (29, 169) |

Each sequence shows the decisions in the final 0.6 s before the logged hit. The number is seconds before impact. W is walk, D is dash, ᵂ marks a wheel-guard choice and † marks a ballista choice.

| Run | Room | Hit (game s) | Decisions before impact |
|---|---|---:|---|
| live107 | C_Combat02 | 5243.19 | 0.558 W Nᵂ · 0.446 W Nᵂ · 0.343 W NEᵂ · 0.240 W Eᵂ · 0.131 D Nᵂ · 0.027 W Eᵂ |
| live112 | C_Combat03 | 1449.09 | 0.534 W S · 0.432 D Eᵂ · 0.324 W NWᵂ · 0.223 W Wᵂ · 0.114 W SWᵂ · 0.013 W NWᵂ |
| live112 | C_Combat03 | 1450.24 | 0.533 W E · 0.425 W E · 0.306 W NW · 0.198 D NEᵂ · 0.098 W Sᵂ |
| live113 | C_Combat11 | 1903.86 | 0.492 W E · 0.392 W SE · 0.283 D Sᵂ · 0.180 W Nᵂ · 0.065 W Nᵂ |
| live113 | C_Combat11 | 1906.96 | 0.511 W Sᵂ · 0.408 W Sᵂ · 0.292 D NWᵂ · 0.186 W Sᵂ · 0.081 W Sᵂ |
| live113 | C_Combat11 | 1909.31 | 0.519 W W · 0.409 W NW · 0.293 W NEᵂ · 0.183 W Wᵂ · 0.069 D NEᵂ |
| live113 | C_Combat11 | 1932.12 | 0.592 W SE · 0.485 W NE · 0.375 W NE · 0.274 W NE · 0.158 D Eᵂ · 0.054 W Nᵂ |
| live113 | C_Combat11 | 1938.88 | 0.556 W Nᵂ · 0.455 W Nᵂ · 0.355 W Nᵂ · 0.236 W Nᵂ · 0.128 W Nᵂ · 0.019 W W |
| live113 | C_Combat05 | 4676.85 | 0.559 W NWᵂ · 0.456 W Wᵂ · 0.348 W SWᵂ · 0.229 D Eᵂ · 0.126 W Sᵂ · 0.023 W Sᵂ |
| live113 | C_Combat05 | 4685.05 | 0.587 W SW† · 0.485 W SW† · 0.382 W SW† · 0.271 W SW† · 0.169 W SW† · 0.065 W SW† |
| live113 | C_Combat05 | 4693.68 | 0.536 W NW · 0.434 W NW · 0.332 W N · 0.222 W NEᵂ · 0.111 W N · 0.008 W NW |
| live113 | C_Combat05 | 4696.85 | 0.570 W Nᵂ · 0.467 D NEᵂ · 0.365 W Nᵂ · 0.261 W Nᵂ · 0.159 W Nᵂ · 0.056 W Nᵂ |
| live113 | C_Combat05 | 4723.30 | 0.584 W NW · 0.481 W SW · 0.378 W SW · 0.276 W W · 0.174 W N · 0.070 D NW |
| live113 | C_Combat05 | 4727.20 | 0.584 W NW · 0.466 D NWᵂ · 0.355 W Eᵂ · 0.237 W NEᵂ · 0.128 W N · 0.019 W NW |
| live113 | C_Combat05 | 4730.14 | 0.522 W N · 0.410 hold · 0.308 W N · 0.199 W N · 0.097 W NE |
| live113 | C_Combat05 | 4730.31 | 0.581 hold · 0.478 W N · 0.369 W N · 0.267 W NE · 0.155 W N · 0.039 D NW |

The replay proposed a wheel dash within the modelled 0.052–0.292 s protection window at 7 of the 16 recorded hits. Positions and controls after each proposal still come from the logs. The replay cannot establish whether those dashes would have prevented damage. The 20-wheel live check remains open.
