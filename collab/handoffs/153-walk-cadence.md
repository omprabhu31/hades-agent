# 153 Asphodel timed walk cadence

Status: DONE (negative result; code NOT merged, kept on fix/153-walk-cadence at 2a9511f)
Owner: Codex
Base: `02b9857` on `origin/main`

## Initial evidence gate

The available recordings support the typical 100 ms island-walk displacement. They leave the upper bound for 200 or 300 ms holds unverified, so the branch stops at the evidence gate. The first commit changed only this handoff.

## Recorded 100 ms walks

I streamed Asphodel combat observations from live089, live090, live093 and live095 and replayed each run's archived policy. I matched controller records by bridge frame and wall timestamp. A timed candidate required a matching idle heading, `approach_pulse` and `reflex_movement` set, `short_bank_pulse` clear, an aim in the controller record, and at least 98 ms between observation receipt and the journal timestamp. The mode is inferred. The watchdog logs after the input callback but does not record whether it executed a timed callback, its actual key-down time or its actual key-up time.

The window begins at the matching input observation and ends at the next matched input observation. Displacement is the maximum projection along the requested heading in that window. The filtered sample requires consecutive bridge frames, constant visible HP, ongoing combat without screens or visible petrification, no observed lava, and at most eight units of perpendicular displacement. The observed-start-rest subset also requires movement under one unit on both immediately preceding observation intervals. Observed rest after the action requires two consecutive intervals under one unit after the last moving sample. Times are relative to the controller journal timestamp, with bridge timestamps measured on receipt. They are neither physical key-up timings nor capture timestamps.

| Run | Timed candidates | Raw max (units) | Filtered | Filtered median / max (units) | Filtered above 98.7 | Observed-start-rest count / max (units) | Filtered rests observed | Rest confirmation median / max (ms) | Latest moving observation median / max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 | 1,450 | 215.5 | 1,260 | 53.7 / 102.1 | 1 | 444 / 59.1 | 435 | 139.2 / 298.0 | 34.2 / 133.5 |
| live090 | 561 | 224.3 | 486 | 53.7 / 163.3 | 1 | 154 / 75.5 | 143 | 144.3 / 217.0 | 39.3 / 84.0 |
| live093 | 1,164 | 224.3 | 960 | 53.7 / 224.3 | 2 | 360 / 89.6 | 310 | 140.0 / 180.7 | 33.1 / 80.7 |
| live095 | 769 | 110.6 | 665 | 53.7 / 75.8 | 0 | 272 / 58.6 | 250 | 139.6 / 183.7 | 33.9 / 69.4 |

Rest data are conditional on observing the hero come to rest within the matched window. The other windows provide no comparable stop sample. The largest rest confirmation in the observed-start-rest subset was 231.9 ms after the live089 journal timestamp. The latest moving observation in that subset arrived up to 122.9 ms afterwards. This may reflect delivery delay in addition to drift. A fixed frame count alone cannot distinguish those explanations.

All four filtered exceedances started in motion. Live089 frame 58452 followed a dash and a reversal. Live090 frame 12200 advanced 163.3 units along its logged heading, with motion spanning five successive observations before the journal entry and a 388 ms observation-to-journal gap. Live093 frame 18411 immediately followed a same-heading dash. Frame 42128 followed two consecutive records in the same direction and moved 121.7 units. The journal cannot divide these trajectories into previous held input, residual motion, scheduling delay and the current press. None of the 1,230 observed-start-rest candidates exceeded 98.7 units. Their maximum was 89.6 units.

## Longer holds and allowances

An independent longer-hold search required an aimed idle walk logged within 40 ms of observation receipt, a following neutral action also logged within 40 ms, at least 200 ms between the journal entries and two post-neutral still intervals. This found five episodes. A neutral journal entry is a proxy for release and the start can already be moving. Only one episode passed the movement filters and started at observed rest. That live089 episode at frame 15603 lasted 392 ms between records, advanced just 62.8 units and showed rest 100.8 ms after the neutral record. The sample does not establish the reach of a sustained 200 or 300 ms walk. The macro `walk_latency.jsonl` summaries measure press to first visible movement and do not supply key-up or stopping trajectories.

These are calculated bounds from the current formula at normal speed. One late bridge frame adds 50 ms. The bounds include the existing update phase, release allowance, drift margin and fastest walk. They are analytical distances and have no terrain clearance verdict.

| Nominal hold | Nominal reach | 20% longer | One frame late | Both |
| ---: | ---: | ---: | ---: | ---: |
| 100 ms | 98.7 | 111.3 | 136.7 | 149.3 |
| 200 ms | 174.7 | 206.3 | 212.7 | 244.3 |
| 300 ms | 250.7 | 295.0 | 288.7 | 333.0 |

`timed_pulse_reach` explicitly assumes motion starts from rest. The normal timed island path releases and waits for two further bridge frames. That wait does not certify a settled pose in the way the separate bank-pulse path does. A longer hold with observation polling also has a different execution path from the existing busy wait. The retrospective records cannot establish its key-up latency on a newly drawn threat or delayed bridge observation.

## Scope and verification

The requested evidence gate precedes hold selection, the Asphodel comparison of longer holds, stress clearance and abort/accounting tests. No hold was lengthened, so there are no promotion counts, savings estimates or modified walks to stress. The branch has zero runtime changes inside and outside Asphodel. I did not use the 151 simulator.

A live capture with actual press and release times and capture-age or validated rest information would be needed to distinguish release delay from bridge delay and verify stopping distance after longer holds. A controlled abort trace would also be needed to establish how quickly a fresh threat observation results in key-up.

Reproduction scripts and per-action rows are under the main checkout's `runtime/analysis/153`. `reach.py RUN` uses that run's archived Python on `PYTHONPATH`, streams observations and inspects only visible policy data. `summarize.py` produces the tables and prints each above-bound trajectory.

Full verification with the Hades interpreter and the main checkout's runtime gave **2,152 passed, 23 skipped**. Pyflakes and `git diff --check` passed.

## Reopened outcome

The archived pulse calibration supports a **200 ms ceiling from observed rest**. The implementation is opt-in through `scripts.run_agent --long-island-walk`. The replay estimates only **0.6 s net saving across four runs**, with no extensions in the Witches' Circle and one recorded damage event during an added 100 ms reaction window. Leave the flag off for normal runs.

| Actual host key-call interval at 1× | Samples | Displacement (units) | Largest fraction of timed reach |
| --- | ---: | ---: | ---: |
| 95–110 ms | 69 | 48.8–58.6 | 0.594 |
| 110–150 ms | 46 | 50.6–81.1 | 0.611 |
| 150–210 ms | 17 | 76.3–107.9 | 0.629 |

All 17 longer timed samples came from the November 28 overrun run. The six nominal 300 ms holds moved 135.4–210.5 units against the calculated 250.7-unit reach. Those six have no measured key-call interval. The tests began from rest on clear floor. Move-speed boons and release latency in combat are unverified.

### Scope of the implementation

The 200 ms option uses a passive rest certificate. Two consecutive bridge observations must show movement under one unit, both received after the existing 120 ms settle delay following a known release, with fresh receipts. A discontinuity in frames or receipts restarts the settle interval. It adds no settling wait. If the certificate or any safety check fails, the environment takes the existing 100 ms path. The longer path is enabled only at speed 1.0. It certifies the complete 244.3-unit stress envelope, which includes 20% extra hold time plus a late 50 ms bridge frame. The retained route needs enough straight distance before its next bend or takeoff. The guard checks the mapped wall and gap corridor, current lava and remembered magma, live trap, fuse and obstacle footprints, predicted projectile zones, spawn and release cues, recent lava contact, recovery state and sword range. Known and fresh unknowns use the shorter hold.

During a longer hold the environment polls at the default 5 ms cadence and releases in `finally`. Room or combat change, new visible threat cues, health change, changed actors or hazards, missing observations and unexpected travel end the hold. The watchdog still handles the pulse as one send followed by a released input. The existing post-release two-frame wait remains. Polling and the observed frames do not provide a hard real-time latency guarantee.

Timed island walks at 100 and 200 ms emit an `inputs.jsonl` event named `timed_walk`, including the driving frame, heading, planned duration, reason for falling back or aborting, abort detection time, and monotonic host key-post brackets for each movement key. These are host timestamps, not game acknowledgement times. Each transition is recorded in memory and the event is written after the step. The watchdog action entry and its accounting remain intact.

### Open loop and stress

I streamed every recorded Asphodel combat room in the four runs. The replay compares matched idle timed directions with the new refusal checks. The settle filter uses the preceding observation and earlier action journal timestamp as proxies. It assumes the live polling loop received both frames in time. It replayed recorded poses from the input journal, so estimated eligible decisions do not establish live frequency. Decisions at visit boundaries without adjoining matched actions are excluded.

The pacing model uses the actual 100 and 200 ms holds, two bridge frames (100 ms) after release, and zero additional waiting for passive settling. A lengthening that can replace the next matching same-direction timed input gets 100 ms of credit for the removed wait. If the next action differs or is uncertain, the model charges 100 ms of extra time before reconsideration. The selected column removes overlaps where the first extended walk would absorb the next eligible input. This estimates the breathing room between decisions, without claiming recovery of long observation or planning delays.

| Run | Combat decisions | Proposed timed | Matched timed | Settled | Eligible | Selected | Net model (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live089 | 11266 | 1678 | 1426 | 113 | 5 | 4 | +0.4 |
| live090 | 4825 | 590 | 556 | 28 | 3 | 3 | +0.1 |
| live093 | 9563 | 1251 | 1154 | 90 | 9 | 9 | -0.1 |
| live095 | 4230 | 849 | 765 | 84 | 5 | 5 | +0.1 |
| All | 29884 | 4368 | 3901 | 315 | 22 | 21 | +0.6 |

| Room | Combat decisions | Proposed timed | Matched timed | Settled | Eligible | Selected | Net model (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B_Boss01 | 4528 | 331 | 290 | 5 | 0 | 0 | +0.0 |
| B_Combat01 | 536 | 38 | 37 | 0 | 0 | 0 | +0.0 |
| B_Combat02 | 3844 | 482 | 476 | 48 | 2 | 2 | +0.0 |
| B_Combat03 | 2383 | 331 | 317 | 24 | 2 | 2 | +0.0 |
| B_Combat04 | 1526 | 222 | 211 | 7 | 3 | 3 | -0.1 |
| B_Combat05 | 1964 | 541 | 421 | 74 | 1 | 1 | +0.1 |
| B_Combat06 | 1404 | 169 | 160 | 17 | 2 | 2 | +0.0 |
| B_Combat07 | 2492 | 303 | 254 | 18 | 2 | 2 | +0.0 |
| B_Combat08 | 952 | 167 | 149 | 12 | 3 | 3 | +0.1 |
| B_Combat09 | 1955 | 350 | 315 | 26 | 1 | 1 | +0.1 |
| B_Combat10 | 785 | 154 | 150 | 9 | 0 | 0 | +0.0 |
| B_Combat21 | 2427 | 297 | 279 | 8 | 1 | 1 | +0.1 |
| B_Combat22 | 845 | 243 | 235 | 12 | 5 | 4 | +0.2 |
| B_MiniBoss01 | 1813 | 172 | 159 | 16 | 0 | 0 | +0.0 |
| B_MiniBoss02 | 1640 | 471 | 355 | 39 | 0 | 0 | +0.0 |
| B_Wrapping01 | 790 | 97 | 93 | 0 | 0 | 0 | +0.0 |
| All | 29884 | 4368 | 3901 | 315 | 22 | 21 | +0.6 |

| First refusal | Walks |
| --- | ---: |
| Input or timing mode uncertain | 467 |
| Pose not settled | 3586 |
| Route bend | 104 |
| No retained route | 73 |
| Near sword range | 39 |
| Release cue | 34 |
| Wind-up | 29 |
| Spawn cue | 7 |
| Magma cue | 3 |
| Recent lava contact | 2 |
| Terrain or gap | 1 |
| Predicted projectile | 1 |

All 22 eligible paths stayed clear of recorded or remembered lava and magma in the nominal, 20% longer, one-frame late and combined reach checks. This checks swept geometry against the recorded scene. It does not model future movement of enemies or changes to hazards during a hold. The damage ledger reported zero hits in the baseline 100 ms portions of the eligible windows and one during an additional 100 ms window. The extra hit was 7 HP from a Burrower in live095 B_Combat09, reported at frame 13508 after the candidate input at 13504. This is reaction-time exposure on the recorded path rather than causal damage under the new policy.

Only the existing timed-walk branch in Asphodel can select the longer hold. A fake-clock differential against the actual `origin/main` combat module matched action, release, watchdog journal and post-release frame timing at the flag-off setting in B, A, C and D rooms. In the B test, both start at 1.000 s, release at 1.100 s and return the same frame at 1.200 s. The new telemetry write follows that decision. The opt-in tests also cover A, C and D action equivalence to ordinary held movement.

### Live check recipe

From the live checkout with the existing bridge running, on wide cleared floor at 1× and with at least 400 units free each way, the lead can run `python -m scripts.measure_pulses --island-cadence` after approval. Default six repeats per duration and mode produce 54 trials. Each duration has a rest case, a paired case with an immediate second press after a 100 ms walk, and a synthetic abort cue halfway into the hold. The paired displacement covers both presses and the post timestamps allow later frame alignment. The abort case captures the host post latency from cue detection to release. It does not inject an attack or measure live cue transport. Expected time is about 35 seconds if frames arrive normally, including settle checks, holds and speed acknowledgement. A bridge timeout ends the trial. This command was not run.

If the lead proceeds with a later combat check, the journal can verify the actual key-post duration, post-release motion and abort time when an observable cue arrives. The offline net saving and the added reaction window argue against enabling it for ordinary runs. The telemetry is available with the flag off for a baseline.

Scratch replays, stress rows, recorded reaction windows, calibration bins and the flag-off differential are under the main checkout's `runtime/analysis/153`.

Final verification with the runtime directory mounted gave **2,193 passed, 23 skipped**. The 41 new tests cover hold selection, settle and refusal checks, the early-release path, the existing watchdog journal order, telemetry and non-Asphodel scope. Eight representative new test cases failed when copied onto the origin snapshot, where the certificate, hold flag and key-transition capture were absent. Pyflakes and the staged whitespace check passed.
