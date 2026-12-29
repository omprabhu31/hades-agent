# 323: slow decisions beside the lava
Status: DONE (offline implementation and verification)
Owner: Codex

## Goal
In Asphodel's fights he decides about every 0.1 s as elsewhere, not every 0.3 to 3 s, so that he can dodge, without falling into the lava more often.

## Context
- Gaps of over 0.3 s between two logged decisions (`runtime/analysis/322/slow.py LIVE..`), share of the fight: 29% and 32% in the two visits of live126 to `B_MiniBoss02` (225 and 205 HP lost), 36% in B_Combat05 (67 HP), 25% in B_Combat06; 23% in B_Combat02 of live125, 25% in B_MiniBoss01 of live123. Other visits 1 to 10%. The worst single gaps are 2.5 to 3.3 s. In Tartarus, Elysium and Styx such gaps are rare (`runtime/analysis/249/spent.py`).
- The question is older: 238 (`collab/handoffs/238-step-times.md`) added `spent` to each logged action (thinking; wait for a frame, after a bank pulse for a settled pose; from there to the keys; the last step's wait for its frames) to answer it, and never did. In live126 the 99 slow steps of `B_MiniBoss02`, 55 s, have 16 s of thinking, 4 s of the settled-pose wait and 27 s of the last step's wait; the rest is in none of the four.
- See also 251 (settled pose), 235, 262, 276, 277. Short pulses beside the bank are there on purpose: a held key can carry him into the lava.
- Other programs were running on the machine during live126 (one light process at a time, and the agents' own shells). How much of the gaps that explains is not known; live123 and live125 had them too.

## Scope
`agent/env/combat.py`, `agent/env/navigation.py`, `scripts/run_agent.py`, `agent/policy/heuristic.py`, `agent/macro/planner.py` as far as the cause needs; tests; this file.

## Acceptance criteria
- What the slow steps are, with counts by kind (bank pulse, search slice, long computation, missing frames from the game, load), over live123, live125 and live126, and the HP lost in them.
- A change for the kinds that are worth it, smallest first. Beside lava it must be shown that he does not enter it more often (recorded poses, the made-up fights of 262, 276 and 321).
- If the cause is the game or the machine and nothing in this repo helps, say so and change nothing.
- Tests that fail without the change; pyflakes clean.

## Report

### Recorded decisions

Joined the action input logs to bridge frames in live123, live125 and live126. Counted adjacent action rows more than 0.3 s apart whose bridge frames both showed combat in the same Asphodel room and depth. Damage is the sum of deduplicated `heroDamage.hpLost` events between those two frames on the game clock. It measures where the hits fell, with frame precision. It does not measure how much HP a faster decision would have saved.

| Session | All intervals | Slow intervals | Seconds in slow intervals | HP lost in slow intervals | Of which lava or magma HP |
| --- | ---: | ---: | ---: | ---: | ---: |
| live123 | 7,169 | 180 | 68.22 | 55 | 0 |
| live125 | 4,919 | 201 | 79.79 | 79 | 0 |
| live126 | 11,468 | 378 | 172.70 | 244 | 14 |
| Total | 23,556 | 759 | 320.71 | 378 | 14 |

Classified each slow interval by its largest `spent` component, or the residual between the measured gap and those components. A bridge receipt gap of at least 0.15 s takes precedence. Bank-associated waits are pre- or post-action waits next to a short bank action or a pulse release. There were 187 slow intervals immediately following a logged short bank move, including intervals classified elsewhere.

| Main timing signal | live123 count / HP | live125 count / HP | live126 count / HP | Total count / HP | Total seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bridge receipt pause | 4 / 33 | 10 / 29 | 27 / 77 | 41 / 139 | 36.62 |
| Bank-associated wait | 70 / 0 | 111 / 15 | 82 / 16 | 263 / 31 | 95.52 |
| Other post-action frame wait | 68 / 22 | 49 / 29 | 133 / 72 | 250 / 123 | 86.98 |
| Other pre-action wait | 9 / 0 | 8 / 6 | 9 / 0 | 26 / 6 | 9.34 |
| Between the environment return and next step | 27 / 0 | 22 / 0 | 96 / 69 | 145 / 69 | 78.77 |
| Timing residual | 2 / 0 | 1 / 0 | 31 / 10 | 34 / 10 | 13.48 |

- The largest receipt pause exceeded 2.6 s, and eight receipt pauses were at least 2 s. The game-clock gap between consecutive logged frames in this analysis never reached 0.15 s. The collector records when it receives a message. The logs cannot split game or bridge-producer stalls from output delivery and machine scheduling.
- Room loads fall outside the in-combat interval definition. Six retained intervals contained intermediate frames with a hidden HUD, an on-screen overlay or inactive combat. They accounted for 0 HP and do not establish a loading stall. Machine load has no attributable count because the recordings have no per-thread CPU or machine-load trace. The residual also includes the input pulse itself, the environment work after the frame wait and logging, so it is not a machine-load estimate.
- The bank wait has a purpose. It lets a released pulse settle before checking the next movement from the current pose. Many such waits cost little HP in these sessions. Shortening them would require evidence about movement and frame delivery that these logs do not provide.
- The between-step component includes the policy and the caller's metrics and bookkeeping. A separate cProfile replay of 34 thought-dominant intervals in live126's `B_MiniBoss02` spent 3.868 s cumulatively in the takeoff pulse search and 1.413 s cumulatively in the route planner's `_plan`, out of 5.443 s profiled. In the unprofiled replay, two individual decisions with no route slice took 232 ms and 229 ms of thread CPU. Their corresponding live between-step times were 838 ms and 1,094 ms. The CPU replay reproduces a component of the delay, with the rest unassigned.

### Change

Precompute the static polygon edges and their bounds when loading a room. The intersection check skips edge predicates when the bounds are disjoint, while still using every edge in the point-in-polygon test. The terrain and lava clearance checks use those same bounds to avoid testing edges too far away to constrain the clearance. Touching edges still take the exact geometric test. Input holds, frame waits and route search budgets are the same.

### Verification and live check

- The fixed-pose replay reconstructed the policy input frame from the prior action's logged frame wait. It matched 21,472 of 23,592 live headings. This is an approximation of the live call path, especially where the recording used a dirty checkout or the policy and input-time navigation disagreed.

| Replay work during a recorded slow interval | live123 count / HP | live125 count / HP | live126 count / HP |
| --- | ---: | ---: | ---: |
| Route search slice ran | 65 / 0 | 74 / 25 | 137 / 78 |
| Route search yielded pending | 27 / 0 | 21 / 6 | 48 / 5 |
| Takeoff pulse search ran | 14 / 0 | 16 / 13 | 93 / 119 |

These diagnostic rows overlap. A slice ran during 34 of the 66 intervals with at least 0.3 s in the live between-step component, and yielded pending in nine. A takeoff pulse search ran in 38 of those 66. A replay call identifies work present around the gap, with no claim that it took the entire time or caused the recorded HP loss.

Across all 23,592 paired decisions, action indices and short-bank, approach and wading flags agreed. The replay used the same deterministic clock for policy deadline checks and measured thread CPU separately. Total policy thread CPU went from 36.243 s to 33.585 s. In live126, takeoff-search p95 fell from 209.5 ms to 175.1 ms, and total takeoff-search CPU went from 7.631 s to 6.607 s. Takeoff-search p95 rose from 203.1 ms to 220.1 ms in live123 and from 77.3 ms to 84.4 ms in live125, while total search CPU fell in both. The timings are offline measurements from one paired run per recording.

- The paired terrain check returned identical lava intervals, lava clearance and terrain clearance for 34,166 segments across ten recorded rooms. It sampled recorded poses and checked mapped edges and their midpoints as well.
- The seeded 262 and 276 models each crossed in all three seeds with zero wet walks and zero wet dash landings in both versions. The 321 model cleared all four fights with zero lava entries and 875 HP lost in each version. Each model returned the same paired outcomes under matched policy clocks. The models use recorded layouts and synthetic movement and enemies. They do not reproduce the Mac's input timing.
- `python -B -m pytest -q -p no:cacheprovider tests/test_walk_planner.py tests/test_lava_room_search.py tests/test_narrow_bank.py tests/test_bc03_combat_approach.py tests/test_bc05_combat_approach.py tests/test_asphodel_crossings.py` returned 189 passed, 12 skipped and one expected failure. Both new work-count regressions failed with the original geometry methods restored.
- `python -B -m pytest -q -p no:cacheprovider tests/test_env_combat.py tests/test_lava_ways.py tests/test_leave_lava.py tests/test_combat_room_search.py` returned 243 passed. `python -B -m pyflakes scripts agent` and `git diff --check` were clean. The Python commands ran at nice 19 under the shared analysis lock in the Hades environment. The lead owns the full suite.
- On the next authorised live batch, compare like rooms, weapons and game speed against live123, live125 and live126. Compare the p99 of the first `spent` component and intervals with that component at least 0.3 s per 1,000 actions. Also compare short bank pulses, dry-to-lava transitions and lava HP per combat minute. Track receipt pauses separately using the bridge clock.
- Pass the live check when both thinking measures fall and neither lava measure rises across matched visits to the affected rooms. Revert on a reproducible newly accepted wet route from a checked pose, or if either lava measure rises across the matched batch. If thinking remains flat with comparable frame delivery, the speed change has missed its live objective. Live timing and lava outcomes remain unverified.

Local analysis is under `runtime/analysis/323/`. The compact frame join is `extract.py` and `count.py`. The fixed-pose timing comparison uses `poses.py`, `compare.py` and `summarise.py`. The paired terrain and closed-loop model comparisons use `geometry.py` and `model.py`.
