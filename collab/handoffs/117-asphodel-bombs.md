# 117: Asphodel bomb throwers
Status: DONE (merged; live check pending)
Owner: Antigravity
## Goal
Cut the health lost to Grenadiers and Pitchers in Asphodel.
## Context
- live078 and live078b (bridge logs `runtime/logs/live078*.jsonl`, 13 Asphodel room visits): 706 health lost, Grenadiers 223, Pitchers 104. Counting script: `runtime/analysis/112/live.py` in the main checkout. live076 and live075 have more visits.
- Earlier analysis and telegraph work: handoffs 109 and 110, `runtime/analysis/asphodel2/report.md`, `docs/knowledge/`. Lava limits where the hero can go: handoffs 103, 108, 112. The policy is `agent/policy/heuristic.py`.
## Work
1. For every Grenadier and Pitcher hit in those logs: what was drawn before it (throw pose, landing marker, fuse), how long it was visible, whether `obs` carries it, what the hero did.
2. Implement the one or two changes with the best evidence: stepping out of the drawn landing area, or killing the throwers sooner. Never trade a bomb hit for lava.
3. Replay over the recorded Asphodel rooms, and confirm Tartarus decisions do not change unless you intend it.
## Scope
`agent/policy/heuristic.py`, related `agent/policy/` and `agent/env/` files, tests, this handoff. Task 116 edits the Fury code in the same file: keep changes to your own code paths. No mod changes; if a visible cue is missing from obs, describe it.
## Acceptance criteria
Report per-hit counts, the fixes with replay evidence, and what only a live run can show. New tests fail on the old code.

## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
Status: READY FOR REVIEW on `fix/117-bombs`. No mod or game files changed.

### 1. Per-hit analysis (visible cues, `obs` coverage, hero behaviour)
Streamed `live078` and `live078b` (13 Asphodel visits, 32 hits, 327 HP: Grenadiers 223 HP / 21 hits, Pitchers 104 HP / 11 hits), plus `live076` (7 hits, 76 HP) and `live075` (19 hits, 184 HP) via `runtime/analysis/117/analyze_bombs.py`, `deep_dive.py`, `room_context.py`, and `pitch_and_lob_stats.py` in the main checkout:

| Source (`live078` + `live078b`) | Hits | HP | Drawn before hit & visibility | Carried in `obs`? | What the hero did |
| --- | ---: | ---: | --- | --- | --- |
| `BloodlessGrenadierCluster` | 10 | 99 | `Enemy_BloodlessGrenadierIdle` (0.5 s) then 3 bombs 120 deg apart (`Speed=1200, Gravity=10000`, `GrenadierShadow` + `Projectile_BloodlessGrenadierActivate`, 0.3 s fuse); detonated 0.74-0.89 s after fire | Idle windup filtered out (`AgentBridge.lua`); `firedAgo` + `angle` + pos carried; no projectile/shadow rows | 10/14 volleys hit. Hero dashed outside the modelled 280-unit circle (`clearance >= 1`) then walked back to 257-462 ellipse distance before detonation |
| `BloodlessGrenadierDeathDrop` | 5 | 60 | `OnDeathWeapon` (`Enemies.sjson:884`); no throw pose; shadow + touchdown graphic for 0.62-0.63 s (`DamageRadius=280`, `y_scale=0.58`) | Unit drops from `obs["enemies"]` on death; dropped bomb/shadow not in `obs` | 5/14 drops hit. Policy tracked death lobs only for `_DIVE_UNITS`; hero stood on corpse (`disp <= 29` in last 0.25 s) |
| `BloodlessGrenadierRangedElite` | 6 | 64 | `Enemy_BloodlessGrenadierAttack_Charge` drawn 0.22-0.28 s, then `GrenadierShadow` + 0.3 s fuse; hit at 1.08-1.16 s after fire | Charge pose (`_LOB_CHARGE`) + `firedAgo` carried; shadow/touchdown graphic omitted | 6/52 lobs hit. 3 missed `_lob_zones` because decision gaps put `firedAgo` at 0.27-0.40 s (`> 0.15`); others walked slowly (`57-80` units in 1.0 s) when `distance > attack_range` prevented dashing |
| `BloodlessPitch` / `BloodlessPitchCurve` | 7 | 64 | `Enemy_BloodlessPitcherAttack_Charge` drawn 0.43-0.47 s (2.48 s on one staggered unit); rolling green projectile + `SlingShotShadow` + 1.4 s fuse flash; hit 0.01-0.73 s after fire (`0.09-1.02` s in `live075`) | Charge pose + `firedAgo` + release `angle` carried (`AITrackTargetDuringCharge=false`, snaps 0-9 deg at fire); projectile/flash omitted | 7/15 shots hit (`6/9` straight `BloodlessPitch`). Zero Pitcher logic in policy; hero walked into or stood along the firing line (`lat <= 21` on all 10 `BloodlessPitch` hits, `<= 48` on all 7 `BloodlessPitchCurve` hits across `live075`-`078b`) |
| `BloodlessPitcherDeathLob` | 4 | 40 | `OnDeathWeapon` (`Enemies.sjson:957`); no throw pose; vertical lob (`DamageRadius=200`, `y_scale=0.58`); hit 0.87-0.91 s after death | Unit drops from `obs["enemies"]` on death; lob/shadow not in `obs` | 4/10 lobs hit. Untracked in `_asphodel_threats`; hero stood still on corpse after kill |

Target priority negative result: across the 6 rooms with Grenadier/Pitcher damage in `live078`+`live078b`, Grenadiers/Pitchers coexisted with other enemy types on only 455 of 8,234 combat frames (5.5%), and 199 of the 327 HP occurred in rooms containing only Grenadiers and Pitchers. Changing kill priority has negligible leverage compared to dodging the drawn landings and Pitcher shots.

### 2. Changes (`agent/policy/heuristic.py`, scoped to Asphodel `B_*`)
All changes sit in `_asphodel_threats`, `_ranged_threats`, and `_evade_ranged`, scoped to `B_*` rooms (except `_asphodel_blasts` owner tracking cleanly reset per room/episode) so Tartarus (including `A_MiniBoss01` `BloodlessGrenadierElite`) and Fury code paths are untouched:
1. **Death drops and death lobs (`_asphodel_threats`)**: extend death-bomb source tracking to `_BOMBERS` (`_DEATH_DROP_RADIUS = 310.0`, `_DEATH_DROP_WINDOW = 0.85`) and `_PITCHER_UNITS` (`_DEATH_LOB_RADIUS = 240.0`, `_DEATH_LOB_WINDOW = 0.95`) when unarmoured (`armorFrac is None` and `hpFrac <= 0.70`, covering `live078b` `0.26` and `live076` `0.44` last-frame HP; 0 non-death disappearances across 26 deaths in `live076`-`078b`). Skip disappearances caused by the optional 107 padded-camera filter (`camera_view.on_screen` near/beyond `EDGE_MARGIN - 100`, or velocity-extrapolated position leaving `EDGE_MARGIN` across the decision gap) and cancel any active `_asphodel_blasts` entry if its unit `id` reappears in `obs["enemies"]`; across `live078`, `live078b`, and `live076` with optional filter 107 enabled, false death cues dropped from `3` to `0`. Enable certified dash priority during the first 0.25 s if still deep inside the blast.
2. **Cluster & Ranged Lob fixes (`_ranged_threats`, `_evade_ranged`)**:
   - **Cluster bound justification**: `BloodlessGrenadierCluster` fires `NumProjectiles = 3` (`ProjectileAngleOffset = 120`, `ProjectileAngleOffsetScaleY = 0.75`, `ProjectileInterval = 0.075`, `AutoLock = true`, `Speed = 1200`, `Gravity = 10000`) with `DamageRadius = 280` and `y_scale = 0.58`. Inspection of `live078b` (`f=21576`, `52122`, `53182`) shows the three headings cannot be read from `obs`: `enemy["angle"]` spins by ~40-55 deg per logged frame (`26-63` deg off `info.shots[0]["angle"]`), and even with true `info.shots[0]["angle"]`, hits 14 (`284.4`), 24 (`298.0`), and 31 (`305.3`) exceed `280` around three rigid `120`-deg offsets at `144`. Because vertical lobe offsets scale by `0.75` and blast radii scale by `0.58`, worst-case reach in the `y_scale = 0.58` metric is `144 * 0.75 / 0.58 + 280 = 466.2`. Across all 10 recorded Cluster hits (`live078` + `live078b`), `y_scale = 0.58` ellipse distances from shooter origin are `256.8, 272.1, 290.5, 297.0, 327.1, 333.2, 339.4, 342.4, 346.0, 462.0`. `_ASPHODEL_CLUSTER_CLEARANCE = 465.0` is the smallest clean 5-unit bound covering every recorded hit (including `live078b` `f=52136` at offset `-254, 224`, `ell_0.58 = 462.0`) with `_ASPHODEL_CLUSTER_WINDOW = 0.95` s.
   - Accept Bomber `firedAgo` resets across decision gaps (`<= max(0.45, dt + _FRAME_SECONDS)`) using `_hero_trail` to interpolate hero position at launch; allow certified dashes out of `_lob_zones` when decision cadence is slow (`_decision_seconds > 0.15`) or still deep inside after 0.30 s; enforce `guarded_escape` (`LavaView.walk_clear`, `landing_clear`, `escape_zones`) for all `B_*` ranged threats.
   - In `dash_score` under `guarded_escape`, check `zone.clearance(near, far) >= (1 if gap >= 1 or zone.normals else gap)` across all threats so an escape dash from one occupied blast (`gap < 1`) cannot land deeper inside another occupied blast over `(0.75..1.4) * dash_distance`.
   - In `_evade_ranged`, remove `not (guarded_escape and exposed)` on the stationary-attack fallback (`if attack is not None and self._attack_cooldown == 0:`) so a trapped hero in a small dry lava pocket with no walk or dash improving clearance keeps its stationary attack in range rather than idling.
3. **Burn-Flinger dodge & lane limits (`_asphodel_threats`)**: treat late `Enemy_BloodlessPitcherAttack_Charge` (`ago >= 0.20`, or `<= 400` and `ago >= 0.12`) as a `_PITCHER_CHARGE_CLEARANCE = 95.0` corridor along the current bearing so the hero keeps sidestepping through release; on first sighting of a Pitcher (`old_age is None`), require `fired <= _PITCHER_FIRST_RELEASE` (`0.12` s) so stale shots (`firedAgo <= 0.35`) seen on entry do not spawn false lanes; on confirmed release, track a `_PITCHER_LANE_WIDTH = 65.0` corridor along `enemy["angle"]` for `_PITCHER_FLIGHT = 0.90` s, with certified dash priority inside `600` units during the first `0.25` s. **Lane limits**: `BloodlessPitch` has `Fuse = 1.4` s (`Speed = 1650`, `Accel = -450`), so `_PITCHER_FLIGHT = 0.90` s drops slow/late shots past `0.90..1.40` s (`0.01-0.84` s across recorded hits, `1.02` s max in `live075`); homing `BloodlessPitchCurve` (`MaxAdjustRate = 200`, `AdjustRateAcceleration = 100`) bends away from the straight launch lane beyond roughly `0.5` s / `> 600` units because `obs` does not carry live projectile coordinates.

### 3. Verification (commands and results)
- **Baseline vs candidate full replay** (`replay_eval.py` against `35f939e`, then `compare_replay.py` and `closed_loop_hits.py` under `nice -n 19` with symlinked main-checkout `runtime/` maps):
  - **Tartarus**: `0 / 10,740` (`live078`), `0 / 21,270` (`live078b`), `0 / 21,631` (`live076`) changed.
  - **Fury / Asphodel_MB / Other**: `0` changed across all three sessions (`19,205` Fury, `962` Asphodel_MB, `2,653` Other decisions).
  - **Asphodel decisions changed**: `245 / 5,489` (`live078`), `292 / 2,681` (`live078b`), `53 / 3,947` (`live076`).
  - **Asphodel `ATTACK` count (`main -> fix`)**: `666 -> 622` (`-44` net across `Asphodel`: `live078` 35 lost / 7 gained, `live078b` 22 lost / 6 gained, `live076` 0 / 0; `839 -> 795` including `Asphodel_MB`). All 44 drops in open-room replay switched to certified escaping walks/dashes; stationary attacks with no improving escape (lava pocket) are preserved.
  - **Single-step `LavaView` safety** (`lava_hit` / `pit_hit` `main -> fix`): `live078` `22->23` / `29->29`, `live078b` `23->22` / `32->31`, `live076` `40->40` / `27->28`.
  - **Asphodel CPU p99 (`main -> fix`)**: `8.10 -> 8.57 ms` (`live078`), `15.68 -> 17.39 ms` (`live078b`), `53.92 -> 56.71 ms` (`live076`).
  - **Asphodel 180-deg reversals (`main -> fix`)**: `6 -> 12` (`live078`), `11 -> 12` (`live078b`), `10 -> 10` (`live076`).
  - **Optional filter 107 replay** (`camera_view.enemy_view` on `live078`, `live078b`, `live076`): `0` false death cues across all three sessions (`[]`, `[]`, `[]`; down from 3 in Round 1).
  - **Closed-loop hit-window counterfactual (`closed_loop_hits.py`, inferred offline projection)**: assumes fixed 540 u/s walk and 300 u dash displacements, frozen enemy aim and projectile paths after release, static hit-proxy geometry, 120-frame room warm-start, and ignores walls/pillars in rollouts. Under those assumptions: `live078` avoids `63 / 98` HP (`lava=0, pit=0`); `live078b` avoids `202 / 229` HP (including `f=52136` at offset `-254, 224` now `AVOIDED`; `f=22288`/`22289` show `lava=True` only under the 120-frame warm-start while single-step replay lava decreased `23->22`); `live076` avoids `72 / 76` HP (`lava=0, pit=0`). Combined projected total under these assumptions: `337 / 403` HP (`83.6%`).
- **New & touched tests (plus mutation suite)**:
  - `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_asphodel_bombs.py` -> **17 passed in 0.17 s** on `fix/117-bombs`.
  - In-process mutation checks on `tests/test_asphodel_bombs.py`:
    - Death windows cut to `0.01` s -> **4 failed, 13 passed** (`test_grenadier_and_pitcher_death_bombs_trigger_escape_even_on_last_enemy`).
    - Pitcher flight cut to `0.04` s -> **1 failed, 16 passed** (`test_pitcher_late_charge_and_release_corridor_sidestep`).
    - `LavaView.landing_clear` bypassed -> **1 failed, 16 passed** (`test_landing_clear_blocks_dash_grazing_lava_edge`).
    - `LavaView.walk_clear` bypassed -> **1 failed, 16 passed** (`test_walk_clear_blocks_step_grazing_lava_edge`).
    - `_ASPHODEL_CLUSTER_CLEARANCE = 320.0` -> **2 failed, 15 passed**; `= 425.0` -> **1 failed, 16 passed**.
  - `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_asphodel_bombs.py tests/test_bc05_hazards.py tests/test_asphodel_telegraphs.py tests/test_policy_heuristic.py tests/test_spawn_circles.py` -> **328 passed, 17 skipped in 7.40 s**.
  - `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` -> both clean.

### 4. Open issues & what only a live run can show
- Full `pytest` suite was not run here per hard rule (pending between-batch run by lead).
- Only a live batch measures actual HP reduction, whether `465` clearance delays re-entry slightly on tight lava islands, and whether `BloodlessPitchCurve` homing bends or tail `0.90-1.40` s shots warrant wider/longer tracking.
- Slow Asphodel decision gaps (`0.25-0.88` s) still limit walking escapes when dashes are on cooldown or blocked by lava (`live078 f=30101`, `live078b f=18352`).
