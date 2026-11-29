# 040: Combat: survive the elite Witch volleys, the Doomstone and the Inferno-Bomber mini-bosses
Status: IN PROGRESS (round-two implementation ready for independent review)
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Cut the damage the heuristic takes from the two attacks that killed it most in live032: the elite Witch's volleys and the Doomstone mini-boss's rays. Keep the gains elsewhere.

## Context
- **Live032 deaths and damage** (`runtime/logs/live032.jsonl`; heroDamage rows de-duplicated; runs `heuristic-baseline-live032b` and `-c`):
  - A_Combat20 at depth 11 and again at depth 10. The room's damage was dominated by the elite Witch's `LightRangedWeaponElite`.
  - A_Combat08B at depth 9: 95 of 110 damage from `LightRangedWeaponElite` (19 hits).
  - A_MiniBoss04 at depth 7: `HeavyRangedWeaponSplitter` 110 (55 hits) and `HeavyRangedSplitterFragment` 27 (27 hits).
  - Earlier ledger (live029+030): elite Witch 480 and Doomstone 289 (`runtime/analysis/damage_by_attacker_029_030.txt`).
- **Elite Witch** (game data: `EnemyData.lua` LightRangedElite, `EnemyWeapons.sjson` LightRangedWeaponElite):
  - It inherits LightRangedWeapon, with Spread 20.
  - `PreAttackDuration` 0.25 s, then `AIFireTicksMin/Max` 3 shots at 0.15 s intervals; `PostAttackDuration` 0.5 s.
  - HealthBuffer 120 (an armour bar).
  - The charge pose `EnemyWretchCasterAttackCharge` is drawn. Today the heuristic answers it only in boss rooms (`_BOSS_ROOM_REACH`); in normal rooms it closes in (`_CLOSE_THREATS`).
- **Doomstone mini-boss** (`HeavyRangedSplitterMiniboss`):
  - Weapon `HeavyRangedWeaponSplitter`: 8 projectiles 45° apart, fired 0.25 s apart, so a ray sweeps around. `FireDuration` 3.75 s; `AIAttackDistance` 50.
  - Fragments (`HeavyRangedSplitterFragment`) break off. Their visible enemy entries (the fragments are enemies in `obs.enemies`) are in the log.
  - 037 deferred drawn-ray avoidance, because ray geometry is not readable from Lua. The attack onset is visible through the mod's fired-ago export.
  - Use the logged hero, Doomstone and fragment positions and the hit times to find where and when he was hit: distance, bearing relative to the stone, and time since fire onset. Derive a movement rule from that and the documented timing, and justify it.
- **Elite Inferno-Bomber mini-boss** (A_MiniBoss01, `BloodlessGrenadierElite`). Over its four live032 visits it took 24-219 HP per visit; once the hero ended on 3 HP and died in the next room.
  - Damage: `BloodlessGrenadierCluster` 300, `BloodlessGrenadierRangedElite` 132, `BloodlessGrenadierDeathDrop` 24.
  - The lob sidestep exists (`Enemy_BloodlessGrenadierAttack_Charge`, reach 1400), but the cluster bombs still land. Find the cluster attack's data and its visible cue in the game scripts, then handle it in the same way.
- **Hard rule 5:** policy input is visible information only. The fire onset, the drawn charge poses, positions and health bars are visible. AI timers are not.
- **The heuristic is the BC teacher.** Obs layout v4 must not change unless that is unavoidable and argued.

## Scope
- **May edit:** agent/policy/heuristic.py, agent/env/navigation.py if needed, tests/, docs/knowledge/enemies_bosses.md.
- **Must not touch:** mod/, scripts/run_agent.py, collab/STATUS.md, AGENTS.md.
- **Hard rules:**
  - Do not launch or drive the game.
  - Work in your own worktree and branch, and commit there only.
  - Never commit runtime/, runs/ or backups/.
  - No absolute home paths in committed files.

## Acceptance criteria
- An offline replay of the live032 frames named above (and of live029/030 frames with the same attackers) projects how many logged hits the new decisions would avoid, against today's heuristic. Label it as a projection.
- No regression on the existing combat tests. New tests run several decisions in a row, with position and facing updated each step, and fail on the parent.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` are clean.

## Report

Round two on `040-ranged-killers` merged main at `0d9b571` in `25ba044` without conflicts. The merged heuristic from main is byte-identical to the original `43aecd0` baseline. The branch was tested offline with the existing observation v4 and bridge. No game or save operations were needed.

- **Doomstone.** The spoke proxy anchors to the visible enemy pose for a 4.25 s game-time window. A fresh fire cue can replace it after 0.3 s. The bridge exposes fire age for up to 2 s, so after it expires the heuristic advances at the 0.1 s decision floor. A visible HP drop can break a predicted safe hold. Safe turns, swings and ordinary combat fallback are covered by regressions. A fresh cue still can be a fragment spawn. On sampled live032 resets with age at most 0.15 s, the shot ledger labelled 296 fragment spawns and 38 main launches. Only two fragment spawns and one main launch coincided with a newly visible fragment entry. That was insufficient to filter the generic cue without suppressing actual volleys.
- **Joint escape.** Walk and dash candidates are scored by their worst clearances across active Witch, Doomstone, Bomber and Brimstone cues. The walk guards use 039's 2:1 world diagonal for trap, fuse, lava and ranged checks. Dash candidates check three landing distances for the same movement geometry. Normal combat can take over when its next step clears the active hazards. A guarded retreat can swing at a target already within reach and facing tolerance.
- **Witch and Bomber.** Witch release refreshes the axis from visible facing, with Spread 20 and a 105-unit clearance buffer in the policy. The cluster uses a 280 × 162.4 launch-centred ellipse. The drawn ordinary lob charge still gets its existing reflex. The actual centres of individual cluster bombs are unavailable to the policy.

### Offline projection across volleys

Each triple is **parent / 13508f6 / round two**. Parent is merged main `0d9b571`. The totals include live029, live030 and live032 through 13:48:27 UTC. Exposure is evaluated at every sampled decision in each complete volley window. Attack presses are emitted sword-attack actions. The evasion share counts moving reflex decisions and excludes tracked approach pulses. The final column counts decisions that project exposure at the time of a matched logged hit, using the same policy traces. Matching requires the recorded hero to lie within the geometric proxy at the hit timestamp.

| Attacker or attack | Decisions per policy | Exposed decisions | Attack presses | Evading | Exposed at matched hit times |
|---|---:|---:|---:|---:|---:|
| Elite Witch | 2,006 | 1,744 / 961 / 918 | 271 / 16 / 66 | 3.2% / 88.3% / 78.4% | 81 / 29 / 20 of 95 |
| Doomstone | 2,970 | 1,007 / 347 / 56 | 510 / 166 / 356 | 1.9% / 16.3% / 38.2% | 182 / 58 / 5 of 298 |
| Elite Bomber cluster | 682 | 433 / 61 / 63 | 72 / 9 / 39 | 9.4% / 50.3% / 63.5% | 34 / 0 / 1 of 41 |
| Elite Bomber lob | 4,549 | 2,323 / 2,373 / 2,303 | 537 / 240 / 366 | 16.2% / 30.8% / 40.9% | 23 / 22 / 20 of 41 |

For the live032b/c window, exposure was 466 / 326 / 315 for Witch, 84 / 51 / 5 for Doomstone, 152 / 19 / 23 for cluster and 543 / 633 / 545 for lob. The cluster's projected exposure rose by two decisions overall from `13508f6`, while attack presses rose from 9 to 39. All four attacks still produced fewer attack presses than main in the replay.

The evaluator uses the shot ledger for labels, source, launch angle and launch age. Each policy receives only recorded visible observations with simulated hero movement. The projection uses 54-unit walks, 300-unit instantaneous dashes, measured 2:1 diagonals and a 0.099 s sample floor. It uses a Witch cone with ±20° and 55 units of padding, eight Doomstone rays 0.25 s apart with 2.5 s lifetimes and 55 units of padding, and 280 × 162.4 Bomber ellipses. The cluster ellipse is centred on the recorded launch position. The lob ellipse is centred on the recorded hero at launch. Enemy positions and targeting follow the original frames. Walls, hitstun, changed kills, projectile clipping and attack interruptions are outside the simulated movement. Logged fragment and death-drop hits lack reliable geometry and are unscored. The geometry JSONL records the inputs and per-volley counts. These projections leave gameplay damage and actual attack effectiveness unverified.

### Verification

```sh
git show 0d9b571:agent/policy/heuristic.py > runtime/040-main.py
git show 13508f6:agent/policy/heuristic.py > runtime/040-previous.py
repo=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  runtime/040-main.py runtime/040-previous.py \
  "$repo/runtime/logs/live029.jsonl" "$repo/runtime/logs/live030.jsonl" "$repo/runtime/logs/live032.jsonl" \
  --until 2026-11-29T13:48:27Z --geometry runtime/040-round2-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  runtime/040-main.py runtime/040-previous.py runtime/040-032.jsonl \
  --since 2026-11-29T06:16:22Z --until 2026-11-29T06:54:30Z \
  --geometry runtime/040-round2-bc-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

Both replay commands completed. Pytest passed all 636 tests, with the existing read-only live032, A_Combat11 and agent3 fixture links. Copying the updated test file into an archived `13508f6` checkout and selecting the nine round-two cases produced nine expected failures. Pyflakes and the whitespace check passed. Logs, extracted frames, review outputs and geometry remain in the worktree's ignored `runtime/`. Independent review and live validation are pending.
