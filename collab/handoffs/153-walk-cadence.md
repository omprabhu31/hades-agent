# 153 Asphodel timed walk cadence

Status: DONE (evidence gate failed, documentation only)
Owner: Codex
Base: `02b9857` on `origin/main`

## Decision

The available recordings support the typical 100 ms island-walk displacement. They leave the upper bound for 200 or 300 ms holds unverified, so the branch stops at the evidence gate. The runtime tree and tests are identical to the base.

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
