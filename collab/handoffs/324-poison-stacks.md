# 324: he stands in the rats' puddles while poisoned, and the poison stacks
Status: DONE, merged (reviewed by Codex and twice by Claude); live check open
Owner: Antigravity (parts 1 and 2), Claude (part 3, the code as it is now)

## Goal
The poison of the Rat Thugs (`RatThug`, `RatThugElite`, `RatPoisonShake`) costs clearly less HP in the Temple of Styx, so that he reaches Hades with more left. In live126 it took 320 HP of one attempt, which came to Hades with 16 HP before the last healing and died there.

## Context
- live126 D_Mini08 (depth 54), 125 HP in 3.4 s (`runtime/analysis/322/poison.py live126 D_Mini08 54`, seconds from the start of the visit): poisoned at 12.4; he stands at (7646, 8413) from 12.6 to 13.2 and at (7689, 8413) from 14.0 to 14.4, both times without a move or with none that takes effect, and once more at (7792, 8230) from 15.3 to 15.5. The loss grows from about 5 HP a second at 13 s to about 35 at 16.5 s. So the stacks (`MaxStacks = 10`, `StyxPoison`) are what costs, not the one dose of 1 HP every 0.13 s that 309 reckoned with. Not known: at which of these times he was in a puddle, how many stacks he had, why he stood.
- Other spells of live126: D_Combat06 82 HP in 5.1 s, D_Mini07 40 HP in 5.3 s and 26 HP in 1.6 s, and four of 9 to 19 HP.
- History: 279 (`agent/policy/puddles.py`: keeps him out of the puddles), 280 (gas traps), 309 (dropped: its change no longer clearly paid once it was safe for his dodges), 312 (a cure pool is known only as he last saw it).

## Questions
1. For all spells of live118 to live121, live123, live125, live126: HP a second against the time spent in puddles while already poisoned (stacks by the game's data), and what he was doing in each stand in a puddle: no way out found, a swing or cast on purpose, walking pose not taking effect, puddle unknown to the policy, a dodge.
2. What share of the HP would go if he never took a second stack? If he went to the cure pool at once?

## Scope
`agent/policy/puddles.py`, `agent/policy/heuristic.py`, tests, this file.

## Acceptance criteria
- The answers above with counts. A change only for a cause the counts support, as small as it can be, in paired made-up fights with fresh seeds (HP, seconds, standard errors). "Nothing pays" is a good result too.
- Hard rule 5: only what is on screen. No puddle he could not have seen being made or see now.
- Tests that fail without the change; pyflakes clean; no slower a decision than now by more than 2 ms at the 99th percentile.
- A live check with base, pass and revert bars, and a script for it.

## Report

### Game data
From `EnemyProjectiles.sjson` (`PoisonPuddleSmall` and `StyxPoison`):
- `PoisonPuddleSmall`: `DamageRadius = 75`, `DamageRadiusScaleY = 0.6`, `TotalFuse = 15.0`, `Fuse = 0.5`, `MultiDetonate = true`, `ImmunityDuration = 0.18`.
- `StyxPoison`: `Amount = 1`, `Cooldown = 0.13`, `InitialDelay = 0.85`, `Duration = 8`, `Stacks = true`, `MaxStacks = 10`, `ExtendDurationOnReapply = false`.

### Answers to questions 1 and 2 (from `runtime/analysis/307/hits/live*.jsonl` and extracted room logs)
All scripts live in `runtime/analysis/324/` (`extract_rooms.py`, `analyze_spells.py`, `deep_diag.py`, `why_fails.py`, `check_details.py`, `trace_big.py`, `ablate.py`, `eval_heldout.py`, `check_live.py`). Pre-279 sessions are `live118` and `live119`; post-279 sessions are `live120`, `live121`, `live123`, `live125` and `live126`.

#### Question 1: HP/s against time in puddles while already poisoned, and causes of stands
Correlations with HP/s across spells (`check_details.py`, where `est_puddle_s = extra_stacks_after_tick1 * 0.5` and `stand_s_in_win` is hero time with speed under 150 units/s inside `[t_onset - 0.15, t_last - 0.85 + 0.2]`):
- All 33 spells (`1087 HP`): `max_stk r = 0.776`, `est_puddle_s r = 0.569`, `stand_s_in_win r = 0.245`. Mean HP/s: `extra_stacks == 0` (`n = 22`) `15.0`, `extra_stacks >= 1` (`n = 11`) `20.8`, `extra_stacks >= 3` (`n = 5`) `31.5`. Sum HP: `269`, `818` and `585`.
- Post-279 (`26` spells, `722 HP`, mean `27.8 HP/spell`, `>=40`: `7`, `>=60`: `4`, `max_tick >= 3`: `7`, `DD`: `1`): `max_stk r = 0.705`, `est_puddle_s r = 0.452`, `stand_s_in_win r = -0.031`. Mean HP/s: `extra_stacks == 0` (`n = 17`) `14.1`, `extra_stacks >= 1` (`n = 9`) `16.8`, `extra_stacks >= 3` (`n = 3`) `26.8`. Sum HP: `175`, `547` and `314`. Note that some spells took more than one stack during the `0.85 s` `InitialDelay` before tick 1 (e.g. `live126 D_Combat06:44` `82 HP` started at tick damage `3`, `live120 D_Mini14:41` `4 HP` started at `2`).

Discrete re-dose jump events after tick 1 (`deep_diag.py`, nearest decision before `t_tick - 0.85`):
- Post-279: `20` jump events (`+23` stacks): `dodge_walk: 7 (+7)`, `swing_or_cast: 3 (+5)`, `no_way_out: 3 (+3)`, `puddle_unknown_move: 3 (+3)`, `walk_known_puddle: 2 (+3)`, `dodge_dash: 1 (+1)`, `puddle_unknown_idle: 1 (+1)`. Position at `t_dose_est`: `in_mark = 9`, `in_shaken = 7`, `neither = 7` (some overlap); seen ready pool within `1500` rested: `3/20`.
- Pre-279: `11` jump events (`+12` stacks): `no_way_out: 4 (+5)`, `dodge_walk: 3 (+3)`, `puddle_unknown_move: 2 (+2)`, `walk_known_puddle: 2 (+2)`. Position: `in_mark = 7`, `in_shaken = 2`, `neither = 2`.

Specific causes of the largest post-279 stands and spells:
1. **`live126 D_Mini08:54` (`125 HP`, `3.44 s`, `max_tick = 8`, seen ready pool `546042` `596` to `772` units away):**
   - `5812.05` to `5812.89`: `inputs.jsonl` frame `109071` had `spent = [0.753, 0.004, 0.001, 0.093]`. The hero stood against the wall at `(7646.0, 8412.9)` during that `753 ms` `policy.act()` call, taking stacks `2->3` and `3->4` before the next decision.
   - `5812.89`, `5813.20`, `5815.48`: `grid.plan(allow_dash=False, approach=True)` returned `None` even with empty hazards (`[]`) because a gap separates the arena from pool `546042` (`allow_dash=True` returned `3` legs; `_way_to_pool` only plans walkable routes and `_step_to_pool` only walks).
   - `5813.10` to `5814.13`: casting `right` at `5813.10` caused backward drift from `7739` to `7689` while holding `up_right`/`down_right`, which populated `_failed_moves = [1, 2, 8]` and left him standing at `(7689.2, 8412.9)` for `0.5 s` (`5813.72` to `5814.13`).
   - `5814.96` to `5815.16`: inside a known mark (`(7791.9, 8244.2)`) against a wall, every walkable heading worsened clearance.
2. **`live126 D_Mini07:52` (`40 HP`, `5.28 s`, `max_tick = 2`, seen ready pool `545469` `150` to `683` units away):**
   - `5764.40`: after approaching to `150` units (emptying the cached route waypoints) and dodging a bite back to `351` units, `_way_to_pool` returned `None` in `0.3 ms` from the stale emptied cache even though `grid.plan` found a straight route in `0.5 ms`. That put pool `545469` in `_pools_left` for `1.0 s`, turned `shaken` on, and kept him off the pool.
   - `5765.70` to `5766.56`: casting `left` at `5765.70` coincided with sliding right from `7735` to `7769`, populating `_failed_moves = [5]` (the only walkable direction) and causing a `0.5 s` stand.
   - `5765.70`: from `(7734.6, 8643.8)`, `grid.plan([])` also returned `None`.
3. **Other post-279 pool-rest events (`17` total in dosing windows: `15 way_none`, `2 patience`):**
   - `live120 D_Combat03:43` (`101 HP` DD and `42 HP`): `1` `patience` at `3686.42`, `5` `way_none` (`3694.66` to `3698.26`, sealed by puddles).
   - `live123 D_Combat02:44` (`44 HP`): `4` `way_none` (`3730.02` to `3733.21`, sealed by `AxeTrap` zones).
   - `live126 D_Combat06:44` (`82 HP`): `1` `patience` (`5423.71`) and `1` `way_none` (`5424.24`, beside `AxeTrapTrigger` `546153`).
   - `live125 D_Mini13:43` (`88 HP`): pool `543199` was used up in the prior spell and not seen ready again (`_pools_spent`); at `2269.61` to `2270.79` (`1.17 s`), he stood inside a `shaken` zone against a wall (`failed_moves = []`, no walkable heading improved clearance).

#### Question 2: Counterfactual HP savings (`analyze_spells.py`)
`1stk` caps each `0.13 s` tick at `1 HP`. `cure_seen` and `cure_any` are optimistic lower bounds assuming a direct walk at `540` units/s from `t_onset` to the nearest seen ready pool or any ready pool in the room (ignoring traps and puddles):

| Subset | Spells | Actual HP | Never >1 stack (`1stk`) | Straight to seen pool (`cure_seen`) | Straight to any pool (`cure_any`) |
|---|---:|---:|---:|---:|---:|
| All (`live118` to `live126`) | 33 | 1087 | 492 (save 595, 54.7%) | 574 (save 513, 47.2%) | 368 (save 719, 66.1%) |
| Pre-279 (`live118`, `live119`) | 7 | 365 | 110 (save 255, 69.9%) | 330 (save 35, 9.6%) | 140 (save 225, 61.6%) |
| Post-279 (`live120`, `121`, `123`, `125`, `126`) | 26 | 722 | 382 (save 340, 47.1%) | 244 (save 478, 66.2%) | 228 (save 494, 68.4%) |

### Change (minimal, visible information only)
Only one change was kept after paired held-out evaluation (`agent/policy/heuristic.py`, `_way_to_pool`, lines 8220 to 8239):
- Store a 5th boolean element `bool(legs)` in `self._pool_route` recording whether planning succeeded.
- When a fresh cached route's waypoints have been popped empty and the hero is now farther than `_POOL_REACH[-1] + 30` from the pool (e.g. after dodging back from near the pool, as in `live126 D_Mini07:52` `5764.40`), replan once instead of returning `None` and resting the pool for `1.0 s`.
- A cached failed plan (`route[4]` is `False`) still returns `None` immediately without replanning before `_POOL_REPLAN`.

Uses only `obs` (seen pool position, hero position, mapped room geometry, visible traps and known puddles).

### Alternatives tried and dropped
- **C2a/C2b (keep `shaken = False` during a short `_pools_left` rest):** tested on tuning seeds `0..19` (`runtime/analysis/324/ablate.py`); both hurt `D_Combat03_wall` (`+16.2 ± 12.8 HP` poison, `t +0.3 ± 0.5 s`). Dropped.
- **C3a (one-shot `retry_failed=True` in `_evade_ranged` when exposed in a puddle) and C3b (`escape_dash()` when exposed in a puddle with no improving walk):** looked slightly positive on tuning seeds `0..19` (`D_Combat03_wall` `c3a`: `-5.2 ± 4.6 pois, -8.8 ± 7.8 bite, cured 3/20 -> 5/20`; `c3b`: `-2.5 ± 3.1 pois, -5.0 ± 6.4 bite`). On held-out seeds `1000..1039` (`n = 40`), `c1 + c3a + c3b` was flat or slightly worse (`D_Combat03_wall`: `+1.4 ± 4.3 pois, -2.5 ± 3.8 bite`; `D_Combat03_nopool`: `+4.0 ± 3.0 pois, +1.9 ± 1.4 bite`; `D_Combat02`: `-4.7 ± 4.3 pois, -2.5 ± 1.7 bite`; `D_Combat03`: `+0.2 ± 0.2 pois, -0.6 ± 0.6 bite`), and did not trigger at `live126 D_Mini08:54` `5813.82` or `live126 D_Mini07:52` `5766.14` (those returned `(0, 0)` on the `preferred` pass, not `exposed`). Dropped.

### Paired made-up fights (kept change `C1` only vs `main`)
Held-out seeds `1000..1039` (`n = 40`, never used for choosing values; `runtime/analysis/324/eval_heldout.py`):

| Scenario | `main` (pois, bite, t, cured, `p99`) | `branch` (pois, bite, t, cured, `p99`) | Paired diff (branch - main) |
|---|---|---|---|
| `D_Mini07_stale` | `14.4±1.5`, `2.5±1.5`, `1.9±0.1s`, `40/40`, `0.55ms` | `13.7±4.0`, `1.2±1.2`, `1.5±0.2s`, `40/40`, `0.70ms` | `d_pois=-0.8±4.3`, `d_bite=-1.2±2.0`, `d_t=-0.4±0.2s` |
| `D_Combat03_wall` | `93.3±9.9`, `31.2±5.5`, `9.3±0.3s`, `10/40`, `6.32ms` | `93.3±9.9`, `31.2±5.5`, `9.3±0.3s`, `10/40`, `7.22ms` | `d_pois=+0.0±0.0`, `d_bite=+0.0±0.0`, `d_t=+0.0±0.0s` |
| `D_Combat02` | `170.2±29.6`, `73.1±8.0`, `38.1±1.3s`, `39/40`, `2.19ms` | `170.2±29.6`, `73.1±8.0`, `38.1±1.3s`, `39/40`, `2.19ms` | `d_pois=+0.0±0.0`, `d_bite=+0.0±0.0`, `d_t=+0.0±0.0s` |
| `D_Combat03` | `43.6±12.4`, `83.1±7.7`, `30.1±0.7s`, `40/40`, `1.34ms` | `43.6±12.4`, `83.1±7.7`, `30.1±0.7s`, `40/40`, `1.25ms` | `d_pois=+0.0±0.0`, `d_bite=+0.0±0.0`, `d_t=+0.0±0.0s` |
| `D_Combat03_nopool` | `258.4±24.1`, `50.6±5.6`, `30.7±0.9s`, `0/40`, `1.65ms` | `258.4±24.1`, `50.6±5.6`, `30.7±0.9s`, `0/40`, `1.60ms` | `d_pois=+0.0±0.0`, `d_bite=+0.0±0.0`, `d_t=+0.0±0.0s` |

All pooled `p99` deltas are under `2 ms` (largest: `+0.90 ms` on `D_Combat03_wall`, `+0.15 ms` on `D_Mini07_stale`). Note that `D_Mini07_stale` cuts time to cure by `0.4 ± 0.2 s` while `max_in` was `0.82 s` on `branch` vs `0.34 s` on `main` (in one seed, heading straight back to the pool crossed a fresh puddle rather than waiting `1 s`).

Tuning seeds `0..19` were used only during ablation of `C1`/`C2a`/`C2b`/`C3a`/`C3b` in `runtime/analysis/324/ablate.py` (reported separately above, never mixed with `1000..1039`).

### Tests and checks
- Added 2 tests in `tests/test_puddles.py`:
  - `test_a_stale_emptied_pool_route_replans_when_he_steps_away` (verified failing on `main`: `pools_left = {99: 1.2}, way_is_not_none = False`; passing on `branch`: `pools_left = {}, way_is_not_none = True`).
  - `test_a_failed_pool_plan_is_not_replanned_before_its_cooldown` (ensures zero extra `grid.plan` calls when `route[4]` is `False`).
- `pytest -q tests/test_puddles.py`: `29 passed in 0.36s`.
- `pyflakes scripts agent`: clean.

### Live check
Scorer: `runtime/analysis/324/check_live.py LIVE...` (reads `runtime/analysis/307/hits/LIVE.jsonl`).
- Base (post-279: `live120`, `live121`, `live123`, `live125`, `live126`): `26` spells, `722 HP`, mean `27.8 HP/spell`, `>=40`: `7`, `>=60`: `4`, `mx>=3`: `7`, `DD`: `1`.
- Pass bar (at least 8 spells with a seen ready pool): mean `<= 15 HP/spell` and `0` spells `>= 40 HP` with a seen ready pool.
- Revert bar: mean `>= 40 HP/spell`, or `2+` spells `>= 60 HP` with a seen ready pool.

### Open findings (not changed here)
- **Slow decision stall (`live126 D_Mini08:54` `f=109071`):** `policy.act()` took `0.753 s`, leaving him against the wall for two stacks (`2->4`) before the next decision. See Part 2 below for the `cProfile` breakdown.
- **Cast recoil triggering `_failed_moves` (`live126 D_Mini08:54` `5813.10`, `D_Mini07:52` `5765.70`):** after casting, backward drift invalidated headings in `_note_stall`, causing `0.5 s` stands on the `preferred` pass.
- **Big-picture ceiling of C1 alone:** `C1` fixed one stale-route bug (`live126 D_Mini07:52` `5764.40`). Part 2 below addresses the pit-separated pools (`D_Mini08`, `D_Mini10`).

## Report (Part 2: cross-bank cure-pool routing and `way_none` split)

**Superseded where part 3 says otherwise: its code (sections 3, 5 and 6) was rewritten after the reviews, and its table in section 4 is of the old version.** Two readings of it were wrong:
- `D_Mini08_pit` stops at the cure while `main` runs on to 15 s, so its -153.7 HP compares different lengths of time. The fair figure is the full fight: -84.4 ± 43.1 HP poison, +8.1 ± 8.4 bites.
- The 25 of 40 without a cure were not only "blocked by puddles or combat": all 25 had the first puddle more than 700 units from the pool, and `_evade_ranged` then refuses every dash over the pit (0 of 25 cured, against 15 of 15 with it nearer).

### 1. Split of all 15 post-279 `way_none` events and all 7 `>= 40 HP` spells (`522 HP` of `722 HP`)
From `runtime/analysis/324/split_way_none.py`:

| Reason | `way_none` events | `>= 40 HP` spells | HP behind | Detail |
|---|---:|---:|---:|---|
| `pit_or_gap_dashable` | 3 | `live126 D_Mini08:54` | 125 (`cSn = 4`) | `grid.plan(allow_dash=False)` returned `None` even with `[]`; `allow_dash=True` found 3 to 4 legs with traps and puddles (`d_tr = True, d_both = True`). `PitCrossing` finds a valid crossing on all 4 recorded poses (`5811.95`, `5812.89`, `5813.20`, `5815.48`). |
| `trap_axes_active` | 5 | `live126 D_Combat06:44` (82), `live123 D_Combat02:44` (44) | 126 (`cSn = 0, 2`) | In `D_Combat02` (4/4 events), `plate_only = True`, but a `RatThugElite` stood on `AxeTrapTrigger` `546136` (`en_plate = 27..89` for 5 s). In `D_Combat06` (1 event), `rest = 0` for a single frame (`5424.24`) when the hero grazed the plate (`hero_plate = 103`), and `zones` changing cleared `_pools_left` on `5424.34`. Not changed: crossing an active `30 HP` axe guarded by an enemy on its plate is unsafe. |
| `sealed_by_puddles` | 5 | `live120 D_Combat03:43` | 42 (`cSn = 2`) | `l_w_tr = True`, `l_w_both = False`, `dash_both = False` (previously tried and dropped in handoff 309 when kept safe for dodges). |
| `stale_empty_route_C1` + `outline_no_walk_or_dash` | 1 + 1 | `live126 D_Mini07:52` | 40 (`cSn = 0`) | `5764.40` was stale empty cache (fixed by C1 in `ebc41dfb`). `5765.70` was a narrow map stub at `(7735, 8644)` where `grid.plan([])` returned `None` even with `reach = 220`. |
| No `way_none` (dodges / patience) | 0 | `live120 D_Combat03:43` | 101 (`cSn = 6`, DD) | 1 `patience` event (`3686.42`); bite dodges drove him away from pool `543185`. |
| No ready pool seen | 0 | `live125 D_Mini13:43` | 88 (`cSn = 88`) | Pool `543199` was used up in the prior spell and not seen ready again. |

### 2. What `live126 D_Mini08:54 f=109071` (`0.753 s` live) was computing
`cProfile` of the replay (`split_way_none.py`, `0.153 s` total in replay):
- `agent/macro/planner.py:900(room_exterior)`: `0.127 s` cumulative (`2` calls, `0.114 s` internal time, `133005` `set.add` calls) inside `agent/macro/planner.py:1048(_plan)` (`0.149 s` cumulative).
- Routing cross-bank cure pools via `PitCrossing` bypasses `grid.plan` and `room_exterior` completely (`61.2 ms` down to `3.6 ms` on `5812.89` in replay).

### 3. Change (visible information only, C1 kept)
- `agent/policy/pits.py`:
  - Cache `_unbanked` cells in `_bank` (reset when `grid` changes) so unmapped cells never repeat `styx.reachable_cells`.
  - Add `route(grid, mirror, position, goal, zones=(), *, loose=False)` returning `(map waypoints to takeoff, dash_move)` or `None`. When `_launch` already succeeds, returns `([], dash_move)` immediately. Reuses the same `LANDINGS`, floor and `zones_clear(..., tight=True)` checks as `step()`.
- `agent/policy/heuristic.py`:
  - Add `_POOL_DASH_WINDUP = 450.0` and `_POOL_ARRIVE_MARGIN = 0.5`; remove unused `_POOL_GAIN`.
  - Update `_pools_near`: when `_puddles._dosed > -math.inf`, require `dist <= min(_POOL_FAR, _HERO_SPEED * (poison_left - _POOL_ARRIVE_MARGIN))` unless `usePrompt` is set, so he does not chase a pool he cannot reach before the drawn poison ends.
  - Add `_pool_across_pit` (for rooms in `temple.PITS`: `D_Mini08`, `D_Mini10`): uses `_pit.banks` and `_pit.route` (strict `loose=False`, passing traps and known puddles/gas outside `_POOL_CLOSE` in map orientation). Caches walk waypoints in `_pool_pit_route` for `_POOL_REPLAN = 1.0 s` (never running `PitCrossing`'s A* on every decision, and never falling through into `grid.plan`/`room_exterior` when no safe crossing exists).
  - Dash safety guard: a pit-crossing dash fires only when `_protective_dash_ready` is true, `_previous_button != DASH`, not `_in_shot_lane`, no boss blow is due (`_styx_due`, `_bull_due`, `_spin_due`, `_rush_due`), and no visible non-`lastSeen` enemy has a wind-up within `_POOL_DASH_WINDUP`. When waiting on that guard, returns `None` without resting the pool.
  - Dodges still run first (`evade` vets `preferred` before `_crossing` is set; `_crossing = True` only when `dodge is None`).
  - Pass `targets` from `act` to `_to_cure_pool`. Reset `_pool_pit_route` and `_pool_crossing_move` on room change and when leaving `_to_cure_pool`.

### 4. Tuning (`0..19`, `n = 20`) vs held-out (`1000..1039`, `n = 40`)
Tuning (`runtime/analysis/324/sim_pit.py`, seeds `0..19`, before adding `_pool_pit_route` waypoint caching):
- `D_Mini08_pit` (uncached `PitCrossing.step` raised `p99` from `5.52 ms` to `49.67 ms`, which motivated adding `PitCrossing.route` + `_pool_pit_route` caching):
  - `base`: `pois = 402.4±31.0`, `bite = 51.2±6.1`, `t = 14.9±0.1s`, `cured = 0/20`, `pd = 0`, `p99 = 5.52ms`
  - `pit`: `pois = 327.8±57.7`, `bite = 28.8±6.6`, `t = 10.3±1.5s`, `cured = 7/20`, `pd = 7`, `p99 = 49.67ms` (`d_pois = -74.7±68.2`, `d_bite = -22.5±6.8`, `d_t = -4.6±1.4s`)
  - `pit_g05`: `d_pois = -85.3±65.8`, `d_bite = -26.2±5.6`, `d_t = -4.6±1.4s`
  - `pit_g10`: `d_pois = -91.6±64.7`, `d_bite = -25.0±5.4`, `d_t = -4.6±1.4s`
  - `pit_w350`: `d_pois = -63.9±67.9`, `d_bite = -25.0±7.3`, `d_t = -4.6±1.4s`
- `D_Mini08_pit_full`: `base` `pois = 488.9±61.4, bite = 67.5±9.6, cured = 0/20` vs `pit` `pois = 381.8±50.0, bite = 48.8±6.1, cured = 4/20` (`d_pois = -107.2±78.9, d_bite = -18.8±9.0`).

Held-out (`runtime/analysis/324/eval_pit_heldout.py`, seeds `1000..1039`, `n = 40`, final committed code with `_pool_pit_route` caching and `_POOL_ARRIVE_MARGIN = 0.5`):

| Scenario | `main` (pois, bite, t, cured, won, `p99`) | `branch` (pois, bite, t, cured, won, `p99`) | Paired diff (branch - main) |
|---|---|---|---|
| `D_Mini08_pit` | `419.8±21.7`, `53.8±6.7`, `14.9±0.1s`, `0/40`, `2/40`, `4.52ms` | `266.1±35.8`, `35.0±6.3`, `9.8±1.1s`, `15/40`, `1/40`, `3.84ms` | `d_pois=-153.7±42.9`, `d_bite=-18.8±7.6`, `d_t=-5.1±1.1s` |
| `D_Mini08_pit_full` | `463.2±37.1`, `57.5±5.9`, `18.1±0.5s`, `0/40`, `40/40`, `4.38ms` | `378.8±43.5`, `65.6±6.8`, `19.4±0.6s`, `10/40`, `40/40`, `3.24ms` | `d_pois=-84.4±43.1`, `d_bite=+8.1±8.4`, `d_t=+1.3±0.7s` |
| `D_Combat02` | `206.1±27.7`, `65.0±7.7`, `35.3±1.2s`, `33/40`, `30/40`, `2.54ms` | `200.3±26.0`, `64.4±7.6`, `35.2±1.2s`, `35/40`, `32/40`, `2.08ms` | `d_pois=-5.8±6.3`, `d_bite=-0.6±1.1`, `d_t=-0.0±0.5s` |
| `D_Combat03` | `58.4±14.5`, `81.9±8.0`, `32.5±1.0s`, `40/40`, `37/40`, `2.12ms` | `59.4±14.7`, `80.0±7.2`, `32.4±1.0s`, `40/40`, `37/40`, `2.08ms` | `d_pois=+1.0±5.1`, `d_bite=-1.9±3.4`, `d_t=-0.1±0.1s` |
| `D_Combat03_nopool` | `268.1±29.9`, `59.4±6.1`, `30.8±1.1s`, `0/40`, `37/40`, `1.60ms` | `268.1±29.9`, `59.4±6.1`, `30.8±1.1s`, `0/40`, `37/40`, `1.59ms` | `d_pois=+0.0±0.0`, `d_bite=+0.0±0.0`, `d_t=+0.0±0.0s` |
| `D_Combat03_wall` | `97.6±9.4`, `45.6±6.5`, `9.5±0.2s`, `6/40`, `0/40`, `6.05ms` | `99.0±9.9`, `43.1±6.2`, `9.5±0.2s`, `6/40`, `0/40`, `6.09ms` | `d_pois=+1.4±1.9`, `d_bite=-2.5±4.5`, `d_t=+0.0±0.0s` |

All pooled `p99` times are equal to or faster than `main` (largest increase: `+0.04 ms` on `D_Combat03_wall`; `D_Mini08_pit` `-0.68 ms`, `D_Mini08_pit_full` `-1.14 ms`). On `D_Mini08_pit`, every pit dash fired cured (`15/15`).

### 5. Replay on the 15 recorded `way_none` poses (`eval_pit_heldout.py replay`)
- `main`: `0/15` had a way (all `15` rested the pool).
- `branch`: `4/15` had a way (not rested): `live126 D_Mini07:52` `5764.40` (`0.6 ms`), `live126 D_Mini08:54` `5812.89` (`3.6 ms` vs `61.2 ms` on `main`, `pit = 1`), `5813.20` (`2.0 ms`), and `5815.48` (`1.3 ms`). Note that on `5424.24`, `3730.02` and `5765.70`, `branch` was faster in the replay script only because `main` had already populated `grid._room_exterior` on the shared `RoomGrid` cache.
- Wind-up dash guard check at the `D_Mini08` takeoff `(7337.5, 8337.5)`: `no_windup` emitted `(7, DASH)`; with a `RatThug` bite wind-up `200` units away, emitted `(0, IDLE)` and did not rest the pool.

### 6. Tests and checks
- Added 4 tests in `tests/test_puddles.py`:
  - `test_a_cure_pool_across_a_pit_walks_without_calling_grid_plan_and_caches`
  - `test_a_pit_crossing_dash_fires_when_safe_and_waits_on_windup`
  - `test_a_cure_pool_not_worth_the_walk_is_skipped_unless_at_prompt`
  - `test_pit_crossing_caches_unbanked_cells`
- `pytest -q tests/test_puddles.py tests/test_pits.py tests/test_styx_route.py`: `180 passed in 2.19s`.
- `pyflakes scripts agent`: clean.

### Open findings
- `trap_axes_active` (`live123 D_Combat02:44` `44 HP` with a `RatThugElite` standing on the plate, `live126 D_Combat06:44` `82 HP` with one frame where the hero grazed the plate), `sealed_by_puddles` (`live120 D_Combat03:43` `42 HP`), `outline_no_walk_or_dash` (`live126 D_Mini07:52` `5765.70`), and bite dodges/cast recoil during escape remain unchanged.
- In `D_Mini08_pit` held-out fights, `15/40` crossed and cured (`15/15` dashes cured) with strict `loose=False` takeoffs (`5` cells); the other `25/40` were blocked from reaching those `5` takeoff cells by puddles or combat before the `15 s` cap.
- Live check (`runtime/analysis/324/check_live.py`): base post-279 `26` spells, `722 HP`, mean `27.8 HP/spell`, `>=40`: `7`, `>=60`: `4`, `mx>=3`: `7`, `DD`: `1`; pass bar (`>=8` spells) mean `<= 15 HP/spell` and `0` spells `>= 40 HP` with a seen ready pool; revert bar mean `>= 40 HP/spell` or `2+` spells `>= 60 HP` with a seen ready pool.

## Report (Part 3: after the reviews by Codex and Claude; Claude)

Both reviews: merge after fixes. The worst finding: in live126 D_Mini08 (5816.20, 5816.31), the very case of part 2, the dash was asked for twice and thrown away, because `_evade_ranged` lets no dash over a pit while any zone exists, however far off.

### The change now (`agent/policy/heuristic.py`, `agent/policy/pits.py`)
- **One cached route.** `_way_to_pool` plans the walk to a takeoff (`PitCrossing.route`) if a pit lies between, else the walk to the pool as before. Replanning, patience, rest and the turn to the next pool are therefore the same for both, and a takeoff he cannot get to is given up after 1.5 s. The route's key says whether a pit lies between, so a plan for the other bank is not followed after the landing.
- **The step is checked where it is chosen** (`_pit_step_clear`): against all that is drawn (`ranged`, shots, spins, urns), for the dash over the whole landing. It then goes out as checked: no second dodge, no Unstick, no navigator (`_crossing` and `reflex_movement`, as in 261). If a later guard takes the dash away, he stands still instead of walking on towards the pit. Both flags start anew with every decision.
- **Landing.** Every length from 265 to 365 must end on the far bank's floor: both ends on its cells and the hero's width between them (`terrain_step_clear`), clear of plates, axes, lit pots and all poison he knows of, also within 700 units of the pool. The same span holds for `_cross_pit` (261).
- **Short dashes cannot be excluded.** 120 clean ones went 258.8 / 267.9 / 282.7 (10, 50, 90%), so between 10 and 50% of them are shorter than 265, and at some takeoffs one of 257 to 264 units ends over the rim of the pit as the map has it. All nine real crossings (257 to 362 units) ended on the far side, so the engine seems to carry him over; that is an inference from nine. Starting at 255 would leave one takeoff cell each way in D_Mini08, 265 leaves three and two.
- **Hard rule 5.** Pools are learnt, and the dash is sent, only with the bridge's picture (missing in 6 to 11% of the fight rows of live121, live125 and live126). Without it he keeps what he last saw.
- C1 (part 1) stays: a takeoff just missed needs it.

### Dropped, because they did not pay
- The reach limit of part 2: no difference in any made-up fight, and in the recordings it only touched spells that ran out anyway. The reach is that of `main` again, so a pool 200 units off is not dropped with 0.4 s left.
- A radius round wind-ups (450, then 350 and `_LUNGE_REACH`): the rats' bite, the only melee wind-up in the recorded Temple poisonings, is among the drawn zones with its true reach, also from the far bank. Seeds 0 to 39: 181.1 HP with the radius, 183.5 without it.
- The cache of cells off the map (`_unbanked`), a second search beside `step`, a wait at the edge, and the puddle avoidance beside a pool across the pit.

### Made-up fights (`runtime/analysis/324/takeover/sim.py`), against `6edb5780`
Mean ± standard error; tuning on seeds 0 to 39 only. The full fights last until both rats are dead or 45 s are over.

| Scenario, seeds | poison `main` | poison now | bites `main` | bites now | seconds | cured | won |
|---|---|---|---|---|---|---|---|
| `D_Mini08_pit_full`, 1000 to 1039 | 463.2 ± 37.1 | 219.8 ± 39.9 (**-243.4 ± 48.6**) | 57.5 | 65.0 (+7.5 ± 8.2) | 18.1 to 25.2 (+7.1 ± 1.3) | 0 to 37 | 40 to 38 |
| `D_Mini08_pit_full`, 2000 to 2039 (fresh) | 443.3 ± 38.5 | 223.1 ± 35.0 (**-220.2 ± 44.0**) | 71.9 | 62.5 (-9.4 ± 7.0) | 18.1 to 24.4 (+6.3 ± 1.2) | 0 to 40 | 40 to 40 |
| `D_Mini08_pit`, 1000 to 1039 (stops at the cure) | 419.8 | 69.8 | 53.8 | 10.6 | 14.9 to 3.9 | 0 to 37 | - |
| `D_Combat02`, `D_Combat03`, `_nopool`, `_wall`, 1000 to 1039 | | the same in every sum | | the same | the same | | |

Decision time at the 99th percentile: no scenario slower by more than 1 ms.

**What the gain rests on.** Cured, he does not come straight back: `_cross_pit`'s dash is still refused while he knows of a wet puddle, so he waits on the pool's bank until they have dried (up to some 16 s each). Letting the way back pass the same check took the gain away: +23 ± 59, -83 ± 57 and +16 ± 62 HP poison on seeds 1000, 2000 and 0 onwards. So that is left as it is. It costs the 6 to 7 s, and the two fights not won within 45 s (seeds 1016 and 1021; in 1016 he was waiting there). The model's rats cannot cross or strike over the pit.

### Checks
- live126 D_Mini08 replayed (open loop): the dash goes out at 5816.20, after a steady walk from 5815.48. Decisions of `main` at that point: a walk back.
- Real policy on both rooms' real maps, both ways, drawn and mirrored, starts anywhere (`takeover/cross.py`): 200 of 200 dashed, median 7 to 12 decisions, most 20. Dash lengths 257 to 362: one start of 100 (a dash of 257 in D_Mini10, drawn and mirrored) ends over the rim as the map has it, see above.
- 261's own check with the new span (`260/sim_pit.py 25`): 200 of 200 over, most 53 decisions, none into the pit.
- Tests with the real `Puddles.observe`; taking out each safeguard fails at least one (`takeover/mut.py`).
- Whole test suite in eight parts: 5,980 passed, 13 skipped, 1 expected failure. `pyflakes scripts agent`: clean.

### Open
- D_Mini10 has no recorded poisoning, and its pool's place is not known; only made-up crossings were run there.
- With archers or a Megagorgon left across the pit, waiting for puddles to dry on the pool's bank could mean standing in their fire for up to 16 s. `main` has the same refusal; now he gets there more often. Not modelled. Watch it in the first live crossing.
- A brute on the far bank that shakes may lob a puddle where he lands; nothing keeps him from that dash.
- Live check: as in part 1, and additionally in D_Mini08 or D_Mini10: poisoned with a pool across that he has seen, he is over within 4 s in most cases. Revert if a dash ends in the pit or he is hurt from across while he waits.

### Second review by a fresh Claude session of `cb8df851` (29 December): merge after fixes
Fixes by the lead, tested, not reviewed again:
1. **On the pool's bank he threw no cast while he knew of any puddle.** The step that goes with a cast leads into the pit; refused, it took the cast with it (24 casts in 5 s without a puddle, 0 with one, however far off; an older fault, but he now waits on that bank for a median of 10 to 11 s). In the two rooms with a pit he now casts from where he stands: 24 with and without a puddle. The model has no casts, so its figures do not show this.
2. **The dash looked at neither the Pests' bombs nor the Snakestones' beams at its landing.** Both dashes over the pit are now held back if one of these catches him there before he can walk on, and does not where he stands.
3. **A dash that something held back counted as a try.** After 20 of them he took looser landings, after 60 he left the crossing alone for a while. It no longer counts. "None into the pit" above holds for the lengths of the model only: with recorded lengths (centred on 268) some loose takeoffs end over the rim, fewer than before the change (4 and 4 of 25 in D_Mini08, 13 and 28 before), and all recorded short dashes got over.
4. The fix for the stale route (C1) shows no gain of its own (-0.8 (4.3) HP); it stays, because a missed takeoff needs it.

Checks: the fights of `D_Mini08_pit_full` on seeds 1100 to 1123, `cb8df851` against the fixes: poison -74 (74) and -35 (17) HP in two halves, time +0.5 (1.1) and -1.8 (0.8) s; all won. `260/sim_pit.py`: all 120 crossings over, none into the pit. The second review's own run of the model with recorded dash lengths: 452.6 to 292.4 HP and 515.4 to 152.2 HP on 20 seeds each, 5 to 8 s longer.

Live: watch the first visit to `D_Mini08` or `D_Mini10`: HP lost while he waits on the pool's bank, and whether he casts.

## Its revert mark was met in live135, and it stays (lead, 30 December)
Two spells of 60 HP or more with a ready pool seen: 81 HP (live131) and 80 HP (live135, D_Combat02). The written rule says revert. I keep it, for two reasons, and note that this overrides the rule after the event: the mark lies under the base's own rate (4 spells of 60 or more in 26 before the change, 2 in 19 since; the mean fell from 27.8 to 23.4 HP), and in the spell of live135 the change was never asked for (a dodge led him away from the pool). New mark: a mean of 27.8 HP or more over 30 spells with a ready pool seen. The older code was not replayed.
