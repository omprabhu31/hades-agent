# 106: A_Combat11 step-limit stall (live075d episodes 26 and 27)
Status: DONE (merged 2026-12-14; needs a live check)
Owner: Claude subagent

## Goal
Find out why the hero hit the 1,800-step limit twice in a row in A_Combat11 (depth 10) in live075d, and fix the cause in the policy or navigation so the room is cleared (or the door taken) well within the limit, without regressions elsewhere.

## Context
- Run: `runs/20261214T065613Z-heuristic-live075d/` (git-ignored): `episodes.jsonl` lines 26-27 (both step_limit, about 180 game seconds each; 48 and 36 kills, 9 and 39 damage taken; ep 26 had 129 rerouted and 241 paused steps, ep 27 45 and 279), `inputs.jsonl`, `walk_latency.jsonl`, clips under `clips/`, `code.tar.gz` (the code that ran).
- Observation log: `runtime/logs/live075.jsonl` (2.4 GB; stream it, never load it whole; filter by the episodes' time ranges and room).
- History: A_Combat11 has stalled before (039 combat route to a far LightSpawner, 073 pit-edge ledge door, ppo-v12b-c1 wedged against a wall beside an urn). See `collab/LOG.md` (grep A_Combat11) and handoffs 039 and 073. Kill counts of 36-48 suggest enemies kept spawning or the hero kept fighting while something (a last enemy, a spawner, a door) was not reached; confirm or refute from the logs.
- Useful code: `agent/policy/heuristic.py` (combat approach, stall recovery, `_recover_movement`), the room maps and planners under `agent/`, offline replay scripts in `tests/offline_*.py` and `runtime/analysis/` for patterns.
- Another agent (Codex, handoff 105) is editing the Alecto saw code in `agent/policy/heuristic.py` on its own branch. Keep your heuristic changes away from the `_alecto_*` functions so the merge stays clean.

## Scope
- May edit: `agent/policy/heuristic.py` and other files under `agent/` as the cause requires, tests under `tests/`, analysis files under `runtime/analysis/acombat11/` (git-ignored), this handoff's Report.
- Must not touch: `mod/`, `scripts/quit_game.py`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`.

## Hard rules
- Visible information only: the policy reads obs and its own history, never info.
- The user is using the Mac. Do not launch the game, touch saves or install the mod. Run everything under `nice -n 19`, one heavy process at a time.
- Public repo: no absolute home paths or personal details in committed files. British English, no em-dashes. Commit only on branch `fix/106-a-combat11-stall` in your worktree, staging specific paths. Every number in the report traces to a command you ran; label inference as inference.

## Acceptance criteria
- Diagnosis first, written to `runtime/analysis/acombat11/report.md`: what the hero and enemies were doing over the two episodes (time split, positions, what was left alive or unreached when the limit hit, why the policy did not finish), with frame numbers.
- A fix for the cause, with regression tests built from recorded frames that fail on main and pass after (say how you checked).
- An offline replay over the two episodes (and the other A_Combat11 visits in live075, for regressions) showing the changed behaviour; 0 decisions changed in the Fury replays (`tests/offline_tisiphone_replay.py`).
- `nice -n 19 /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `python -m pyflakes scripts agent` clean; `git diff --check` clean.
- If the cause cannot be fixed safely offline (for example it needs a mod change or a live check), say so with the evidence and stop after the diagnosis.

## Report
Claude subagent, branch `fix/106-a-combat11-stall`. Full write-up: `runtime/analysis/acombat11/report.md`, with scripts and outputs beside it (git-ignored).

**Diagnosis.** Episodes 26 and 27 are one A_Combat11 visit (frames 349629-356852). The hero spent most of both episodes in the wedge under the two northern LightSpawners: 3,066 of 3,619 frames in episode 26 and 3,024 of 3,605 in episode 27. The wedge ends at the pit-edge ledge tip (5667, 8342), the same tip as handoff 073.

- He pushed "up" into the wall below spawner 1000001, about 616 units away. Unstick's sidesteps slid him back to the tip about every 120 frames.
- The spawners kept making Swarmers. He killed 46 and 35 of them at the tip, but was within 240 units of a spawner on only 41 frames (episode 26) and 0 frames (episode 27).
- At the limit, 2 spawners were alive after episode 26 and 1 after episode 27.
- An open-loop replay reproduces every live movement. `CombatApproach.move` returned no route on every decision: the only walk loops round the pit to cell x 193, outside the combat search's 32-cell padded box (x 119-184).
- 073 added the room-wide retry to `RoomGrid.plan` (macro) only.

**Changes.**

- `agent/macro/planner.py`: `combat_search` retries with a room-wide search after a failed padded one. This applies outside lava rooms, to forward searches only and when `widen` is set. A pending slice sits between the two searches.
- `agent/env/navigation.py`: a widened search never holds the hero and never switches to a reverse search. Boss targets pass `widen=False`.
- Tests:
  - New file `tests/test_combat_room_search.py`, with 5 tests: synthetic room, sealed target, 12 recorded frames, recorded search.
  - Eight `combat_search` stubs in `tests/test_combat_approach.py` now accept extra keyword arguments; their assertions are unchanged.

**Verification.**

- Closed-loop projection from the 12 stuck frames at the measured live stride of 54 units:
  - Fix: 12/12 reach melee range of the spawner with sight in 49-65 decisions, and 12/12 in 49-75 decisions with all logged enemies frozen.
  - HEAD: 1/12.
  - Fix at strides 40, 50 and 60: 12/12 each. At stride 65: 11/12.
- Full live075 open-loop regression (125,189 combat decisions):
  - 2,654 decisions changed: 2,255 in A_Combat11, 399 in 20 other Tartarus rooms and mini-boss rooms.
  - 0 in A_Boss01, A_Boss02 or A_Boss03.
  - Each divergence starts at a room-wide route adoption.
- `tests/offline_tisiphone_replay.py`: 0 decisions changed in A_Boss01, A_Boss02 and A_Boss03.
- Regression tests: 4 of the 5 new tests fail on a HEAD archive and all pass here.
- `pytest -q tests`: 1653 passed, 42 skipped, 1 xfailed.
- `pyflakes scripts agent` and `git diff --check` are clean.

**Open issues.**

- Needs a live A_Combat11 check: Swarmers chasing the hero along the ~2.4k-unit route were not modelled.
- Room-wide detours of 1.6-3.8 times the straight distance now occur in A_Combat14, A_Combat15, A_Combat03, RoomSimple01 and A_Combat13. They are untested live, and no length cap was added, because the A_Combat11 fix itself needs a ratio of 4.
- Lava rooms, reverse searches and boss targets keep the padded box.

### Round 2 (Antigravity changes requested, Grok approved 2c60ea0)

**P2: widening after a failure a wider box cannot fix.**
- `_plan` now reports a distinct `SEARCH_EXHAUSTED` result when its A* (or the reverse goal-rooted search) actually ran and exhausted the padded box. Only `combat_search` asks for this result.
- `_widen_on_failure` widens only on that result. A missing goal, an unsnapped start or no mapped cells return `None` on the first slice: no `on_widen()`, no pending slice and no stale origin.
- In live075 the three cited spots no longer change: A_MiniBoss04 103296-103316, A_Combat04 9796-9806 and A_Combat02 71708-71712.

**P2: reverse flip bypassing widening.**
- Reverse searches now widen too. `_combat_route` takes the room box (with the `room_exterior` exclusion and the `ROOM_SEARCH_EXPANSIONS` cap), and `_widen_on_failure` passes the hero positions sent by navigation on to both phases.
- So once the padded search really fails, forward or reverse, the room-wide retry is reached.
- I did not reset holds on a target switch. That would undo the review of 18e285d (alternating targets holding the hero still), and with reverse widening it is not needed.
- A widened forward search still never flips to reverse, so it never restarts the padded phase and its holds. Its legs are dropped if the hero cannot join them.

**P3: zones cropped to the padded box.**
- A widened search remembers every zone it started with. It restarts when a hazard appears anywhere that matches none of them; matching uses the existing `_zone_present` tolerance.
- Exact equality would restart it every decision for moving lane zones (SpikeCube enemies). `zones_clear` still checks every step.

**Tests** (`tests/test_combat_room_search.py`, now 13):
- No goal and unsnapped start end at once: 2 cases.
- An exhausted padded search widens.
- A reverse search widens and joins the hero's latest pose.
- Lava rooms and boss targets (`widen=False`) do not widen.
- A widened search neither holds nor turns reverse.
- After the holds are spent, a reverse flip still reaches the room-wide route (`reverse` calls `[False, True]`).
- A new hazard outside the box restarts a widened search; a plate shifted 20 units does not.
- On an archive of 2c60ea0, 5 of these fail: both "end at once" cases, the reverse widening, the reverse flip and the zone restart. The lava, boss and no-hold tests pass on both, as intended guards.

**Considered and not kept.** I tried making the room-wide phase goal-rooted, so it follows the walking hero.
- It fixed a one-decision delay at A_Combat18 frame 74945: the padded search exhausted from the old origin, and a fresh one from the new pose would have found a 2-leg route at once.
- But it made the A_Combat11 projection slower: 59-226 decisions at stride 54 instead of 49-65, and the recorded-frame test failed. The forward room-wide phase stays.

**Verification, round 2 code.**
- A_Combat11 projection (12 frames):
  - Stride 54: 12/12 in 49-65 decisions; 12/12 in 49-75 with all logged enemies frozen.
  - Strides 40, 50 and 60: 12/12 each. Stride 65: 11/12 (352500).
  - Frames 353500 and 354000, whose start pose the map puts inside the wall, fail at every stride, as before and on HEAD.
  - Maximum decision time: 15.9 ms.
- Full live075 open-loop replay against main (125,189 decisions):
  - 2,308 decisions changed: A_Combat11 2,113, A_Combat14 170, A_Combat15 9, A_Combat08A 4, A_Combat10 4, A_Combat24 2, and 1 each in A_Combat18, A_Combat12, A_Combat13, A_MiniBoss01, A_Combat04 and A_Combat05.
  - 0 in the Fury rooms.
  - Outside A_Combat11 that is 195 decisions, down from 399 in round 1. Mean decision time was 0.61 ms; maximum 189.4 ms, which includes map loading.
- `wide_routes.py`, with attribution fixed to the pending plan the call consumed, logged 187 room-wide route adoptions:
  - 166 in A_Combat11, with a ratio up to 5.11 of route length to straight distance.
  - 10 in A_Combat14 and 3 in A_Combat15.
  - 1 each in A_Combat06, A_Combat03, A_MiniBoss01, A_Combat16, RoomSimple01, A_Combat07, A_Combat08A and A_Combat24.
  - Ratio above 1.6: A_Combat11 164, A_Combat14 9, A_Combat15 2.
- Of the 19 divergence points outside A_Combat11, 15 are single decisions not at an adoption. They are inferred to be the delay above (checked at A_Combat18 74945 only).
- `tests/offline_tisiphone_replay.py`: 0 changed decisions in A_Boss01 (9,245), A_Boss02 (5,426) and A_Boss03 (11,953).
- `pytest -q tests`: 1661 passed, 42 skipped, 1 xfailed.
- `pyflakes scripts agent` and `git diff --check` are clean.

**Open issues.**
- A live A_Combat11 check is still needed.
- After a genuine padded failure, the room-wide phase runs from its origin. A fresh padded route from the hero's newer pose can therefore come one or two decisions late, as at A_Combat18 74945.

### Round 3 (Grok and Antigravity changes requested on 252dd00)

**P2 (Grok): a widened reverse search restarted forward.**
- `on_widen` runs before the handover slice, so `pending.widened` was set when the next decision computed `reverse`. Round 2 then forced `reverse` to False while `pending.reverse` stayed True, the mismatch restarted the search, and the room-wide reverse phase never ran.
- Navigation now keeps `pending.reverse` once a search has widened. A widened forward search still never flips to reverse, and a widened reverse search now resumes.
- The flip test now runs at budgets 16 and 384, with the hero held still or walking. It asserts `reverse` calls `[False, True]` with no later forward start, and that the reverse search's own legs leave the padded box.

**P2 (Antigravity): reverse room-wide phase started from a stale pose.**
- `_widen_on_failure` now passes the latest hero pose to `wider(hero)`. A reverse room-wide `_plan` starts from that pose; a forward one still starts from its origin, as round 2 chose.
- New test: a divider room. The hero walks behind the divider while the padded search exhausts, and the room-wide search joins on its first slice. On 252dd00 it returned `Leg((112.5, 262.5))`, which the hero cannot reach from (280, -40); it now returns a leg he can reach.

**P3 (Antigravity): widening after 0 expansions.**
- The forward A* and `_combat_route` report `SEARCH_EXHAUSTED` only after at least one expansion. A start inside a hazard buffer whose escape cells are all blocked now ends with `None` at once, without widening.
- New test: hero at (0, 0) on a SpikeCube trap; `None`, 0 pending slices, no `on_widen`.

**Tests.** `tests/test_combat_room_search.py` now has 18 tests. On an archive of 252dd00, 6 fail (the 4 flip variants, the divider test and the SpikeCube test); all 18 pass on the new code.

**Verification, round 3 code.**
- A_Combat11 projection (12 frames): identical to round 2 at strides 40, 50, 54, 60 and 65 and with all logged enemies frozen, apart from timing. Stride 54: 12/12 in 49-65 decisions (49-75 with all enemies). Stride 65: 11/12 (352500), as before.
- Full live075 open-loop replay against main (125,189 decisions):
  - 2,191 decisions changed by `diff` hunk lines, as round 2 counted (2,183 by exact line comparison; round 2 was 2,308 and 2,303).
  - By room: A_Combat11 2,019, A_Combat14 136, A_Combat15 25, A_Combat08A 4, A_Combat24 2, and 1 each in A_Combat18, A_Combat13, A_Combat12, A_Combat05 and A_Combat04. 0 in the Fury rooms.
  - Outside A_Combat11: 172, down from 195.
  - Against round 2 (by line): A_Combat11 1,018, A_Combat14 34, A_Combat15 22, A_Combat10 4, A_MiniBoss01 1.
  - Mean decision time 0.60 ms; maximum 187.0 ms, which includes map loading.
- A_Combat15 frames 303981-304021, traced with `debug_visit.py`: on 252dd00 a reverse search widened at 303981, restarted forward at 303983 and left the hero on the fallback action for 19 decisions. With this round the widened reverse search returns a 4-leg route at 303985. The 3 holds at 304001-304005 belong to a fresh padded search after that route ran out.
- `tests/offline_tisiphone_replay.py`: 0 changed decisions in A_Boss01 (9,245), A_Boss02 (5,426) and A_Boss03 (11,953).
- `pytest -q tests`: 1666 passed, 42 skipped, 1 xfailed.
- `pyflakes scripts agent` and `git diff --check` are clean.

**Open issues.**
- A live A_Combat11 check is still needed.
- `wide_routes.py` was not re-run this round.
- A widened forward search still runs from its origin, so a fresh padded route from a newer pose can come a decision or two late (round 2, A_Combat18 74945).
