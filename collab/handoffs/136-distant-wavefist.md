# 136: Reach ranged enemies across Asphodel banks
Status: DONE
Owner: Codex

## Goal

Reach sword range of ranged enemies across Asphodel lava channels before repeated shots wear Zagreus down.

## Cause

In live084, B_Combat07 episode 14, 422 action frames from 25 to 130 seconds showed only BloodlessWaveFistElite 1000004. Its median distance was 1,055 units (59 to 1,558) and it was in the 240-unit sword envelope on six frames. The two recorded sword presses in range produced one sword hit and one Piercing Wave hit in the damage ledger. The ledger also registered two Festive Fog hits on it and 63 damage to Zagreus from its two wave weapons. Logs and replay used action-frame joins. The damage ledger was used only for measurement.

The baseline replay matched recorded movement on 394 of the 422 frames. The table counts the final branches of the heuristic decision, with the underlying combat choice shown when a released wave pre-empted it.

| Combat choice | Kept | Taken over by released-wave defence |
| --- | ---: | ---: |
| Explore the bank after planning failed | 136 | 81 |
| Approach movement or hold | 84 | 54 |
| Ordinary movement or idle | 26 | 18 |
| Ordinary cast | 11 | 4 |
| Hold for escalated search | 4 | 2 |
| Other attack choices | 2 | 0 |
| Total | 263 | 159 |

The generic wind-up reflex, recent-hit retreat and pool escape took zero of these decisions. The route planner had legs remaining on 40 frames and reported no route on 218. After about 85 seconds, exhausted search or cached failure repeatedly sent the hero back to bank exploration. Released waves could interrupt an approach, but standing on the bank and lining up the crossing cost time even in the projectile-free simulation. The 10 sampled lone-enemy poses at 35 through 125 seconds produced two entirely dry walking routes and eight routes that needed one or two bank dashes. All had a route with crossing enabled on the aligned static map and current obstacle zones. The mirrored coordinates used the blocked-cell raster and exact terrain checks.

Cast ammo was visible on 314 frames, but only 15 also fell within the policy's 280 to 550-unit cast envelope. Eight casts were sent over the window. Widening cast reach would leave the main crossing problem unresolved.

The later wave had a related crossing problem plus a different defensive branch. In the 145 to 172-second window, 99 frames had exactly two SpreadShotUnits. The baseline used the ranged-lane defence on 57, ordinary combat on 41 and a mapped-lava escape on one. The combat choices underneath were 47 approach moves or holds, 13 bank explorations, four casts and three other ordinary choices, with 32 early returns before combat choice. The planner reported no route on 22 frames and the nearest unit remained 408 to 891 units away. The room ledger attributed 40 damage to SpreadShot fire in this window, including the part before only two units remained. Magma was tracked on 35 of these 99 frames, with one hero overlap.

## Input timing

| live084 room | Slow action intervals (>0.25 s) | Slow short taps | Time in slow short taps | Median slow tap interval | Median displacement |
| --- | ---: | ---: | ---: | ---: | ---: |
| B_Combat07 | 196 / 841 | 120 | 54.52 s | 0.379 s | 18.224 units |
| B_MiniBoss02 | 152 / 373 | 97 | 64.56 s | 0.538 s | 18.200 units |

The watchdog records timed actions after key-up. A null aim identifies the short bank tap. A separate `pulse_release` event records an explicit release by the watchdog. For slow taps, the earliest reconstructed consecutive still pair arrived at a median 0.198 and 0.201 seconds after the action timestamp, respectively. Four and 14 reconstructed waits exceeded 0.25 seconds. Observation gaps would restart the settle window on four and 12 taps, and a position change after the minimum wait was observed once and zero times, respectively.

There were 57 and 61 slow tap intervals spanning at least eight frames, including two and three spanning at least 25 frames. The reconstructed still pair arrived more than a frame before the next input observation on 74 and 71 intervals. The median interval from the still pair to that input observation was 0.108 and 0.219 seconds. These intervals can include policy computation and a second settle check. The logs lack instrumentation to assign that time between them. The short taps accounted for most slow intervals in both rooms, with ordinary actions contributing another 33.43 and 26.80 seconds.

## Change

- Give the bank takeoff search two independently guarded moves. A full timed walk uses the existing 100 ms press and full terrain guard. A short tap has its own swept check. The search ranks by timed cost at each leg, projects short taps from recent movement and reuses a planned continuation only when the pose and terrain still support it.
- Use the existing narrow guard earlier after repeated failed takeoffs and three applied taps within the short-travel bound. A held 100 ms walk still requires the full guard. Keep short tap settling and input-time checks for the exact applied heading.
- Carry a timed island walk's release forward into a following bank tap. When the last pulse already settled and the fresh visible pose is identical, the input-time check can use that pose immediately. A changed pose still needs a fresh consecutive still pair.
- The bank tap configuration is disabled above 1×. The mixed takeoff search and earlier narrowing depend on that configuration. The ranged and magma reflexes are unchanged.

## Verification

The closed loop ran the policy and navigator against aligned room geometry from 10 recorded B_Combat07 poses and eight B_MiniBoss02 poses. It used 18 units and 0.40 s per bank tap in B_Combat07, 18 units and 0.55 s per tap in B_MiniBoss02, 53 units and 0.20 s per timed walk, and a 300-unit dash. It held enemies at their observed positions and set cast ammo to zero. The WaveFist trials below replay a repeating pair of visible release cues and turn each volley towards the simulated hero. The B_MiniBoss02 trials isolate crossing with stationary enemies and muted shooting. Sword range requires clear melee sight within 240 units. A swing also requires cooldown ready and compatible aim. The clock stops after three such swings or 40 seconds. Geometry constrains movement, but hit reactions, projectile damage and live kills are outside the simulation. The simulator charges the same fixed tap timings to both versions, without credit for faster reuse of the settled observation.

B_Combat07 with scripted waves. “None” means the event did not occur within the trial.

| Frame | Sword range before → after (s) | First ready swing before → after (s) | First bank dash before → after (s) |
| --- | --- | --- | --- |
| 14100 | 23.9 → 15 | 23.9 → 15.2 | 15.3 → 3.8 |
| 14286 | 18.9 → 5.7 | 18.9 → 5.7 | 3.5 → 2.4 |
| 14479 | None → 6 | None → 6 | None → 3.2 |
| 14666 | 2.8 → 2.8 | 3.2 → 3.2 | None → None |
| 14858 | 2.5 → 2.5 | 2.5 → 2.5 | None → None |
| 15055 | None → 12.9 | None → 12.9 | None → 10.6 |
| 15236 | None → 4.9 | None → 5.1 | None → 4.8 |
| 15432 | None → None | None → None | None → None |
| 15622 | None → None | None → None | None → None |
| 15817 | 25.2 → 10.2 | 25.2 → 10.5 | 23.4 → 9.1 |

B_MiniBoss02 with muted shooting.

| Frame | Sword range before → after (s) | First ready swing before → after (s) | First bank dash before → after (s) |
| --- | --- | --- | --- |
| 17673 | 2.3 → 1.05 | 2.3 → 1.05 | 2.2 → 0.95 |
| 17736 | 3.95 → 1.05 | 3.95 → 1.05 | 3.85 → 0.95 |
| 17821 | 0.65 → 0.65 | 0.65 → 0.65 | 0.55 → 0.55 |
| 17932 | 5.6 → 1.25 | 5.6 → 1.25 | 5.5 → 1.15 |
| 18086 | 7.15 → 1.7 | 7.15 → 1.7 | 6.05 → 0.8 |
| 18189 | 7.15 → 2.45 | 7.15 → 2.45 | 6.65 → 1.95 |
| 18320 | 6.35 → 2.55 | 6.35 → 2.55 | 6.25 → 2.45 |
| 18611 | 1.45 → 1.45 | 1.45 → 1.45 | 1.15 → 1.15 |

With waves enabled, sword range improved from five to eight of ten starts. Eligible swings increased from 15 to 24. Two starts still failed to approach within 40 seconds under the repeated waves. Without waves, B_Combat07 improved from nine to ten successes and 27 to 30 eligible swings. B_MiniBoss02 reached sword range from all eight starts in both versions and reduced short taps from 56 to nine. Across all three sets the simulator recorded zero wet landings before and after. Atypical movement or knockback can still differ from nominal travel. The early narrow guard is conditional on measured travel and uses the existing narrow margin, so the simulation does not establish live lava damage rates.

### Sampled travel replay

The independent four-seed simulator sampled tap and walk lengths from live logs and varied dash landings within the guarded span. It sampled recorded displacements of 0 to 30 units for taps and 20 to 100 units for walks, so tap outliers beyond the narrow guard were outside this model. It used eight poses per room, 32 trials per condition and a 40-second cap. Unreached trials contribute 40 seconds to the mean. Its earlier run on the weighted planner branch reported the following baseline and candidate results.

| Condition | Baseline reached / mean | Earlier candidate reached / mean | Final tree reached / mean |
| --- | --- | --- | --- |
| B_Combat07, muted waves | 16/32, 28.01 s | 32/32, 7.48 s | 32/32, 7.62 s |
| B_Combat07, scripted waves | 9/32, 35.74 s | 21/32, 20.91 s | 21/32, 21.62 s |
| B_MiniBoss02, muted shooting | 32/32, 4.29 s | 32/32, 1.75 s | 32/32, 1.71 s |

The earlier run observed zero wet movements and measured p90 policy time of 62.4 ms at baseline and 67.0 ms on the candidate. The final rerun observed zero wet movements and measured p90 policy time of 67.9 ms. The final tree requires three actual applied taps before early narrowing. The earlier candidate seeded its travel history with nominal samples.

The earlier open-loop run counted changes on 72/1,959 live084 Asphodel decisions, 83/7,375 live083b decisions, 0/12,760 Tartarus decisions and 0/9,334 above-normal-speed decisions. These counts describe the earlier candidate and its replay method.

### Recorded decisions on the final tree

The final-tree replay used the same initial recorded walk graph for each run and supplied recorded applied inputs as feedback. The continued live082b and live083b episodes were matched to the original bridge logs by input timestamp and frame. This is a replay of visible observations, with no simulated changes to subsequent recorded poses. Each changed post-navigation action is counted by its final policy branch below. A change in pulse length alone does not count as a changed action triple.

| Run | Decisions | Changed | Planned walk or hold | Bank exploration | Wave dodge | Other ranged dodge | Lava guard | Other combat or reflex |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live082b | 9,275 | 164 | 107 | 18 | 11 | 9 | 3 | 16 |
| live083 | 833 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| live083b | 7,375 | 106 | 56 | 0 | 28 | 19 | 1 | 2 |
| live084 | 8,349 | 150 | 112 | 4 | 4 | 15 | 7 | 8 |

The final count for live084 uses the full log after the session, including Asphodel visits after the initial 1,959-decision extract. Over that initial extract the final tree changed 81 decisions.

In the 842-frame B_Combat07 window, the timing replay reduced short taps from 115 to 66 and increased full timed walks from 185 to 229. Fifty frames changed movement timing mode. The 842-frame comparison with bank pulses disabled had zero action changes.

### Checks

The focused verification ran with `HADES_TEST_RUNTIME` pointing to the read-only local geometry and `nice -n 19 /opt/miniconda3/envs/hades/bin/python`:

```sh
-m pytest -q tests/test_asphodel_telegraphs.py tests/test_asphodel_crossings.py tests/test_asphodel_bombs.py tests/test_policy_heuristic.py tests/test_spawner_approach.py tests/test_witch_press.py tests/test_narrow_bank.py tests/test_combat_approach.py tests/test_bc05_combat_approach.py tests/test_bc03_combat_approach.py tests/test_hydra.py tests/test_unstick.py tests/test_env_combat.py tests/test_navigation.py tests/test_combat_step_limit.py
-m pyflakes scripts agent
```

Pytest reported 740 passed, 12 skipped and one xfailed. Pyflakes and `git diff --check` were clean. The full suite and live game were outside the brief. Offline scripts and raw counts are in `/tmp/hades-136`. The final sampled run used `cl.py "$PWD" 4` from the lead’s scratchpad and wrote `claude-cl-final.out` there.
