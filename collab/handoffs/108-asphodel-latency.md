# 108: Slow decisions in Asphodel, and the B_Combat03 near stall
Status: OPEN
Owner: Codex

## Goal
In Asphodel the agent decides as often as it does in Tartarus (about every 0.1 s of game time), and the hero no longer wanders for minutes in B_Combat03 when enemies are reachable.

## Context
Measured by the lead from `runs/*live076/episodes.jsonl` and `inputs.jsonl`:
- Game time per decision, median over rooms: Tartarus combat 102 ms in live075 and live076. Asphodel combat 143 ms (live074, 7 rooms), 144 ms (live075, 22 rooms), 232 ms (live076, 9 rooms; worst rooms B_Combat10 361, B_Combat03 330, B_Combat09 298).
- Gaps between consecutive sent actions: A_Combat10 has 2 bridge frames (0.1 s) for 434 of 435. B_Combat03 has 2 frames for 457 but 5 or more for most of the rest, up to 30 (1.5 s). Only 101 `pulse_release` events exist in the whole run, so bank pulses do not obviously explain the gaps. Slow computation is the leading suspect, NOT established: separate compute time from deliberate waits (`agent/env/combat.py` pulse and settle waits around lines 490-525) first.
- Between live075 and live076 main gained 104 (Asphodel movement), 105, 106 (combat search) and 107 (flag off). Which of them, if any, made it slower is unknown; room mix also differs.
- B_Combat03 near stall: live076 episode 84, depth 17, clip `clips/room_0106.mp4`, 438 s of game time, 1,327 decisions, 779 with navigation paused, 0 rerouted. For about 400 s the hero dithered around (3300-3900, 7200-7900), HP constant at 77, with two BloodlessNakedBerserkers near (4450, 6700) and (5200, 6950). Compact track: `runtime/analysis/live076/bc03.json`. The enemies' moves and the hero's final crossing at about 410 s show what a working approach looks like. 106's room-wide search is skipped in lava rooms by design (`collab/handoffs/106-a-combat11-stall.md`); whether that matters here is unknown.
- Earlier traversal work: handoffs 063, 073, 089, 104. Replay patterns: `tests/offline_camera_replay.py`, `tests/offline_alecto_saw_replay.py`, `runtime/analysis/asphodel/replay.py`.

## Work
1. Profile policy plus navigator per decision on the recorded Asphodel rooms of live075 and live076 (CPU time and call counts; another agent may be running, so wall time is noisy). Attribute the cost to functions. Compare the code before 104, after 104 and current main on the same frames. Say how much of the recorded gap compute explains.
2. Reduce the cost, preferring changes that leave decisions identical (caching per observation or per grid, avoiding repeated geometry, early exits). If a decision must change, justify it and count the changes.
3. Diagnose the B_Combat03 stall and fix it with the smallest general change. Check whether slow decisions alone cause it before adding logic. No room-specific rule.
4. Add tests, including a cost regression test that counts work (calls or expansions), not seconds.

## Scope
May edit `agent/policy/heuristic.py`, `agent/env/navigation.py`, `agent/macro/planner.py`, `agent/env/combat.py` (timing paths), tests, this Report. Commit only on `fix/108-asphodel-latency`, staging specific paths, trailer `Co-Authored-By: Codex <noreply@openai.com>`.

## Acceptance criteria
- Before and after table per room: decision CPU time median, p90, p99, max, and the share of decisions over 50 ms. Target: p99 under 50 ms of CPU on this Mac; if not reached, say what remains.
- Full live075 and live076 replays: changed decisions by room family. Tartarus and Fury 0 unless justified.
- The recorded B_Combat03 stall frames: closed-loop projection reaches the enemies, against main.
- Full suite, `pyflakes scripts agent` and `git diff --check` clean.

## Report
### Diagnosis

An aimless action with movement is a timed bank pulse. The watchdog logs
`pulse_release` when entering pulse mode. The timed action releases its own
keys and waits for a settled observation, so counting release events misses
consecutive pulses. At 1× the pulse holds for 35 ms, then settling requires
two consecutive still observations received after the 120 ms delivery
allowance.

| Recorded gaps | Gaps | ≥5 bridge frames | Median game ms | Median wall ms |
| --- | ---: | ---: | ---: | ---: |
| live075 Asphodel, adjacent to a pulse-mode action or release | 733 | 712 | 350 | 388.1 |
| live075 Asphodel, ordinary | 2907 | 2 | 100 | 105.8 |
| live076 Asphodel, adjacent to a pulse-mode action or release | 1480 | 1469 | 350 | 369.5 |
| live076 Asphodel, ordinary | 2629 | 8 | 100 | 106.0 |
| live076 B_Combat03, adjacent to a pulse-mode action or release | 880 | 880 | 350 | 366.3 |
| live076 B_Combat03, ordinary | 446 | 1 | 100 | 101.1 |

Every long pulse-associated B_Combat03 gap touches a movement pulse. Over
all B_Combat03 gaps, game time above the two-frame cadence totals 304.65 s.
Even assigning all the replayed policy and navigator CPU that overlaps the
excess to those gaps accounts for only 4.12 s (1.35%) under that model.
Live075 and live076 Asphodel totals are 3.80 of 244.30 s (1.56%) and 7.42 of
514.35 s (1.44%). These are offline estimates. The logs timestamp actions
and observations. They do not time the live policy, bridge scheduling or
input call individually. The observed ordinary cadence and pulse-specific
gaps establish deliberate settling as the main identified cause.

### Implementation

- `agent/env/navigation.py` uses an ordinary held walk when an adopted
  island route's chosen heading advances towards a distant waypoint and
  passes terrain, lava and hazard checks over the full guard segment. The
  navigator rechecks the segment against the observation at input time.
  Tighter bank manoeuvres still use the timed pulse and settle check.
- `agent/env/navigation.py` reuses lava clearance calculations within a
  visible observation. `agent/macro/planner.py` caches static bank launch
  links and removes repeated bounding-box work. Search still checks the
  current hazard zones against each candidate link.
- `tests/test_asphodel_crossings.py` checks the full-step transition,
  input-time veto and geometry call counts.

### Replay CPU

CPU is policy plus navigator thread time with profiling disabled. Values
are median / p90 / p99 / maximum in ms, followed by % over 50 ms.
Percentiles use nearest rank. The same extracted frames, geometry and
applied movement feedback were used across revisions.

| Run | Before 104 (`01dc88d`) | After 104 (`1cdc3a0`) | Main (`a08d662`) | Candidate |
| --- | --- | --- | --- | --- |
| live075 | 0.36 / 1.58 / 22.57 / 92.30 / 0.33 | 0.36 / 1.55 / 22.64 / 92.81 / 0.33 | 0.36 / 1.59 / 23.76 / 92.14 / 0.38 | 0.34 / 1.51 / 17.36 / 68.96 / 0.16 |
| live076 | 0.49 / 4.09 / 31.80 / 109.06 / 0.75 | 0.49 / 4.18 / 31.73 / 106.53 / 0.75 | 0.49 / 4.28 / 39.95 / 120.77 / 0.87 | 0.47 / 3.91 / 34.04 / 87.84 / 0.53 |

104 left the CPU distribution broadly flat on these frames. Main had a
larger live076 tail than either 104 revision, while the logged pulse
frequency also differed between the two runs.

A separate `cProfile` pass counted calls. On live076 main the heaviest
policy work was `CombatApproach.move`, including `RoomGrid._plan`,
polygon intersections, and the search for a viable pulse near a dash
takeoff. The timing table above uses separate, uninstrumented runs.

| Run and revision | `_intersecting_polygons` | `segments_intersect` | `lava_clearance` | `_lava_crossings` |
| --- | ---: | ---: | ---: | ---: |
| live075 before 104 | 481210 | 1435943 | 107563 | 132554 |
| live075 after 104 | 479269 | 1425800 | 106279 | 132554 |
| live075 main | 479269 | 1425800 | 106279 | 132554 |
| live075 candidate | 371759 | 1151798 | 73949 | 13130 |
| live076 before 104 | 918422 | 2474427 | 257003 | 208440 |
| live076 after 104 | 917355 | 2472714 | 255929 | 208440 |
| live076 main | 917355 | 2472714 | 255929 | 208440 |
| live076 candidate | 696550 | 2027104 | 161966 | 11104 |

| Run | Room | Decisions | Main med/p90/p99/max/% | Candidate med/p90/p99/max/% |
| --- | --- | ---: | --- | --- |
| live075 | B_Combat01 | 542 | 0.50/4.16/13.37/92.14/0.18 | 0.46/2.92/10.43/68.96/0.18 |
| live075 | B_Combat03 | 450 | 0.31/1.54/13.23/80.65/0.44 | 0.30/1.53/9.19/63.51/0.22 |
| live075 | B_Combat05 | 1046 | 0.37/1.11/41.09/87.85/0.96 | 0.35/1.21/30.69/63.89/0.38 |
| live075 | B_Combat06 | 520 | 0.41/7.14/27.78/68.12/0.19 | 0.41/5.62/26.36/49.86/0.00 |
| live075 | B_Combat10 | 1092 | 0.23/0.75/3.34/13.34/0.00 | 0.21/0.58/2.74/12.45/0.00 |
| live076 | B_Combat01 | 865 | 0.30/1.17/31.47/120.77/0.58 | 0.29/0.86/17.13/82.39/0.46 |
| live076 | B_Combat03 | 1327 | 0.93/8.73/63.47/89.43/1.51 | 0.82/6.04/48.99/87.84/0.90 |
| live076 | B_Combat07 | 621 | 0.37/3.60/54.91/94.05/1.13 | 0.34/3.49/42.46/67.29/0.81 |
| live076 | B_Combat09 | 178 | 0.59/20.08/69.36/109.48/2.25 | 0.50/12.79/48.41/74.03/0.56 |
| live076 | B_Combat10 | 328 | 0.65/3.79/8.42/16.20/0.00 | 0.51/3.52/8.00/34.05/0.00 |
| live076 | B_Combat22 | 528 | 0.56/1.30/8.46/17.56/0.00 | 0.55/1.20/7.32/17.17/0.00 |
| live076 | B_MiniBoss01 | 272 | 0.29/0.46/1.78/7.07/0.00 | 0.29/0.47/1.76/40.09/0.00 |

Each room type was below 50 ms at p99. At the visit level, live076
B_Combat07 episode 57 still exceeded the target (78.74 → 56.74 ms).
The local `report-data.md` contains the per-visit table.

### Full decision comparison

Action changes compare movement, button and aim after navigation. The last
column counts the union of action and pulse-mode changes.

| Run | Family | Decisions | Action changes | Pulse-mode changes | Either |
| --- | --- | ---: | ---: | ---: | ---: |
| live075 | Tartarus | 23873 | 0 | 0 | 0 |
| live075 | Fury | 6680 | 0 | 0 | 0 |
| live075 | Asphodel | 3650 | 10 | 268 | 269 |
| live075 | Opening/other | 1876 | 0 | 0 | 0 |
| live076 | Tartarus | 21631 | 0 | 0 | 0 |
| live076 | Fury | 6570 | 0 | 0 | 0 |
| live076 | Asphodel | 4119 | 5 | 435 | 438 |
| live076 | Opening/other | 1822 | 0 | 0 | 0 |

All action changes were movement. Applying only the geometry optimisations
changed zero replay decisions across the two runs. Requested Asphodel bank
mode fell from 606 to 338 in live075 and 1363 to 928 in live076, including
851 to 714 in B_Combat03. Open-loop replay holds recorded poses fixed. These are mode
counts under the new code, not measurements of the next live cadence.

### B_Combat03 projection

Frozen visible targets, measured median movement rounded to 18 units for a
bank pulse and 53 units for an ordinary step, mapped terrain and the same
navigator. A target counts once the hero is in melee range with a clear
attack line. Remove that target for the second approach. The two-frame
control feeds only two elapsed frames per decision to the main policy,
using the same stride and action logic.

| live076 bridge frame | Main first target | Main at 2 frames, first target | Candidate first target | Main both targets | Candidate both targets |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 98365 | 71 | 71 | 72 | 84 | 85 |
| 99090 | >220 | >220 | 41 | >220 | 54 |
| 99716 | 120 | 120 | 148 | 135 | 163 |
| 101346 | 55 | 55 | 48 | 69 | 62 |
| 102886 | >220 | >220 | 63 | >220 | 81 |
| 104437 | 24 | 24 | 24 | 38 | 38 |
| 106000 | 16 | 16 | 16 | 31 | 31 |

Main repeatedly adopted routes then lost them on the bank from frame 99090.
From frame 102886 it crossed but stopped short of strike range. Faster
decision time alone reproduced both failures. The recorded crossing
starts with an upward dash from about (3445, 7328) at 409.2 s. From frame
99090 the candidate found a similar launch at (3427, 7319) on projected
decision 24. It reached both targets from all seven starts. Two starts took
more decisions. Live cadence and combat outcomes remain unverified.

### Verification

Analysis files and reusable commands are under the main checkout's
`runtime/analysis/108/`. The reused extract matched every input action by
frame and timestamp, 36,079 and 34,142 respectively, with no duplicates.
Replays use estimated policy observations and exact
recorded input-time observations. Fury warnings use the existing
drawn-and-on-screen gate before reaching the policy view.

- `compare_replay.py main live075 live076` and
  `compare_replay.py held live075 live076` completed with 70,221 decisions.
  Repeated Asphodel-only with `--prefix B_` on the before/after 104
  snapshots, and `--profile` for all four versions to obtain call counts.
  `compare_replay.py cache-only live075 live076` isolated geometry changes
  from the held-walk change.
- `project.py 100 180 250 450 650 850 1050 --steps 220` ran on main and
  candidate, with `--fast` on main and `--both` on both.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests`
  with `HADES_TEST_RUNTIME` set to the main checkout's runtime passed
  1,696 tests with 16 skipped. The focused crossing, navigation and combat
  pass before the added tests passed 273 with 11 skips.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`
  and `git diff --check` were clean. Analysis and verification processes
  ran at nice 19.

## Hard rules
- The user is working on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and stream the large logs line by line (`runtime/logs/live076.jsonl` is 874 MB). Never launch the game, touch saves or install the mod.
- Visible information only (AGENTS.md rule 5): the policy reads obs, never `info`. Hidden fields are for measurement only.
- Public repo: never commit clips, logs, frames or game files. Analysis output goes in the main checkout's git-ignored `runtime/analysis/` (first entry of `git worktree list`). No absolute home paths or personal details in committed files.
- British English, no em-dashes. Every number traces to a command you ran; label inference. Report negative results.
- Must not touch: `mod/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents.
