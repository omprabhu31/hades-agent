# 118: Reach the Furies with more health
Status: OPEN
Owner: Codex
## Goal
Find what costs the agent most health and revives in Tartarus before the Fury room, and implement the fixes with the best evidence.
## Context
- live080 (17 December 2026, Mirror maxed for survival: three Death Defiances, +25 health): its second run still entered the Alecto fight on 18 of 150 health and died. Handoff 116's table shows most Fury losses began well below full health.
- Bridge logs `runtime/logs/live076.jsonl`, `live077`, `live078`, `live078b`, `live080` (still being written: read, never lock); runs under `runs/` with `episodes.jsonl`. Earlier ledger work: `runtime/analysis/damage_by_attacker_029_030.txt`, `runtime/analysis/live076/dmg.json`, handoffs 040, 046, 047.
- Policy: `agent/policy/heuristic.py`. Boon, hammer, shop and door choices: `agent/macro/rules.py`.
## Work
1. Over those sessions: health lost and revives spent per Tartarus room, by attacker, by room, and by what the hero was doing. Normalise by how often the attacker is present.
2. Damage output: time to clear, share of decisions spent attacking while a target is in reach, idle or walking time with no threat near, and how dealt damage and clear time vary with the hammer, boons and casts held. Is slow killing a cause of the health loss? Say what the data can and cannot show.
3. Health economy: healing offered and not taken (fountains, shop food, hearts, wells), using visible information.
4. Implement at most three changes with the best expected health saved, each replayed over the recorded rooms. Prefer simple, general changes over enemy-specific ones where the evidence allows.
## Scope
`agent/policy/`, `agent/macro/rules.py`, `agent/env/`, tests, this handoff. Not Alecto saw code (116) and not Grenadier or Pitcher code (117). No mod changes.
## Acceptance criteria
A ranked table of causes with health figures and sample sizes; each change with replay evidence and a test that fails on the old code; what only a live run can show.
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
