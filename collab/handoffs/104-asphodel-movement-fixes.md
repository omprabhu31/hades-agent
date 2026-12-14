# 104: Asphodel movement fixes (close-range ping-pong, lava-exit loop, spawn-wait shuttle)
Status: IN PROGRESS
Owner: Codex (GPT-6.2 Sol, medium)

## Goal
Cut the back-and-forth movement the user saw in Asphodel, and the lava damage that goes with it, without making Tartarus or Fury play worse. Measured offline by replaying recorded observations.

## Context
- Read `AGENTS.md`, handoff `103-asphodel-movement.md` (Report section) and `runtime/analysis/asphodel/report.md` (git-ignored; full numbers, clip times, scripts).
- Offline replay tooling from 103: `runtime/analysis/asphodel/replay.py` (feeds recorded observations through the current policy and tags the return line of each move), `metrics.py`, `lava.py`, `attrib.py`, extracted data `frames.jsonl.gz`, `replay_B.jsonl.gz` (Asphodel), `replay_A_Combat.jsonl.gz` (Tartarus). Reuse or copy them; the bridge log `runtime/logs/live075.jsonl` is 2.4 GB, so stream it if you need it again.
- Causes found in 103 (line numbers at main cc799bd, `agent/policy/heuristic.py`):
  1. Close-range ping-pong, 322 of 404 Asphodel reversals: under 100 units and facing the target the hero steps away (4413-4415; bombers included even in reach via `threat == "bomber"`), which turns him, so the next decision walks back because he no longer faces it (4422-4424, returned at 4477/4453). Two thirds against SelfDestruct, Pitcher and Grenadier.
  2. Lava-edge loop: the lava exit (3737) runs only inside mapped lava (3705-3708); one step later the approach route (4409), walk-toward (4477) or the move sent with a cast (4476) heads back in.
  3. Spawn-wait shuttle: `_await_spawns` (4027-4049, `agent/policy/navigation.py:218`) alternating with the lava-margin escape, 22 reversals.
- Decisions already made: fix 1 first (largest effect). Suggested shape (you may do better, with evidence): in attack range and not facing, stand and swing (the cursor is aimed before a standing attack); once a retreat starts, commit to it until a distance or a decision count; retreat from a bomber only while its wind-up is drawn. For 2: a short memory of the lava contact point that vetoes moves ending near it (including the move sent with a cast). For 3: hysteresis.
- Not in scope: exporting temporary magma puddles from the mod (needs a separate visible-information decision).

## Scope
- May edit: `agent/policy/heuristic.py`, `agent/policy/navigation.py`, tests under `tests/` (new or existing), and offline scripts under `tests/` or `runtime/analysis/asphodel/` (git-ignored).
- Must not touch: the mod, `agent/env/*` reward code, `scripts/quit_game.py`, `AGENTS.md`, collab files except this handoff's Report section.
- Work on branch `fix/104-asphodel-movement` from main; commit there; do not merge or push.

## Hard rules
- Visible information only (AGENTS.md rule 5): policy changes may read only `obs`, never `info` (`info.hero.onLava` may be used to measure, not to decide).
- Do not launch or touch the game. Run heavy offline scripts with `nice -n 19`, well under 8 GB of RAM.
- Repo is public: no absolute home paths in committed files. British English, no em-dashes in prose.

## Acceptance criteria
- Offline replay on live075, before and after, reported per area (Asphodel combat, Asphodel mini-boss, Tartarus combat, each Fury room A_Boss01-03): 135-180 degree reversals per minute, idle fraction, decisions changed, and for Asphodel the replayed lava entries (moves whose end point is in mapped lava or near a recorded contact). Asphodel reversals must fall clearly (target: at least halved); Tartarus and Fury rooms must not get worse on reversals, and changed decisions there must be explained.
- Unit tests for each fix (ping-pong case, bomber wind-up gating, lava-exit memory including a cast's move, spawn-wait hysteresis).
- `/opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean.
- Note the replay is open loop; say what it cannot show.

## Report
(owner fills in: changes, commits, before/after table, commands, open issues, disagreements with this brief)
