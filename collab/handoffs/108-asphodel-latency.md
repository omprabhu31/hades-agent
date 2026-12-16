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
(owner fills in)

## Hard rules
- The user is working on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and stream the large logs line by line (`runtime/logs/live076.jsonl` is 874 MB). Never launch the game, touch saves or install the mod.
- Visible information only (AGENTS.md rule 5): the policy reads obs, never `info`. Hidden fields are for measurement only.
- Public repo: never commit clips, logs, frames or game files. Analysis output goes in the main checkout's git-ignored `runtime/analysis/` (first entry of `git worktree list`). No absolute home paths or personal details in committed files.
- British English, no em-dashes. Every number traces to a command you ran; label inference. Report negative results.
- Must not touch: `mod/`, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents.
