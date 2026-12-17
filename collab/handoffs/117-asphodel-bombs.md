# 117: Asphodel bomb throwers
Status: OPEN
Owner: Antigravity
## Goal
Cut the health lost to Grenadiers and Pitchers in Asphodel.
## Context
- live078 and live078b (bridge logs `runtime/logs/live078*.jsonl`, 13 Asphodel room visits): 706 health lost, Grenadiers 223, Pitchers 104. Counting script: `runtime/analysis/112/live.py` in the main checkout. live076 and live075 have more visits.
- Earlier analysis and telegraph work: handoffs 109 and 110, `runtime/analysis/asphodel2/report.md`, `docs/knowledge/`. Lava limits where the hero can go: handoffs 103, 108, 112. The policy is `agent/policy/heuristic.py`.
## Work
1. For every Grenadier and Pitcher hit in those logs: what was drawn before it (throw pose, landing marker, fuse), how long it was visible, whether `obs` carries it, what the hero did.
2. Implement the one or two changes with the best evidence: stepping out of the drawn landing area, or killing the throwers sooner. Never trade a bomb hit for lava.
3. Replay over the recorded Asphodel rooms, and confirm Tartarus decisions do not change unless you intend it.
## Scope
`agent/policy/heuristic.py`, related `agent/policy/` and `agent/env/` files, tests, this handoff. Task 116 edits the Fury code in the same file: keep changes to your own code paths. No mod changes; if a visible cue is missing from obs, describe it.
## Acceptance criteria
Report per-hit counts, the fixes with replay evidence, and what only a live run can show. New tests fail on the old code.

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
