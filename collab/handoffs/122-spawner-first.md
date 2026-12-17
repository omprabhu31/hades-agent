# 122: Reach the spawner instead of farming what it spawns
Status: IN PROGRESS (round 2)
Owner: Codex
## Goal
When a visible spawner keeps producing enemies, the hero crosses to it and kills it, instead of fighting its spawns from the wrong bank until the step limit.
## Context
- live080 (seed 84), B_Combat02 at depth 18, log `runtime/logs/live080.jsonl` in the main checkout, frames about 65826 to 78900 (`"k": "obs"`, observation is a JSON string in `d.obs`). Inputs: `runs/20261217T143429Z-heuristic-live080/inputs.jsonl`. Read the log in a streaming way; it is over 650 MB and a game is running on this machine (use `nice -n 19`).
- The elite spawner (`LightSpawnerElite`) stood at (3692, 6571). From about frame 66800 the hero hovered at x 3400-3900, y 7350-7800 for about 11 minutes, killing over 100 `SwarmerElite`, with the spawner never hurt. Health went from 46 to 1, and at least one Death Defiance was used (count them from the log). Episode 63 ended in a step limit; episode 64 was the retry.
- At frame 78708 a dash "up_left" from (3492, 7447) landed at about (3256, 7188). From there the hero walked (3511, 7060), (3140, 7110), (3283, 6994), (3144, 6839), (3444, 6690) and killed the spawner within about 130 frames. So a route existed the whole time.
- Earlier work on this room and on banks: handoffs 094, 106, 108, 112. Brief 121 (standing still) is in progress on another branch and covers a hero that does not move; here the hero moves but never advances on the spawner.
## Scope
May edit: `agent/policy/`, new tests in `tests/`, this handoff's Report. Must not touch: `agent/env/`, `mod/`, `scripts/`, AGENTS.md, STATUS, LOG. Policy input is the visible observation only, never `info`. Do not touch the running game, `runtime/` or the main checkout's branch.
## Acceptance criteria
- State the cause with evidence: target choice, route search (budget, remembered failures, reset by each kill), dash gate, or a mix.
- A fix that is general (any spawner, any room), not keyed to this room or these coordinates.
- A regression test built from a small excerpt of the recorded geometry that fails before and passes after.
- Replay of other live080 rooms with the old and new policy: report how many decisions change and where.
- `python -m pytest -q` on the policy and navigation tests, pyflakes on `agent scripts`, through `/opt/miniconda3/bin/conda run -n hades`, at `nice -n 19`. Not the full suite while the game runs.
- Commit on `fix/122-spawner` only. No pushing. Live behaviour is untested unless a live run shows it: say so.
## Report
(owner fills in)
