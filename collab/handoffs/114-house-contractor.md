# 114: Buy run-relevant House Contractor work
Status: OPEN
Owner: Codex
## Goal
The agent spends its idle gems on House Contractor items that make an escape attempt easier, as a normal player would, between runs and without supervision.
## Context
- The training save has about 290 escape attempts and, read by the lead off a screenshot's resource column, about 1,055 gems and 219 keys (icons inferred, not confirmed). Nothing has ever been bought from the Contractor.
- Costs, requirements and value: `docs/knowledge/meta_progression.md` section 2.5. Wanted, subject to your own check of the installed scripts: fountain chambers (Tartarus, Asphodel, Elysium), the regional keepsake rack, the Fated List only because it gates the fountain upgrades, both fountain upgrades. Nothing that raises difficulty, no decorations.
- Model to follow: the Mirror (`Sections.mirror` in `mod/AgentBridge.lua`, `agent/macro/mirror.py`, `agent/macro/house_route.py`, `agent/macro/house.py`, the House part of `scripts/run_agent.py`). Read what those do about stalls, STOP, unexpected screens, retries and confirming each purchase from the refreshed menu.
- Check that run_agent already copes with what the purchases add: fountain rooms as door choices and their use (`BlockExitUntilUsed`), the post-boss keepsake rack. Say what it does today for each and fix only what would stall a run.
## Scope
`mod/AgentBridge.lua`, `agent/macro/`, `agent/bridge/` if needed, the House part of `scripts/run_agent.py`, tests, this handoff. Not `agent/macro/mirror.py` (changed in 113) nor `agent/policy/`. Task 115 edits gifts and keepsakes in `agent/macro/house.py` and `house_route.py` in parallel: keep your changes there small.
## Acceptance criteria
- Any new hidden-value risk is listed field by field with the script line that draws it.
- A failed or unreachable Contractor never blocks starting a run; it is tried at most once per House visit.
- Unit tests for choice, confirmation, unaffordable, locked, frozen stream, STOP and an unexpected screen; mod tests pass; pyflakes clean.
- State what must be checked in the first live visit, and how the lead can tell from the log that it worked.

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
