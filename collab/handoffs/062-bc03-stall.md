# 062: Stop the heuristic stalling at the magma bank in Asphodel's B_Combat03
Status: DONE
Owner: Codex

## Goal
In B_Combat03 the heuristic must reach and kill the remaining enemies (or wait for them to come to it in a way that ends the fight) instead of holding near the magma bank until the 1,800-step limit stops the run.

## Evidence (session 059, heuristic-live059, episode 126, 2026-12-05; first heuristic visit to this room)
- `outcome: step_limit`, 1,800 steps (183 game s), damage dealt 620, damage taken 0, kills 2, `paused_steps: 1733` (the policy's `reflex_movement` flag was set on 96% of steps; task 061's island-search hold and deferral also set this flag), `rerouted_steps: 0`.
- Final observation: hero at (3433, 7402.4); three `BloodlessNaked` at (4366.5, 6500), (3889.8, 6721.5), (4967.7, 7123.2). Screenshot: Zagreus at the edge of a magma channel beside a spiked object, enemies across the channel.
- A PPO run (ppo-v12b-c2) also hit the step limit in B_Combat03 on 2026-12-05 before 061 merged; other learned-policy visits cleared it in 18-38 s. So 061 is not proven to be the cause; establish it.
- Evidence in the main checkout's git-ignored runtime: `runtime/analysis/bc03-059-obs.jsonl` (4,338 bridge observation lines for this visit; JSON with `t` and `d.obs`), `runtime/analysis/bc03-059-stuck.png`, walk map `runtime/geometry/B_Combat03.json`, run log `runtime/logs/heuristic-live059.txt`, run record `runs/20261205T095423Z-heuristic-live059/` (`episodes.jsonl`, `inputs.jsonl`). The lead gives the absolute path of the main checkout in your task message.

## Context
- Task 061 (merged 82ac291): island search (`agent/env/navigation.py` `CombatApproach`, per-target `_island_holds`, `_island_failures` with `ISLAND_RETRY_DISTANCE`), cast positions, urn clearing, `_lava_unreachable` deferral in `agent/policy/heuristic.py` `_choose_combat` / `_reachable_lava_target`. Known limitation: zero-ammo crossings (`tests/test_bc05_combat_approach.py` xfails).
- `BloodlessNaked` are melee enemies that walk to the hero; check whether they could reach him and why they did not, using only what the observations show.

## Hard rules (repeat)
- Policy input is visible information only. No hidden values.
- Do not touch `mod/`, saves or the game. Do not launch Hades or send input to it.
- No absolute home paths in committed files. Keep every earlier reviewed lava, pit, trap, fuse, Doomstone, Meg and Alecto behaviour and test.

## Scope
May edit: `agent/policy/heuristic.py`, `agent/env/navigation.py`, `agent/macro/planner.py` / `walkgraph.py` if needed, tests under `tests/`. Must not touch: `mod/`, `agent/learn/`, saves, the game, `runtime/` and `runs/` (read only).

## Task
1. Replay the visit against the real B_Combat03 geometry and establish why the hero made no progress for most of 183 s: what the policy chose each decision, whether 061's island search held or deferred repeatedly, whether the enemies were reachable on foot or by a guarded dash, what cast ammo the HUD showed. State the cause with evidence, and say whether it is a 061 regression.
2. Fix it in the general mechanism.
3. Tests replaying the logged pose against the real geometry (skip cleanly without `runtime/`), plus a synthetic test that runs without `runtime/`.

## Acceptance criteria
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passes (also with `HADES_TEST_RUNTIME` set); `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` is clean.
- Commit on branch `fix/062-bc03-stall` only. Fill in the Report below.

## Report

### Cause and evidence

- Matched all 1,800 recorded input decisions to bridge observations by frame. The input log has 1,370 decisions with no move or button and three dashes across the visit. Replaying the archived live controller with the real map reproduced 1,370 idle decisions, including 1,359 pending island-search holds. There were five no-route returns and 538 searches, including 317 at one bank pose. Switching enemy grid cells restarted the in-flight search. Target deferral was rare compared with pending holds.
- Throughout frames 138755–139255 the HUD was hidden and cast ammo was unavailable to the policy. Across the last 1,485 logged decisions, 1,263 had the HUD hidden and the other 222 showed three casts. The closest enemy was still about 820 units away throughout the final 501 bridge frames, beyond the 550-unit cast range. Those three enemies stayed across the bank throughout that window.
- At the last input pose, the mirrored map's bounded dry combat search reached a swing position for one enemy and found none for the other two. The dash search found crossings for those two. The controller could nevertheless circle near a planned takeoff because its fixed walk pulses could miss that launch. In the projected replay, the pre-061 parent of merge 82ac291 walked around the bank and reached all three targets by decision 48. The archived live build reached none in 220 projected decisions. This is a task-061 heuristic regression on the recorded visit. Earlier PPO stalls show the room can also stall for other reasons.

### Change and verification

- Keep a pending island search keyed to the visible enemy across small position changes. Continue checking the current hazards, range and target position before following a route. Near a mapped crossing, search a bounded set of dry guarded walking pulses for a pose with a checked dash and a clear connection to the planned landing. Recheck the launch from the observed pose before issuing it.
- The BC03 replay with projected movement issues a guarded crossing and reaches valid swings on all three recorded targets. The test retires each target at the first valid swing to exercise all three approaches. The synthetic test checks that a sliced search can finish while an enemy crosses grid cells. Both existing BC05 no-ammo crossing cases now pass without an expected-failure marker.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` passed with 1,077 passed and 37 skipped. With `HADES_TEST_RUNTIME` set to the main checkout's ignored runtime, 1,098 passed and 16 skipped. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.
- Open: independent review and live validation of pulse travel, combat reactions and room clearance. The replay models movement and valid attacks. No game, save, mod, run or runtime files were changed.

### Fix round 1

- P1: island approach walks now require the full hero-radius lava clearance along each 105-unit guard segment, including the pulses in the bank search and ordinary waypoint steering. The cast and existing hazard escape paths retain their behaviour. Both room replays check each issued walk for full clearance and still check the entire landing interval for any dash.
- P2: island failures cache the hero and target poses at exhaustion, including at the hold cap. The separate exact-coordinate failure cache now applies only to non-island searches. A regression test moves both poses during the search, then moves the target across the original retry threshold and verifies it does not restart.
- P2: bank search depth now follows the observed stride within a fixed world-distance budget. If no launch is found and local steering would revisit a recent pose, the approach can defer that target. A synthetic test requires ten 35-unit pulses.
- P3: a far-bank observation with a dry connection to the nominal landing consumes the crossed leg. A synthetic test checks both an unchanged pose after issuing the dash and a short landing 225 units away. Removed the unused launch-radius expression.

Projected replay results with the full guard:

| Replay | Dash launches | Landing clearance | Minimum walk clearance | Targets reached |
| --- | ---: | --- | ---: | --- |
| B_Combat03, 50-unit walk | 0 | N/A | 20.46 | 0 of 3 |
| B_Combat03, 35-unit walk | 0 | N/A | 21.75 | 0 of 3 |
| B_Combat05, zero ammo | 0 | N/A | 20.24 | Northern enemy out of range |
| B_Combat05, zero ammo plus western enemy | 0 | N/A | 20.24 | Northern enemy out of range |

The four variants reach the expected-failure branch only after the replay executes and checks the issued walks. The strict guard removes the routes that previously reached the launch positions. A separate bounded offline probe also found no valid crossing launch from the sampled nearby poses using full-clearance guard segments. The real-room crossing and target-reach requirements remain open. Live pulse travel and combat reactions remain unverified.

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,080 passed and 38 skipped. With `HADES_TEST_RUNTIME` set to the main checkout's runtime, it gave 1,098 passed, 16 skipped and the four expected failures above.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

### Fix round 2

- Search holds accumulate per enemy across interrupted or abandoned routes. Stalls, blocked waypoints and unusable island routes record a failure at the observed pose before handing movement back. The task 061 retry conditions still apply when the hero or enemy relocates, cast range grows or a recorded hazard clears.
- A target gets at most 24 bank approach decisions without an available launch before deferral. The next decision can select another target. If all candidates are deferred, the heuristic tries a guarded walk back from the bank. Stall recovery checks for a guarded dash when it exhausts its untried walks, then uses a checked walk if the cooldown excluded the only safe heading.
- Task 063's 10-unit centre clearance applies at the pulse endpoint and over the 105-unit walking guard. A dry start already within 10 units can move to greater clearance without approaching the lava along the guard. The 20-unit dash landing clearance still applies to the full landing interval. The guard covers short pulses, as measured in 063.
- The bank search now uses the whole bounded launch disk at 10-unit bucket resolution. The depth remains limited by pulse stride. Tests cover a two-dimensional half-plane at strides 35, 25 and 20, outward steps from within the clearance margin, deferral with 11 units of drift per decision, persistence across interrupts and the full recorded replay. The room projections assert bounded deferral or success directly. The four expected failures from round 1 were removed.

**Recorded B_Combat03 replay.** Matched all 1,800 logged decisions to observations by exact frame, preserving the observed hero positions. Main at `a806f6c` reproduced 1,359 search holds and 1,370 idle decisions. Round 2 produced **53 holds (2.94%) and 58 idle decisions (3.22%)**. The island search slice increased from 768 to 1,536 expansions. The pinned replay measures decisions and cannot show whether a movement command would dislodge the hero.

**Movement projections.** Step numbers below are one-based. Walk clearance is the minimum measured over the full 105-unit guard.

| Replay | First deferral | Further deferrals | Walk clearance | Dash launches / landing clearance | After deferral |
| --- | ---: | --- | ---: | --- | --- |
| B_Combat03, 50-unit walk | 19 | 48 and 82 | 10.43 | 0 / N/A | Tried the two remaining enemies, then backed off to (3220.2, 7355.2) at step 100 |
| B_Combat03, 35-unit walk | 27 | 56 and 90 | 10.66 | 0 / N/A | Tried the two remaining enemies, then backed off to (3234.1, 7401.5) at step 100 |
| B_Combat05, zero ammo | 3 | 5 and 28 (northern enemy) | 10.08 | 0 / N/A | Took 114 walks after the northern deferral and ended at (5123.2, 7341.4) at step 150 |
| B_Combat05, zero ammo plus western enemy | 3 | 6, 8 and 42 (northern enemy) | 19.52 | 0 / N/A | Took 66 walks after the northern deferral and ended at (5096.8, 7390.2) at step 150 |

**Open.** Both rooms met the bounded deferral alternative. Neither projection found a crossing or reached the remaining enemies. Fight clearance, live reaction to the fallback, and independent review of this round remain open. Verification used only offline fixtures and logs.

Verification commands and results:

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,085 passed and 39 skipped.
- The same command with `HADES_TEST_RUNTIME` set to the main checkout's ignored runtime gave 1,108 passed and 16 skipped, with no expected failures.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

### Fix round 3

- Preserve a queued dash near its bank even if the straight chord to a raster waypoint fails the 20-unit terrain check. The bank search validates each walk and rechecks available dash headings from the observed pose. It requires a valid dash corridor, the full 20-unit landing clearance and a dry connection to the intended far bank.
- The recorded B_Combat03 geometry had no launch reachable from the initial bank under the 105-unit guard at strides 35 and 50 in the offline reachability probe. Combat now uses a timed 35 ms walk at 1x for search-selected bank pulses, with a 48-unit guard derived from the macro input timing bound. The engine-side input path rechecks the current observation and releases keys before logging or watchdog recovery. It settles an earlier held walk before certifying the pulse. Ordinary walks retain their existing guard. The shorter guard is enabled only when the caller can enforce the pulse timing at a configured speed.
- The walk guard keeps 10 units of centre clearance, rejects a segment that touches lava even at float-scale gaps, and allows outward motion to the capped margin. A route found for a target clears its accumulated search holds.
- The target selector and route planner share the 150-unit retry distance. The selector retains each failure's own hero and target poses, and the chosen walk cannot approach a target on the decision that defers it. In the four-enemy, 450-unit magma reproducer, a 100-decision diagnostic visited 8 distinct rounded poses on round 2 and 93 on round 3. Round 3 left the bank and walked around the synthetic corridor.

**Recorded B_Combat03 replay.** Exact-frame matching reproduced 53 island-search holds and 58 idle decisions out of 1,800 with timed pulses enabled and with them disabled. Main had 1,359 holds and 1,370 idle decisions.

**Movement applied.** The B_Combat03 regression uses a 300-decision horizon and retires each recorded enemy on its first valid swing. All four cases terminate earlier by reaching all three enemies. Across the active decisions each case had two idle decisions, a longest idle streak of two, and one crossing dash. Clearances below are minima over the actual walk guards and the full allowed dash landing span, in world units.

| Projection | First crossing | Attack reach | Walk clearance | Dash landing clearance |
| --- | ---: | --- | ---: | ---: |
| B_Combat03, stride 50 (timed walks capped at 48) | 5 | All three by 41 | 11.93 | 34.25 |
| B_Combat03, stride 35 | 7 | All three by 54 | 13.72 | 26.65 |
| B_Combat03, stride 25 | 10 | All three by 76 | 10.14 | 24.29 |
| B_Combat03, stride 20 | 12 | All three by 93 | 11.83 | 21.83 |
| B_Combat05, zero ammo | 28 | Northern enemy reached | 12.50 | 30.45 |
| B_Combat05, zero ammo plus western enemy | 71 | Northern enemy reached | 10.39 | 20.75 |

**Verification.** `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,090 passed and 42 skipped. The same command with `HADES_TEST_RUNTIME` set to the main checkout's runtime gave 1,116 passed and 16 skipped. The focused run gave 119 passed, including the 2D bank search at strides 35, 25 and 20, the timed release with and without the watchdog, and rejection of a stale takeoff approach. `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed.

**Open.** The projections model positions and valid swings. Live timing, enemy reactions, actual defeat of the targets and independent review of this round remain unverified. The game, mod and saves were untouched.

### Fix round 4

- Bank pulses now certify movement only after releasing input, waiting at least the macro walk's 120 ms settle interval, and observing two consecutive eligible frames with less than one unit of travel. The same check runs after each pulse before returning a pose to the policy. A motion sample keeps the wait open, and a receive gap restarts the settle interval. The bridge supplies receipt timestamps, so freshness uses the macro walk's delivery allowance. These waits sleep with movement released.
- Timed pulses send movement alone and start the 35 ms hold after the controller posts the movement keys. The release stays in `finally`. Timing is enabled only with navigation and a configured speed at or below 1.0×. Higher speeds use the ordinary 105-unit walking guard.
- Kept the 48-unit timed guard. The live032 pulse log had 280 release-call samples and a 5.10 ms maximum. Both a 5.00 and a 5.10 ms allowance round up to the same five 120 Hz updates for the 35 ms press, before the phase allowance.
- Fake-clock tests cover held walk → pulse and pulse → pulse, with and without the input watchdog. They reject early stationary frames and a late pair still in motion, exercise a settled pose that vetoes launch, and confirm the 35 ms hold survives 60 ms of simulated dispatch overhead. The speed boundary is tested below, at and above 1.0×.

The recorded B_Combat03 replay again produced 53 search holds and 58 idle decisions of 1,800 (3.22%) with timed pulses enabled and disabled. In the 300-decision movement projections, first crossings again occurred at decisions 5, 7, 10 and 12 for strides 50, 35, 25 and 20. Valid swings on all three enemies terminated those projections at decisions 41, 54, 76 and 93, with two idle decisions and a longest idle run of two in each case. Both B_Combat05 variants again crossed at decisions 28 and 71. Clearance minima across all six cases were 10.14 units for walks and 20.75 for landings. The four-enemy and short-stride bank-search regressions passed. The offline decision counts match round 3. Settling is a wait inside the input step with no additional idle action. The decision projections do not measure the change in live wall-clock crossing time.

Verification:

- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` gave 1,099 passed and 42 skipped.
- With `HADES_TEST_RUNTIME` set to the main checkout's runtime, the same command gave 1,125 passed and 16 skipped.
- The focused bank-input tests gave 13 passed, and the B_Combat03 and B_Combat05 replay and projection tests gave 29 passed.
- `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` and `git diff --check` passed. Live timing and fight clearance remain unverified.
