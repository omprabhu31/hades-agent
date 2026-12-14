# 106: A_Combat11 step-limit stall (live075d episodes 26 and 27)
Status: OPEN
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
(owner fills in: diagnosis, changes, verification with commands and results, open issues)
