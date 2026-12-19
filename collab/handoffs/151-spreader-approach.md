# 151 Spreader approach in the Witches' Circle

Status: DONE (analysis only, no policy change merged)
Owner: Codex (implementation)

## Diagnosis

The current-movement visit, live095, spent 28% of combat observations within 240 units of an enemy. It recorded 24 attack presses, 165 HP lost and a death. At matched action frames, the historical policy replay put the hero outside 240 for 130 decisions. The approach planner supplied 89 walking directives and three crossing dashes. Another eight decisions used island repositioning and two held for a route or dash. Thirteen of the 16 casts held the hero in place across lava, and 13 of the 89 walking directives came from searches that could finish at cast range. Across the 95 route or ordinary walk decisions, the next recorded pose closed at least eight units towards the old target position 52 times. Twelve moved fewer than eight units in any direction.

All these nearest enemies had visible LOS. LOS is sufficient for a cast to cross a channel but says nothing about where a sword can reach or how to get there on dry ground. Target selection and search could both prefer a castable bank, and a different target could restart the melee approach. The cone pass had no movement overrides on live095. The earlier live092 froze under the reverted 148 ranged pass and has a different diagnosis.

| Visit (start frame) | Out-of-range replay decisions | Recorded move matched | Approach directives | Holds | Casts | Island reposition | Ordinary combat | Ranged evasion | Lava/gap guard | Unstick | Other | Plan switches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 144 | 97 | 63 | 0 | 23 | 11 | 14 | 0 | 11 | 7 | 15 | 13 |
| live089 (92060) | 41 | 38 | 24 | 0 | 12 | 0 | 2 | 0 | 0 | 3 | 0 | 2 |
| live089 (112416) | 125 | 115 | 77 | 2 | 22 | 0 | 11 | 0 | 3 | 2 | 8 | 7 |
| live090 (40319) | 106 | 70 | 67 | 1 | 13 | 0 | 7 | 0 | 0 | 1 | 17 | 16 |
| live092 (20399) | 356 | 159 | 72 | 3 | 8 | 0 | 0 | 270 | 0 | 0 | 3 | 14 |
| live095 (18742) | 130 | 104 | 92 | 2 | 16 | 8 | 6 | 0 | 1 | 0 | 5 | 14 |

The historical scripts stream only bridge observations, match applied inputs by frame and wall timestamp, load each run's archived Python, and trace the last movement-changing pass. These are inferred pass attributions over matched replay decisions. The recorded final direction and button are measured, and the direction match column indicates where the attribution agrees with the recorded final direction. Replay starts fresh per visit, supplies observed inputs as feedback, and does not rerun the live navigator. Some directives labelled approach are pending-search pulses. The lava guard owns the gap veto used inside that pass. Separate circle, trap and stall-recovery movement overrides each counted zero. Other covers decisions that returned before the traced combat planning passes. Plan switches count consecutive combat target selections, including handoffs after a target disappears.

In live095, successive poses of the same Spreader moved at least five units in 418 of 2,829 comparisons. Of those 418, 179 increased distance from the previous hero pose by more than one unit. Eleven moved at least 100 units, with a maximum of 129 units rounded to the nearest unit. The counts for the five earlier layouts were 276/2,458, 164/598, 200/2,625, 343/2,579 and 171/3,219. Of the moving comparisons, 118, 39, 70, 108 and 32 respectively went away from the previous hero pose. The snapshots show short jumps in position in several visits and provide no cause for those jumps. They do not establish intentional kiting or a teleport mechanic. The nearest visible ID changed 20 times in the matched live095 replay. The combat planner changed target 14 times over 237 traced selections. Its previous target was still visible at 13 of those switches. For the earlier layouts, the previous target was still visible at 12/13, 2/2, 4/7, 16/16 and 14/14 switches respectively.

## First implementation (removed)

In `B_MiniBoss02`, select and plan for sword reach before spending cast ammo. A failed approach still permits the existing cast fallback. Keep a visible, vulnerable Spreader as the focus while the approach is viable, or while it remains in sword range. Another Spreader in reach can take priority when the focus is still out of reach. Existing terrain, trap, projectile and immediate dodge checks continue to apply.

## Original fixed-cadence simulation (superseded)

Both policies start at the same recorded hero pose and receive observations with their own updated hero pose. The main comparison uses recorded enemy positions over time, retaining the last position if that enemy disappears from the recording before the simulated kill. Spawns are sampled from the trace. Movement uses 540 units/s, the eight observed heading vectors, short bank pulses and a 300-unit dash approximation. The room map supplies mirrored geometry, physical blocking, lava and attack sight. Walk collision is sampled in increments up to 10 units. The model uses the recorded room obstacles, approximate cast replenishment and eight geometrically valid swings to retire a Spreader. It applies neither cast damage nor hero damage, animation locks, knockback, dash invulnerability or live navigation. Recorded projectile release cues are reconstructed as five staggered cone pellets, even when the real release may have used a cross or radial pattern. Each pellet can count once within 52 units of an interpolated hero step. Its trajectory is fixed and does not aim in response to the simulated hero. Contacts measure geometric exposure only.

Results are `origin/main` at `f8edccb` → branch. Time and range share run to the end of the recorded window or synthetic clear, whichever comes first. Target switches come from consecutive combat planner selections.

| Visit | First swing (s) | Swings | Within 240 | Target switches | Pellet contacts | Lava entries | Modelled duration (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 1.0 → 0.5 | 32 → 32 | 56.1% → 80.8% | 6 → 4 | 38 → 20 | 0 → 0 | 25.3 → 17.2 |
| live089 (92060) | 1.1 → 1.7 | 12 → 12 | 70.9% → 68.2% | 3 → 1 | 21 → 13 | 0 → 0 | 7.5 → 7.5 |
| live089 (112416) | 1.2 → 0.7 | 32 → 32 | 64.8% → 80.9% | 8 → 4 | 35 → 34 | 0 → 0 | 23.3 → 18.3 |
| live090 (40319) | 1.3 → 0.8 | 32 → 32 | 72.8% → 52.7% | 4 → 4 | 0 → 5 | 0 → 0 | 19.1 → 26.0 |
| live092 (20399) | 1.0 → 0.5 | 32 → 32 | 71.2% → 57.9% | 4 → 4 | 36 → 35 | 0 → 0 | 20.8 → 24.7 |
| live095 (18742) | 1.3 → 0.6 | 32 → 32 | 69.5% → 81.8% | 6 → 5 | 16 → 27 | 0 → 0 | 20.0 → 17.6 |

Five layout windows produced four synthetic kills for both policies. The short live089 (92060) window produced one for each. The baseline model was already in range much more often than the historical hero, which limits what these results can explain about time spent outside melee. The live095 layout improved in range time and first swing but had more estimated contacts. The live090 layout also had more contacts and took longer. In a sensitivity run pinning each caster at its first observed position, the direction of some differences changed. Live089 (92060) fell from 12 to 10 attack presses. The scratch results include both models.

## First implementation replay (superseded)

Each policy received the recorded visible observations, elapsed bridge frames and applied action feedback. These attack decisions were made on the historical hero trajectory.

| Visit | Changed decisions / total | Swings |
| --- | ---: | ---: |
| live089 (17102) | 34 / 218 | 14 → 14 |
| live089 (92060) | 27 / 59 | 0 → 0 |
| live089 (112416) | 59 / 358 | 47 → 49 |
| live090 (40319) | 51 / 225 | 22 → 24 |
| live092 (20399) | 133 / 374 | 0 → 0 |
| live095 (18742) | 55 / 260 | 24 → 24 |
| **Total inside** | **359 / 1,494** | **107 → 111** |
| **Total outside** | **0 / 74,842** | **6,094 → 6,094** |

## First implementation checks

- The three new `policy.act` regressions failed on `origin/main` and passed on the branch. They cover closing with cast ammo available, retaining a Spreader until it is gone, and dry movement or a safe dash landing when lava separates the hero from the target.
- `python -m pytest -q tests` in the Hades environment with `HADES_TEST_RUNTIME` pointed at the main checkout's runtime gave **2,155 passed, 23 skipped**. `python -m pyflakes scripts agent` and `git diff --check` exited successfully.
- Reproduction scripts and outputs are in the main checkout under `runtime/analysis/151`. `extract.py` streams the log windows. Run `diagnose.py RUN` with the corresponding archived code directory on `PYTHONPATH`. With the implementation worktree on `PYTHONPATH`, `replay.py --full` compares the policy with the baseline saved as `baseline.py`. `simulate.py` runs the closed-loop comparison. `SIM_MOVING=0` pins the enemy placements.
- A live run would need to confirm sustained sword contact, kill order, clearance time, actual damage and lava exposure under the real animation and projectile patterns. In particular, the modelled cone-contact increase in the live095 layout leaves the lower-damage goal open.

## Follow-up finding

**The dominant delay in live095 was the cadence of full timed island walks.** Short bank pulses were a minority. The controller journal distinguishes bank pulses from aimed actions. The combat environment constructs bank pulses with movement only, so an idle movement record with a null aim identifies this path. Full timed island walks and held walks both have an aim. Their mode is inferred by replaying the archived policy at the logged input frame. The timed column below requires both the replayed timed flags and agreement with the recorded movement direction. An aimed walk logged less than 95 ms after receipt of its input observation is classified as held-like when replay has no matching timing mode. The timed controller call logs after at least a 100 ms hold. The remaining aimed rows are unresolved. Rows and classifications are in the scratch timing files.

Each cell gives seconds in decision intervals of at least 0.30 s / 0.15 to under 0.30 s / under 0.15 s. Intervals run between consecutive matched controller action timestamps. The attribution describes the action at the beginning of the interval. It includes waiting and work before the next action.

| Visit | Bank pulse | Timed with matching direction | Ranged with matching direction | Held-like | Unresolved aimed |
| --- | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 7.58 / 0.78 / 0.00 | 2.14 / 3.51 / 0.65 | 0.00 / 0.00 / 0.00 | 1.85 / 3.04 / 3.57 | 3.08 / 2.95 / 0.37 |
| live089 (92060) | 0.00 / 0.00 / 0.00 | 1.54 / 2.88 / 0.26 | 0.00 / 0.00 / 0.00 | 0.68 / 0.00 / 0.56 | 0.00 / 0.50 / 0.00 |
| live089 (112416) | 4.58 / 0.22 / 0.00 | 4.56 / 9.97 / 0.57 | 0.00 / 0.00 / 0.00 | 0.00 / 1.06 / 2.12 | 0.00 / 0.62 / 0.12 |
| live090 (40319) | 2.26 / 0.49 / 0.00 | 4.41 / 7.31 / 0.26 | 0.00 / 0.00 / 0.00 | 3.76 / 2.70 / 1.31 | 0.33 / 1.84 / 0.36 |
| live092 (20399) | 1.91 / 0.00 / 0.00 | 2.62 / 1.13 / 0.31 | 1.48 / 1.32 / 1.98 | 0.00 / 0.20 / 0.95 | 0.00 / 0.00 / 0.21 |
| live095 (18742) | 5.26 / 0.50 / 0.00 | 8.57 / 12.01 / 0.58 | 0.00 / 0.00 / 0.00 | 1.17 / 1.68 / 0.58 | 1.26 / 1.93 / 0.43 |

- The nine live095 bank pulses outside sword range spent 5.76 s at a median mapped lava clearance of 62.0 units. Eight failed the longer walk's lava clearance check and the remaining pose passed the straight walk guard. The replay did not reproduce its movement direction. All nine had a lava channel between the hero and the replay target. The shorter bank press is necessary at the eight poses that failed the longer guard. There is insufficient evidence to assign a more specific route constraint to the ninth.
- The 71 matching timed walks account for 21.15 s. All pass 123's normal-walk guard in the recorded direction and 70 have a lava channel between the hero and their replay target. Median mapped clearance was 109.2 units. The 15 long timed intervals moved a median 48.9 units, and the 50 middle intervals moved a median 52.1 units. These advances fit the 100 ms timed walk at base speed.
- The 50 middle timed intervals total 12.01 s. Their medians were 84 ms from the action journal entry to receipt of the second subsequent bridge frame, 0 ms from that frame to the next input observation, and 132 ms from that observation to the next action journal entry. The corresponding medians for the 15 long timed intervals were 113, 112 and 136 ms. The release frame is inferred from the latest received frame at the journal timestamp. The extra time can include bridge delivery, planning and pauses. The journal cannot split those precisely.
- For the nine bank pulses and 71 matching timed walks, the recorded pose offered no straight dry route to another vulnerable Spreader and no 300-unit crossing dash with a clear landing span, more than 50 units of gain and a dry remainder directly to the replay target. This rules out those immediate alternatives at the sampled poses. Multi-step route improvements remain possible.
- The shared path appears in other Asphodel rooms. Open-loop replay of live095 outside this room covered 3,986 Asphodel combat decisions, including 768 timed walks (709 matched inputs) and 241 short bank pulses (218 matched inputs). The counts are replay estimates. They show why a change to timing would affect other rooms too.
- A bounded exact cache for static lava intervals was tested as a way to cut search time without changing safety. Three paired cold-cache live095 replays took 1,209 / 1,083 / 1,074 ms of policy time before and 1,192 / 1,162 / 1,167 ms with the cache. It provided no stable saving and was removed. Its open-loop comparison had zero action or timing-flag changes across 1,494 Circle and 20,476 other Asphodel combat decisions from the four archived runs. The 100 ms press plus two post-release bridge frames is part of the shared environment, so a successful change to that cadence would need independent evidence about pose freshness and late-input safety.

## Follow-up simulations (calibration failed)

The newer simulator uses the environment's 35 ms bank and 100 ms island hold functions, settle and bridge-frame constants, Navigator, measured mode-conditioned action intervals, geometry and approximate dash travel over 0.25 s. It samples interval tails with a fixed seed, simulates cast replenishment, and applies one synthetic five-HP hit at most every 0.2 s when an estimated cone pellet overlaps the hero. A synthetic kill requires eight valid swings. It omits accurate enemy aiming, cast damage, hit knockback and dash invulnerability. It stops at the recorded window or a synthetic clear.

With recorded enemy motion in live095, baseline range share was **67.0% versus 28% recorded**, and out-of-range walking speed was **248.1 versus 135 units/s recorded**. The pinned baseline came closer on speed at 128.1 units/s but was only in range 17.1% of the time. Neither reproduced both observed measures. These results are diagnostic comparisons only. The focus/cast variant is `1622843`, evaluated independently from the discarded cache. It had mixed outcomes and in the late/long-walk stress run added two lava entries in the live090 layout. The branch restores the baseline policy and its tests. The stress test adds 150 ms to every tenth decision and multiplies movement by 1.2. These checks do not establish that a faster timing path is safe.

### Recorded enemy movement

| Visit | First swing (s) | Swings/s | Time to clear (s) | Within 240 | Switches | Modelled hero hits | Lava entries | Out-of-range walk (units/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 1.7 → 1.3 | 0.74 → 1.05 | window ended → 30.5 | 46.3% → 63.8% | 11 → 3 | 35 → 23 | 1 → 0 | 216.1 → 207.5 |
| live089 (92060) | 2.8 → 5.2 | 1.06 → 0.71 | window ended → window ended | 49.0% → 38.8% | 3 → 0 | 10 → 8 | 0 → 0 | 392.0 → 166.5 |
| live089 (112416) | 2.9 → 3.1 | 1.05 → 0.97 | 30.6 → 33.1 | 60.6% → 57.5% | 6 → 5 | 5 → 5 | 0 → 0 | 111.7 → 127.0 |
| live090 (40319) | 3.8 → 3.7 | 0.61 → 0.64 | window ended → window ended | 43.2% → 43.9% | 8 → 5 | 16 → 15 | 0 → 0 | 138.9 → 160.2 |
| live092 (20399) | 5.6 → 3.6 | 0.88 → 0.68 | 36.4 → 47.2 | 50.8% → 40.0% | 5 → 4 | 11 → 13 | 0 → 0 | 106.4 → 97.9 |
| live095 (18742) | 2.9 → 3.1 | 1.13 → 1.08 | 28.4 → 29.6 | 67.0% → 63.2% | 5 → 4 | 2 → 18 | 0 → 0 | 248.1 → 211.4 |

### Pinned enemies

| Visit | First swing (s) | Swings/s | Time to clear (s) | Within 240 | Switches | Modelled hero hits | Lava entries | Out-of-range walk (units/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 1.7 → 2.0 | 0.57 → 0.69 | window ended → window ended | 36.4% → 41.7% | 4 → 3 | 21 → 22 | 0 → 0 | 189.9 → 206.8 |
| live089 (92060) | 1.9 → 6.1 | 0.94 → 0.59 | window ended → window ended | 43.2% → 28.4% | 2 → 0 | 6 → 10 | 0 → 0 | 253.0 → 177.7 |
| live089 (112416) | 3.7 → 4.3 | 0.81 → 0.64 | 39.5 → 50.1 | 46.5% → 37.5% | 4 → 4 | 5 → 14 | 0 → 0 | 148.4 → 135.9 |
| live090 (40319) | 4.2 → 4.8 | 0.57 → 0.57 | window ended → window ended | 40.7% → 37.9% | 4 → 3 | 7 → 6 | 0 → 0 | 148.5 → 149.8 |
| live092 (20399) | 3.9 → 3.9 | 0.34 → 0.32 | window ended → window ended | 19.2% → 18.8% | 3 → 3 | 9 → 19 | 0 → 0 | 86.2 → 100.7 |
| live095 (18742) | 2.3 → 6.3 | 0.31 → 0.47 | window ended → window ended | 17.1% → 28.0% | 3 → 4 | 11 → 14 | 0 → 0 | 128.1 → 146.3 |

### Recorded movement, late decisions and 20% longer travel

| Visit | First swing (s) | Swings/s | Time to clear (s) | Within 240 | Switches | Modelled hero hits | Lava entries | Out-of-range walk (units/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 3.4 → 2.0 | 0.83 → 0.96 | 38.8 → 33.2 | 54.8% → 66.3% | 7 → 3 | 34 → 22 | 1 → 0 | 202.9 → 225.8 |
| live089 (92060) | 3.0 → 5.3 | 0.82 → 0.59 | window ended → window ended | 47.1% → 33.7% | 4 → 0 | 8 → 9 | 0 → 0 | 372.5 → 204.2 |
| live089 (112416) | 2.8 → 2.8 | 0.90 → 1.01 | 35.6 → 31.8 | 57.8% → 68.9% | 5 → 8 | 12 → 12 | 0 → 0 | 153.4 → 187.9 |
| live090 (40319) | 4.5 → 3.2 | 0.61 → 0.68 | window ended → window ended | 47.3% → 50.5% | 7 → 6 | 9 → 13 | 0 → 2 | 189.8 → 238.5 |
| live092 (20399) | 8.8 → 6.9 | 0.69 → 0.67 | 46.5 → 47.7 | 43.4% → 45.8% | 5 → 4 | 19 → 16 | 0 → 0 | 105.0 → 108.7 |
| live095 (18742) | 2.8 → 2.1 | 1.04 → 1.07 | 30.7 → 29.8 | 66.5% → 75.1% | 5 → 3 | 17 → 11 | 0 → 0 | 303.6 → 270.6 |

### Original fixed-cadence model with pinned enemies

| Visit | First swing (s) | Swings | Within 240 | Switches | Pellet contacts | Lava entries | Modelled duration (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 (17102) | 0.8 → 0.8 | 32 → 32 | 64.0% → 58.3% | 3 → 4 | 5 → 7 | 0 → 0 | 22.5 → 24.7 |
| live089 (92060) | 0.8 → 2.2 | 12 → 10 | 73.5% → 55.0% | 2 → 1 | 8 → 6 | 0 → 0 | 7.5 → 7.5 |
| live089 (112416) | 1.0 → 1.4 | 32 → 32 | 50.9% → 62.6% | 6 → 4 | 3 → 4 | 0 → 0 | 28.3 → 23.0 |
| live090 (40319) | 1.1 → 1.1 | 32 → 32 | 61.0% → 60.5% | 3 → 3 | 9 → 16 | 0 → 0 | 23.6 → 23.8 |
| live092 (20399) | 0.8 → 0.8 | 32 → 32 | 45.4% → 65.2% | 4 → 3 | 14 → 14 | 0 → 0 | 31.7 → 22.1 |
| live095 (18742) | 1.4 → 0.8 | 32 → 32 | 65.8% → 61.8% | 4 → 4 | 15 → 16 | 0 → 0 | 21.9 → 23.3 |

Final branch verification in the Hades environment with the recorded runtime directory gave **2,152 passed, 23 skipped**. Pyflakes and `git diff --check` passed. The final diff against `origin/main` is this handoff. Scratch entry points are `timing.py`, `delay.py`, `timed_sim.py`, `wider.py` and `tables.py` under the main checkout's `runtime/analysis/151`.
