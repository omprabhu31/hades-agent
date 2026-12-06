# 068: B_Combat03 island approach livelock
Status: DONE (merged f6657fb; live test pending)
Owner: Codex

## Goal
In combat rooms with lava islands (B_Combat03 first), the hero must reach and kill enemies that stand on another landmass instead of pacing in place until the step limit. A room the policy cannot finish must not end a whole training session.

## Context
Live session live068 (2026-12-06, run dir `runs/20261206T044435Z-heuristic-live068`, obs log `runtime/logs/live068.jsonl`, inputs `runs/.../inputs.jsonl`; all git-ignored, read them locally). Episode 1, B_Combat03 depth 17, ended `step_limit` after 1800 steps (368 game s): 2 kills, 0 damage taken, `paused_steps` 1753 of 1800. The batch then stopped ("episode truncated; stopping so the scene can be checked", `scripts/run_agent.py:813`), wasting the session six minutes in.

Lead diagnosis (offline replay; scripts in `runtime/analysis/068/`, run with `PYTHONPATH=. conda run -n hades python <script> runtime/logs/live068.jsonl runs/20261206T044435Z-heuristic-live068/inputs.jsonl [lo hi]`):

1. The three remaining enemies (BloodlessNaked ids 1000002/4/5) wandered on other landmasses 1000 to 2400 units away at full health and never came to the hero. The hero stayed in a strip x 3100 to 3360, y about 7360, for six minutes.
2. `CombatApproach.move` (`agent/env/navigation.py`) returned 0 (hold) on about 1150 decisions: island searches report `SEARCH_PENDING`, each target gets up to `MAX_ISLAND_SEARCH_HOLDS` = 64 holds, then `_fallback` records an island failure. The enemies drift more than `ISLAND_RETRY_DISTANCE` (150), so the failure no longer matches, the hold count is cleared and a fresh 64-hold search starts. With three targets alternating this is a livelock: hold, fail, retry, hold.
3. When a route was found (e.g. replay frame 4477, target 1000002, 4 legs), it was dropped two decisions later via `_fallback` and the hero walked back left. The route's first waypoint in real coordinates is about (3428, 7338) followed by a bank crossing up to about (3452, 7012); the hero never got past x 3360. Find what turns him back (candidates: lava guard `_guard_lava`, the "not near_bank and not terrain_step_clear" island fallback, fuse/BlastCubeFused avoidance near (3418, 7507), the ranged guard).
4. `srch.py`: from the final pose, `grid.combat_search` with an unlimited budget finds a one-bank route to every enemy at once; with budget 1536 per send it finishes in 3, 7 and 41 sends. So the route exists and is cheap; the failure is in holding, invalidation and following, not in the planner.
5. `ranged_guard_only` (heuristic.py around line 964) set `reflex_movement` on about 1170 idle steps, which sets `env.navigation_paused`, so the live Navigator never helped either. Check whether that is right when the hero is idle with no ranged threat.
6. Caveat: the replay does not reproduce the live inputs exactly (live sent moves where the replay holds), because hold counters and timing depend on decision cadence. Do not trust a fix that only passes the replay; add deterministic unit tests on the B_Combat03 geometry.

## Scope
May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `agent/macro/planner.py`, `scripts/run_agent.py`, tests under `tests/`, `docs/knowledge/*.md`, this handoff's Report. Work on branch `fix/068-island-livelock` and commit there (stage specific paths). Do not touch the mod (`mod/`), saves, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `docs/blog-draft.md`, `docs/meg-fights.png`. Do not launch the game or send input.

Required changes:
- Break the hold/fail/retry livelock: a per-room, per-target cumulative cap that is not reset by target drift, and keep moving (follow a found route or close distance on dry ground) instead of standing still while a search is pending.
- Make a found island route actually get followed to the takeoff and across; fix whatever turns the hero back at x about 3360 in this room.
- Stall safety net: if a combat room makes no progress (no damage dealt and no route progress) for a bounded time well below the step limit, escalate to a different strategy (e.g. follow the unlimited-budget route, walk the planner route ignoring soft vetoes, or approach the nearest reachable enemy) rather than idling.
- Batch: a single `step_limit` truncation must not end the session. After a truncation that the existing rescue cannot resolve, continue (the room stays in combat; let the next episode try again) and stop only after 2 consecutive truncations in the same room visit. Keep `dead`/`interrupted`/input-lost behaviour unchanged, and keep the STOP file working.

Hard rules: visible information only as policy input (positions, health bars as shown, drawn telegraphs); hidden values only for reward/logging. No absolute home paths or personal details in committed files. British English, no em-dashes.

## Acceptance criteria
- New deterministic tests on the B_Combat03 geometry (`runtime/geometry` / `planner.load("B_Combat03")`, skip cleanly without runtime like the existing BC03 tests) covering: drifting island targets do not cause indefinite holds; a found route is followed to the takeoff from the live068 pose (hero about (3348, 7362), enemies about (5669, 7418), (5280, 6933), (4256, 6840) real coordinates); the batch continues after one truncation and stops after two.
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `... python -m pyflakes scripts agent` clean, with and without `HADES_TEST_RUNTIME`.
- Re-run the replay scripts and report holds and paused counts before and after.

## Report

### Changes

- The batch keeps the room visit open after the first unresolved step limit, including when a rescue uses its full allowance or times out in the same room. A second consecutive unresolved limit ends the batch. The retry starts a fresh episode and retains the room's island search budgets. The integration tests cover the existing rescue outcomes, a successful same-room retry, two successive truncations and a STOP request before a retry.
- Each island target can consume 64 pending search slices per visit. Target drift, target switches, a found route, an interruption and a same-room episode retry preserve the cumulative count. While a search runs, the hero closes on the target along a guarded dry heading whenever one makes progress. The new-hazard test verifies that an active escape has priority over a pending approach.
- On the original replay, the route found at frame 4477 was discarded after two eastward steering requests produced no progress in the recorded poses. In the mapped geometry, from (3370, 7351) the 105-unit guard rejects east, north-east and north for lava clearance. The existing 48-unit timed guard admits all three. Island walks now use the timed pulse on the way **to** the takeoff as well as during the final bank search. A pulse vetoed at input time no longer counts as a wall stall. The timed path continues to validate terrain and visible hazards before sending input.
- After 48 decisions without a visible health-bar decrease or 105 units of net waypoint progress, the island approach searches to completion from the current pose. This can bypass a depleted slice budget or stale route failure. An idle action does not set the ranged-only movement flag. Timed walks protect their heading through their input-time guard.

### Verification

The live068 replay matched all 1,800 action frames against the original observations. Island holds count `CombatApproach.move(..., island=True)` returning zero. Paused decisions count the policy movement flag passed to the live navigator. Idle decisions have zero movement and button. Timed pulses use the bank guard independently of the pause flag.

| Replay | Island holds | Paused | Idle |
| --- | ---: | ---: | ---: |
| `52e6d80` | 1,173 | 1,753 | 1,177 |
| Fix | 0 | 1,447 | 4 |

Executed the supplied scripts against the baseline and the fix using the commands below. For the baseline, `PYTHONPATH` pointed to an export of `git archive 52e6d80 agent` with the same `runtime` linked into that export. A separate counter matched the same action frames and counted the three events defined above.

```bash
analysis=runtime/analysis/068
observations=runtime/logs/live068.jsonl
inputs=runs/20261206T044435Z-heuristic-live068/inputs.jsonl
for replay in r068b r068c r068d srch; do
  PYTHONPATH=. /opt/miniconda3/bin/conda run -n hades python \
    "$analysis/$replay.py" "$observations" "$inputs" 4470 4580
done
```

`r068c.py` reported baseline hold counts of 790, 353 and 30 for the three enemies, with no holds after the fix. `r068d.py` exposed repeated fallback on the recorded poses after the slice caps were consumed. `srch.py` returned the same three plans on both revisions, after 40, 4 and 3 sends. The first of those final-pose plans contains two crossing legs, and the other two have one each.

`/opt/miniconda3/bin/conda run -n hades python -m pytest -qs tests/test_bc03_combat_approach.py -k 'live068 or new_hazard'` gave 7 passed and 16 deselected. The geometry projection moves beyond x = 3360 in its first two decisions and models movement, guard clearance, cast ammo use and valid melee range. It retires each target at the first valid swing.

| Projected walk stride | First crossing decision | Valid swings in target order 5, 4, 2 |
| ---: | ---: | --- |
| 20 | 11 | 44, 95, 120 |
| 25 | 10 | 38, 79, 100 |
| 35 | 7 | 27, 56, 71 |
| 50 | 5 | 19, 40, 52 |

| Command | Result |
| --- | --- |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | 1,218 passed, 10 skipped, 1 expected failure in 44.75 s |
| `HADES_TEST_RUNTIME=runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | 1,218 passed, 10 skipped, 1 expected failure in 45.01 s |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `HADES_TEST_RUNTIME=runtime /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `HADES_TEST_RUNTIME="$empty_runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc03_combat_approach.py -k 'live068 or new_hazard'` | With an empty temporary runtime, 1 passed, 6 skipped, 16 deselected |
| `git diff --check` | Exit 0, no output |

The expected failure is the existing B_Wrapping01 boat connectivity case. With the environment variable unset, the suite still found this checkout's local runtime.

### Open

Live validation and independent review remain pending. The replay retains the old positions and therefore cannot measure the new route's displacement or establish the exact cause of each live reversal. The geometry projection measures banks and attack eligibility without modelling enemy reactions, damage or live input timing. The planner's complete search can do more work in a single decision than a normal slice.

### Round 2

- Escalation uses up to 1,536 heap pops per decision and up to 128 slices per attempt, independently of the ordinary 64-slice allowance. The transition from a dry search to a crossing search yields to the next decision, and the planner retains its shortcut-check budget. While searching, the policy holds movement through Unstick and the live navigator. A visible hazard escape can interrupt the search.
- The 48-decision stall counter resets when the search actually starts and does not charge time spent holding for a slice against the resulting route. A failed escalation is remembered for that enemy within 105 units of the starting pose, even across a same-room retry. The policy can select another enemy or use its existing guarded fallback when every target has failed.
- A combat reset timeout in the same active visit consumes one truncation allowance without recording an empty episode. The regression cases cover a step limit followed by a reset timeout, and independent retries in successive rooms. The B_Combat03 tests count heap pops for every decision of a 300-decision fixed-pose replay, verify that holds survive the movement wrapper and check that overlapping a hazard defers escalation without consuming the stall counter.

All 1,800 live068 action frames matched the observations. The same counter and supplied `r068b.py`, `r068c.py`, `r068d.py` and `srch.py` scripts were rerun. The counter used `UnstickPolicy(HeuristicPolicy())` with the normal-speed bank pulse guard, counted zero returns from island approaches, counted the final policy movement flag and counted actions with both movement and button zero.

| Replay | Island holds | Paused | Idle |
| --- | ---: | ---: | ---: |
| Baseline `52e6d80` (from the first report) | 1,173 | 1,753 | 1,177 |
| Round 1 `6d8d478` | 0 | 1,447 | 4 |
| Round 2 | 175 | 1,638 | 179 |

All 175 island holds were escalation slices across eight starts. The replay retains the old hero and enemy poses, so the counts do not measure progress from newly issued actions.

| Command | Output |
| --- | --- |
| `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc03_combat_approach.py tests/test_step_limit_rescue.py` | `37 passed in 9.47s` |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | `1221 passed, 10 skipped, 1 xfailed in 34.81s` |
| `HADES_TEST_RUNTIME=runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | `1221 passed, 10 skipped, 1 xfailed in 32.63s` |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `HADES_TEST_RUNTIME=runtime /opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` | Exit 0, no output |
| `HADES_TEST_RUNTIME="$empty_runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc03_combat_approach.py -k 'live068 or new_hazard'` | With an empty temporary runtime, `1 passed, 7 skipped, 16 deselected in 0.24s` |
| `git diff --check` | Exit 0, no output |

Live confirmation and Round 2 review are pending.

### Round 3

- A route invalidated by a visible obstacle, target movement or attack reach is discarded so the next decision can plan from the current pose. A search result that no longer reaches the target also leaves the pose eligible for another search.
- An exhausted or stalled escalation remains cached for that enemy near the starting pose while all routing zones recorded at failure are present. The same rule applies to target selection and same-room retries. Both slice budgets remain in force. Removing a zone allows another search without replenishing the ordinary per-visit allowance.
- Four new B_Combat03 regression cases cover a lit fuse on the last waypoint of a four-leg route, spending the last cast, slight target drift, and exhausting the escalation budget while a fuse is lit. Both the existing approach and a fresh same-room attempt reach the crossing after the temporary fuse clears. All four cases fail on `a53efc9` and pass with Round 3.

The replay counter and all four supplied live068 scripts ran offline. The counter matched 1,800 action frames to their observations on both revisions.

| Replay | Island holds | Paused | Idle |
| --- | ---: | ---: | ---: |
| Round 2 `a53efc9` | 175 | 1,638 | 179 |
| Round 3 | 175 | 1,638 | 179 |

Both replays counted eight escalation starts. The recorded poses cannot show the effect of new inputs. The game was not launched.

| Command | Output |
| --- | --- |
| `env -u HADES_TEST_RUNTIME /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | 1,225 passed, 10 skipped, 1 xfailed in 35.53 s |
| `HADES_TEST_RUNTIME=runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` | 1,225 passed, 10 skipped, 1 xfailed in 35.56 s |
| `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent`, with and without `HADES_TEST_RUNTIME=runtime` | Exit 0 in both cases |
| `HADES_TEST_RUNTIME="$empty_runtime" /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests/test_bc03_combat_approach.py -k 'live068 or new_hazard'` | 1 passed, 11 skipped, 16 deselected |
| `git diff --check` | Exit 0 |

### Lead notes (Claude)
- Reviews: round 1 6d8d478 (Antigravity sign-off; fresh Codex changes), round 2 a53efc9, round 3 a37eb0d, then lead fixes d46158d, 96317ee, 0d91cb5 and d04a353 after reviewer findings (zone drift tolerance, per-slice escalation budget of 192 per target and 320 per visit, hazard-kind matching, budget cutoff handed to ordinary search). Fresh Codex and Antigravity both signed off d04a353. Grok was unavailable in the host.
- Follow-up (P3, both reviewers): tighten `test_live068_visit_budget_cutoff_mid_search_records_no_failure` to assert the handed-over frontier yields a route and drop the unused `calls` list.

### Round 2 (cutoff follow-up)

- Adopting an island route clears stall recovery from the dry search pulses. Route stall inference uses the planned walk only when its heading and button survive the policy and input guards.
- Each handed-over frontier stores its remaining slices. The cutoff slice counts once towards the 128-slice attempt limit. The 192-slice target cap can cut off one frontier before the 320-slice visit cap cuts off another. Each frontier can carry at most 127 slices, so the ceiling is 574 escalation and continuation slices per visit, alongside the ordinary allowance of 64 pending slices per target.
- The cutoff tests on `b41b16f` gave 4 failed, 2 passed. The pinned trace sent heading 4 instead of 2 and recorded an island failure. The first frontier stopped after 2 slices while the second reached 128, and a substituted heading was recorded as a route pulse. With the fix, the same tests gave 6 passed, and both frontiers reached exactly 128 slices.
- The full runtime-backed pytest suite gave 1,204 passed and 16 skipped. Pyflakes and `git diff --check` passed. Independent review and live confirmation of this follow-up remain open.

### Round 3 (cutoff follow-up)

- Every adopted island route starts a fresh 48-decision progress window. A route expires after 48 decisions without visible damage or 105 units of net waypoint progress, even if a budget hand-over cleared the escalation state. A sent heading that makes no progress still retires the route after `STALLS_TO_PLAN` (two pulses). Both retirements record the enemy, current pose and visible routing zones in the visit's failure cache, so a retry from the same pose cannot adopt the same blocked approach while those zones remain.
- The B_Combat03 fixed-pose test uses enemy 4 and hero position `(3200, 7362)`. The four-leg route is adopted after the budget hand-over, outside the 210-unit launch radius. A lit fuse in the input-time snapshot makes the real Navigator withhold the walk. A second test sends the planned pulses while holding the observed hero position fixed. The heading-substitution test now goes through `HeuristicPolicy.act`, `Navigator.adjust` and `HeuristicPolicy.note_applied_movement`, with a fresher snapshot that triggers a westward lava escape.
- The existing cutoff tests start at the escalation threshold before an ordinary route can be adopted. They still verify that the handed-over search survives dry-pulse stalls and that its route takes over from stall recovery.

| Check | Result |
| --- | --- |
| New regressions on `766298f` | `2 failed, 1 passed, 35 deselected in 0.63s`. The withheld route was adopted at decision 68 and active at decision 150 after 83 withheld requests. The sent route was adopted at decision 6 and re-adopted at decision 55. |
| Regression and cutoff selection with the fix | `8 passed, 30 deselected in 0.84s` |
| Full pytest suite with the project runtime | `1206 passed, 16 skipped in 26.73s` |
| `python -m pyflakes scripts agent` in the `hades` environment and `git diff --check` | Exit 0 |

The input-time fuse and fixed poses are offline test conditions. Live validation and independent review of this follow-up remain open.
