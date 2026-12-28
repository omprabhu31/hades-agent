# 309: the Rat Thugs' poison
Status: DROPPED (28 December 2026: safe for his dodges it no longer clearly beats the policy as it is; branch `fix/309-rat-poison` kept; its rule for pools out of view merged as 312)
Owner: Antigravity (Grok is out of usage until 31 December); reviewed by two others

## Goal
The Rat Thugs of the Temple of Styx (`RatThug`, `RatThugElite`, weapon `RatPoisonShake`) cost him clearly less HP, without longer fights, so that he reaches Hades with more left.

## Context
- 655 HP in the last six full sessions (400 by the elites), though he reached the Temple in only some of them: with the archers and saws there the reason why attempts end in `D_Mini..` and `D_Combat..` rooms. Every hit of eleven sessions is listed in `runtime/analysis/307/hits/LIVE.jsonl` (room, depth, time, weapon, attacker, HP).
- **279 (`agent/policy/puddles.py`) already keeps him out of the puddles they shake off; first live in live120**, so live120, live121 and live123 are the sessions that count (about 240 HP in 7 rooms). Read it first, and find out why he is still hit.
- `D_Combat02` and `D_Combat03`, the crowded rooms, take 596 of the 786 HP of eleven sessions; look at those fights as a whole (whom he goes for first, where he stands, whether he is cornered).
- What else exists: 280 (gas traps of the floor), 278, 287 (crowded Temple rooms: tried and dropped), `agent/policy/styx.py`. Find out first what the attack is (wind-up pose, reach, how long the cloud or puddle lasts, whether the HP go by the blow itself or by the poison afterwards, and what the cure at the basins does for it), what of it is drawn on the screen and known to the policy, and what he does while it is on: swings on, stands in it, or walks back into it.
- Tools: `runtime/analysis/regions.py`, `runtime/analysis/hitsum.py LIVE ROOM[:DEPTH] -v`, `runtime/analysis/280/*`. Logs: `runtime/logs/LIVE.jsonl` (live114, 116 to 121 and 123 reach the Temple), rows {"t","k":"obs","f","d":{"obs","info"}} about 0.05 s apart; game time `info.camera.time`; his decisions in `runs/*LIVE/inputs.jsonl`.
- Game data (read only): `~/Library/Application Support/Steam/steamapps/common/Hades/Game.macOS.app/Contents/Resources/Content/{Scripts/*.lua,Game/Weapons/*.sjson,Game/Projectiles/*.sjson}`.

## Scope
Work only in `~/projects/hades-309` (branch `fix/309-rat-poison`); own folder `runtime/analysis/309/`.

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

### Cause (from live120, live121 and live123, the first sessions with 279)
Game data (`EnemyProjectiles.sjson`, `WeaponData.lua`, `Enemies.sjson`) confirms `RatPoisonShake` deals zero impact damage: all HP lost comes from `StyxPoison` (1 HP every 0.13 s, `InitialDelay = 0.85 s`, `Duration = 8 s`, `MaxStacks = 10`, `ExtendDurationOnReapply = false`, spawned by 4 to 6 `PoisonPuddleSmall` pools of radius 75, `y_scale = 0.6`, lasting 15 s). The shake wind-up is `EnemyRatThugShake_Start` (0.4 s) followed by `EnemyRatThugShake_Loop` (0.8 s).

Across `live120`, `live121` and `live123` (`runtime/analysis/309/check_live.py` reading `runtime/analysis/307/hits/LIVE.jsonl`), `RatPoisonShake` cost **251 HP in 13 spells (19.3 HP/spell)**:
- **7 spells in `D_Mini..` rooms: 45 HP total** (2 to 13 HP each, mean 6.4 HP/spell). Puddle avoidance and cure routing worked there (`way_fail = 0`, `bs_on_pool = 0`).
- **6 spells in the 2 crowded `D_Combat..` rooms: 206 HP total** (`live120 D_Combat03:43`: 143 HP in 2 spells, plus 68 HP from `PoisonTrapWeapon` before 280 merged; `live123 D_Combat02:44`: 63 HP in 4 spells).

Replaying `HeuristicPolicy.act` on the extracted `live120`, `live121` and `live123` Styx rat rooms (with full `doors` and `interactables`, so walkgraph alignment matched live play) exposed two defects in cure-pool steering and routing (plus one separate `AxeTrap` interaction noted under open risks):

1. **`_beside_puddles` ignored the cure-pool heading (`live120 D_Combat03:43` EP2: 101 HP, 4.02 s, max 6 HP/tick, Death Defiance at 3688.27).**
   At 3683.62 to 3686.31, `_way_to_pool` succeeded and `_to_cure_pool` returned `preferred = (6, IDLE)` (down-left towards pool `543185`, 605 to 985 units away). On 8 non-consecutive frames (`bs_on_pool = 8`, all 8 `diff_dir`) when `evade` returned `(0, IDLE)` at a puddle edge, `_beside_puddles` ignored `preferred[0]` and steered round `goals[0]` (the nearest `RatThugElite`). However, closed-loop replays of that spell (`runtime/analysis/309-review-claude/closed2.py`, 16 seeds) show **no gain** from this fix alone (3684.16: 18.75 vs 18.75; 3684.61: 11.0 vs 11.0; 3685.77: 41.0 vs 41.125): what drove him away from the pool twice during EP2 were his dodges from brutes' bites 194 to 267 units away, which remains an open cause.

2. **`_way_to_pool` returned `None` when puddles sealed off the corridor (`live120 D_Combat03:43` EP3: 42 HP, 7.00 s of ticks, full 8 s without curing).**
   At 3694.66 to 3698.26, `traps = 0`, `puds = 5`, `around = 4` (pool `543185` at 1,031 to 1,422 units). `grid.plan` succeeded with `[]` and with `traps`, but returned `None` with `around` (`way_fail = 6`). Resting the pool via `_pools_left` emptied `_pools_near`, which turned on 12 `SHAKEN = 200` zones (`pz` jumped from 4 to 15 to 18) and kept him trapped behind the wall until the 8 s expired.

3. **Separate finding in `live123 D_Combat02:44` EP3 (44 HP, 4.79 s to go 538 units to pool `546044`, plus 50 HP `GrenadierWeapon`).**
   Here `around = 0` and `puds = 2` (all puddles were within `_POOL_CLOSE = 700` of pool `546044`). Six `AxeTrap` units fired at 3729.90 (`firedAgo = 0.02` at 3729.92), keeping `walkgraph._axes_rest` false; afterwards he stayed 159 units from `AxeTrapTrigger` `546136`, so the 14 `AxeTrap`/`AxeTrapTrigger` zones kept blocking `grid.plan` (`way_fail = 4`, `plan(traps) = 0`, `plan(puds) = 1`) until he drifted south-west to `(8671, 12573)` at 3734.25 and cured in 0.89 s. `AxeTrap` routing was left unchanged here to avoid risking 30 HP axe hits.

Also checked `live123 D_Mini03:43` (2 HP): the pool was 969 to 1,244 units away and never seen (`_pools_seen` empty), so not walking to it respects hard rule 5.

### Change
Minimal edit in `agent/policy/heuristic.py` (48 insertions, 21 deletions):
- `agent/policy/heuristic.py:2843`, `:3181`: add `self._pool_crossing` (tracks the cure-pool id whose fallback route crosses a sealing puddle wall; reset on `reset`/room change).
- `agent/policy/heuristic.py:7760-7769`: in `_puddle_zones`, while `self._pool_crossing` matches a pool in `_pools_near`, still call `_puddles.observe` and `_gas.observe`, then return `[], False` so he walks straight across the sealing wall to cure instead of stalling at its edge. Clears `_pool_crossing` when leaving Styx, losing position, or the pool disappears from `_pools_near`.
- `agent/policy/heuristic.py:7792-7814`: add optional `heading=None` to `_beside_puddles`. When set (heading to a cure pool), skip the attack-at-edge loop and step round `heading - 1` instead of `goals[0]` (works even when `goals` is empty).
- `agent/policy/heuristic.py:7891-7920`: clear `_pool_crossing` whenever `_to_cure_pool` resets, sees `zones` change, reaches `usePrompt`, gets `move == 0` from `_step_to_pool`, or returns `None`.
- `agent/policy/heuristic.py:7936-7943`: in `_way_to_pool`, if `grid.plan` with `[*traps, *around]` finds no route and `around` is non-empty, fall back to planning with `traps` only (still avoiding armed traps and walls) and set `self._pool_crossing = pool.get("id")` when a route is found.
- `agent/policy/heuristic.py:12450-12468`: pass `heading=preferred[0]` to `_beside_puddles` when `preferred` came from `_to_cure_pool`.

New test file `tests/test_rat_poison.py` (6 tests): cure-pool heading overrides enemy/attack in `_beside_puddles`, heading works with empty `goals`, sealing 4-puddle wall on the real `D_Combat03` map triggers crossing fallback and re-enables puddle zones once cured, `_pool_crossing` clears when `_step_to_pool` returns 0, armed traps still block the fallback route, and end-to-end `HeuristicPolicy.act` passes `heading` through to `_beside_puddles`.

Visible information only: reads only `obs` (seen puddles, seen pools, armed traps, enemy positions and wind-ups).

### Verification
Paired-seed closed-loop simulation (`runtime/analysis/309/sim.py`, 20 seeds per scenario, `D_Combat02` and `D_Combat03` with real cure pools, `D_Combat03_nopool` without pools, `D_Combat03_wall` reproducing the 4-puddle seal of `live120 D_Combat03:43` EP3 against 3 `RatThugElite`):

| Scenario | Baseline poison HP | Baseline bite HP | After poison HP | After bite HP | Paired diff (poison) | Paired diff (bite) | Cured | `stand>=1s` (`max_in`) | `p99` ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `D_Combat02` | 174.9 ± 40.0 | 56.2 ± 8.5 | 163.3 ± 43.4 | 43.8 ± 6.8 | -11.6 ± 18.4 | -12.5 ± 4.6 | 18/20 to 18/20 | 5 to 6 (1.65 to 1.89 s) | 2.0 to 2.5 |
| `D_Combat03` | 48.2 ± 16.5 | 76.2 ± 8.8 | 44.1 ± 12.8 | 76.2 ± 8.8 | -4.1 ± 4.1 | 0.0 ± 0.0 | 20/20 to 20/20 | 11 to 11 (2.54 to 2.54 s) | 1.2 to 1.2 |
| `D_Combat03_nopool` | 261.9 ± 33.5 | 50.0 ± 8.1 | 261.9 ± 33.5 | 50.0 ± 8.1 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0/20 to 0/20 | 5 to 5 (1.38 to 1.38 s) | 1.6 to 1.3 |
| `D_Combat03_wall` | 78.0 ± 7.0 | 23.8 ± 6.9 | 38.6 ± 5.6 | 1.2 ± 1.2 | -39.4 (ablation: -40.0 ± 11.0) | -22.5 (ablation: -22.5 ± 7.0) | 5/20 to 19/20 | 2 to 0 (1.07 to 0.58 s) | 7.0 to 8.1 |

Notes on ablation (`runtime/analysis/309/ablate2.py`, 20 paired seeds):
- `fix1` alone did not help `D_Combat03_wall` (`78.7 ± 7.4`, `cured 4/20`) because no route existed around the wall.
- `fix1+2A` (fallback route keeping puddle zones in `ranged`) stalled at the puddle edge (`76.8 ± 18.8`, `cured 13/20`, `max_in 1.30 s`).
- `fix1+2B` (chosen; fallback route + crossing via `_pool_crossing`) cut `D_Combat03_wall` poison by `40.0 ± 11.0 HP` and bites by `22.5 ± 7.0 HP`, time from `9.1 ± 0.4 s` to `3.5 ± 0.4 s`, cured from `5/20` to `19/20`, and `stand>=1s` from `2` to `0`.
- `fix3` (widening `_step_to_pool` to all 8 sectors past enemy bodies) did not improve over `fix1+2B` (`D_Combat03_wall` `-38.1 ± 11.1`, `D_Combat03` `-1.1 ± 6.4`), so it was dropped.
- Decision time `p99`: +0.5 ms on `D_Combat02`, +0.0 ms on `D_Combat03`, -0.3 ms on `D_Combat03_nopool`, +1.1 ms on `D_Combat03_wall` (all under the 2 ms bar).
- `python -m pytest -q tests`: `5670 passed, 13 skipped, 1 xfailed in 117.20s`.
- `python -m pyflakes scripts agent`: clean.

### Live check
Scorer: `runtime/analysis/309/check_live.py LIVE...` (reads `runtime/analysis/307/hits/LIVE.jsonl`).
- Base (`live120`, `live121`, `live123`): **251 HP in 13 `RatPoisonShake` spells (19.3 HP/spell)**; 3 spells >= 40 HP (101, 42, 44), 1 >= 60 HP, 1 Death Defiance (`live120 D_Combat03:43`).
- Pass bar (at least 8 spells): mean <= 15 HP per spell and 0 spells >= 40 HP in rooms with a seen cure pool (and no continuous stand >= 1.0 s in a puddle).
- Revert bar: mean >= 35 HP per spell, or 2+ spells >= 60 HP in rooms with a seen cure pool, or a Death Defiance spent to `RatPoisonShake` after a crossing route failed to cure.

### Not checked and open risks
- No live game test (offline worktree while a live session ran from the main checkout).
- During `live120 D_Combat03:43` EP2 (101 HP), dodges from brutes' bites 194 to 267 units away drove him back from pool `543185` twice; not changed here.
- `live123 D_Combat02:44` EP3 (44 HP) was blocked by armed `AxeTrap`/`AxeTrapTrigger` zones (`_axes_rest` false), not puddles; this change does not alter `AxeTrap` handling.
- In `D_Combat02` closed-loop simulation, variance remains high largely because `_step_to_pool` returns `0` when a rat body sits between hero and pool, or because the hero is cornered.
- On the safe narrower rule, the gain over `main` is small/mixed (see Reviews below): `live120 3695.20` improved sharply over `7fde88b7` and beat `main`, while `live120 3694.66` regressed against `main` because a brute's bite forced him off the crossing and triggered the 0.5 s / 80-unit crossing abort.

## Reviews
Reviewed at `7fde88b7` by Codex and a fresh Claude session; both returned "merge after fixes". Changes made after review:
1. **Per-action crossing exemption (HIGH, both):** `_puddle_zones` no longer drops puddle or gas zones globally. Every dodge, dash, combat move, swing step and wrapper keeps full zones as landing checks. Only the actual cure-pool `IDLE` walk step may pass the sealing rat puddles **on the planned crossing route** (`_puddles_on_route`), and only when `evade(non_cross, False, step, replan=True)` is `None` (and no non-crossing hazard is on him or demanding a dash). A crossing aborts on setback (`_CROSS_SETBACK = 80.0`) or no progress for `_CROSS_PATIENCE = 0.5 s`.
   - **Disagreement / evidence on `_brute_on_way`:** we initially added `_brute_on_way` checking 160 units along `way[1]` (up to 1,307 units) and also tested clamping it to 260 units ahead. Both hurt `live120` replays (`3694.66`: 83.88 and 85.88 HP, 0/16 cured; `3695.20`: 88.38 and 70.94 HP, 0/16 cured) because brutes standing beside the corridor blocked even starting to cross. Relying on `_step_to_pool`'s `_POOL_BODY = 90` + `evade(non_cross)` avoids walking into rat bodies/bites and beat both variants, so `_brute_on_way` was removed.
2. **Crossing state inside cached route (both):** removed the separate mutable `_pool_crossing` flag. Crossing metadata (`cross_zones`) now lives inside `self._pool_route` and per-pool cache `self._pool_plans`, and `_active_crossing` derives it on each decision.
3. **Gas kept out of fallback (MEDIUM, both):** clean planning uses `[*traps, *pool_puddles, *pool_gas]`; fallback drops **only** `pool_puddles`, keeping both `traps` and `pool_gas`. If only gas seals the way, behaviour stays as on `main` (gas costs 7.7 HP/s per stack and handoff 280 exists to keep him out of it).
4. **Clean pool before crossing pool (MEDIUM, Claude):** `_to_cure_pool` runs pass 1 looking for a clean route to every near pool first, and pass 2 considers crossing routes only when no pool has a clean route.
5. **Guarded swing fallback in `_beside_puddles` (MEDIUM, Codex):** with `heading` set, `_beside_puddles` tries detours and dash round `heading - 1` first, then falls back to the guarded swing when none is open instead of idling.
6. **Decision time (MEDIUM, Codex):** `_plan_pool_way` tries `_POOL_REACH[-1]` (`150.0`) first as a feasibility gate and skips `120.0` when `150.0` fails; `_pool_plans` caches per pool across passes. Warmed paired timing on `D_Combat03_wall` (`seeds 30941..30952`, same method as `runtime/analysis/309-review-codex/paired_timing.py`): `main` pooled `p99 = 6.94 ms` (`mean_seed 7.75`, `max 12.03`), branch pooled `p99 = 8.75 ms` (`+1.81 ms`, `mean_seed 9.13`, `max 9.87`).
7. **Last-seen pool readiness (LOW, Codex, rule 5):** added `self._pools_ready` populated in `_note_pools` only when a pool is inside `cue_in_view` (or at `usePrompt` for a seen pool); `_pools_near` reads `self._pools_ready` instead of live out-of-view `row.get("ready")`. `self._pools_seen` remains a `set` for compatibility with `tests/test_resting_axes.py`.
8. **`check_live.py` bars (LOW, Claude):** updated `runtime/analysis/309/check_live.py` to check whether a pool had actually been seen (`CueView` + `cue_in_view` over `runtime/analysis/309/rooms/`) and match the handoff bars (no longer prints `REVERT` on its own baseline: outputs `WAIT` with `>=40(seen): 3, >=60(seen): 1, DD: 1`).
9. **Handoff text:** corrected defect 1 above (non-consecutive overrides, no replay gain, bite dodges at 194 to 267 units as the open cause).
10. **Tests:** expanded `tests/test_rat_poison.py` to 9 tests covering exact heading (fails if off by 1 sector), `heading=None` for non-pool walks, swing fallback when blocked, full zones & gas observation during crossing, cache hit preserving crossing, clearing/inactivity across room change / outside Styx / cured / prompt / rested / used up, gas and armed traps never dropped, clean pool chosen before nearer crossing pool, last-seen pool readiness, and a brute bite during a crossing keeping both on-route and off-route puddles in `evade`.

### Re-evaluation after review fixes
`live120` `runtime/analysis/309-review-claude/closed2.py` (16 seeds each, 8 s):

| `t0` | `main` HP (cured) | `7fde88b7` HP (cured) | Final branch HP (cured) | Final `s in pud` |
|---|---:|---:|---:|---:|
| `3684.16` | 18.75 (16/16) | 18.75 (16/16) | 18.75 (16/16) | 0.1 |
| `3684.61` | 11.00 (16/16) | 11.00 (16/16) | 11.00 (16/16) | 0.1 |
| `3685.77` | 41.00 (0/16) | 41.13 (0/16) | 41.00 (0/16) | 0.0 |
| `3694.66` | 65.25 (0/16) | 26.38 (16/16) | 77.81 (0/16) | 0.5 |
| `3695.20` | 83.19 (0/16) | 131.75 (0/16) | 65.19 (0/16) | 0.5 |

Fresh unseen seeds `100..119` (`n=20`, `runtime/analysis/309/sim.py` physics):
- `D_Combat02`: `main` `pois=244.3±60.5 bite=88.8±13.7 t=35.1±1.5s cured=19/20 stand>=1s=9`; branch `pois=184.1±48.4 bite=86.2±11.4 t=34.3±1.6s cured=20/20 stand>=1s=8` (paired `d_pois=-60.2±55.9 d_bite=-2.5±5.7 d_t=-0.8±1.5s`).
- `D_Combat03_wall`: `main` `pois=89.3±12.7 bite=33.8±8.2 t=9.5±0.3s cured=3/20 stand>=1s=3`; branch `pois=93.8±9.7 bite=16.2±4.5 t=8.8±0.5s cured=6/20 stand>=1s=1` (paired `d_pois=+4.5±18.2 d_bite=-17.5±8.7 d_t=-0.7±0.5s`).

Plain verdict: the narrower rule eliminates the `3695.20` regression (`131.75` to `65.19`, beating `main` by 18.0 HP), keeps all dodges and dashes safe, and improves `D_Combat02` poison (`-60.2±55.9`) and `D_Combat03_wall` bites (`-17.5±8.7`, cured `3/20` to `6/20`, `stand>=1s` `3` to `1`). However, `D_Combat03_wall` poison is flat (`+4.5±18.2`) and `live120 3694.66` is worse than `main` (`77.81` vs `65.25`, `0/16` cured) because a brute's bite during the crossing forces him off the route and trips the 0.5 s / 80-unit abort. The large wall win of `7fde88b7` came from blinding dodges to puddles.

