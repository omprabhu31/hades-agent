# 116: Win more Fury fights, Alecto first
Status: OPEN
Owner: Codex
## Goal
Cut the health lost to the Furies, above all Alecto, with fixes backed by the recorded fights.
## Context
- live078 and live078b (17 December 2026, bridge logs `runtime/logs/live078*.jsonl`, runs `runs/20261217T092408Z*` and `runs/20261217T101726Z*`): Furies 4 of 9, Alecto 0 of 3, Megaera 1 of 2, Tisiphone 3 of 4; five of eight deaths. live076 the day before: 5 of 5 with nearly the same code, so part of this may be noise. Say so if the evidence points there.
- Alecto work so far: handoffs 064, 069, 076, 097, 100, 105 and `_alecto_*` in `agent/policy/heuristic.py`. Known gaps: enraged saws are not handled, and the rage pose is not always exported. Analyses: `runtime/analysis/alecto`.
- Mirror, gift and Contractor changes (113 to 115) are separate.
## Work
1. Table every Fury fight of live076, live077, live078 and live078b: health on entry, revives used, duration, health lost by attack, the boss's health left. Was the fight lost on dodging, on damage output, or on entering weak?
2. For Alecto: for each hit, what was drawn before it, what the hero did, and whether `obs` carried enough to dodge in time.
3. Implement at most three fixes, best expected health saved first. Replay them over all recorded Fury fights (Tisiphone and Megaera included) to show what changes and that other rooms do not.
## Scope
`agent/policy/heuristic.py`, related `agent/policy/` and `agent/env/` files, tests, this handoff. Task 117 works on Asphodel bombs in the same file: keep changes to Fury code paths. No mod changes; if a visible cue is missing from obs, describe it.
## Acceptance criteria
Report the table, the fixes with replay evidence, and what only a live run can show. New tests fail on the old code.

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
