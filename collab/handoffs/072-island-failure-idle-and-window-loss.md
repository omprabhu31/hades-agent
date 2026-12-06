# 072: Idle after island failures (B_Combat05) and a hidden window ending the batch
Status: OPEN
Owner: Codex

## Goal
1. When every visible enemy is an island-approach failure at the hero's pose, the agent must not stand still for the rest of the room. It must try something else that can make progress (for example move to a different bank position and search again, use a ranged attack or cast if one can reach, or another approach the evidence supports).
2. A Hades window that stops being visible (another app in front, a call, a Space change) must pause the batch like other interruptions, and resume when the window is back, instead of ending the run. A STOP file must still end it at once.

## Context
- live070 (2026-12-06, run dir `runs/20261206T123214Z-heuristic-live070`, observation log `runtime/logs/live070.jsonl`):
  - Episode 11, B_Combat05 (Asphodel, depth 17): `step_limit` after 1,800 steps, 0 kills, 0 damage dealt or taken, `paused_steps` 1,679. The hero stood at (5781.1, 8126.2) for about 4 minutes while two BloodlessGrenadiers stayed near (4100-4300, 7600-8100), with line of sight, firing nothing.
  - Offline replay (`runtime/analysis/072/replay05.py` over `runtime/analysis/072/bc05_live070.jsonl`, frames 14600-15200, `UnstickPolicy(HeuristicPolicy())`): both grenadiers end up in `CombatApproach._island_failures` keyed to the hero's pose with radius 240; after that the policy returns movement 0 every decision. Because the hero never moves, the failure disc keeps covering it, so nothing changes.
  - B_Combat05 had an earlier `step_limit` with 0 kills on 2026-12-05 08:40, so this predates the 068 follow-up, but the merged 068 retirement may make it more likely.
  - The batch retried the room once, then ended with `GameWindowNotFound: The Hades window is no longer visible.` (`agent/input/quartz.py:159`). The screen was not locked; the window was behind other apps. The user's standing rule: calls and pop-ups must not end a run; the agent pauses and resumes on its own (see handoff 054 and `scripts/run_agent.py` interruption handling).
- Read: `collab/handoffs/068-island-approach-livelock.md`, `collab/handoffs/054-*` (interruption pause), `agent/env/navigation.py` (CombatApproach), `agent/policy/heuristic.py`, `scripts/run_agent.py`, `agent/input/quartz.py`. Room geometry is under the main checkout's `runtime/geometry`.

## Scope
- May edit: `agent/env/navigation.py`, `agent/policy/heuristic.py`, `agent/policy/unstick.py`, `scripts/run_agent.py`, `agent/input/*.py`, `tests/`, `docs/knowledge/` and this handoff's Report.
- Must not touch: other handoffs, `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `mod/`. Do not launch the game or send input.

## Hard rules (repeat of AGENTS.md)
- Visible information only as policy input; hidden values only for reward and logging.
- Public repo: no absolute home paths, secrets or personal details in committed files.
- British English, no em-dashes.

## Acceptance criteria
- Explain from the replay why the island search fails from that pose (no route at all, budget, a guard rejecting the crossing) with numbers.
- A replay-based test on the B_Combat05 frames (or a minimal fixture derived from them, since `runtime/` is not committed: skip cleanly when the data is absent, like other runtime tests) showing the agent leaves the idle state and makes progress within a bounded number of decisions. It must fail on main and pass after.
- A test that `GameWindowNotFound` during a batch pauses and resumes rather than ending the run, and that a STOP file still ends it. Fails before, passes after.
- `HADES_TEST_RUNTIME=<main checkout>/runtime /opt/miniconda3/bin/conda run -n hades python -m pytest -q tests` and `/opt/miniconda3/bin/conda run -n hades python -m pyflakes scripts agent` clean; `git diff --check` clean.
- Commit on branch `fix/072-island-idle-window` only. Do not push.

## Report
(owner fills in: cause, changes, verification, what the next live session must check, open issues)
