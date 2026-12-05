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
