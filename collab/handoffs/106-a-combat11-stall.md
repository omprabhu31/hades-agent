# 106: A_Combat11 step-limit stall (live075d episodes 26 and 27)
Status: DONE (offline; live check pending)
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
