# 324: he stands in the rats' puddles while poisoned, and the poison stacks
Status: IN PROGRESS
Owner: Antigravity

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
- **Cure-pool dash routes across pits (`D_Mini08`):** `_way_to_pool` uses `allow_dash=False` and `_step_to_pool` only walks, so in `D_Mini08` he cannot plan a route across the pit to pool `546042` (`allow_dash=True` found `3` legs). Adding dash-across-gap routing to cure pools is a separate change.
- **Slow decision stall (`live126 D_Mini08:54` `f=109071`):** `policy.act()` took `0.753 s`, leaving him against the wall for two stacks (`2->4`) before the next decision.
- **Cast recoil triggering `_failed_moves` (`live126 D_Mini08:54` `5813.10`, `D_Mini07:52` `5765.70`):** after casting, backward drift invalidated headings in `_note_stall`, causing `0.5 s` stands on the `preferred` pass.
- **Big-picture ceiling:** `C1` fixes one concrete stale-route bug (`live126 D_Mini07:52` `5764.40`), not the whole `722 HP` post-279 cost. The remaining large spells come from pit-separated pools (`D_Mini08`), `AxeTrap`-blocked pool routes (`D_Combat02`/`D_Combat06`), un-replenished used pools (`D_Mini13`), and bite dodges/cast recoil during escape (`D_Combat03`/`D_Combat06`/`D_Mini07`/`D_Mini08`).
