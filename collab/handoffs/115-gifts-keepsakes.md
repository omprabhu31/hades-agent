# 115: Use the idle Nectar for keepsakes that win runs
Status: PARKED (built, not merged)
Owner: Grok
## Goal
The agent gifts Nectar to the House characters whose keepsakes help it finish a run, and equips the best keepsake it owns for the part of the run it is in.
## Context
- The save shows 92 Nectar. It owns only `MaxHealthKeepsakeTrait` (Cerberus) and `DirectionalArmorTrait`; the log now prints `gift {'target': None, 'status': 'no_eligible_target'}` on every visit.
- Code: `agent/macro/house.py` (gift_nectar, equip_keepsake), `agent/macro/house_route.py`, the House part of `scripts/run_agent.py`, `Sections.house` and `houseGifts` in `mod/AgentBridge.lua`. Knowledge: `docs/knowledge/meta_progression.md` section 2.3. Candidates to judge from the installed scripts: Skelly (Lucky Tooth), Achilles, Nyx, Hypnos, Dusa, Megaera, Thanatos.
- Why Lucky Tooth may matter: deaths are mostly in the Fury fights (first region boss) and Asphodel. Compare it with the Old Spiked Collar at its present rank using numbers from the scripts, and recommend one; make the choice a short ordered list that is easy to change.
- Past live trouble: NPC anchors block the hero outside small walk radii, and dialogue may open before the gift prompt.
## Scope
`agent/macro/house.py`, `agent/macro/house_route.py`, the House part of `scripts/run_agent.py`, `mod/AgentBridge.lua` only if a needed visible field is missing, tests, this handoff. Not `agent/macro/mirror.py`, not `agent/policy/`. Task 114 (House Contractor) edits the same area in parallel: keep changes local.
## Acceptance criteria
- One gift per character for the keepsake only, unless a further gift has a reason you can cite; a failed gift never blocks starting a run, and no character is retried without limit.
- Unit tests for target choice, missing characters, failure and the frozen-stream and STOP guards; pyflakes clean.
- State what the first live visit must show in the log.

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
