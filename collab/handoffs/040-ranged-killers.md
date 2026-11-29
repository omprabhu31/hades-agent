# 040: Combat: survive the elite Witch volleys, the Doomstone and the Inferno-Bomber mini-bosses
Status: IN PROGRESS (round-three implementation ready for independent review)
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

### Round three

Merged main `cb2ff29` in `21024bb`. The policy still uses observation v4, the existing bridge and visible inputs. Game and save operations were outside this offline check.

- **Damage dash and terrain.** A clear lane yields to the existing close-damage dash. When the ranged dash scores tie, the nearest attacker's opposite bearing breaks the tie. Ranged moves use the same door-aligned terrain grid and segment check as CombatApproach, including the longest sampled dash segment. Walk stalls persist when the threat set changes in the same room visit.
- **Witch.** The charge keeps its ±20° cone. Released bolts each hold their visible source and facing as a forward lane. `EnemyProjectiles.sjson` gives `LightRangedWeapon` lateral vertices of ±24 units and a 1,200-unit range. The policy and evaluator use a 55-unit full lane, including 3.5 units of padding on each side.
- **Doomstone.** A qualifying fire reset adds a spoke pattern. Older patterns expire on their original 4.25 s lifetime. The existing 0.3 s guard filters closely repeated generic cues. A reported HP drop can still break a predicted safe gap.
- **Bomber and Brimstone.** `WeaponData.lua` gives the cluster its idle animation and a 300-unit selection cap. Projectile identity is only in `info.shots`, so the policy applies that cap to the visible generic fire cue. Once clear, the policy accepts ordinary safe combat movement and holds when a route would return to a live zone. The joint Brimstone guard retains the initial bearing for 0.6 s so the hero has time to leave the 100-unit buffer after the fresh fire cue disappears. Rejected combat turns discard their strafe updates.

#### Reviewer fixtures

| Fixture | Round-three result |
|---|---|
| Melee attacker 20 units east and a released Witch lane clear of the hero | Visible HP drop produces a west dash, as on main. |
| Witch firing straight west, hero 60 units off the lane | Hero walks east towards the Witch with the normal approach. |
| Witch 500 units east and a mapped wall 25 units north | Both the walk and damage dash take the clear south side. The dash also works after the alignment anchor disappears. |
| Doomstone cue resets 0.4 s into an older volley at a new angle | The hero clears the old spoke by at least 50 units within two pulses and can cross its former line after expiry. |
| Two Bombers 200 units east and west | Hero leaves both ellipses by the third pulse, holds clear through the 1.3 s cue and resumes normal approach when it expires. |
| Witch 500 units east, Brimstone 400 units south | Brimstone clearance reaches 102.3 units on the third pulse and stays there through the fixture. |
| Bomber fire 325 units away | Hero approaches without the cluster dodge. |
| Known blocked walk followed by a second Witch's cue | The blocked direction remains in the stall set. |

#### Offline projection across volleys

Each triple is **main `cb2ff29` / `15a5426` / round three**. Logs are live029, live030 and live032, through 13:48:27 UTC on 29 November. Counts are sampled decision endpoints within labelled windows. The Witch lane scores the union of actual shot-ledger bolt lanes within each volley window. The cone column retains the earlier ±20° first-shot proxy with 55-unit padding. The revised grouping gives 1,999 Witch decisions per policy. Hit-time matching uses the same cone, ray or ellipse proxy for all three policies. Evasion counts moving reflex decisions and excludes planned approach pulses.

| Attacker or attack | Decisions per policy | Projected exposed decisions | Attack presses | Evade share | Projected exposure at matched hit times |
|---|---:|---:|---:|---:|---:|
| Elite Witch | 1,999 | Lane 595 / 21 / 49, cone 1,737 / 918 / 1,611 | 270 / 65 / 126 | 3.2% / 78.5% / 17.7% | 81 / 20 / 66 of 95 (cone) |
| Doomstone | 2,970 | 1,007 / 56 / 125 | 510 / 356 / 284 | 1.9% / 38.2% / 10.0% | 182 / 5 / 7 of 298 |
| Elite Bomber cluster | 682 | 433 / 63 / 101 | 72 / 39 / 41 | 9.4% / 63.5% / 27.9% | 34 / 1 / 2 of 41 |
| Elite Bomber lob | 4,549 | 2,323 / 2,303 / 2,531 | 537 / 366 / 412 | 16.2% / 40.9% / 20.7% | 23 / 20 / 28 of 41 |

In a separate Doomstone projection with round three held constant, retaining overlaps moved exposure from 130 to 125, attack presses from 291 to 284 and evading decisions from 267 to 296 of 2,970. The full round-three comparison has higher projected Doomstone exposure and fewer attacks than `15a5426`. The Witch and lob revisions recover attacks and reduce evasion, with higher projected exposure than `15a5426`. Ordinary lob exposure also exceeds main. The lob data therefore do not support an unchanged-exposure claim for the reduced evasion.

The replay's room geometry set was **`A_Combat11.json` only**, SHA-256 `eff5bd2803cd753cab30ef8d98b6f97d1d6d1dd01d4bb91236cf483cb1f6a3d7`. All policies shared that set and the recorded door anchors. Geometry constrains candidate selection where aligned. The nominal 54-unit walk and instantaneous 300-unit dash do not simulate collision resolution, hitstun, enemy reactions to simulated movement or changes to kills. The danger geometry uses the window, width, duration, interval and reach values in the first row of `runtime/040-round3-geometry.jsonl`. Fragments and death drops remain unscored. The synthetic regression covers policy re-anchoring to a fragment cue. All replay artefacts are worktree-local.

```sh
git show main:agent/policy/heuristic.py > runtime/040-main.py
git show 15a5426:agent/policy/heuristic.py > runtime/040-15a5426.py
repo=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  runtime/040-main.py runtime/040-15a5426.py \
  "$repo/runtime/logs/live029.jsonl" "$repo/runtime/logs/live030.jsonl" "$repo/runtime/logs/live032.jsonl" \
  --until 2026-11-29T13:48:27Z --geometry runtime/040-round3-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

The replay and single-pattern projection completed. Pytest passed **649 tests**. On an archive of `15a5426` with the updated test file, selecting the nine review cases yielded **nine expected failures**. Pyflakes and the whitespace check passed. Round-three independent review and live validation are pending.

### Round four

Merged main at `0d2b610` in `6adc5d8` before editing. Validation was offline and used observation layout v4. The policy consumes visible position, facing, poses, HP changes and generic fire age. The shot ledger is used only to score the replay.

- **Bomber.** A drawn lob charge in the preceding second excludes the cluster reflex for that release. The existing lob sidestep still drives the charge. The 300-unit range decision is made once per fire cue, interpolating visible source and hero positions for a delayed sample. Large visible source movement in the preceding 0.4 s also excludes the stationary cluster wind-up. After an escape, safe normal movement resumes. When a normal turn would re-enter an active zone, the action aims in place.
- **Doomstone and movement rewrites.** When terrain leaves no walk that improves clearance, try a terrain-checked dash. If no dash improves clearance, hold, with a swing if already faced and in range. Meg's orbit and the trap filter can only substitute a ranged-safe, terrain-safe step. Rejection retains the checked movement. The checked action also owns movement through the Unstick wrapper and navigator during an active cue.
- **Damage dash.** When the direct retreat is blocked and the hero is clear of a ranged zone, test all available terrain-clear dash headings in order of alignment away from the nearest attacker. Check all sampled landings against the active zones. If already exposed, clearance improvement takes priority.

#### Full-geometry offline projection

Triples are **main `0d2b610` / `a82b44c` / this commit**. All policies used the same geometry and recorded door anchors. Logs are live029, live030 and live032 through 13:48:27 UTC on 29 November. Witch exposure and hit matching both use the 55-unit bolt lanes. Witch hit-time counts therefore use a narrower set of matched hits than the earlier cone-based report.

| Attacker or attack | Decisions per policy | Projected exposed decisions | Attack presses | Projected exposure at matched hit times |
|---|---:|---:|---:|---:|
| Elite Witch | 1,999 | 572 / 64 / 78 | 256 / 129 / 111 | 27 / 0 / 0 of 60 |
| Doomstone | 2,970 | 1,096 / 271 / 309 | 492 / 233 / 200 | 182 / 9 / 16 of 298 |
| Elite Bomber cluster | 682 | 431 / 109 / 124 | 70 / 37 / 42 | 34 / 3 / 7 of 41 |
| Elite Bomber lob | 4,549 | 2,291 / 2,471 / 2,340 | 533 / 412 / 529 | 22 / 28 / 20 of 41 |

The full set contains 28 per-room geometry files. The runtime directory also includes `walk-validation.json`.

| Geometry files | Rooms |
|---|---|
| Boss and miniboss | `A_Boss01`, `A_MiniBoss01`, `A_MiniBoss04` |
| Combat | `A_Combat01`, `A_Combat02`, `A_Combat03`, `A_Combat04`, `A_Combat05`, `A_Combat06`, `A_Combat07`, `A_Combat08A`, `A_Combat09`, `A_Combat10`, `A_Combat11`, `A_Combat12`, `A_Combat13`, `A_Combat14`, `A_Combat15`, `A_Combat16`, `A_Combat18`, `A_Combat19`, `A_Combat20`, `A_Combat21`, `A_Combat24` |
| Other | `A_PreBoss01`, `A_Shop01`, `RoomOpening`, `RoomSimple01` |

The replay's nominal walks ignore wall collisions. It can give main credit for crossing a wall on a step that the branch's extra ranged terrain checks reject. The shared approach planner still uses geometry on all versions. A worktree-local control clipped walked strides against the aligned polygons for all three policies. The lob counts in that control were 2,325 / 2,513 / 2,371 exposed, 528 / 401 / 524 attack presses and 23 / 28 / 21 exposed at matched hit times. This control retains the fixed dash, targeting and timing assumptions.

**Open acceptance criterion.** The cited live030 lob at 1795856163.253 in A_MiniBoss01 now projects 3 / 15 / 3 exposed decisions out of 15 and three attack presses on each version. Overall lob exposure still exceeds main by 49 decisions and the new policy produces four fewer attack presses. The wall-clipped control also misses the aggregate target. The replay traces show overlapping generic Bomber fire cues in several of the remaining divergent windows. In live032 at 1795935187.620, the ledger shows several `BaseCollisionWeapon` releases alongside a lob whose charge is absent from the sampled observations. Those labels can explain replay differences but are unavailable to the policy. The visible recent-motion filter improves the aggregate result marginally. Allowing at most 10 units of source motion instead of 30 in the same window gives 2,338 exposed and 528 presses, and increases cluster exposure from 124 to 127. The more tolerant threshold was kept. Actual damage and stationary aiming remain unverified in gameplay.

#### Verification

```sh
git merge main
git show 0d2b610:agent/policy/heuristic.py > runtime/040-main.py
git show a82b44c:agent/policy/heuristic.py > runtime/040-a82b44c.py
repo=$(git worktree list --porcelain | sed -n '1s/^worktree //p')
rsync -a --copy-links "$repo/runtime/geometry/" runtime/geometry/
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python tests/offline_ranged_replay.py \
  runtime/040-main.py runtime/040-a82b44c.py \
  "$repo/runtime/logs/live029.jsonl" "$repo/runtime/logs/live030.jsonl" "$repo/runtime/logs/live032.jsonl" \
  --until 2026-11-29T13:48:27Z --geometry runtime/040-round4-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

The replay and wall-clipped control completed. Pytest passed **658 tests**. Running the ten selected regressions in a worktree-local archive of `a82b44c` with the updated test file produced **ten expected failures**. Pyflakes and the whitespace check passed. Replay output, geometry, extracts and fixtures are under ignored `runtime/` in this worktree.

### Round five

Merged main at `5a96f1f` in `ffefb00`. The policy checks each elite Bomber's recent stationary samples for its closest distance during the half-second before release. The bridge omits the idle animation used by the cluster wind-up, so this window approximates the visible stationary phase. The range margin is 27 units, half the nominal 54-unit walking decision. A release without prior samples retains the 300-unit cap. The drawn lob exclusion and source-motion check still apply.

A wind-up reflex walk or dash must pass the joint ranged guard. If its original heading fails, the guard ranks permitted headings using the existing clearance score and movement tie-breaks. It updates dash cue state to reflect the action sent. Urgent lava and lit-fuse escapes also check the joint guard, retaining the immediate escape if every heading conflicts. Observation layout v4 and the bridge are unchanged. The replay uses the shot ledger for scoring only.

#### Full-geometry offline projection

Triples are **main `5a96f1f` / `8aa01e8` / round five**. The replay used the same 28 room geometries and the same live029, live030 and live032 window as round four, through 13:48:27 UTC on 29 November. Witch exposure and matched hits use the bolt lanes.

| Attacker or attack | Decisions per policy | Projected exposed decisions | Attack presses | Projected exposure at matched hit times |
|---|---:|---:|---:|---:|
| Elite Witch | 1,999 | 572 / 78 / 80 | 256 / 111 / 111 | 27 / 0 / 0 of 60 |
| Doomstone | 2,970 | 1,096 / 309 / 309 | 492 / 200 / 200 | 182 / 16 / 16 of 298 |
| Elite Bomber cluster | 682 | 431 / 124 / 54 | 70 / 42 / 36 | 34 / 7 / 3 of 41 |
| Elite Bomber lob | 4,549 | 2,291 / 2,340 / 2,336 | 533 / 529 / 527 | 22 / 20 / 20 of 41 |

The live032 cluster at 1795936877.562 projects 8 / 8 / 0 exposed decisions over 13 decisions, with 1 / 1 / 0 attack presses. Compared with `8aa01e8`, Witch lane exposure rose by two decisions out of 1,999 across two volleys. Matched Witch hit-time exposure remained zero. The cluster improvement comes with six fewer attack presses in its windows, including the one at the cited release. Lob windows had two fewer presses. Margins of 13.5, 27 and 54 units gave the same aggregate projection in the wind-up-only comparison before including emergency escapes. No sampling error was estimated, so the attack-count reductions are reported as measured trade-offs. The previously accepted aggregate lob exposure gap to main persists. Actual gameplay damage and effectiveness remain unverified.

#### Verification

```sh
git merge --no-edit main
git show main:agent/policy/heuristic.py > runtime/040-round5-main.py
git show 8aa01e8:agent/policy/heuristic.py > runtime/040-8aa01e8.py
sed 's/"a82b44c"/"8aa01e8"/' tests/offline_ranged_replay.py > runtime/040-round5-replay.py
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/040-round5-replay.py \
  runtime/040-round5-main.py runtime/040-8aa01e8.py runtime/040-round4-live{029,030,032}.jsonl \
  --until 2026-11-29T13:48:27Z --geometry runtime/040-round5-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests -rs
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

The replay completed and pytest passed all 664 tests. In a worktree-local archive of `8aa01e8` with the updated test file, pytest with `-k 'uses_windup_range or lob_windup_sidestep'` failed both regressions as expected. Pyflakes and the whitespace check passed. The replay output and verification logs are under the worktree's ignored `runtime/`.

### Round six

Merged main `a2c6095` in `cdf4a75`. Wind-up reflexes now report the cue that triggered the move. A replacement excludes headings within 45° of that source, clears the cue's radius or line at all sampled dash landings, and makes progress out of the cue on a walk. Ranged clearance ranks the qualified headings, with alignment to the original heading breaking ties. Lava replacements continue towards the entry side and respect visible lava tiles. Lit-fuse replacements also clear the visible blast footprint. Both emergency paths retain the original escape if every replacement conflicts.

If all eight walking headings fail the aligned terrain check, that pulse uses the visible hazards and ranged cues with terrain treated as unknown. This disables `ranged_guard_only` for the pulse and can choose a moving fallback for an otherwise stationary action. Already active movement reflexes retain their normal ownership. Overlapping Doomstone cues can trade up to 0.05 of the worst normalised gap for an improvement in the next gap when no walk improves the worst-first score. An exposed Witch or cluster can now use a checked dash when no walk passes the terrain and hazard checks, provided the dash is ready and improves clearance.

The checked-action Unstick behaviour is unchanged on valid terrain. The regular Witch's drawn wind-up line constrains reflex replacements. A separate change to rank it in the joint zone set remains open. Observation layout v4 and the bridge are unchanged. Policy decisions use visible position, facing, poses, hazard rows and generic fire cues. The shot ledger labels the offline projection. The game and saves were outside this validation.

#### Verification commands

```sh
git merge main
git show main:agent/policy/heuristic.py > runtime/040-round6-main.py
git show 4dd2533:agent/policy/heuristic.py > runtime/040-4dd2533.py
sed 's/"a82b44c"/"4dd2533"/' tests/offline_ranged_replay.py > runtime/040-round6-replay.py
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/040-round6-replay.py \
  runtime/040-round6-main.py runtime/040-4dd2533.py runtime/040-round4-live{029,030,032}.jsonl \
  --until 2026-11-29T13:48:27Z --geometry runtime/040-round6-final-geometry.jsonl
/opt/miniconda3/bin/conda run -n hades env PYTHONPATH=. python runtime/040-round6-freeze.py
/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests
/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent tests
git diff --check
```

The six new regressions cover the three attacker swaps, lava backtracking, an off-grid hero and the overlapping Doomstone trade-off. All 670 tests passed. Pyflakes and the whitespace check passed. The same regression file overlaid on a worktree-local archive of `4dd2533` produced six expected failures with `-k 'windup_replacement or lava_replacement or off_the_walkable_grid or worst_gap_tradeoff'`. Replay inputs and outputs remain in the worktree's ignored `runtime/`.

#### Full-geometry offline projection

Each triple is **main `a2c6095` / `4dd2533` / round six**. The policies shared 28 room geometries and the recorded door anchors from live029, live030 and live032 through 13:48:27 UTC. Witch counts use the released bolt lanes. As in the earlier comparison, the replay fixes enemy behaviour and uses nominal movement without collision resolution. Live damage remains unverified.

| Attacker or attack | Decisions per policy | Projected exposed decisions | Attack presses | Projected exposure at matched hit times |
|---|---:|---:|---:|---:|
| Elite Witch | 1,999 | 572 / 80 / 58 | 256 / 111 / 108 | 27 / 0 / 1 of 60 |
| Doomstone | 2,970 | 1,096 / 309 / 240 | 492 / 200 / 202 | 182 / 16 / 15 of 298 |
| Elite Bomber cluster | 682 | 431 / 54 / 44 | 70 / 36 / 35 | 34 / 3 / 0 of 41 |
| Elite Bomber lob | 4,549 | 2,291 / 2,336 / 2,340 | 533 / 527 / 527 | 22 / 20 / 20 of 41 |

Compared with `4dd2533`, Witch exposure fell by 22 sampled decisions and rose by one matched hit. Lob exposure rose by four sampled decisions with the same attack and matched-hit counts.

The recorded-frame audit fed all three Unstick-wrapped policies the same visible frames at the 0.099 s sample floor. It used the `4dd2533` cue tracker for the common mask, and tested the eight 105-unit walk segments from the actual logged hero position. Of 8,248 active-cue decisions, all headings failed the aligned terrain check in 166 decisions. Main/parent/round-six holds were **30 / 166 / 0** in those frames. Across all active-cue frames, zero-movement decisions including intentional attacks and safe holds were 3,249 / 5,287 / 5,142. This reproduces the review's all-blocked count. Main held in 30 such frames under this audit, compared with 32 in the earlier review.

No disagreement with the three required changes. Independent review is pending.
