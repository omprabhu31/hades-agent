# 121: Standing still for minutes with enemies in the room
Status: OPEN
Owner: Grok
## Goal
The hero never stands still for long in a combat room while enemies are left and nothing threatens it.
## Context
- live080, episode 44, A_Combat15 depth 9 (`runtime/logs/live080.jsonl` frames about 44900 to 48100, run `runs/*live080`): the hero stood at (5760, 6078) from about frame 44964 to the 1,800-decision limit. Two idle `ThiefMineLayer` at (6188, 6684) and (6155, 6728), line of sight reported true, took no damage. 1,605 of 1,800 steps are counted as paused by the navigator. After the limit, `retrying the room` reset the policy and the room was cleared in 21 s of game time.
- Earlier stalls had the same shape: handoffs 094, 106, 108, 112 (an island in B_Combat02, whose fix waits 240 decisions and only covers banks). Each fix so far was for one room.
## Work
1. Find which rule, guard or remembered failure held the hero here (replay the recorded frames through the policy, Unstick and Navigator; planner maps are in the main checkout's `runtime/`).
2. Fix that cause.
3. Add one general recovery: after a bounded time (propose it from the data) with the hero still, no damage dealt or taken, at least one hittable enemy and no drawn threat, clear the remembered failures and route state that a room retry clears. Bound how often it can fire. It must not lift any lava, pit or trap guard, and must not fire in legitimate waits (spawn waits, boss phases, invulnerable enemies).
4. Replay all step limits and long stalls in live076 to live080 and show when the recovery would fire, and that it never fires in fights that were going normally.
## Scope
`agent/policy/unstick.py`, `agent/policy/heuristic.py` (stall state only), `agent/env/navigation.py`, `agent/env/combat.py`, `scripts/run_agent.py` if the runner must trigger it, tests, this handoff. Branch fix/121-still from the local branch `integration`. Others are editing attack code in heuristic.py: keep changes local.
## Acceptance criteria
The named cause with evidence, the replay table, tests that fail on the old code.
## Hard rules
- A live game batch is running on this Mac. Run everything under `nice -n 19`, one heavy process at a time, and no full pytest suite: run only the test files your change touches, plus pyflakes. The lead runs the full suite between batches. Stream the large logs (`runtime/logs/*.jsonl`, up to 2.4 GB) line by line.
- Never launch, focus, stop or send input to the game, never touch saves, never install or uninstall the mod, never write to `runtime/STOP`.
- Visible information only (AGENTS.md rule 5): the policy and macros read obs, never `info`. The mod is read-only and exports only what is drawn on screen; anything else is for measurement only. No change to gameplay, RNG or difficulty.
- Work in your own worktree and branch. Git-ignored data (`runs/`, `runtime/`, `backups/`) is only in the main checkout (first entry of `git worktree list`); read it there, and write analysis output only under its `runtime/analysis/NNN/`. Planner maps are in the main checkout's `runtime/` too: symlink what a replay needs, and never commit the symlink.
- Public repo: never commit clips, logs, frames, saves or game files; quote game scripts only as short cited excerpts. No absolute home paths or personal details in committed files.
- Do not touch `collab/STATUS.md`, `collab/LOG.md`, `AGENTS.md`, `README.md`, other handoffs, `docs/blog-draft.md`, `docs/meg-fights.png`. Start no subagents. Commit on your branch only; do not push or merge.
- British English, no em-dashes. Every number traces to a command you ran; label inference; report negative results. Commit trailer: your own tool's attribution is fine.

## Report
Fill in a Report section in this handoff (changes, verification with commands and results, open issues) and return its summary plus branch and head commit as your final message.
