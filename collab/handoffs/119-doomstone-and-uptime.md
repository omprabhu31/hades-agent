# 119: Doomstone fragments, and hits taken while standing idle
Status: OPEN
Owner: Codex
## Goal
Cut the two largest remaining Tartarus losses found by 118: the Doomstone mini-boss, and health lost while the hero stands still doing nothing.
## Context
- 118's report (branch fix/118-attrition, `collab/handoffs/118-tartarus-attrition.md`; data and scripts in `runtime/analysis/118/`): Doomstone fragments cost 731 health over 13 visits in `A_MiniBoss04` (769 in the room, five revives). 1,264 of 5,795 health was lost with an idle input. Only 5,813 of 32,951 decisions with a visible enemy within 240 units in line of sight pressed attack, special or cast. Longer fights lose more health (r = 0.61 within room names; not shown to be causal).
- Doomstone work so far: handoffs 040, 059. The policy is `agent/policy/heuristic.py`.
- 118 also found that buying the Heart first at 47/150 health left too little for an affordable meal in one pre-boss visit (`agent/macro/rules.py`).
## Work
1. Classify the idle decisions and the in-reach decisions without an attack: attack recovery or cooldown (the hero cannot act), a deliberate hold by a named rule, no safe heading, waiting for a cue, or unexplained. Count decisions and health for each, per rule. Cooldown is not waste; say how much really is.
2. Where a rule holds the hero still or keeps it from attacking without a matching visible threat, fix it. This is the main prize: shorter fights at no more risk.
3. Doomstone: what is drawn before the fragments hit, what the hero does, and the one change with the best evidence.
4. Pre-boss shop: at low health, buy an identified affordable meal before the Heart when both cannot be afforded.
## Scope
`agent/policy/`, `agent/env/`, `agent/macro/rules.py`, tests, this handoff. Not the Alecto saw, elite Witch or Grenadier and Pitcher code. No mod changes. Branch fix/119-uptime from fix/118-attrition.
## Acceptance criteria
The classification table; each change as its own commit with replay evidence across Tartarus, the Furies and Asphodel and a test that fails on the old code; what only a live run can show.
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
