# 323: slow decisions beside the lava
Status: merged 29 December 2026 (the live check is open)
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
- `python -B -m pytest -q -p no:cacheprovider tests/test_walk_planner.py tests/test_lava_room_search.py tests/test_narrow_bank.py tests/test_bc03_combat_approach.py tests/test_bc05_combat_approach.py tests/test_asphodel_crossings.py` returned 189 passed, 12 skipped and one expected failure. On the complete old tree (`5bf0a279`) both new work-count tests fail for the right reason, all four edges being checked (Claude's review; the run recorded here before had restored methods the tests do not reach).
- `python -B -m pytest -q -p no:cacheprovider tests/test_env_combat.py tests/test_lava_ways.py tests/test_leave_lava.py tests/test_combat_room_search.py` returned 243 passed. `python -B -m pyflakes scripts agent` and `git diff --check` were clean. The Python commands ran at nice 19 under the shared analysis lock in the Hades environment. The lead owns the full suite.
- On the next authorised live batch, compare like rooms, weapons and game speed against live123, live125 and live126. Compare the p99 of the first `spent` component and intervals with that component at least 0.3 s per 1,000 actions. Also compare short bank pulses, dry-to-lava transitions and lava HP per combat minute. Track receipt pauses separately using the bridge clock.
- Pass the live check when both thinking measures fall and neither lava measure rises across matched visits to the affected rooms. Revert on a reproducible newly accepted wet route from a checked pose, or if either lava measure rises across the matched batch. If thinking remains flat with comparable frame delivery, the speed change has missed its live objective. Live timing and lava outcomes remain unverified.

Local analysis is under `runtime/analysis/323/`. The compact frame join is `extract.py` and `count.py`. The fixed-pose timing comparison uses `poses.py`, `compare.py` and `summarise.py`. The paired terrain and closed-loop model comparisons use `geometry.py` and `model.py`.

### Second pass on the takeoff search

The committed change keeps the synchronous search and its choices. A mapped crossing can use the first mapped lava intersection as evidence of water before the landing instead of collecting and merging intervals. A heading with no mapped intersection still checks unmatched visible lava. Landing and dispatch checks run as before. The queue rejects steps outside the launch radius or in an already visited bucket before inserting them, while retaining the order of equal-cost candidates and checking each edge before marking its bucket visited.

| Replay | Compared actions | Takeoff search calls | Thread CPU p95 at `25718525` | Thread CPU p95 after | Speed-up |
| --- | ---: | ---: | ---: | ---: | ---: |
| live123 | 7,181 | 19 | 220.07 ms | 49.47 ms | 4.45× |
| live125 | 4,926 | 57 | 84.40 ms | 57.11 ms | 1.48× |
| live126 | 11,485 | 200 | 175.06 ms | 55.97 ms | 3.13× |

**These p95 figures overstate the gain (both reviews).** With 19 calls the p95 of live123 is the maximum, and single calls of the replay jump by 75 to 185 ms of thread CPU at frames that differ from run to run, probably Python's collector going through the replay's own data. By the same runs: median 37.7 to 33.2, 5.6 to 4.4 and 12.3 to 10.9 ms; total CPU of the search 0.79 to 0.54, 0.93 to 0.66 and 6.61 to 4.39 s (1.4 to 1.5 times less); the longest search of live126 257 to 237 ms. The agent itself clears and freezes its heap before play (`gc.freeze` in the runner); a full collection in a process with policy and planner loaded took 3 to 9 ms (`gcprobe.py`).

Across the 23,592 fixed-pose comparisons, every action index and short-bank, approach and wading flag agreed. The exact optimisation missed the threefold target on live125. A wider map-bounds filter measured 55.52 ms there, with more code and a higher maximum of 100.06 ms versus 79.25 ms. It was dropped.

I also tried keeping the takeoff frontier across neutral decisions. It resumed only with the same pose, approach and visible constraints, and left dodges ahead of the search. With 48 candidate checks per slice, p95 was 3.54, 4.82 and 4.99 ms in session order. This was the cost per resumed decision. It changed 210 fixed-pose decisions, failed 20 targeted tests and raised simulated spreader miniboss damage from 875 to 1,075 HP across four fights. With 240 checks, nine tests still failed in the smaller bank-routing batch and the model took 970 HP. All four fights cleared with zero lava entries at both budgets. Slicing introduces holds that break existing approaches and can cost more HP, so it was dropped.

### Where the live wall time may go

The live executable tails the bridge file with `LogTailBridge`, on the decision thread. The game launcher parses stdout and writes JSONL in its own process. The screen recorder is an FFmpeg subprocess. The Python clip join worker writes a segment list, starts FFmpeg and probes the resulting clip. Normal combat does not join a clip on the decision thread. Input JSONL writes, the episode metrics and the Quartz safety check are synchronous.

Replayed 45 fixed-pose decisions from the live126 miniboss at the recorded wall times. The excerpt was 8.147 s and fed 147 recorded frames in both threaded variants. The tail variant used a lightweight thread to append preformatted frames and ran the real tail parser, fairness callback and episode metrics with the policy. The shared-reader variant additionally parsed and reserialised frames in the appender, counterfactually moving launcher work into the policy's interpreter. The logged input row was a stand-in written to an already-open file. No live Quartz, capture or clip subprocess ran in the probe.

| Pace variant | Policy thread CPU p95 | Policy wall p95 | p95 policy wall minus CPU |
| --- | ---: | ---: | ---: |
| Quiet | 16.155 ms | 16.218 ms | 0.112 ms |
| Tail and synchronous bookkeeping | 16.262 ms | 16.307 ms | 0.203 ms |
| Tail with reader JSON in the same interpreter | 16.416 ms | 16.455 ms | 0.211 ms |

In the tail variant, 1,354 polls consumed 27.271 ms of thread CPU in total, including 16.311 ms in polls taking over 0.05 ms. Metrics and the extra tail read before a decision took 0.141 ms at wall p95. The stand-in input write took 0.075 ms at wall p95. Parsing and reserialising in the appender cost 32.140 ms of producer CPU across the excerpt, against 4.608 ms for preformatted writes. The longest policy decision in normal tail mode was 105.102 ms wall and 103.947 ms thread CPU. This did not reproduce the live four- to fivefold gap. The existing live timing combines policy and other caller work, and lacks a thread CPU clock. Quartz and external process load remain unmeasured.

The measured costs do not justify changing the recorder or moving JSON writes. Reading only the latest observation would lose the intervening frames used by the fairness check and bank-settling certificate. The next authorised live diagnostic can record paired wall and thread CPU deltas around `policy.act`, episode metrics, the input safety check and tail polling. Associate those samples with each existing `spent` row and its frame so a slow policy call can be separated from a caller wait or a delivery pause.

Second-pass local evidence is under `runtime/analysis/323/`. The main outputs are `round2-part.log`, `round2-exact3.log`, the paced replay outputs and the paired model summary. Use the same live latency and lava gates above. Live improvement remains unverified.

Second-pass verification repeated the 34,166 exact terrain comparisons in ten rooms. The two three-seed models (262 and 276) returned identical outcomes with zero wet walks or dashes. The four-seed 321 comparison returned identical outcomes, four clears, 875 HP lost and zero lava entries. The targeted `python -B -m pytest -q -p no:cacheprovider` batch covered `test_bc03_combat_approach.py`, `test_bc05_combat_approach.py`, `test_asphodel_crossings.py`, `test_narrow_bank.py`, `test_lava_ways.py`, `test_lava_room_search.py` and `test_walk_planner.py`. It returned 250 passed, 12 skipped and one expected failure. The final two work-count regressions both passed and both failed after restoring the methods from `25718525`. The Hades environment's `pyflakes scripts agent` and `git diff --check` were clean.

## Reviews
- Claude, of cc8f5f8a: merge. 42,000 segments, 1,187 random graphs and 675 whole `move` calls, old against new: no difference but 28 of 2.6 million made-up clearances by at most 1.4e-14 units, none of which changed an answer.
- Antigravity: merge after fixes (the figures above, a test for lava the map does not show, both done by the lead; 100 random graphs without a difference). Its proposal for the next live run is in: each logged action has `thought_cpu`, what the thread itself computed of the first `spent` spell. If the wall time is far above it, he waits for other threads or the machine and faster code will not help.
