# 148: Witches Circle cone volleys in Asphodel
Status: DONE (offline)
Owner: Codex (implementation)

## Damage breakdown

`B_MiniBoss02` selects `MiniBossSpreadShot` (`Scripts/RoomDataAsphodel.lua`, `Scripts/EncounterData.lua`). The Witches Circle consists of Dire Spreaders, exported as `SpreadShotUnitMiniboss` (`Game/Text/en/HelpText.en.sjson`). I streamed live084–090 and the live085b restart. The ledger below sums `hpLost` once per hit per visit using the deduplication approach from `runtime/analysis/123/dmg.py` and the HP and input attribution from 144. All five visits reconcile with the episode records.

| Visit | Outcome | Cone | Cross | Radial | Lava | Total HP lost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| live084 episode 15 | Cleared, 27 HP | 192 | 75 | 80 | 17 | 364 |
| live089 episode 16 | Died | 98 | 40 | 20 | 0 | 158 |
| live089 episode 68 | Died | 13 | 5 | 5 | 0 | 23 |
| live089 episode 84 | Cleared, 11 HP | 28 | 65 | 40 | 7 | 140 |
| live090 episode 36 | Died | 132 | 34 | 30 | 9 | 205 |
| **Total** | | **463** | **219** | **175** | **33** | **890** |

No visits appeared in live085, live085b, live086, live087 or live088. Cone, Cross and Radial refer to the ledger weapons `SpreadShotMinibossCone`, `SpreadShotMinibossCross` and `SpreadShotMinibossRadial`. Lava includes one HP from `LavaTileTriangle02Weapon`.

| Source | Movement without a button | Hold without a button | Attack | Cast | Dash | No recent matched input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cone | 323 | 20 | 18 | 45 | 5 | 52 |
| Cross | 149 | 45 | 10 | 5 | 0 | 10 |
| Radial | 120 | 25 | 5 | 5 | 5 | 15 |
| Lava | 20 | 8 | 0 | 0 | 1 | 4 |

Actions are the latest recorded input strictly before the first bridge frame reporting the hit, within eight frames. The sampled `obs` had a caster within 400–599 units for 332 cone HP. A caster's charge had been visible within the preceding wall second for 152 cone, 75 cross and 65 radial HP. These are nearby-caster associations. Overlapping volleys and travel time limit attribution to an individual caster.

## Drawn cues and policy

- `Scripts/EnemyData.lua` gives the Dire Spreader the regular Spreader's visible charge and firing poses. `Scripts/WeaponData.lua` sets the same 0.5 s charge for all three weapons. The cone repeats at 0.375 s, the cross at 0.3 s and the radial at 1.35 s. The shared charge does not identify which pattern will fire.
- `Game/Weapons/EnemyWeapons.sjson` specifies five cone pellets 20° apart, four cross pellets 90° apart with spread, and 18 radial pellets 20° apart. The bursts use 0.075 s projectile spacing and a zero-length barrel. `Game/Projectiles/EnemyProjectiles.sjson` gives the straight projectile speed 450 and range 1600. The pellets are drawn after release. The bridge supplies generic `firedAgo` and the visible caster facing, with no individual pellet positions.
- The existing Asphodel fan guard covered regular and elite Spreaders only. Before this change the Dire Spreaders had no pattern-specific projectile guard. The cone accounted for 54% of caster HP loss, so this change targets its lanes. Cross and radial still lack dedicated tracking.
- Within `B_MiniBoss02`, the policy projects the five staggered cone pellets from the visible caster position and heading. The drawn charge predicts imminent pellets near release and each fresh visible release starts a bounded volley estimate. Narrow moving portions feed the existing ranged and lava guards. This uses `obs` only and required no bridge changes. The projection can be wrong on a cross or radial volley, or when a release is missed between samples.

## Open-loop replay

Baseline `5055848a8652b51c5e0cfc11358faca43f44d203` versus this branch. Both policies receive the same recorded observations and elapsed bridge frames, start fresh per visit and receive the recorded applied movements and buttons. Stall inference is enabled. Swing counts are attack decisions. The longest gap is the longest run of decisions without an attack press, with its observed wall duration in parentheses.

| Visit | Decisions changed / total | Swings old → new | Longest gap old → new | Projected cone contacts old → new |
| --- | ---: | ---: | ---: | ---: |
| live084 episode 15 | 203 / 374 | 19 → 21 | 106 → 106 (41.1 → 41.1 s) | 119 → 80 |
| live089 episode 16 | 153 / 218 | 14 → 14 | 57 → 85 (15.8 → 22.9 s) | 95 → 71 |
| live089 episode 68 | 30 / 59 | 0 → 0 | 59 → 59 (10.1 → 10.1 s) | 24 → 8 |
| live089 episode 84 | 189 / 358 | 47 → 48 | 50 → 55 (13.5 → 15.0 s) | 142 → 112 |
| live090 episode 36 | 116 / 225 | 22 → 24 | 65 → 65 (19.8 → 19.8 s) | 113 → 87 |
| **Total** | **691 / 1234** | **102 → 107** | | **493 → 358** |

The contact metric uses the logging-only shot ledger as an independent launch history. It places a five-pellet cone on each generic recorded Spreader release and scores a projected step endpoint against its travel during the next 0.1 s. This estimates exposure to cone-shaped fire, with false positives on the shared cross and radial release records. At the first reporting frame of actual labelled cone hits, the 40°-left-first staggered reconstruction passed within 75 units of the hero in 89/95 hits. Replay measures action changes and exposure on the recorded trajectory. Live HP saved and damage dealt remain unverified.


Across live084–090, including the live085b restart, replay changed 0 of 120,631 matched combat decisions outside the Witches Circle. The initial live085 attempt had no input file and contributed zero matched decisions.

## Verification and reproduction

- Branch `fix/148-asphodel-miniboss02` was created from the freshly fetched `origin/main` at `5055848`. The tracking ref advanced during the task.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` passed with 2,075 passed and 23 skipped. The Asphodel tests cover late charge geometry, the order and spacing of pellets, release deduplication, expiry and room exit.
- `nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pyflakes scripts agent` and `git diff --check` passed.
- Scratch scripts and outputs are under the main checkout's `runtime/analysis/148/`. With this worktree on `PYTHONPATH`, run `replay.py --full` with the Hades Python environment. `extract.py` streams the bridge logs into room-only extracts and `breakdown.py` matches the ledger to `inputs.jsonl`. The active log was read through fixed byte cutoffs, ignoring an incomplete trailing line. The game was untouched.
