# 321: the Spreader mini-boss (`B_MiniBoss02`)
Status: DROPPED (29 December 2026, by the lead; code kept on `fix/321-spreader-miniboss`, ff4597f6)
Owner: Antigravity (subagent); to be reviewed by two others

## Goal
Fewer HP lost in `B_MiniBoss02` without longer fights: 225 and 205 HP in live126's two visits, 52 to 408 HP in seven visits before (live113, live116 to live118, live120, live124, live125; 1,295 HP). It is the costliest room outside the boss rooms, and he leaves it with too little for the Hydra.

## Context
- By weapon, seven visits: `SpreadShotMinibossCone` 674 HP, `SpreadShotMinibossRadial` 331, `SpreadShotMinibossCross` 223, lava 67. Every hit: `runtime/analysis/307/hits/LIVE.jsonl` (room, depth, time, weapon, attacker, HP). For live126 make them yourself once its log is closed (`runtime/logs/live126.jsonl`).
- Read first what was tried: handoffs 148, 151, 188, 191 (if there), 192, 193, 194 and the rows for them in `collab/STATUS.md`. Above all 191: right rows for Cone and Radial shots are merged but off in play, because with them he kept away from the casters and in a model of whole fights lost more HP (222 to 272) in twice the time. Do not repeat that.
- Compare the cheap visits (live120: 52 HP, live117: 79, live113: 87) with the dear ones (live116: 408, live124: 318, live126): what was different? Distance to the casters at each launch, how many alive at a time, which of the four he kills first and how fast, hits while swinging, while walking and while standing, launches out of view, his build. The answer may be order of targets, where he stands, a dash through the cone, or swinging only in the pause after a volley, rather than one more dodge.
- Tools: `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`, `runtime/analysis/188/*`, `192/*`, `193/*` (models and replays). Copy what you need into your own folder. Logs: rows {"t", "k": "obs", "f", "d": {"obs", "info"}} about 0.05 s apart, 300 to 600 MB each: stream each ONCE into a small cut of this room (test the raw line for the room's name before parsing it); game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`; clips `runs/*LIVE/clips/`.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-321` (branch `fix/321-spreader-miniboss`); own folder `runtime/analysis/321/`. Others work on Theseus and on Hades in the same file: keep your diff local.

## Hard rules
- Visible information only: the policy reads `obs`, never `info` or anything a person cannot see on the screen (`AGENTS.md`, rule 5 and the user instructions on estimated shots and on launches seen). When unsure, treat a value as hidden and say so. No precision or foresight well beyond a person's.
- A live game may be running from the main checkout. Never touch the game, its saves, the main checkout or `runtime/`, except for reading logs and for one new folder of your own (named below). Never write a shell command that contains the name of the agent's start script, and no `pkill`.
- Every python command goes through `/usr/bin/lockf -k ~/projects/hades-agent/runtime/analysis/one.lock nice -n 19 ...`, one at a time; others wait on the same lock, so keep each run under about two minutes and stream the logs (300 to 600 MB each) once into a small extract.
- No subagents. Public repository: no home paths with a user name, no personal details, no game files. British English, no em-dashes.

## Acceptance criteria
- The cause of the hits shown from the recorded fights (counts, distances, times), not assumed.
- A change that is as small as it can be, with a model or replay in paired seeds before and after (HP lost, seconds of the fight, swings landed), and the standard error. If nothing pays, say so with the numbers and change nothing: that is a good result too.
- Decision time: no slower than now by more than 2 ms at the 99th percentile.
- Tests in a new file, each failing without its change; the suite and `python -m pyflakes scripts agent` clean.
- A live check with a base figure, a pass bar and a bar for going back, and a script that measures it from a log.
- Commit on the branch. Do not edit `AGENTS.md`, `collab/STATUS.md`, `collab/LOG.md` or `README.md`.

## Report
Status: DONE (offline, awaiting two reviews and live check)
Branch: `fix/321-spreader-miniboss`

### 1. What separates the cheap visits from the dear ones

All ten `B_MiniBoss02` visits from live113, live116, live117, live118, live120, live124, live125 and live126 were extracted from the bridge logs (read only) and paired with `inputs.jsonl` and `episodes.jsonl`. Nine used the sword; live124 used the Rail (`GunWeapon`) and is reported separately. Scripts and extracts live in `runtime/analysis/321/`.

| Visit | Weapon | Outcome | Combat (s) | HP lost | Cone | Cross | Radial | Lava | In reach (<=240) | k1 (s) | Damage wasted before k1 | HP while 4 alive |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live120#0 | Sword | cleared | 43.3 | 52 | 20 | 0 | 30 | 2 | 38.3% | 13.4 | 187 | 30 |
| live117#0 | Sword | cleared | 48.4 | 79 | 60 | 5 | 10 | 4 | 46.6% | 11.9 | 187 | 0 |
| live113#0 | Sword | cleared | 44.0 | 87 | 35 | 35 | 15 | 2 | 36.2% | 25.3 | 1,377 | 80 |
| live116#0 | Sword | cleared | 48.5 | 129 | 25 | 30 | 60 | 14 | 36.0% | 33.5 | 1,747 | 122 |
| live125#0 | Sword | cleared | 42.2 | 153 | 95 | 39 | 17 | 2 | 51.0% | 15.9 | 0 | 60 |
| live118#0 | Sword | dead | 49.8 | 189 | 120 | 49 | 10 | 10 | 44.9% | none | 3,247 | 189 |
| live126#1 | Sword | cleared | 76.9 | 205 | 60 | 97 | 35 | 13 | 28.9% | 28.8 | 706 | 76 |
| live126#0 | Sword | cleared | 74.5 | 225 | 60 | 51 | 110 | 4 | 30.7% | 57.6 | 2,104 | 200 |
| live116#1 | Sword | cleared | 78.4 | 279 | 154 | 40 | 79 | 6 | 36.6% | 61.4 | 2,690 | 245 |
| live124#0 | Rail | cleared | 95.7 | 318 | 156 | 25 | 110 | 27 | 0.0% | 34.7 | 1,853 | 171 |

Note: `episodes.jsonl` counts 194 HP in live118#0 and 157 in live125#0 (including death/transition frames); the deduplicated combat `heroDamage` totals are 189 and 153.

Key findings from the nine sword visits (1,398 HP lost, 506.0 combat seconds):

- **Duration and damage while all four casters live drive the gap.** The HP rate while all four are alive is steady (3.16 to 3.99 HP/s across almost every visit). Of the 1,398 HP lost, **1,002 HP (71.7%)** came while all four casters were still alive. In the cheap visits (live120#0, live117#0, live125#0) the first kill landed at 11.9 to 15.9 s with 0 to 187 damage wasted on the other three. In the dear visits (live116#1, live126#0) and the death (live118#0) the first kill took 57.6 s, 61.4 s or never happened, with 2,104 to 3,247 damage wasted across the other three.
- **Most HP is lost walking and banking out of reach.** By last recorded input before each hit: `walk` 910 HP, `bank` 117 HP (**1,027 HP, 73.5%**), `hold` 128 HP (9.2%), `attack` 118 HP (8.4%), `cast` 57 HP (4.1%), `dash` 30 HP (2.1%). Out of sword reach (> 240 units) accounted for **1,080 HP (77.3%)**.
- **Long stretches of zero damage spent pacing and reversing.** In replay of the nine sword visits, `approach` accounted for 94.3 s / 276 HP / 169 reversals of at least 135 degrees; `cross_walk` + `cross_wet` + `cross_dash` 85.9 s / 306 HP / 71 reversals; `reposition` 33.1 s / 142 HP / 46 reversals; `follow_other` 216.3 s / 351 HP. The three dear sword visits (live126#0, live126#1, live116#1) had 74 to 99 target switches in `CombatApproach`, 31 to 67 `BankPlan` resets and 41 to 64 approach reversals, against 34 to 50 switches, 14 to 20 resets and 16 to 26 reversals in the three cheap visits (live120#0, live117#0, live113#0). In live126#0 between 30 and 50 s he dealt 144 damage and lost 80 HP walking; in live126#1 between 10 and 20 s he dealt 0 damage and lost 41 HP walking.
- **Standing still waiting for dash recharge in `_cross_lava_bank` was small:** 20 HP total across the nine sword visits (0 to 10 HP per visit, 0.1 to 3.3 s).
- **Separate Rail issue (live124#0):** from 60 to 85 s the last caster sat at 598 to 608 units with clear sight while the Rail fired 173 attacks for 0 damage; 302 of its 318 HP were lost standing still. Not changed here.
- **Launch visibility:** 80% to 94% of launches were inside the camera view, 46% to 68% inside the 800 x 400 cue box, 37% to 65% inside the 810 x 350 shot-row box (sword visits).
- **Shot rows of 191 stay off**, as instructed.

### 2. What was tried and rejected on whole fights

Using `runtime/analysis/321/fight.py` (copied from `193/fight.py`, with `HOLD=8` for the live held walk and `OBSLAG=0.05`, six layouts, 36 paired fights on seeds 0 to 5):

| Variant | HP | Time (s) | k1 (s) | Reach | Cleared | Paired dHP (SE) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `base` | 242.2 | 62.7 | 18.6 | 0.396 | 36/36 | |
| `focus_wounded` (lowest visible bar) | 330.3 | 79.0 | 21.2 | 0.297 | 32/36 | +88.1 (34.3) |
| `focus_wounded_near` (bucketed bar) | 304.6 | 77.7 | 21.1 | 0.303 | 34/36 | +62.4 (32.9) |
| `focus_sticky_nearest` (keep first id) | 287.4 | 75.5 | 20.9 | 0.322 | 35/36 | +45.1 (26.5) |
| `focus_near_bar` (bar only within +150) | 240.3 | 63.0 | 18.6 | 0.385 | 36/36 | -1.9 (not kept) |
| `keep_plan_only` (don't wipe `BankPlan`) | 237.9 | 61.2 | 18.6 | 0.406 | 36/36 | -4.3 (3.4) |
| `keep_and_nolava_stale` | 241.5 | 62.7 | 18.6 | 0.395 | 36/36 | -0.7 (not kept) |

Strict target focusing lost heavily (+45 to +88 HP) because chasing a faraway caster across lava dropped sword reach from 40% to 30% and lengthened fights by 13 to 16 s. Keeping `BankPlan` across target switches moved HP by only -4.3 (SE 3.4).

### 3. The change (`agent/policy/heuristic.py`)

Added `_circle_dash_close` (and `_CIRCLE_DASH_GAIN = 140.0`), called only in `B_MiniBoss02` immediately before `_circle_step`. When a melee player is out of sword reach (`> attack_range + 5`), idle, dry, and has a ready dash (`_protective_dash_ready` and `_previous_button != DASH`), it picks the best dry dash (of the 8 headings) that closes on the nearest visible (`not lastSeen`) `SpreadShotUnitMiniboss` by at least 140 units, checking:

- `view.dash_clear` (full landing span free of static lava, walls, pits and live magma)
- `view.grid.zones_clear` on `combat_zones` and live magma
- `not self._enters_shot(position, choice, DASH)` and wave-lane clearance
- skips `_failed_moves` and `_stall_headings`
- skips ranged weapons (`rail.held(hero)` or `BowWeapon`), menus, spawn holds, `_leaving_lava`, `_emergency_move`, `_sword_chain`, `_spawn_walks`, `_stall_origin`, `hero.lava` and `contact_blocked`.

Visible `obs` only; no hidden values, no `info`, no change outside `B_MiniBoss02`. When a dash is taken, `reflex_movement` is set, approach state is cleared and `_combat_approach.interrupt()` is called, matching `_circle_step`.

### 4. Paired whole-fight results (`runtime/analysis/321/fight.py`)

`off` disables `_circle_dash_close`; `on` runs the branch code unmodified. Modelled with `HOLD=8` (live `held_walk`), six layouts of `193`:

| Set | Fights | dHP (SE) | dTime (SE) | dk1 (SE) | dReach (SE) | dSwings | dLava s (SE) | dEntries | Better/worse |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exploratory `0.05` (seeds 0 to 5) | 36 | -38.6 (14.9) | -4.8 (4.0) | -1.2 (1.6) | +0.049 (0.023) | +0.2 | -0.025 (0.036) | -0.056 | 25/10 |
| Held out `0.05` (seeds 200 to 209) | 60 | -11.1 (8.4) | -1.6 (2.0) | -2.3 (1.4) | +0.023 (0.014) | +1.3 | +0.013 (0.020) | +0.050 | 33/25 |
| Held out `0.10` (seeds 300 to 309) | 60 | -3.4 (10.4) | -1.8 (2.8) | +1.0 (1.3) | +0.021 (0.018) | -0.8 | +0.048 (0.066) | +0.033 | 31/27 |
| **Combined held out** | **120** | **-7.2 (6.7)** | **-1.7 (1.7)** | | **+0.022 (0.011)** | | **+0.031 (0.035)** | **+0.042 (0.094)** | **64/52** |
| Combined all | 156 | -14.5 (6.2) | -2.4 (1.6) | | +0.028 (0.010) | | +0.018 (0.028) | +0.019 (0.075) | 89/62 |

All 156 fights in both arms cleared (100%). Held-out base mean: 226.6 HP, 59.7 s, 43.4% in reach, 0.127 s lava, 0.425 entries. Note honestly: on the held-out 120 fights alone the HP saving is about 1.1 standard errors (modest); direction is consistent across all three seed blocks for HP, fight time and sword reach, with a small and noisy lava difference. The change only fires about 2.1 extra dashes per modelled fight because wide lava pools leave `no_dash_clear` as the dominant blocker in replay (168 to 490 decisions per sword visit).

### 5. Replay and decision time

Across all 9,258 combat decisions of the nine sword visits (`runtime/analysis/321/check_dc_replay.py`):

- `_circle_dash_close` fired 3 to 25 times per visit (13 in live126#0, 25 in live126#1, 19 in live116#1, 3 in live117#0, 8 in live120#0, 7 in live125#0, 9 in live113#0, 16 in live116#0, 6 in live118#0).
- On live124#0 (`GunWeapon`): **0 changed, 0 fired** (615 skipped as ranged).
- Outside `B_MiniBoss02`: 0 calls by construction (verified by test).
- Decision time, pooled 9,258 decisions: `off` p50 0.57 ms / p99 54.64 ms, `on` p50 0.57 ms / p99 54.31 ms (**diff p99 -0.33 ms**, well inside the +2 ms bar).

### 6. Verification

- New tests: `tests/test_circle_dash_close.py` (10 passed): closing dash, already in reach, ranged weapons, recharge and previous dash, guarded states (lava, leaving lava, stall, spawn hold, emergency, sword chain, attack, menu), `lastSeen` and non-spreader enemies, failed and stall headings, lava landing rejection, magma landing rejection, and `act()` scoping to `B_MiniBoss02`.
- `python -m pyflakes scripts agent`: clean.
- Full test suite: 5,897 passed, 10 skipped, 1 xfailed (137.69 s).

### 7. Live check (`scripts/circle_live_check.py`)

Measure with `python scripts/circle_live_check.py LOG [LOG ...]` (ranged weapons are shown separately and excluded from the melee summary).

- **Base (9 melee visits, live113 to live126):** mean HP lost **155.3** (52 to 279, SD about 77), mean combat seconds **56.2** (42.2 to 78.4), mean time in sword reach (<= 240) **38.8%** (28.9% to 51.0%), lava HP **6.3/visit** (57 total).
- **Pass bar (at 10 melee visits or more):** mean reach >= **42%** and mean combat seconds <= **56 s** and mean HP lost <= **145** (with lava HP <= **10/visit**). Between pass and revert: keep and review at 20 visits.
- **Revert bar (at 10 melee visits or more):** mean HP lost > **185**, or mean combat seconds > **65 s**, or lava HP > **15/visit**.

### 8. What could not be checked

- Live play under Rosetta (real input latency, knockback, dash i-frames and real enemy repositioning).
- Because the dominant blocker is `no_dash_clear` over wide lava pools, closing the remaining gap in `B_MiniBoss02` would likely require a different mechanism (such as safe multi-step staging to dry-landing takeoffs, or addressing the Rail range issue in live124#0 separately).

## Decision (lead)
Not merged. On the 120 fights with seeds not used for the choice the dash saves 7.2 HP (standard error 6.7) of about 240, and 3.4 (10.4) with the longer lag; the larger figure over all 156 fights has the seeds of the choice in it. What the recordings show stays useful: 72% of the HP goes while all four casters are alive, dear visits come to the first kill four to five times later than cheap ones, with two to three times the changes of target, and to stay on one caster at all costs is worse still.
